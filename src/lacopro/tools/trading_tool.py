"""交易执行工具（支持 dry-run 和实盘交易）。"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
import structlog
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed

from lacopro.config.settings import Settings, get_settings
from lacopro.memory.store import Database
from lacopro.tools.base import AsyncTool

logger = structlog.get_logger("trading_tool")


class TradingMode(str, Enum):
    DRY_RUN = "dry_run"
    REAL = "real"


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


@dataclass
class TradingRequest:
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Optional[float] = None
    price: Optional[float] = None
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TradingResult:
    success: bool
    executed: bool
    order_id: Optional[str]
    filled_quantity: float
    avg_price: float
    raw_response: Dict[str, Any]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class TradingTool(AsyncTool):
    """交易执行工具。

    - 默认 dry-run，记录模拟执行结果。
    - REAL 模式接入币安交易 API，执行真实交易。
    """

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        mode: TradingMode = TradingMode.DRY_RUN,
        client: Optional[httpx.AsyncClient] = None,
        database: Optional[Database] = None,
        recv_window: int = 5000,
    ) -> None:
        self.settings = settings or get_settings()
        self.mode = mode
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=30.0)
        self._dry_run_orders: list[TradingResult] = []
        self._lock = asyncio.Lock()
        self._database = database
        self.recv_window = recv_window

    def set_mode(self, mode: TradingMode) -> None:
        logger.info("trading.mode_change", old=self.mode.value, new=mode.value)
        self.mode = mode

    async def place_order(self, request: TradingRequest) -> TradingResult:
        logger.info("trading.place_order", mode=self.mode.value, request=request)
        if self.mode is TradingMode.DRY_RUN:
            return await self._simulate_order(request)
        return await self._execute_real_order(request)

    async def cancel_order(self, order_id: str) -> TradingResult:
        logger.info("trading.cancel_order", mode=self.mode.value, order_id=order_id)
        if self.mode is TradingMode.DRY_RUN:
            result = TradingResult(
                success=True,
                executed=False,
                order_id=order_id,
                filled_quantity=0.0,
                avg_price=0.0,
                raw_response={"mode": "dry_run", "action": "cancel"},
            )
            async with self._lock:
                self._dry_run_orders.append(result)
            return result
        return await self._cancel_real_order(order_id)

    async def _simulate_order(self, request: TradingRequest) -> TradingResult:
        async with self._lock:
            filled_qty = request.quantity or 0.0
            avg_price = request.price or 0.0
            result = TradingResult(
                success=True,
                executed=True,
                order_id=f"dry-{len(self._dry_run_orders)+1}",
                filled_quantity=filled_qty,
                avg_price=avg_price,
                raw_response={
                    "mode": "dry_run",
                    "side": request.side.value,
                    "type": request.order_type.value,
                    "extra": request.extra,
                },
            )
            self._dry_run_orders.append(result)
            logger.debug("trading.dry_run_recorded", result=result)

        await self._persist_trade(request, result)
        return result

    async def list_dry_run_orders(self) -> list[TradingResult]:
        async with self._lock:
            return list(self._dry_run_orders)

    async def close(self) -> None:
        if not self._client_provided:
            await self._client.aclose()

    async def _persist_trade(
        self, request: TradingRequest, result: TradingResult
    ) -> None:
        if not self._database:
            return
        try:
            raw_payload = {
                "request": {
                    "symbol": request.symbol,
                    "side": request.side.value,
                    "order_type": request.order_type.value,
                    "quantity": request.quantity,
                    "price": request.price,
                    "extra": request.extra,
                },
                "result": {
                    "success": result.success,
                    "executed": result.executed,
                    "order_id": result.order_id,
                    "filled_quantity": result.filled_quantity,
                    "avg_price": result.avg_price,
                    "raw_response": result.raw_response,
                    "created_at": result.created_at.isoformat(),
                },
            }
            await self._database.log_trade(
                symbol=request.symbol,
                side=request.side.value,
                quantity=result.filled_quantity or (request.quantity or 0.0),
                price=result.avg_price or (request.price or 0.0),
                mode=self.mode.value,
                order_id=result.order_id,
                raw=raw_payload,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("trading.persist_failed", error=str(exc))

    async def _execute_real_order(self, request: TradingRequest) -> TradingResult:
        """执行实盘交易订单"""
        try:
            # 构建订单参数
            params = {
                "symbol": request.symbol,
                "side": request.side.value,
                "type": request.order_type.value,
            }
            
            # 添加数量
            if request.quantity is not None:
                if request.order_type == OrderType.MARKET:
                    params["quoteOrderQty"] = request.quantity  # 市价单使用报价数量
                else:
                    params["quantity"] = request.quantity
            
            # 添加价格（限价单）
            if request.order_type == OrderType.LIMIT and request.price is not None:
                params["price"] = request.price
                params["timeInForce"] = "GTC"  # Good Till Cancelled
            
            # 添加额外参数
            params.update(request.extra)
            
            # 发送订单到币安
            response_data = await self._signed_post(
                endpoint="https://api.binance.com/api/v3/order",
                params=params
            )
            
            # 解析响应
            order_id = str(response_data.get("orderId", ""))
            filled_qty = float(response_data.get("executedQty", 0))
            
            # 计算平均价格
            if filled_qty > 0 and response_data.get("cummulativeQuoteQty"):
                avg_price = float(response_data["cummulativeQuoteQty"]) / filled_qty
            else:
                avg_price = float(response_data.get("price", 0))
            
            result = TradingResult(
                success=True,
                executed=response_data.get("status") == "FILLED",
                order_id=order_id,
                filled_quantity=filled_qty,
                avg_price=avg_price,
                raw_response=response_data,
            )
            
            logger.info("trading.real_order_success", 
                       symbol=request.symbol, 
                       order_id=order_id,
                       filled_qty=filled_qty,
                       avg_price=avg_price)
            
            await self._persist_trade(request, result)
            return result
            
        except Exception as exc:
            logger.exception("trading.real_order_failed", 
                           symbol=request.symbol,
                           error=str(exc))
            
            result = TradingResult(
                success=False,
                executed=False,
                order_id=None,
                filled_quantity=0.0,
                avg_price=0.0,
                raw_response={"error": str(exc)},
            )
            
            await self._persist_trade(request, result)
            return result

    async def _cancel_real_order(self, order_id: str) -> TradingResult:
        """取消实盘交易订单"""
        try:
            # 需要symbol来取消订单，这里简化处理
            # 实际应用中可能需要维护订单ID到symbol的映射
            logger.warning("trading.cancel_not_implemented", 
                         order_id=order_id,
                         reason="需要symbol参数")
            
            result = TradingResult(
                success=False,
                executed=False,
                order_id=order_id,
                filled_quantity=0.0,
                avg_price=0.0,
                raw_response={"error": "Cancel not implemented - need symbol"},
            )
            
            return result
            
        except Exception as exc:
            logger.exception("trading.cancel_failed", 
                           order_id=order_id,
                           error=str(exc))
            
            return TradingResult(
                success=False,
                executed=False,
                order_id=order_id,
                filled_quantity=0.0,
                avg_price=0.0,
                raw_response={"error": str(exc)},
            )

    async def _signed_post(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """发送签名的POST请求到币安API"""
        if params is None:
            params = {}
            
        params.update({
            "timestamp": int(time.time() * 1000),
            "recvWindow": self.recv_window,
        })

        query = urlencode(params)
        signature = hmac.new(
            self.settings.binance_secret_key.encode("utf-8"),
            query.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        signed_params = dict(params)
        signed_params["signature"] = signature

        async for attempt in AsyncRetrying(
            reraise=True,
            stop=stop_after_attempt(3),
            wait=wait_fixed(1),
            retry=retry_if_exception_type(httpx.HTTPError),
        ):
            with attempt:
                response = await self._client.post(
                    endpoint,
                    data=signed_params,  # POST请求使用data而不是params
                    headers={"X-MBX-APIKEY": self.settings.binance_api_key},
                )
                response.raise_for_status()
                data = response.json()
                if isinstance(data, dict) and data.get("code"):
                    raise Exception(f"Binance API error: {data}")
                return data


__all__ = [
    "TradingTool",
    "TradingMode",
    "OrderSide",
    "OrderType",
    "TradingRequest",
    "TradingResult",
]
