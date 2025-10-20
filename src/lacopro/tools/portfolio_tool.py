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
        MAX_POSITIONS = 7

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
            1: 0.95,   # 1个持仓，降低5%
            2: 0.90,   # 2个持仓，降低10%
            3: 0.85,   # 3个持仓，降低15%
            4: 0.75,   # 4个持仓，降低25%
            5: 0.65,   # 5个持仓，降低35%
            6: 0.55,   # 6个持仓，降低45%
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

    async def analyze_trading_performance(self, days: int = 7) -> Dict[str, Any]:
        """分析最近的交易表现，让AI自己反思策略质量。

        Args:
            days: 分析最近多少天的交易（默认7天）

        Returns:
            包含交易统计、币种分布、策略问题、对比基准的完整分析报告
        """
        if not self._database:
            logger.warning("portfolio.analyze_performance.no_database")
            return {
                "error": "数据库未初始化",
                "分析提示": "无法分析交易表现，数据库连接不可用"
            }

        try:
            from datetime import timedelta
            from sqlmodel import select, func
            from lacopro.memory.models import TradeLog, TradingPlanRecord

            # 计算时间范围
            cutoff_time = datetime.now(timezone.utc) - timedelta(days=days)

            async with self._database.session() as session:
                # 1. 查询所有交易记录
                result = await session.exec(
                    select(TradeLog)
                    .where(TradeLog.executed_at >= cutoff_time)
                    .where(TradeLog.mode == "real")  # 只统计实盘交易
                    .order_by(TradeLog.executed_at.asc())
                )
                trades = result.all()

                if not trades:
                    return {
                        "分析周期": f"最近{days}天",
                        "交易统计": {"总交易次数": 0},
                        "分析结论": "暂无交易记录"
                    }

                # 2. 计算交易统计
                total_trades = len(trades)
                buy_trades = [t for t in trades if t.side == "BUY"]
                sell_trades = [t for t in trades if t.side == "SELL"]

                # 计算总手续费（币安现货手续费0.1%）
                total_fee_rate = 0.001  # 0.1%
                total_fees = sum(t.quantity * t.price * total_fee_rate for t in trades)

                # 2.5 分析交易频率趋势（关键：让AI看到时间维度的变化）
                now = datetime.now(timezone.utc)
                day_1_ago = now - timedelta(days=1)
                day_3_ago = now - timedelta(days=3)

                # 处理时区：确保比较的时间都有时区信息
                def ensure_aware(dt):
                    """确保datetime有时区信息"""
                    if dt.tzinfo is None:
                        return dt.replace(tzinfo=timezone.utc)
                    return dt

                trades_last_1d = [t for t in trades if ensure_aware(t.executed_at) >= day_1_ago]
                trades_last_3d = [t for t in trades if ensure_aware(t.executed_at) >= day_3_ago]

                count_1d = len(trades_last_1d)
                count_3d = len(trades_last_3d)
                count_7d = total_trades

                # 计算日均交易次数
                avg_per_day_7d = count_7d / days
                avg_per_day_3d = count_3d / 3 if count_3d > 0 else 0
                avg_per_day_1d = count_1d  # 1天就是日均

                # 判断趋势
                def analyze_trend(recent: float, baseline: float) -> str:
                    """分析趋势：recent相比baseline的变化"""
                    if baseline == 0:
                        return "无基准数据"
                    ratio = recent / baseline
                    if ratio < 0.3:
                        return "显著下降 ✅"
                    elif ratio < 0.7:
                        return "明显下降 ✅"
                    elif ratio < 1.3:
                        return "基本稳定"
                    elif ratio < 2.0:
                        return "明显上升 ⚠️"
                    else:
                        return "显著上升 ⚠️"

                trend_1d_vs_7d = analyze_trend(avg_per_day_1d, avg_per_day_7d)
                trend_3d_vs_7d = analyze_trend(avg_per_day_3d, avg_per_day_7d)

                # 综合趋势判断
                if "显著下降" in trend_1d_vs_7d or "明显下降" in trend_1d_vs_7d:
                    overall_trend = "交易频率显著改善，问题正在解决"
                elif "显著上升" in trend_1d_vs_7d or "明显上升" in trend_1d_vs_7d:
                    overall_trend = "交易频率恶化，需要警惕"
                elif avg_per_day_1d == 0 and avg_per_day_7d > 10:
                    overall_trend = "已完全暂停交易，可能过度矫正"
                else:
                    overall_trend = "交易频率基本稳定"

                frequency_trend = {
                    "最近1天交易": f"{count_1d}次",
                    "最近3天交易": f"{count_3d}次",
                    f"最近{days}天交易": f"{count_7d}次",
                    "日均交易（1天）": f"{avg_per_day_1d:.1f}次/天",
                    "日均交易（3天）": f"{avg_per_day_3d:.1f}次/天",
                    "日均交易（7天）": f"{avg_per_day_7d:.1f}次/天",
                    "1天趋势": trend_1d_vs_7d,
                    "3天趋势": trend_3d_vs_7d,
                    "综合评估": overall_trend
                }

                # 计算实际盈亏（简化版：只考虑已平仓的交易对）
                realized_pnl = 0.0
                symbol_positions = {}  # {symbol: [(buy_price, quantity), ...]}

                for trade in trades:
                    symbol = trade.symbol
                    if symbol not in symbol_positions:
                        symbol_positions[symbol] = []

                    if trade.side == "BUY":
                        symbol_positions[symbol].append((trade.price, trade.quantity))
                    elif trade.side == "SELL":
                        # 计算这次卖出的盈亏（FIFO）
                        sell_qty = trade.quantity
                        sell_price = trade.price

                        while sell_qty > 0 and symbol_positions[symbol]:
                            buy_price, buy_qty = symbol_positions[symbol][0]
                            if buy_qty <= sell_qty:
                                # 完全卖出这个批次
                                realized_pnl += (sell_price - buy_price) * buy_qty
                                sell_qty -= buy_qty
                                symbol_positions[symbol].pop(0)
                            else:
                                # 部分卖出
                                realized_pnl += (sell_price - buy_price) * sell_qty
                                symbol_positions[symbol][0] = (buy_price, buy_qty - sell_qty)
                                sell_qty = 0

                # 3. 分析币种分布
                from collections import Counter, defaultdict

                symbol_stats = defaultdict(lambda: {
                    "交易次数": 0,
                    "买入次数": 0,
                    "卖出次数": 0,
                    "总成交额": 0.0,
                    "交易时间": []
                })

                for trade in trades:
                    symbol = trade.symbol
                    symbol_stats[symbol]["交易次数"] += 1
                    if trade.side == "BUY":
                        symbol_stats[symbol]["买入次数"] += 1
                    else:
                        symbol_stats[symbol]["卖出次数"] += 1
                    symbol_stats[symbol]["总成交额"] += trade.quantity * trade.price
                    symbol_stats[symbol]["交易时间"].append(trade.executed_at)

                # 计算平均持仓时间和交易频率
                for symbol, stats in symbol_stats.items():
                    times = sorted(stats["交易时间"])
                    if len(times) >= 2:
                        intervals = [(times[i+1] - times[i]).total_seconds() / 60
                                    for i in range(len(times) - 1)]
                        stats["平均交易间隔（分钟）"] = round(sum(intervals) / len(intervals), 1) if intervals else 0
                    else:
                        stats["平均交易间隔（分钟）"] = 0
                    del stats["交易时间"]  # 删除时间列表，不返回

                # 找出交易最频繁的币种
                top_traded = sorted(
                    symbol_stats.items(),
                    key=lambda x: x[1]["交易次数"],
                    reverse=True
                )[:5]

                # 4. 识别策略问题
                strategy_issues = []

                # 检测过度交易
                for symbol, stats in top_traded:
                    if stats["交易次数"] > 30:  # 7天内交易超过30次
                        avg_interval = stats["平均交易间隔（分钟）"]
                        strategy_issues.append(
                            f"⚠️ {symbol}过度交易：{days}天内交易{stats['交易次数']}次，"
                            f"平均{avg_interval:.0f}分钟一次，手续费消耗严重"
                        )

                # 检测主流币缺失
                mainstream_coins = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
                mainstream_trades = sum(
                    symbol_stats.get(coin, {}).get("交易次数", 0)
                    for coin in mainstream_coins
                )
                mainstream_ratio = mainstream_trades / total_trades if total_trades > 0 else 0

                if mainstream_ratio < 0.1:  # 主流币交易占比<10%
                    strategy_issues.append(
                        f"⚠️ 主流币交易严重不足：{mainstream_ratio*100:.1f}%占比，"
                        f"过度集中在高波动小币种"
                    )

                # 检测短线低效（买入后很快卖出）
                quick_trades = 0
                for trade in sell_trades:
                    # 查找对应的买入时间
                    for buy_trade in reversed(buy_trades):
                        if buy_trade.symbol == trade.symbol and buy_trade.executed_at < trade.executed_at:
                            hold_duration = (trade.executed_at - buy_trade.executed_at).total_seconds() / 3600
                            if hold_duration < 1:  # 持仓时间<1小时
                                quick_trades += 1
                            break

                quick_trade_ratio = quick_trades / len(sell_trades) if sell_trades else 0
                if quick_trade_ratio > 0.5:
                    strategy_issues.append(
                        f"⚠️ 短线交易过多：{quick_trade_ratio*100:.0f}%的卖出发生在买入后1小时内，"
                        f"难以覆盖手续费成本"
                    )

                # 5. 对比基准（BTC持有策略）
                # 获取BTC在分析周期内的涨跌幅
                try:
                    btc_benchmark = "无法获取"
                    if self._market_data_tool:
                        from lacopro.tools.market_data_tool import Interval

                        # 获取BTC的K线数据
                        btc_klines = await self._market_data_tool.fetch_klines(
                            "BTCUSDT",
                            interval=Interval.ONE_DAY,
                            limit=days + 1
                        )

                        if len(btc_klines) >= 2:
                            start_price = btc_klines[0].close
                            end_price = btc_klines[-1].close
                            btc_return = ((end_price - start_price) / start_price) * 100
                            btc_benchmark = f"{btc_return:+.2f}%"
                except Exception as e:
                    logger.warning("portfolio.analyze_performance.btc_benchmark_error", error=str(e))

                # 6. 计算当前策略收益率
                # 获取初始权益（从最早的portfolio_snapshot）
                initial_equity_result = await session.exec(
                    select(func.min(TradingPlanRecord.created_at))
                    .where(TradingPlanRecord.created_at >= cutoff_time)
                )

                current_snapshot = await self.fetch_snapshot()
                current_equity = current_snapshot.total_equity

                # 简化计算：实际盈亏 - 手续费
                net_pnl = realized_pnl - total_fees
                net_return_pct = (net_pnl / current_equity) * 100 if current_equity > 0 else 0

                # 7. 生成分析报告
                analysis = {
                    "分析周期": f"最近{days}天",
                    "交易统计": {
                        "总交易次数": total_trades,
                        "买入次数": len(buy_trades),
                        "卖出次数": len(sell_trades),
                        "总手续费消耗": f"{total_fees:.2f} USDT",
                        "已实现盈亏": f"{realized_pnl:+.2f} USDT",
                        "扣除手续费后净盈亏": f"{net_pnl:+.2f} USDT",
                        "净收益率": f"{net_return_pct:+.2f}%"
                    },
                    "交易频率趋势": frequency_trend,  # ← 新增：让AI看到时间维度的变化
                    "币种分布TOP5": {
                        symbol: {
                            "交易次数": stats["交易次数"],
                            "平均交易间隔": f"{stats['平均交易间隔（分钟）']:.0f}分钟",
                            "成交额": f"{stats['总成交额']:.2f} USDT"
                        }
                        for symbol, stats in top_traded
                    },
                    "策略问题诊断": strategy_issues if strategy_issues else ["✅ 暂未发现明显问题"],
                    "基准对比": {
                        "BTC持有策略": btc_benchmark,
                        "当前策略": f"{net_return_pct:+.2f}%",
                        "说明": "如果当前策略收益低于BTC持有策略，说明频繁交易降低了收益"
                    },
                    "AI反思建议": self._generate_reflection_advice(
                        net_return_pct,
                        total_trades,
                        mainstream_ratio,
                        quick_trade_ratio,
                        strategy_issues
                    )
                }

                logger.info(
                    "portfolio.analyze_performance.completed",
                    days=days,
                    total_trades=total_trades,
                    net_pnl=net_pnl
                )

                return analysis

        except Exception as exc:
            logger.error(
                "portfolio.analyze_performance.error",
                error=str(exc),
                days=days
            )
            return {
                "error": f"性能分析失败: {str(exc)}",
                "分析提示": "请检查数据库连接和数据完整性"
            }

    def _generate_reflection_advice(
        self,
        net_return_pct: float,
        total_trades: int,
        mainstream_ratio: float,
        quick_trade_ratio: float,
        strategy_issues: List[str]
    ) -> List[str]:
        """根据分析结果生成反思建议。"""
        advice = []

        if total_trades > 100:
            advice.append(
                f"💭 交易频率过高：{total_trades}次交易可能导致过高的交易成本。"
                "考虑降低交易频率，提高每次交易的质量。"
            )

        if mainstream_ratio < 0.2:
            advice.append(
                "💭 主流币配置不足：主流币（BTC/ETH/BNB）通常能提供更稳定的收益。"
                "考虑将20-30%的仓位配置在主流币上作为基础仓位。"
            )

        if quick_trade_ratio > 0.5:
            advice.append(
                "💭 持仓时间过短：频繁的短线交易难以覆盖手续费成本。"
                "考虑延长持仓时间，让盈利空间更充分。"
            )

        if net_return_pct < 0:
            advice.append(
                f"💭 当前策略亏损：净收益率{net_return_pct:.2f}%。"
                "建议暂停频繁交易，重新评估策略有效性。"
            )

        if not advice:
            advice.append(
                "✅ 当前策略表现尚可，继续保持理性决策，避免过度交易。"
            )

        return advice

    async def reflect_on_recent_decisions(self, count: int = 10) -> Dict[str, Any]:
        """回顾最近的决策，分析成功和失败的模式。

        Args:
            count: 回顾最近多少个决策（默认10个）

        Returns:
            包含成功案例、失败案例、模式识别的反思报告
        """
        if not self._database:
            logger.warning("portfolio.reflect_decisions.no_database")
            return {
                "error": "数据库未初始化",
                "反思提示": "无法分析决策质量，数据库连接不可用"
            }

        try:
            from sqlmodel import select
            from lacopro.memory.models import TradingPlanRecord, TradeLog

            async with self._database.session() as session:
                # 1. 查询最近的决策记录
                result = await session.exec(
                    select(TradingPlanRecord)
                    .order_by(TradingPlanRecord.created_at.desc())
                    .limit(count)
                )
                plans = result.all()

                if not plans:
                    return {
                        "反思周期": f"最近{count}个决策",
                        "分析结论": "暂无决策记录"
                    }

                # 2. 分析每个决策的结果
                success_cases = []
                failure_cases = []
                hold_cases = []

                for plan in plans:
                    # 解析决策内容
                    plan_data = plan.plan
                    action = plan_data.get("action", "UNKNOWN")
                    symbol = plan_data.get("symbol", "UNKNOWN")
                    confidence = plan_data.get("confidence", 0.0)
                    reason = plan_data.get("reason", "")

                    # 查询决策后的交易结果
                    if action in ["BUY", "SELL"]:
                        # 查找决策后5分钟内的交易记录
                        trade_result = await session.exec(
                            select(TradeLog)
                            .where(TradeLog.symbol == symbol)
                            .where(TradeLog.side == action)
                            .where(TradeLog.executed_at >= plan.created_at)
                            .where(TradeLog.executed_at <= plan.created_at + timedelta(minutes=5))
                            .limit(1)
                        )
                        trade = trade_result.first()

                        if trade:
                            # 如果是BUY，查找后续的SELL来判断盈亏
                            if action == "BUY":
                                sell_result = await session.exec(
                                    select(TradeLog)
                                    .where(TradeLog.symbol == symbol)
                                    .where(TradeLog.side == "SELL")
                                    .where(TradeLog.executed_at > trade.executed_at)
                                    .limit(1)
                                )
                                sell_trade = sell_result.first()

                                if sell_trade:
                                    pnl_pct = ((sell_trade.price - trade.price) / trade.price) * 100
                                    hold_duration = (sell_trade.executed_at - trade.executed_at).total_seconds() / 3600

                                    case = {
                                        "决策": f"{action} {symbol}",
                                        "买入价": f"${trade.price:.4f}",
                                        "卖出价": f"${sell_trade.price:.4f}",
                                        "盈亏": f"{pnl_pct:+.2f}%",
                                        "持仓时长": f"{hold_duration:.1f}小时",
                                        "置信度": f"{confidence:.0%}",
                                        "决策理由": reason[:100] + "..." if len(reason) > 100 else reason
                                    }

                                    if pnl_pct > 1:  # 盈利超过1%（扣除手续费后仍有盈利）
                                        case["关键因素"] = self._analyze_success_factors(pnl_pct, hold_duration, symbol)
                                        success_cases.append(case)
                                    elif pnl_pct < -0.5:  # 亏损超过0.5%
                                        case["问题原因"] = self._analyze_failure_factors(pnl_pct, hold_duration, reason)
                                        failure_cases.append(case)

                            # 如果是SELL，查找之前的BUY来判断盈亏
                            elif action == "SELL":
                                buy_result = await session.exec(
                                    select(TradeLog)
                                    .where(TradeLog.symbol == symbol)
                                    .where(TradeLog.side == "BUY")
                                    .where(TradeLog.executed_at < trade.executed_at)
                                    .order_by(TradeLog.executed_at.desc())
                                    .limit(1)
                                )
                                buy_trade = buy_result.first()

                                if buy_trade:
                                    pnl_pct = ((trade.price - buy_trade.price) / buy_trade.price) * 100
                                    hold_duration = (trade.executed_at - buy_trade.executed_at).total_seconds() / 3600

                                    case = {
                                        "决策": f"{action} {symbol}",
                                        "买入价": f"${buy_trade.price:.4f}",
                                        "卖出价": f"${trade.price:.4f}",
                                        "盈亏": f"{pnl_pct:+.2f}%",
                                        "持仓时长": f"{hold_duration:.1f}小时",
                                        "置信度": f"{confidence:.0%}",
                                        "决策理由": reason[:100] + "..." if len(reason) > 100 else reason
                                    }

                                    if pnl_pct > 1:
                                        case["关键因素"] = self._analyze_success_factors(pnl_pct, hold_duration, symbol)
                                        success_cases.append(case)
                                    elif pnl_pct < -0.5:
                                        case["问题原因"] = self._analyze_failure_factors(pnl_pct, hold_duration, reason)
                                        failure_cases.append(case)
                    elif action == "HOLD":
                        hold_cases.append({
                            "决策": f"{action} {symbol}",
                            "置信度": f"{confidence:.0%}",
                            "决策理由": reason[:100] + "..." if len(reason) > 100 else reason
                        })

                # 3. 模式识别
                pattern_analysis = self._identify_decision_patterns(
                    success_cases,
                    failure_cases,
                    hold_cases
                )

                # 4. 生成反思报告
                reflection = {
                    "反思周期": f"最近{count}个决策",
                    "决策分布": {
                        "成功案例": len(success_cases),
                        "失败案例": len(failure_cases),
                        "持仓决策": len(hold_cases),
                        "胜率": f"{len(success_cases) / max(len(success_cases) + len(failure_cases), 1) * 100:.1f}%"
                    },
                    "成功案例TOP3": success_cases[:3] if success_cases else ["暂无成功案例"],
                    "失败案例TOP3": failure_cases[:3] if failure_cases else ["暂无失败案例"],
                    "模式识别": pattern_analysis,
                    "改进建议": self._generate_improvement_suggestions(
                        success_cases,
                        failure_cases,
                        pattern_analysis
                    )
                }

                logger.info(
                    "portfolio.reflect_decisions.completed",
                    count=count,
                    success_count=len(success_cases),
                    failure_count=len(failure_cases)
                )

                return reflection

        except Exception as exc:
            logger.error(
                "portfolio.reflect_decisions.error",
                error=str(exc),
                count=count
            )
            return {
                "error": f"决策反思失败: {str(exc)}",
                "反思提示": "请检查数据库连接和数据完整性"
            }

    def _analyze_success_factors(
        self,
        pnl_pct: float,
        hold_duration: float,
        symbol: str
    ) -> str:
        """分析成功案例的关键因素。"""
        factors = []

        if pnl_pct > 5:
            factors.append(f"高盈利{pnl_pct:.1f}%")

        if hold_duration > 4:
            factors.append("长线持有")
        elif hold_duration > 1:
            factors.append("适度持仓")

        if "BTC" in symbol or "ETH" in symbol or "BNB" in symbol:
            factors.append("主流币")
        else:
            factors.append("把握小币机会")

        return "，".join(factors) if factors else "盈利交易"

    def _analyze_failure_factors(
        self,
        pnl_pct: float,
        hold_duration: float,
        reason: str
    ) -> str:
        """分析失败案例的问题原因。"""
        problems = []

        if abs(pnl_pct) > 3:
            problems.append(f"亏损严重{pnl_pct:.1f}%")

        if hold_duration < 0.5:
            problems.append("过早卖出")

        if "追涨" in reason or "突破" in reason:
            problems.append("追涨买入")

        if "止损" not in reason and pnl_pct < -2:
            problems.append("未及时止损")

        return "，".join(problems) if problems else "亏损交易"

    def _identify_decision_patterns(
        self,
        success_cases: List[Dict],
        failure_cases: List[Dict],
        hold_cases: List[Dict]
    ) -> Dict[str, str]:
        """识别决策模式。"""
        patterns = {}

        # 分析持仓时长模式
        if success_cases:
            avg_success_duration = sum(
                float(case["持仓时长"].replace("小时", ""))
                for case in success_cases
                if "持仓时长" in case
            ) / len([c for c in success_cases if "持仓时长" in c]) if success_cases else 0

            patterns["高胜率持仓时长"] = f"平均{avg_success_duration:.1f}小时"

        if failure_cases:
            avg_failure_duration = sum(
                float(case["持仓时长"].replace("小时", ""))
                for case in failure_cases
                if "持仓时长" in case
            ) / len([c for c in failure_cases if "持仓时长" in c]) if failure_cases else 0

            patterns["低胜率持仓时长"] = f"平均{avg_failure_duration:.1f}小时"

        # 分析币种模式
        success_symbols = set()
        failure_symbols = set()

        for case in success_cases:
            symbol = case["决策"].split()[1] if len(case["决策"].split()) > 1 else ""
            if symbol:
                success_symbols.add(symbol)

        for case in failure_cases:
            symbol = case["决策"].split()[1] if len(case["决策"].split()) > 1 else ""
            if symbol:
                failure_symbols.add(symbol)

        if success_symbols:
            patterns["成功币种"] = ", ".join(list(success_symbols)[:3])

        if failure_symbols:
            patterns["失败币种"] = ", ".join(list(failure_symbols)[:3])

        # 分析HOLD决策质量
        if hold_cases:
            patterns["HOLD决策占比"] = f"{len(hold_cases) / (len(success_cases) + len(failure_cases) + len(hold_cases)) * 100:.1f}%"

        return patterns if patterns else {"暂无明显模式": "需要更多数据"}

    def _generate_improvement_suggestions(
        self,
        success_cases: List[Dict],
        failure_cases: List[Dict],
        patterns: Dict[str, str]
    ) -> List[str]:
        """根据反思结果生成改进建议。"""
        suggestions = []

        win_rate = len(success_cases) / max(len(success_cases) + len(failure_cases), 1)

        if win_rate < 0.5:
            suggestions.append(
                f"💭 胜率偏低（{win_rate*100:.1f}%）：建议暂停频繁交易，"
                "重新评估决策标准，提高决策质量而非数量"
            )

        # 分析持仓时长差异
        if "高胜率持仓时长" in patterns and "低胜率持仓时长" in patterns:
            success_duration = float(patterns["高胜率持仓时长"].replace("平均", "").replace("小时", ""))
            failure_duration = float(patterns["低胜率持仓时长"].replace("平均", "").replace("小时", ""))

            if success_duration > failure_duration * 2:
                suggestions.append(
                    f"💭 成功案例持仓时间更长（{success_duration:.1f}h vs {failure_duration:.1f}h）："
                    "考虑延长持仓时间，避免过早止盈"
                )

        # 分析失败案例共性
        if failure_cases:
            short_term_failures = sum(
                1 for case in failure_cases
                if "持仓时长" in case and float(case["持仓时长"].replace("小时", "")) < 1
            )

            if short_term_failures > len(failure_cases) * 0.6:
                suggestions.append(
                    "💭 大部分失败案例源于短线交易：建议减少1小时内的短线操作，"
                    "给趋势更多时间发展"
                )

        # 如果失败案例中有重复币种
        if "失败币种" in patterns and len(patterns["失败币种"].split(", ")) >= 2:
            suggestions.append(
                f"💭 在某些币种上反复失败（{patterns['失败币种']}）："
                "考虑暂时避开这些币种，或调整对它们的分析方法"
            )

        if not suggestions:
            suggestions.append(
                "✅ 最近决策质量尚可，继续保持深思熟虑的决策方式"
            )

        return suggestions


__all__ = [
    "PortfolioTool",
    "PortfolioSnapshot",
    "Position",
    "Balance",
    "PortfolioError",
]
