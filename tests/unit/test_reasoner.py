import pytest

from lacopro.agent.context import MarketContext, Observation
from lacopro.agent.events import AgentEvent, EventType
from lacopro.agent.reasoner import RuleBasedReasoner, SimpleRuleReasoner
from lacopro.tools.market_data_tool import Ticker
from lacopro.tools.portfolio_tool import PortfolioSnapshot
from lacopro.tools.trading_tool import OrderSide, OrderType


@pytest.mark.asyncio
async def test_simple_reasoner_generates_demo_trade() -> None:
    reasoner = SimpleRuleReasoner()
    event = AgentEvent.create(
        EventType.MANUAL_COMMAND,
        source="test",
        payload={
            "command": "demo_trade",
            "symbol": "ETHUSDT",
            "quantity": "2",
            "side": "SELL",
            "price": "1200",
        },
    )
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=1000.0,
        cash_balance=1000.0,
    )
    observation = Observation(event=event, snapshot=snapshot)

    result = await reasoner.plan(observation)

    assert result.plan is not None
    assert len(result.plan.trades) == 1
    trade = result.plan.trades[0]
    assert trade.symbol == "ETHUSDT"
    assert trade.side is OrderSide.SELL
    assert trade.order_type is OrderType.LIMIT
    assert trade.quantity == 2.0
    assert trade.price == 1200.0
    assert "demo 交易计划" in result.plan.summary
    assert len(result.plan.steps) == 2
    assert result.plan.steps[1].action.startswith("SELL")
    assert "cash_balance" in result.plan.preconditions
    assert result.plan.to_dict()["summary"] == result.plan.summary


@pytest.mark.asyncio
async def test_rule_based_reasoner_triggers_on_threshold() -> None:
    reasoner = RuleBasedReasoner(price_drop_threshold=0.01)
    event = AgentEvent.create(
        EventType.MANUAL_COMMAND,
        source="test",
        payload={"command": "noop"},
    )
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=1000.0,
        cash_balance=1000.0,
    )
    observation = Observation(
        event=event,
        snapshot=snapshot,
        market=MarketContext(tickers={
            "BTCUSDT": Ticker(
                symbol="BTCUSDT",
                price_change_percent=-2.0,
                last_price=30000,
                high_price=31000,
                low_price=29000,
                volume=1000,
                close_time=snapshot.last_updated,
                raw={},
            )
        }),
    )

    result = await reasoner.plan(observation)
    assert result.plan is not None
    assert result.plan.trades[0].side is OrderSide.BUY
