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
        self._exchange_info_cache: Dict[str, Dict[str, Any]] = {}  # 交易规则缓存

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

        # 只记录成功执行的订单，失败订单不记录（避免污染历史记录）
        if not (result.success and result.executed):
            logger.debug("trading.skip_persist_failed_order",
                        symbol=request.symbol,
                        success=result.success,
                        executed=result.executed)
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

    async def _get_symbol_filters(self, symbol: str) -> Dict[str, Any]:
        """获取交易对的过滤器规则（带缓存）"""
        if symbol in self._exchange_info_cache:
            return self._exchange_info_cache[symbol]

        try:
            response = await self._client.get(
                f"https://api.binance.com/api/v3/exchangeInfo",
                params={"symbol": symbol}
            )
            response.raise_for_status()
            data = response.json()

            if not data.get("symbols"):
                logger.warning("trading.no_symbol_info", symbol=symbol)
                return {}

            symbol_info = data["symbols"][0]
            filters = {}

            for f in symbol_info.get("filters", []):
                filter_type = f.get("filterType")
                if filter_type == "LOT_SIZE":
                    filters["LOT_SIZE"] = {
                        "minQty": float(f["minQty"]),
                        "maxQty": float(f["maxQty"]),
                        "stepSize": float(f["stepSize"])
                    }
                elif filter_type == "MIN_NOTIONAL":
                    filters["MIN_NOTIONAL"] = {
                        "minNotional": float(f.get("minNotional", f.get("notional", 0)))
                    }
                elif filter_type == "PRICE_FILTER":
                    filters["PRICE_FILTER"] = {
                        "minPrice": float(f["minPrice"]),
                        "maxPrice": float(f["maxPrice"]),
                        "tickSize": float(f["tickSize"])
                    }

            self._exchange_info_cache[symbol] = filters
            logger.debug("trading.filters_cached", symbol=symbol, filters=filters)
            return filters

        except Exception as exc:
            logger.error("trading.get_filters_failed", symbol=symbol, error=str(exc))
            return {}

    def _normalize_quantity(self, quantity: float, filters: Dict[str, Any]) -> float:
        """根据LOT_SIZE规则规范化数量"""
        if not filters or "LOT_SIZE" not in filters:
            return quantity

        lot_size = filters["LOT_SIZE"]
        step_size = lot_size["stepSize"]
        min_qty = lot_size["minQty"]
        max_qty = lot_size["maxQty"]

        # 向下取整到stepSize的整数倍
        import math
        # 修复：使用format避免科学计数法，确保精度计算正确
        # 例如：stepSize=0.00001时，str()会返回"1e-05"导致精度计算错误
        precision = len(f"{step_size:.10f}".rstrip('0').split('.')[-1])
        normalized = math.floor(quantity / step_size) * step_size
        normalized = round(normalized, precision)

        # 检查范围
        if normalized < min_qty:
            logger.warning("trading.quantity_too_small",
                          original=quantity,
                          normalized=normalized,
                          min_qty=min_qty)
            return min_qty

        if normalized > max_qty:
            logger.warning("trading.quantity_too_large",
                          original=quantity,
                          normalized=normalized,
                          max_qty=max_qty)
            return max_qty

        logger.debug("trading.quantity_normalized",
                    original=quantity,
                    normalized=normalized,
                    step_size=step_size)
        return normalized

    async def _execute_real_order(self, request: TradingRequest) -> TradingResult:
        """执行实盘交易订单"""
        try:
            # 获取交易规则并规范化数量
            filters = await self._get_symbol_filters(request.symbol)

            normalized_qty = request.quantity
            if request.quantity is not None and filters:
                normalized_qty = self._normalize_quantity(request.quantity, filters)
                if normalized_qty != request.quantity:
                    logger.info("trading.quantity_adjusted",
                               symbol=request.symbol,
                               original=request.quantity,
                               normalized=normalized_qty)

            # 构建订单参数
            params = {
                "symbol": request.symbol,
                "side": request.side.value,
                "type": request.order_type.value,
            }

            # 添加规范化后的数量
            # 重要：币安API不接受科学计数法（1e-05），必须转换为普通小数格式（0.00001）
            if normalized_qty is not None:
                # 使用format确保不会出现科学计数法
                # 获取LOT_SIZE的精度来确定小数位数
                if filters:
                    # 修复：filters是字典，不是列表，直接用get获取
                    lot_size = filters.get("LOT_SIZE")
                    if lot_size:
                        step_size = lot_size["stepSize"]
                        # 修复：使用format避免科学计数法，确保精度计算正确
                        # 例如：stepSize=0.00001时，str()会返回"1e-05"导致精度计算错误
                        precision = len(f"{step_size:.10f}".rstrip('0').split('.')[-1])
                        # 格式化为固定精度的小数字符串
                        params["quantity"] = f"{normalized_qty:.{precision}f}"
                    else:
                        # 如果没有LOT_SIZE，使用默认8位精度
                        params["quantity"] = f"{normalized_qty:.8f}".rstrip('0').rstrip('.')
                else:
                    # 没有filters时的降级方案
                    params["quantity"] = f"{normalized_qty:.8f}".rstrip('0').rstrip('.')

            # 添加价格（限价单）
            if request.order_type == OrderType.LIMIT and request.price is not None:
                params["price"] = request.price
                params["timeInForce"] = "GTC"  # Good Till Cancelled

            # 注意：request.extra包含内部元数据（source, confidence, risk_level等）
            # 这些不应该发送给币安API，仅用于内部记录
            # 如果将来需要支持币安API的特殊参数（如newClientOrderId），
            # 应该在extra中使用特殊前缀并在这里过滤提取

            # 发送订单到币安
            response_data = await self._signed_post(
                endpoint="https://api.binance.com/api/v3/order",
                params=params
            )
            
            # 解析响应
            order_id = str(response_data.get("orderId", ""))
            filled_qty = float(response_data.get("executedQty", 0))
            
            # 计算平均价格（优先级：cummulativeQuoteQty > fills加权平均 > price字段）
            avg_price = 0.0
            if filled_qty > 0:
                # 方法1：使用cummulativeQuoteQty计算（最准确）
                cumulative_quote = response_data.get("cummulativeQuoteQty")
                if cumulative_quote and float(cumulative_quote) > 0:
                    avg_price = float(cumulative_quote) / filled_qty
                    logger.debug("trading.avg_price_from_cumulative", avg_price=avg_price)

                # 方法2：从fills中计算加权平均价格
                elif "fills" in response_data and response_data["fills"]:
                    total_cost = 0.0
                    total_qty = 0.0
                    for fill in response_data["fills"]:
                        fill_price = float(fill.get("price", 0))
                        fill_qty = float(fill.get("qty", 0))
                        total_cost += fill_price * fill_qty
                        total_qty += fill_qty
                    if total_qty > 0:
                        avg_price = total_cost / total_qty
                        logger.debug("trading.avg_price_from_fills", avg_price=avg_price, fills_count=len(response_data["fills"]))

                # 方法3：降级到price字段（限价单）
                elif response_data.get("price"):
                    avg_price = float(response_data["price"])
                    logger.debug("trading.avg_price_from_price_field", avg_price=avg_price)

            # 如果还是0，记录警告
            if avg_price == 0.0:
                logger.warning("trading.avg_price_zero",
                             filled_qty=filled_qty,
                             response_keys=list(response_data.keys()))
            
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

                # 先解析响应，获取币安错误详情
                data = response.json()

                # 检查币安API错误
                if isinstance(data, dict) and data.get("code"):
                    logger.error("binance.api_error_detail",
                               code=data.get("code"),
                               msg=data.get("msg"),
                               full_response=data)
                    raise Exception(f"Binance API error {data.get('code')}: {data.get('msg')}")

                # 检查HTTP状态码
                response.raise_for_status()
                return data


__all__ = [
    "TradingTool",
    "TradingMode",
    "OrderSide",
    "OrderType",
    "TradingRequest",
    "TradingResult",
]
