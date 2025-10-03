"""RiskEngine 单元测试。"""

from __future__ import annotations

import pytest

from lacopro.agent.events import EventType
from lacopro.risk import MarginSafetyRule, PositionLossRule, RiskEngine
from lacopro.tools.portfolio_tool import Balance, PortfolioSnapshot, Position


def _sample_snapshot() -> PortfolioSnapshot:
    return PortfolioSnapshot(
        balances=[Balance(asset="USDT", free=1000.0, locked=0.0)],
        positions=[
            Position(
                symbol="BTCUSDT",
                quantity=0.5,
                entry_price=60000.0,
                mark_price=55000.0,
                unrealized_pnl=-2500.0,
                leverage=10.0,
            )
        ],
        total_equity=20000.0,
        cash_balance=1000.0,
        margin_balance=3000.0,
        unrealized_pnl=-2500.0,
        raw={},
    )


@pytest.mark.asyncio
async def test_risk_engine_generates_alerts_and_events() -> None:
    snapshot = _sample_snapshot()
    engine = RiskEngine(
        [PositionLossRule(max_loss_pct=0.02), MarginSafetyRule(min_margin_ratio=0.2)]
    )

    alerts = await engine.evaluate(snapshot)
    # 修复后：只有position_loss警报，margin_safety不再误报
    # 因为保证金比例 = 3000/(3000-2500) = 600% > 20%，所以不触发保证金警报
    assert len(alerts) == 1
    assert alerts[0].rule_id == "position_loss"

    events = await engine.build_auto_events(alerts)
    assert len(events) == 1
    assert all(event.event_type is EventType.AUTO_SIGNAL for event in events)


@pytest.mark.asyncio
async def test_margin_safety_rule_no_alerts_when_no_positions() -> None:
    """测试无持仓时不触发保证金警报"""
    snapshot = PortfolioSnapshot(
        balances=[Balance(asset="USDT", free=1000.0, locked=0.0)],
        positions=[],  # 无持仓
        total_equity=1000.0,
        cash_balance=1000.0,
        margin_balance=100.0,  # 即使保证金比例很低
        unrealized_pnl=0.0,
        raw={},
    )
    
    rule = MarginSafetyRule(min_margin_ratio=0.25)
    alerts = await rule.evaluate(snapshot)
    
    # 无持仓时不应该触发保证金警报
    assert len(alerts) == 0
