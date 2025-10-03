from typing import Any, Dict, Optional

import pytest

from lacopro.agent.context import MarketContext, Observation
from lacopro.agent.events import AgentEvent, EventType
from lacopro.agent.orchestrator import Orchestrator
from lacopro.agent.reasoner import RuleBasedReasoner, SimpleRuleReasoner
from lacopro.tools.trading_tool import TradingMode, TradingResult
from lacopro.tools.portfolio_tool import PortfolioSnapshot
from lacopro.memory.store import Database


class DummyDatabase(Database):
    def __init__(self) -> None:
        self.logged = []

    async def log_trading_plan(self, summary, plan, source_event_id=None):  # noqa: D401, ANN001
        self.logged.append({"summary": summary, "plan": plan, "event_id": source_event_id})

class DummyContextBuilder:
    def __init__(self, snapshot: PortfolioSnapshot) -> None:
        self._snapshot = snapshot

    async def build(
        self,
        event: AgentEvent,
        *,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Observation:
        return Observation(event=event, snapshot=self._snapshot, market=MarketContext())


class DummyTradingTool:
    def __init__(self) -> None:
        self.requests = []
        self.mode = TradingMode.DRY_RUN

    async def place_order(self, request):
        self.requests.append(request)
        return TradingResult(
            success=True,
            executed=True,
            order_id=f"demo-{len(self.requests)}",
            filled_quantity=request.quantity or 0.0,
            avg_price=request.price or 0.0,
            raw_response={},
        )

    async def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_manual_command_triggers_demo_trade() -> None:
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=1000.0,
        cash_balance=1000.0,
    )
    builder = DummyContextBuilder(snapshot)
    reasoner = SimpleRuleReasoner()
    trading_tool = DummyTradingTool()
    database = DummyDatabase()
    orchestrator = Orchestrator(
        context_builder=builder,
        reasoner=reasoner,
        trading_tool=trading_tool,
        database=database,
    )

    event = AgentEvent.create(
        EventType.MANUAL_COMMAND,
        source="unit-test",
        payload={
            "command": "demo_trade",
            "symbol": "BTCUSDT",
            "quantity": 1,
        },
    )

    await orchestrator.handle_event(event)

    assert len(trading_tool.requests) == 1
    assert len(database.logged) == 1
    assert database.logged[0]["plan"]["summary"].startswith("demo")
    trade = trading_tool.requests[0]
    assert trade.symbol == "BTCUSDT"
    assert trade.quantity == 1


@pytest.mark.asyncio
async def test_auto_signal_runs_pipeline() -> None:
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=1000.0,
        cash_balance=1000.0,
    )
    builder = DummyContextBuilder(snapshot)
    reasoner = RuleBasedReasoner(price_drop_threshold=0.0)
    trading_tool = DummyTradingTool()
    database = DummyDatabase()
    orchestrator = Orchestrator(
        context_builder=builder,
        reasoner=reasoner,
        trading_tool=trading_tool,
        database=database,
    )

    event = AgentEvent.create(
        EventType.AUTO_SIGNAL,
        source="auto",
        payload={"symbol": "BTCUSDT", "price_change_percent": -5},
    )

    await orchestrator.handle_event(event)

    assert len(trading_tool.requests) == 1
