"""上下文构建工具。

负责在处理事件时收集必要的观测数据（如账户快照、行情快照、派生指标），
为 Reasoner 提供决策所需输入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import structlog

from lacopro.agent.events import AgentEvent, EventType
from lacopro.agent.memory_system import TradingMemory
from lacopro.tools.market_data_tool import MarketDataError, MarketDataTool, Ticker
from lacopro.tools.portfolio_tool import PortfolioSnapshot, PortfolioTool

logger = structlog.get_logger("context_builder")


@dataclass
class ContextCacheStats:
    """上下文缓存统计。"""

    observation_hits: int = 0
    observation_misses: int = 0
    market_hits: int = 0
    market_misses: int = 0

    @property
    def observation_hit_rate(self) -> float:
        total = self.observation_hits + self.observation_misses
        return self.observation_hits / total if total > 0 else 0.0

    @property
    def market_hit_rate(self) -> float:
        total = self.market_hits + self.market_misses
        return self.market_hits / total if total > 0 else 0.0


@dataclass
class MarketContext:
    """行情观测数据。"""

    tickers: Dict[str, Ticker] = field(default_factory=dict)
    errors: Dict[str, str] = field(default_factory=dict)


@dataclass
class Observation:
    """Reasoner 所需的观测信息。"""

    event: AgentEvent
    snapshot: PortfolioSnapshot
    market: MarketContext = field(default_factory=MarketContext)
    metrics: Dict[str, Any] = field(default_factory=dict)
    collected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)
    memory_context: str = ""  # 记忆系统提供的上下文


class ContextBuilder:
    """基于 PortfolioTool 与可选 MarketDataTool 构建观测上下文。"""

    def __init__(
        self,
        portfolio_tool: PortfolioTool,
        *,
        market_data_tool: Optional[MarketDataTool] = None,
        memory_system: Optional[TradingMemory] = None,
        max_assets: int = 8,
        market_cache_ttl_seconds: int = 10,
        observation_cache_ttl_seconds: int = 5,
    ) -> None:
        self._portfolio_tool = portfolio_tool
        self._market_data_tool = market_data_tool
        self._memory_system = memory_system or TradingMemory()
        self._max_assets = max(max_assets, 1)
        self._market_cache_ttl = timedelta(seconds=max(market_cache_ttl_seconds, 0))
        self._observation_cache_ttl = timedelta(seconds=max(observation_cache_ttl_seconds, 0))

        # Market context 缓存：(时间戳, 资产列表, MarketContext)
        self._market_cache: Optional[Tuple[datetime, List[str], MarketContext]] = None

        # Observation 缓存：(时间戳, Observation)
        self._observation_cache: Optional[Tuple[datetime, Observation]] = None

        # 缓存统计
        self._stats = ContextCacheStats()

    async def build(
        self,
        event: AgentEvent,
        *,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Observation:
        """构建观测上下文，支持 Observation 级别缓存。"""

        # 检查 Observation 缓存
        now = datetime.now(timezone.utc)
        cached = self._observation_cache
        if (
            cached
            and self._observation_cache_ttl.total_seconds() > 0
            and (now - cached[0]) < self._observation_cache_ttl
        ):
            self._stats.observation_hits += 1
            logger.debug(
                "context.observation.cache_hit",
                age_seconds=(now - cached[0]).total_seconds(),
            )
            # 返回缓存的 Observation，但更新事件引用
            obs = cached[1]
            return Observation(
                event=event,  # 使用新事件
                snapshot=obs.snapshot,
                market=obs.market,
                metrics=obs.metrics,
                collected_at=obs.collected_at,
                metadata=metadata or {},
            )

        self._stats.observation_misses += 1

        # 重新构建 Observation
        snapshot = await self._portfolio_tool.fetch_snapshot()
        market = await self._collect_market(snapshot, event)
        metrics = self._compute_metrics(snapshot)

        # 获取记忆上下文
        memory_context = self._memory_system.get_full_context()

        observation = Observation(
            event=event,
            snapshot=snapshot,
            market=market,
            metrics=metrics,
            metadata=metadata or {},
            memory_context=memory_context,
        )

        # 更新缓存
        self._observation_cache = (now, observation)
        return observation

    async def _collect_market(self, snapshot: PortfolioSnapshot, event: AgentEvent) -> MarketContext:
        if not self._market_data_tool:
            return MarketContext()

        assets = self._select_assets(snapshot)
        if event.event_type is EventType.AUTO_SIGNAL and event.payload:
            symbol = event.payload.get("symbol")
            if symbol:
                symbol = symbol.upper()
                assets = [symbol] + [a for a in assets if a != symbol]
        if not assets:
            return MarketContext()

        cached = self._market_cache
        now = datetime.now(timezone.utc)
        if (
            cached
            and self._market_cache_ttl.total_seconds() > 0
            and (now - cached[0]) < self._market_cache_ttl
            and set(cached[1]) == set(assets)
        ):
            self._stats.market_hits += 1
            logger.debug(
                "context.market.cache_hit",
                age_seconds=(now - cached[0]).total_seconds(),
                assets_count=len(assets),
            )
            return cached[2]

        self._stats.market_misses += 1

        try:
            tickers = await self._market_data_tool.fetch_tickers(assets)
        except MarketDataError as exc:  # noqa: BLE001
            logger.warning("context.market.fetch_failed", error=str(exc))
            return MarketContext(errors={"__all__": str(exc)})
        except Exception as exc:  # noqa: BLE001
            logger.exception("context.market.fetch_unexpected", error=str(exc))
            return MarketContext(errors={"__all__": "unexpected error"})

        missing = {symbol: "missing" for symbol in assets if symbol not in tickers}
        if missing:
            logger.debug("context.market.missing", count=len(missing))
        context = MarketContext(tickers=tickers, errors=missing)
        self._market_cache = (now, assets, context)
        return context

    def _select_assets(self, snapshot: PortfolioSnapshot) -> List[str]:
        ranked: List[Tuple[str, float]] = []
        for balance in snapshot.balances:
            amount = balance.total
            if amount <= 0:
                continue
            symbol = f"{balance.asset.upper()}USDT"
            ranked.append((symbol, amount))

        ranked.sort(key=lambda item: item[1], reverse=True)
        return [symbol for symbol, _ in ranked[: self._max_assets]]

    def _compute_metrics(self, snapshot: PortfolioSnapshot) -> Dict[str, Any]:
        total_equity = snapshot.total_equity
        metrics: Dict[str, Any] = {
            "total_equity": total_equity,
            "cash_balance": snapshot.cash_balance,
            "positions_count": len(snapshot.positions),
            "balances_count": len(snapshot.balances),
            "margin_balance": snapshot.margin_balance,
            "unrealized_pnl": snapshot.unrealized_pnl,
        }
        if total_equity:
            metrics["margin_ratio"] = snapshot.margin_balance / total_equity
        else:
            metrics["margin_ratio"] = None
        return metrics

    def get_cache_stats(self) -> ContextCacheStats:
        """获取缓存统计信息。"""

        return ContextCacheStats(
            observation_hits=self._stats.observation_hits,
            observation_misses=self._stats.observation_misses,
            market_hits=self._stats.market_hits,
            market_misses=self._stats.market_misses,
        )

    def reset_cache_stats(self) -> None:
        """重置缓存统计。"""

        self._stats = ContextCacheStats()

    def clear_cache(self) -> None:
        """清空所有缓存。"""

        self._observation_cache = None
        self._market_cache = None
        logger.info("context.cache_cleared")

    @property
    def memory_system(self) -> TradingMemory:
        """获取记忆系统实例（用于外部记录决策）。"""
        return self._memory_system


__all__ = ["ContextBuilder", "Observation", "MarketContext", "ContextCacheStats"]
