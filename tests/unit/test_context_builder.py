from __future__ import annotations

import pytest

from lacopro.agent.context import ContextBuilder
from lacopro.agent.events import AgentEvent, EventType
from lacopro.tools.market_data_tool import MarketDataError, Ticker
from lacopro.tools.portfolio_tool import Balance, PortfolioSnapshot


class DummyPortfolioTool:
    def __init__(self, snapshot: PortfolioSnapshot) -> None:
        self._snapshot = snapshot

    async def fetch_snapshot(self) -> PortfolioSnapshot:
        return self._snapshot


class DummyMarketDataTool:
    def __init__(self, tickers):
        self._tickers = tickers
        self.requested = None

    async def fetch_tickers(self, symbols):
        self.requested = list(symbols)
        return {symbol: self._tickers[symbol] for symbol in symbols if symbol in self._tickers}


class ErrorMarketDataTool:
    async def fetch_tickers(self, symbols):  # noqa: ANN001
        raise MarketDataError("boom")


class CountingMarketDataTool:
    def __init__(self) -> None:
        self.calls = 0

    async def fetch_tickers(self, symbols):  # noqa: ANN001
        self.calls += 1
        return {}


@pytest.mark.asyncio
async def test_context_builder_collects_market_data() -> None:
    snapshot = PortfolioSnapshot(
        balances=[
            Balance(asset="BTC", free=0.3, locked=0.0),
            Balance(asset="ETH", free=2.0, locked=0.0),
        ],
        positions=[],
        total_equity=2000.0,
        cash_balance=500.0,
        margin_balance=600.0,
    )
    btc_ticker = Ticker(
        symbol="BTCUSDT",
        price_change_percent=1.0,
        last_price=30000.0,
        high_price=31000.0,
        low_price=29000.0,
        volume=1000.0,
        close_time=snapshot.last_updated,
        raw={"symbol": "BTCUSDT"},
    )
    eth_ticker = Ticker(
        symbol="ETHUSDT",
        price_change_percent=2.0,
        last_price=2000.0,
        high_price=2050.0,
        low_price=1980.0,
        volume=500.0,
        close_time=snapshot.last_updated,
        raw={"symbol": "ETHUSDT"},
    )
    market_tool = DummyMarketDataTool(
        tickers={
            "BTCUSDT": btc_ticker,
            "ETHUSDT": eth_ticker,
        }
    )
    builder = ContextBuilder(
        DummyPortfolioTool(snapshot),
        market_data_tool=market_tool,
        max_assets=2,
    )

    event = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    observation = await builder.build(event=event, metadata=None)

    assert set(observation.market.tickers.keys()) == {"BTCUSDT", "ETHUSDT"}
    assert observation.metrics["total_equity"] == 2000.0
    assert observation.metrics["margin_ratio"] == pytest.approx(0.3)
    assert observation.market.errors == {}


@pytest.mark.asyncio
async def test_context_builder_handles_market_errors() -> None:
    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="BTC", free=0.1, locked=0.0)],
        positions=[],
        total_equity=100.0,
        cash_balance=50.0,
    )
    builder = ContextBuilder(
        DummyPortfolioTool(snapshot),
        market_data_tool=ErrorMarketDataTool(),
    )

    event = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    observation = await builder.build(event=event)

    assert observation.market.tickers == {}
    assert observation.market.errors["__all__"] == "boom"


@pytest.mark.asyncio
async def test_context_builder_uses_cache() -> None:
    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="BTC", free=0.2, locked=0.0)],
        positions=[],
        total_equity=500.0,
        cash_balance=100.0,
    )
    market_tool = CountingMarketDataTool()
    builder = ContextBuilder(
        DummyPortfolioTool(snapshot),
        market_data_tool=market_tool,
        market_cache_ttl_seconds=60,
    )

    event = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    await builder.build(event=event)
    await builder.build(event=event)

    assert market_tool.calls == 1


class CountingPortfolioTool:
    """用于测试的 PortfolioTool，记录调用次数。"""

    def __init__(self, snapshot: PortfolioSnapshot) -> None:
        self._snapshot = snapshot
        self.calls = 0

    async def fetch_snapshot(self) -> PortfolioSnapshot:
        self.calls += 1
        return self._snapshot


@pytest.mark.asyncio
async def test_observation_cache_reduces_portfolio_fetches() -> None:
    """测试 Observation 缓存减少 portfolio API 调用。"""

    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="BTC", free=0.5, locked=0.0)],
        positions=[],
        total_equity=1000.0,
        cash_balance=200.0,
    )
    portfolio_tool = CountingPortfolioTool(snapshot)
    builder = ContextBuilder(
        portfolio_tool,
        observation_cache_ttl_seconds=10,
    )

    # 第一次调用 - 应该 miss
    event1 = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    obs1 = await builder.build(event1)
    assert portfolio_tool.calls == 1

    # 第二次调用 - 应该 hit（缓存有效）
    event2 = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    obs2 = await builder.build(event2)
    assert portfolio_tool.calls == 1  # 没有新的调用

    # 验证 Observation 数据
    assert obs1.snapshot.total_equity == obs2.snapshot.total_equity
    assert obs1.metrics == obs2.metrics


@pytest.mark.asyncio
async def test_cache_stats_tracking() -> None:
    """测试缓存统计功能。"""

    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="ETH", free=1.0, locked=0.0)],
        positions=[],
        total_equity=2000.0,
        cash_balance=500.0,
    )
    market_tool = CountingMarketDataTool()
    builder = ContextBuilder(
        DummyPortfolioTool(snapshot),
        market_data_tool=market_tool,
        observation_cache_ttl_seconds=10,
        market_cache_ttl_seconds=10,
    )

    # 初始状态
    stats = builder.get_cache_stats()
    assert stats.observation_hits == 0
    assert stats.observation_misses == 0
    assert stats.market_hits == 0
    assert stats.market_misses == 0

    # 第一次调用 - 两层都 miss
    event = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    await builder.build(event)

    stats = builder.get_cache_stats()
    assert stats.observation_misses == 1
    assert stats.market_misses == 1

    # 第二次调用 - observation hit（market 不会被调用）
    await builder.build(event)

    stats = builder.get_cache_stats()
    assert stats.observation_hits == 1
    assert stats.observation_misses == 1
    assert stats.market_hits == 0  # observation 命中后不会检查 market 缓存
    assert stats.market_misses == 1

    # 验证命中率
    assert stats.observation_hit_rate == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_clear_cache() -> None:
    """测试清空缓存功能。"""

    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="BTC", free=0.3, locked=0.0)],
        positions=[],
        total_equity=1500.0,
        cash_balance=300.0,
    )
    portfolio_tool = CountingPortfolioTool(snapshot)
    market_tool = CountingMarketDataTool()
    builder = ContextBuilder(
        portfolio_tool,
        market_data_tool=market_tool,
        observation_cache_ttl_seconds=60,
        market_cache_ttl_seconds=60,
    )

    # 第一次调用
    event = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", payload={})
    await builder.build(event)
    assert portfolio_tool.calls == 1
    assert market_tool.calls == 1

    # 第二次调用 - 缓存命中
    await builder.build(event)
    assert portfolio_tool.calls == 1
    assert market_tool.calls == 1

    # 清空缓存
    builder.clear_cache()

    # 第三次调用 - 缓存清空后重新获取
    await builder.build(event)
    assert portfolio_tool.calls == 2
    assert market_tool.calls == 2

