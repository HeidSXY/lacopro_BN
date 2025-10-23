"""Dashboard 数据聚合服务。

该模块负责从数据库中提取 Agent 运行过程的关键指标、时间轴与
链式推理数据，供前端可视化展示。
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select

from lacopro.memory.models import (
    PortfolioSnapshotRecord,
    RiskAlertRecord,
    TradeLog,
    TradingPlanRecord,
)
from lacopro.memory.store import Database

Timestamp = str


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.replace(microsecond=0).isoformat() + "Z"


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _extract_chain(plan_payload: Dict[str, Any]) -> Dict[str, Any]:
    """构造链式推理可视化数据。

    为了兼容不同版本的 metadata，存在以下优先级：
    1. metadata.reasoning_trace / reasoning_steps
    2. metadata.tool_calls
    3. plan.steps + plan.trades 的降级组合
    """

    metadata = plan_payload.get("metadata", {}) or {}
    reasoning_trace = metadata.get("reasoning_trace") or metadata.get("reasoning_steps")
    tool_calls = metadata.get("tool_calls") or metadata.get("tools")
    steps = plan_payload.get("steps") or []
    trades = plan_payload.get("trades") or []

    nodes: List[Dict[str, Any]] = []
    links: List[Dict[str, Any]] = []

    node_id = 0

    def add_node(label: str, kind: str, detail: Optional[str] = None) -> str:
        nonlocal node_id
        node_id += 1
        node_key = f"n{node_id}"
        nodes.append(
            {
                "id": node_key,
                "label": label,
                "type": kind,
                "detail": detail or "",
            }
        )
        return node_key

    def link(a: str, b: str, reason: str) -> None:
        links.append({"source": a, "target": b, "label": reason})

    observation_node = add_node("Observation", "observation", metadata.get("observation_summary"))

    previous = observation_node

    if reasoning_trace and isinstance(reasoning_trace, list):
        for idx, step in enumerate(reasoning_trace, start=1):
            description = step.get("thought") or step.get("summary") or step.get("content")
            node = add_node(f"Thought {idx}", "reasoning", description)
            link(previous, node, "thought")
            previous = node

    if tool_calls and isinstance(tool_calls, list):
        for idx, call in enumerate(tool_calls, start=1):
            tool_name = call.get("name") or call.get("tool_name") or call.get("tool")
            detail = call.get("arguments") or call.get("input")
            if isinstance(detail, dict):
                detail_repr = ", ".join(f"{k}: {v}" for k, v in detail.items())
            else:
                detail_repr = detail if detail is not None else ""
            node = add_node(tool_name or f"Tool {idx}", "tool", str(detail_repr))
            link(previous, node, "tool_call")
            previous = node

    if not reasoning_trace and steps:
        for step in steps:
            label = step.get("name") or step.get("action") or "Step"
            detail = step.get("result") or step.get("action")
            node = add_node(label, "step", detail)
            link(previous, node, "step")
            previous = node

    if trades:
        for trade in trades:
            symbol = trade.get("symbol", "???")
            side = trade.get("side", "-")
            quantity = trade.get("quantity", 0)
            label = f"{side} {symbol}"
            detail = f"qty={quantity}"
            node = add_node(label, "trade", detail)
            link(previous, node, "trade")
            previous = node

    decision_summary = metadata.get("decision") or plan_payload.get("summary")
    decision_node = add_node("Decision", "decision", str(decision_summary))
    link(previous, decision_node, "decision")

    return {
        "nodes": nodes,
        "links": links,
    }


def _parse_plan(record: TradingPlanRecord) -> Dict[str, Any]:
    payload = record.plan or {}
    trades = payload.get("trades") or []
    metadata = payload.get("metadata") or {}
    decision = metadata.get("decision") or {}

    return {
        "id": record.id,
        "created_at": _iso(record.created_at),
        "summary": payload.get("summary") or record.summary,
        "trades": trades,
        "steps": payload.get("steps") or [],
        "metadata": metadata,
        "decision": {
            "action": decision.get("action") or ("TRADE" if trades else "HOLD"),
            "symbol": decision.get("symbol") or (trades[0].get("symbol") if trades else None),
            "confidence": _safe_float(decision.get("confidence")),
            "risk_level": decision.get("risk_level") or metadata.get("risk_level"),
        },
        "llm": {
            "provider": metadata.get("llm_provider"),
            "model": metadata.get("llm_model"),
            "rounds": metadata.get("reasoning_rounds") or metadata.get("rounds"),
        },
        "chain": _extract_chain(payload),
    }


async def get_dashboard_summary(database: Database) -> Dict[str, Any]:
    async with database.session() as session:
        total_decisions = (
            await session.exec(select(func.count(TradingPlanRecord.id)))
        ).scalar_one()
        total_trades = (
            await session.exec(select(func.count(TradeLog.id)))
        ).scalar_one()
        total_alerts = (
            await session.exec(select(func.count(RiskAlertRecord.id)))
        ).scalar_one()

        latest_plan = (
            await session.exec(
                select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(1)
            )
        ).scalars().first()

        latest_snapshot = (
            await session.exec(
                select(PortfolioSnapshotRecord).order_by(PortfolioSnapshotRecord.captured_at.desc()).limit(1)
            )
        ).scalars().first()

        plans_for_ratio = (
            await session.exec(
                select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(200)
            )
        ).scalars().all()

    trade_decisions = 0
    hold_decisions = 0
    confidence_values: List[float] = []
    recent_models: List[str] = []

    for p in plans_for_ratio:
        parsed = _parse_plan(p)
        if parsed["trades"]:
            trade_decisions += 1
        else:
            hold_decisions += 1
        conf = parsed["decision"].get("confidence") or 0.0
        if conf:
            confidence_values.append(conf)
        model = parsed["llm"].get("model")
        if model:
            recent_models.append(model)

    avg_confidence = sum(confidence_values) / len(confidence_values) if confidence_values else 0.0
    model_counter = Counter(recent_models)
    favorite_model = model_counter.most_common(1)[0][0] if model_counter else None

    return {
        "meta": {
            "generated_at": _iso(datetime.utcnow()),
        },
        "totals": {
            "decisions": int(total_decisions),
            "trade_decisions": trade_decisions,
            "hold_decisions": hold_decisions,
            "executed_trades": int(total_trades),
            "risk_alerts": int(total_alerts),
        },
        "confidence": {
            "average": round(avg_confidence, 4),
            "samples": len(confidence_values),
        },
        "latest_plan": _parse_plan(latest_plan) if latest_plan else None,
        "portfolio": {
            "total_equity": latest_snapshot.total_equity if latest_snapshot else None,
            "cash_balance": latest_snapshot.cash_balance if latest_snapshot else None,
            "positions": latest_snapshot.positions_count if latest_snapshot else None,
            "captured_at": _iso(latest_snapshot.captured_at) if latest_snapshot else None,
        },
        "models": {
            "favorite": favorite_model,
            "distribution": dict(model_counter),
        },
    }


async def get_decision_timeline(database: Database, limit: int = 20) -> List[Dict[str, Any]]:
    limit = max(1, min(limit, 200))
    async with database.session() as session:
        records = (
            await session.exec(
                select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(limit)
            )
        ).scalars().all()
    return [_parse_plan(r) for r in records]


async def get_performance_series(database: Database, limit: int = 200) -> Dict[str, Any]:
    limit = max(10, min(limit, 1000))
    async with database.session() as session:
        snapshots = (
            await session.exec(
                select(PortfolioSnapshotRecord)
                .order_by(PortfolioSnapshotRecord.captured_at.desc())
                .limit(limit)
            )
        ).scalars().all()

        trades = (
            await session.exec(
                select(TradeLog).order_by(TradeLog.executed_at.desc()).limit(limit)
            )
        ).scalars().all()

        alerts = (
            await session.exec(
                select(RiskAlertRecord).order_by(RiskAlertRecord.created_at.desc()).limit(limit)
            )
        ).scalars().all()

    equity_curve = [
        {
            "time": _iso(s.captured_at),
            "equity": s.total_equity,
            "cash": s.cash_balance,
            "positions": s.positions_count,
        }
        for s in reversed(snapshots)
    ]

    trade_points = [
        {
            "time": _iso(t.executed_at),
            "symbol": t.symbol,
            "side": t.side,
            "quantity": t.quantity,
            "price": t.price,
            "mode": t.mode,
        }
        for t in trades
    ]

    alert_points = [
        {
            "time": _iso(a.created_at),
            "rule_id": a.rule_id,
            "severity": a.severity,
            "message": a.message,
        }
        for a in alerts
    ]

    return {
        "equity_curve": equity_curve,
        "trades": trade_points,
        "alerts": alert_points,
    }


async def get_chain_snapshot(database: Database) -> Optional[Dict[str, Any]]:
    async with database.session() as session:
        record = (
            await session.exec(
                select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(1)
            )
        ).scalars().first()
    if not record:
        return None
    return _parse_plan(record)["chain"]


__all__ = [
    "get_dashboard_summary",
    "get_decision_timeline",
    "get_performance_series",
    "get_chain_snapshot",
]
