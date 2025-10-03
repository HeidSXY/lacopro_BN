"""RiskService 行为测试。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List

import pytest

from lacopro.agent.events import EventQueue, EventType
from lacopro.memory.store import Database
from lacopro.risk import RiskAlert, RiskSeverity
from lacopro.services.risk_service import RiskService
from lacopro.tools.portfolio_tool import Balance, PortfolioSnapshot, Position


class _DummyPortfolioTool:
    def __init__(self, snapshot: PortfolioSnapshot) -> None:
        self.snapshot = snapshot
        self.closed = False

    async def fetch_snapshot(self) -> PortfolioSnapshot:
        await asyncio.sleep(0)
        return self.snapshot

    async def close(self) -> None:
        self.closed = True


class _DummyRiskEngine:
    def __init__(self, alerts: List[RiskAlert]) -> None:
        self.alerts = alerts
        self.notified = False
        self.events_built = False

    async def evaluate(self, snapshot: PortfolioSnapshot) -> List[RiskAlert]:
        return self.alerts

    async def dispatch_notifications(self, alerts: List[RiskAlert]) -> None:
        self.notified = True

    async def build_auto_events(self, alerts: List[RiskAlert]):
        self.events_built = True
        if not alerts:
            return []
        return [RiskAlertEventFactory.create(alerts[0])]

    async def close(self) -> None:
        self.closed = True


class RiskAlertEventFactory:
    @staticmethod
    def create(alert: RiskAlert):
        from lacopro.agent.events import AgentEvent, EventType

        return AgentEvent.create(
            EventType.AUTO_SIGNAL,
            source="test",
            payload={"message": alert.message},
        )


@pytest.mark.asyncio
async def test_risk_service_enqueues_events_when_alerts_exist() -> None:
    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="USDT", free=100.0, locked=0.0)],
        positions=[
            Position(
                symbol="BTCUSDT",
                quantity=0.1,
                entry_price=60000.0,
                mark_price=58000.0,
                unrealized_pnl=-2000.0,
            )
        ],
        total_equity=120.0,
        cash_balance=100.0,
        margin_balance=20.0,
        unrealized_pnl=-2000.0,
        raw={},
    )
    alert = RiskAlert(
        rule_id="test_rule",
        severity=RiskSeverity.CRITICAL,
        message="test alert",
    )
    queue = EventQueue()
    portfolio_tool = _DummyPortfolioTool(snapshot)
    risk_engine = _DummyRiskEngine([alert])

    service = RiskService(
        portfolio_tool=portfolio_tool,
        risk_engine=risk_engine,
        queue=queue,
        alert_cooldown_seconds=0,
    )

    await service.run_health_check()

    event = await queue.get()
    assert event.event_type is EventType.AUTO_SIGNAL
    queue.task_done()

    assert risk_engine.notified is True
    assert risk_engine.events_built is True

    await service.close()
    assert portfolio_tool.closed is True


@pytest.mark.asyncio
async def test_risk_service_skips_when_no_alerts() -> None:
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=0.0,
        cash_balance=0.0,
        margin_balance=0.0,
        unrealized_pnl=0.0,
        raw={},
    )
    queue = EventQueue()
    portfolio_tool = _DummyPortfolioTool(snapshot)
    risk_engine = _DummyRiskEngine([])

    service = RiskService(
        portfolio_tool=portfolio_tool,
        risk_engine=risk_engine,
        queue=queue,
        alert_cooldown_seconds=0,
    )

    await service.run_health_check()
    assert queue.empty()

    await service.close()
    assert portfolio_tool.closed is True


@pytest.mark.asyncio
async def test_risk_service_suppresses_alerts_within_cooldown() -> None:
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=0.0,
        cash_balance=0.0,
        margin_balance=0.0,
        unrealized_pnl=0.0,
        raw={},
    )
    alert = RiskAlert(
        rule_id="test_rule",
        severity=RiskSeverity.WARNING,
        message="duplicate",
    )

    queue = EventQueue()
    portfolio_tool = _DummyPortfolioTool(snapshot)
    risk_engine = _DummyRiskEngine([alert])
    service = RiskService(
        portfolio_tool=portfolio_tool,
        risk_engine=risk_engine,
        queue=queue,
        alert_cooldown_seconds=60,
    )

    await service.run_health_check()
    first_event = await queue.get()
    assert first_event.event_type is EventType.AUTO_SIGNAL
    queue.task_done()

    # 再次运行，因未过冷却期应无新事件
    await service.run_health_check()
    assert queue.empty()

    await service.close()
    assert portfolio_tool.closed is True


@pytest.mark.asyncio
async def test_risk_service_logs_alerts_to_database(tmp_path: Path) -> None:
    snapshot = PortfolioSnapshot(
        balances=[],
        positions=[],
        total_equity=0.0,
        cash_balance=0.0,
        margin_balance=0.0,
        unrealized_pnl=0.0,
        raw={},
    )
    alert = RiskAlert(
        rule_id="rule",
        severity=RiskSeverity.INFO,
        message="test",
    )

    db_path = tmp_path / "risk.db"
    database = Database(url=f"sqlite+aiosqlite:///{db_path}")
    await database.init_db()

    queue = EventQueue()
    portfolio_tool = _DummyPortfolioTool(snapshot)
    risk_engine = _DummyRiskEngine([alert])

    service = RiskService(
        portfolio_tool=portfolio_tool,
        risk_engine=risk_engine,
        queue=queue,
        alert_cooldown_seconds=0,
        database=database,
    )

    await service.run_health_check()
    event = await queue.get()
    assert event.event_type is EventType.AUTO_SIGNAL
    queue.task_done()

    records = await database.fetch_recent_risk_alerts(limit=5)
    assert len(records) == 1
    record = records[0]
    assert record.rule_id == "rule"
    assert record.severity == RiskSeverity.INFO.value
    assert record.message == "test"

    await service.close()
    assert portfolio_tool.closed is True
