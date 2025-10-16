"""账户与持仓工具。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx
import structlog
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed

from lacopro.config.settings import Settings, get_settings
from lacopro.memory.store import Database
from lacopro.tools.base import AsyncTool
from lacopro.tools.market_data_tool import MarketDataTool, MarketDataError

logger = structlog.get_logger("portfolio_tool")

BINANCE_API_BASE = "https://api.binance.com"
BINANCE_FUTURES_API_BASE = "https://fapi.binance.com"


class PortfolioError(Exception):
    """Portfolio 工具异常。"""


@dataclass
class Balance:
    asset: str
    free: float
    locked: float
    raw: Dict[str, object] = field(default_factory=dict)

    @property
    def total(self) -> float:
        return self.free + self.locked


@dataclass
class Position:
    symbol: str
    quantity: float
    entry_price: float
    mark_price: float
    unrealized_pnl: float
    leverage: Optional[float] = None
    raw: Dict[str, object] = field(default_factory=dict)


@dataclass
class PortfolioSnapshot:
    balances: List[Balance]
    positions: List[Position]
    total_equity: float
    cash_balance: float
    last_updated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    margin_balance: float = 0.0
    unrealized_pnl: float = 0.0
    spot_equity: float = 0.0
    raw: Dict[str, object] = field(default_factory=dict)


class PortfolioTool(AsyncTool):
    """持仓管理工具，当前实现 Spot 账户快照获取。"""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spot_client: Optional[httpx.AsyncClient] = None,
        futures_client: Optional[httpx.AsyncClient] = None,
        market_data_tool: Optional[MarketDataTool] = None,
        database: Optional[Database] = None,
        recv_window: int = 5000,
        quote_asset: str = "USDT",
    ) -> None:
        self.settings = settings or get_settings()
        self.recv_window = recv_window
        self._spot_client_provided = spot_client is not None
        self._futures_client_provided = futures_client is not None
        self._spot_client = spot_client or httpx.AsyncClient(
            timeout=10.0, base_url=BINANCE_API_BASE
        )
        self._futures_client = futures_client or httpx.AsyncClient(
            timeout=10.0, base_url=BINANCE_FUTURES_API_BASE
        )
        self._market_data_tool = market_data_tool or None
        self._market_data_tool_provided = market_data_tool is not None
        self._database = database
        self._quote_asset = quote_asset.upper()

    async def fetch_snapshot(self) -> PortfolioSnapshot:
        """获取现货账户快照。"""

        spot_task = self._signed_get(self._spot_client, "/api/v3/account")
        futures_task = self._signed_get(self._futures_client, "/fapi/v2/account")
        position_task = self._signed_get(self._futures_client, "/fapi/v2/positionRisk")

        account, futures_account, position_risks = await asyncio.gather(
            spot_task, futures_task, position_task
        )

        balances: List[Balance] = []
        for item in account.get("balances", []):
            try:
                free = float(item["free"])
                locked = float(item["locked"])
            except (KeyError, ValueError) as exc:
                raise ValueError(f"Invalid balance payload: {item}") from exc

            if free == 0 and locked == 0:
                continue

            balances.append(
                Balance(asset=item["asset"], free=free, locked=locked, raw=item)
            )

        positions: List[Position] = []
        total_unrealized = 0.0

        # 1. 添加合约持仓（futures positions）
        for item in position_risks:
            try:
                quantity = float(item["positionAmt"])
                if quantity == 0.0:
                    continue
                entry_price = float(item["entryPrice"])
                symbol = item.get("symbol", "")

                # 获取实时市场价格（不依赖positionRisk API的markPrice）
                mark_price = float(item["markPrice"])  # 降级方案
                try:
                    # 尝试获取实时价格
                    if self._market_data_tool:
                        ticker = await self._market_data_tool.fetch_ticker(symbol)
                        mark_price = ticker.last_price
                    else:
                        # 直接调用币安API获取实时价格
                        price_response = await self._futures_client.get(
                            "/fapi/v1/ticker/price",
                            params={"symbol": symbol}
                        )
                        price_data = price_response.json()
                        mark_price = float(price_data.get("price", mark_price))

                    logger.debug("portfolio.futures_realtime_price",
                                symbol=symbol,
                                api_mark_price=float(item["markPrice"]),
                                realtime_price=mark_price)
                except Exception as price_exc:
                    logger.warning("portfolio.futures_price_fetch_failed",
                                  symbol=symbol,
                                  error=str(price_exc))
                    # 保持使用API返回的markPrice

                # 重新计算未实现盈亏（使用实时价格）
                unrealized_pnl = (mark_price - entry_price) * quantity
                leverage = float(item.get("leverage", 0.0)) or None
            except (KeyError, ValueError) as exc:
                raise PortfolioError(f"Invalid futures position payload: {item}") from exc

            positions.append(
                Position(
                    symbol=symbol,
                    quantity=quantity,
                    entry_price=entry_price,
                    mark_price=mark_price,
                    unrealized_pnl=unrealized_pnl,
                    leverage=leverage,
                    raw=item,
                )
            )
            total_unrealized += unrealized_pnl

        # 2. 添加现货持仓（spot positions）
        for balance in balances:
            # 跳过稳定币
            if balance.asset.upper() in {"USDT", "BUSD", "USDC", "DAI"}:
                continue

            # 只统计有余额的资产
            if balance.total <= 0:
                continue

            symbol = f"{balance.asset.upper()}USDT"

            try:
                # 获取实时市场价格
                mark_price = 0.0
                if self._market_data_tool:
                    try:
                        ticker = await self._market_data_tool.fetch_ticker(symbol)
                        mark_price = ticker.last_price
                    except Exception:
                        pass

                if mark_price == 0.0:
                    price_response = await self._spot_client.get(
                        "/api/v3/ticker/price",
                        params={"symbol": symbol}
                    )
                    price_data = price_response.json()
                    mark_price = float(price_data.get("price", 0.0))

                # 从交易历史计算真实成本价
                entry_price = await self._calculate_cost_basis(symbol, balance.total)
                if entry_price == 0.0:
                    entry_price = mark_price  # 降级：无交易记录时用当前价

                # 计算盈亏和持仓价值
                position_value = mark_price * balance.total
                unrealized_pnl = (mark_price - entry_price) * balance.total

                # 过滤掉价值小于1 USDT的持仓
                if position_value < 1.0:
                    logger.debug("portfolio.spot_position_too_small",
                                symbol=symbol,
                                value=position_value)
                    continue

                positions.append(
                    Position(
                        symbol=symbol,
                        quantity=balance.total,
                        entry_price=entry_price,
                        mark_price=mark_price,
                        unrealized_pnl=unrealized_pnl,
                        leverage=None,
                        raw={"type": "spot", "balance": balance.raw},
                    )
                )
                total_unrealized += unrealized_pnl

            except Exception as exc:
                logger.warning(
                    "portfolio.spot_position_error",
                    symbol=symbol,
                    error=str(exc)
                )

        # 先将 USDT 余额作为 cash_balance；总权益待引入估值逻辑。
        cash_balance = next(
            (b.total for b in balances if b.asset.upper() in {"USDT", "BUSD"}),
            0.0,
        )
        spot_equity = cash_balance + await self._estimate_spot_equity(balances)
        futures_wallet = float(futures_account.get("totalWalletBalance", 0.0))
        margin_balance = float(futures_account.get("totalMarginBalance", futures_wallet))
        total_unrealized = float(futures_account.get("totalUnrealizedProfit", total_unrealized))
        total_equity = spot_equity + futures_wallet + total_unrealized

        snapshot = PortfolioSnapshot(
            balances=balances,
            positions=positions,
            total_equity=total_equity,
            cash_balance=cash_balance,
            margin_balance=margin_balance,
            unrealized_pnl=total_unrealized,
            spot_equity=spot_equity,
            raw={
                "spot_account": account,
                "futures_account": futures_account,
                "position_risk": position_risks,
            },
        )

        logger.info(
            "portfolio.snapshot.retrieved",
            balances=len(balances),
            positions=len(positions),
            total_equity=total_equity,
        )

        await self._persist_snapshot(snapshot)
        return snapshot

    async def _signed_get(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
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
                response = await client.get(
                    endpoint,
                    params=signed_params,
                    headers={"X-MBX-APIKEY": self.settings.binance_api_key},
                )
                response.raise_for_status()
                data = response.json()
                if isinstance(data, dict) and data.get("code"):
                    raise PortfolioError(f"Binance error: {data}")
                return data

    async def close(self) -> None:
        if not self._spot_client_provided:
            await self._spot_client.aclose()
        if not self._futures_client_provided:
            await self._futures_client.aclose()
        if self._market_data_tool and not self._market_data_tool_provided:
            close_callable = getattr(self._market_data_tool, "close", None)
            if close_callable:
                await close_callable()

    async def _persist_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        if not self._database:
            return
        try:
            await self._database.record_snapshot(
                total_equity=snapshot.total_equity,
                cash_balance=snapshot.cash_balance,
                positions_count=len(snapshot.positions),
                balances_count=len(snapshot.balances),
                raw=snapshot.raw,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("portfolio.snapshot.persist_failed", error=str(exc))

    async def _estimate_spot_equity(self, balances: List[Balance]) -> float:
        tool = self._ensure_market_data_tool()
        if not tool:
            return 0.0

        total = 0.0
        tasks = []
        assets = []
        for balance in balances:
            asset = balance.asset.upper()
            if asset == self._quote_asset:
                continue
            assets.append((asset, balance.total))
            tasks.append(self._fetch_asset_price(asset))

        if not tasks:
            return 0.0

        prices = await asyncio.gather(*tasks, return_exceptions=True)
        for (asset, amount), price in zip(assets, prices):
            if isinstance(price, Exception):
                logger.warning("portfolio.price_fetch_failed", asset=asset, error=str(price))
                continue
            total += amount * price
        return total

    async def _fetch_asset_price(self, asset: str) -> float:
        if not self._market_data_tool:
            return 0.0
        symbol = f"{asset}{self._quote_asset}"
        tool = self._ensure_market_data_tool()
        if not tool:
            raise MarketDataError("market data tool unavailable")
        ticker = await tool.fetch_ticker(symbol)
        return ticker.last_price

    def _ensure_market_data_tool(self) -> Optional[MarketDataTool]:
        if self._market_data_tool is None:
            try:
                self._market_data_tool = MarketDataTool(settings=self.settings)
                self._market_data_tool_provided = False
            except Exception as exc:  # noqa: BLE001
                logger.warning("portfolio.market_tool_init_failed", error=str(exc))
                return None
        return self._market_data_tool

    async def _calculate_cost_basis(self, symbol: str, current_quantity: float) -> float:
        """从交易历史计算加权平均成本价（正确的FIFO实现）。

        Args:
            symbol: 交易对符号
            current_quantity: 当前持仓数量

        Returns:
            加权平均成本价，如果无法计算返回0.0
        """
        if not self._database:
            return 0.0

        try:
            from collections import deque
            from sqlmodel import select
            from lacopro.memory.models import TradeLog

            async with self._database.session() as session:
                # 查询该交易对的所有交易记录（买入+卖出，按时间正序）
                result = await session.exec(
                    select(TradeLog)
                    .where(TradeLog.symbol == symbol)
                    .order_by(TradeLog.executed_at.asc())
                )
                trades = result.all()

                if not trades:
                    logger.debug("portfolio.no_trade_history", symbol=symbol)
                    return 0.0

                # FIFO库存队列：每个元素是 (quantity, price)
                inventory = deque()

                for trade in trades:
                    if trade.side == "BUY":
                        # 跳过无效记录（price=0是失败订单的遗留数据）
                        if trade.price == 0.0:
                            logger.debug("portfolio.skip_invalid_buy",
                                        symbol=symbol,
                                        qty=trade.quantity,
                                        price=trade.price)
                            continue

                        # 买入：加入库存队列
                        inventory.append((trade.quantity, trade.price))

                    elif trade.side == "SELL":
                        # 卖出：从库存队列中FIFO消耗
                        remaining_to_sell = trade.quantity

                        while remaining_to_sell > 0 and inventory:
                            oldest_qty, oldest_price = inventory[0]

                            if oldest_qty <= remaining_to_sell:
                                # 完全卖出这一批
                                inventory.popleft()
                                remaining_to_sell -= oldest_qty
                            else:
                                # 部分卖出，更新剩余数量
                                inventory[0] = (oldest_qty - remaining_to_sell, oldest_price)
                                remaining_to_sell = 0

                        if remaining_to_sell > 0:
                            logger.warning("portfolio.sell_exceeds_inventory",
                                          symbol=symbol,
                                          excess_qty=remaining_to_sell)

                # 计算库存的加权平均成本
                if not inventory:
                    logger.debug("portfolio.empty_inventory", symbol=symbol)
                    return 0.0

                total_cost = 0.0
                total_qty = 0.0

                for qty, price in inventory:
                    total_cost += qty * price
                    total_qty += qty

                if total_qty > 0:
                    avg_cost = total_cost / total_qty
                    logger.debug(
                        "portfolio.fifo_cost_basis_calculated",
                        symbol=symbol,
                        inventory_qty=total_qty,
                        current_qty=current_quantity,
                        avg_cost=avg_cost,
                        inventory_batches=len(inventory)
                    )
                    return avg_cost
                else:
                    return 0.0

        except Exception as exc:
            logger.warning("portfolio.cost_basis_calculation_failed",
                          symbol=symbol,
                          error=str(exc))
            return 0.0

    def calculate_position_size(
        self,
        symbol: str,
        total_equity: float,
        current_price: float,
        risk_level: str,
        confidence: float,
        current_positions_count: int,
    ) -> Dict[str, Any]:
        """智能计算建议仓位大小。

        Args:
            symbol: 交易对
            total_equity: 总权益（USDT）
            current_price: 当前价格
            risk_level: 风险等级 (HIGH/MEDIUM/LOW)
            confidence: 置信度 (0-1)
            current_positions_count: 当前持仓数量

        Returns:
            {
                "suggested_usdt": 50.0,      # 建议投入USDT
                "suggested_quantity": 0.02,  # 建议购买数量
                "position_ratio": 0.1,       # 占总权益比例
                "max_positions_reached": False,  # 是否达到最大持仓数
                "reason": "风险LOW+置信度0.8，建议10%仓位"
            }
        """

        # 最大持仓数量限制
        MAX_POSITIONS = 3

        if current_positions_count >= MAX_POSITIONS:
            logger.warning(
                "portfolio.max_positions_reached",
                current=current_positions_count,
                max=MAX_POSITIONS
            )
            return {
                "suggested_usdt": 0.0,
                "suggested_quantity": 0.0,
                "position_ratio": 0.0,
                "max_positions_reached": True,
                "reason": f"已达到最大持仓数量{MAX_POSITIONS}，建议HOLD"
            }

        # 风险等级对应的仓位范围
        risk_ranges = {
            "LOW": (0.10, 0.15),      # 10-15%
            "MEDIUM": (0.05, 0.10),   # 5-10%
            "HIGH": (0.03, 0.05),     # 3-5%
        }

        # 获取仓位范围
        min_ratio, max_ratio = risk_ranges.get(risk_level.upper(), (0.05, 0.10))

        # 根据置信度调整：
        # confidence > 0.8: 使用上限
        # 0.6 < confidence < 0.8: 使用中位数
        # confidence < 0.6: 使用下限
        if confidence >= 0.8:
            ratio = max_ratio
        elif confidence >= 0.6:
            ratio = (min_ratio + max_ratio) / 2
        else:
            ratio = min_ratio

        # 根据当前持仓数量调整（风险分散）
        position_adjustment = {
            0: 1.0,    # 无持仓，可用全额
            1: 0.9,    # 1个持仓，降低10%
            2: 0.75,   # 2个持仓，降低25%
        }
        ratio *= position_adjustment.get(current_positions_count, 0.5)

        # 计算建议投入金额
        suggested_usdt = total_equity * ratio
        suggested_quantity = suggested_usdt / current_price if current_price > 0 else 0.0

        reason = (
            f"风险{risk_level}+置信度{confidence:.2f}，"
            f"建议{ratio*100:.1f}%仓位"
        )
        if current_positions_count > 0:
            reason += f"（已有{current_positions_count}个持仓，降低比例）"

        result = {
            "suggested_usdt": round(suggested_usdt, 2),
            "suggested_quantity": round(suggested_quantity, 6),
            "position_ratio": round(ratio, 4),
            "max_positions_reached": False,
            "reason": reason
        }

        logger.info(
            "portfolio.position_size_calculated",
            symbol=symbol,
            risk_level=risk_level,
            confidence=confidence,
            current_positions=current_positions_count,
            **result
        )

        return result


__all__ = [
    "PortfolioTool",
    "PortfolioSnapshot",
    "Position",
    "Balance",
    "PortfolioError",
]
