"""Dashboard 数据聚合服务。

该模块负责从数据库中提取 Agent 运行过程的关键指标、时间轴与
链式推理数据，供前端可视化展示。
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.exc import DatabaseError, OperationalError

from lacopro.memory.models import (
    PortfolioSnapshotRecord,
    RiskAlertRecord,
    TradeLog,
    TradingPlanRecord,
)
from lacopro.memory.store import Database

Timestamp = str

LITE_SUMMARY_SAMPLE = 120
LITE_TIMELINE_LIMIT = 12
LITE_PERFORMANCE_LIMIT = 120
LITE_QUERY_TIMEOUT = 2.0
CACHE_TTL_SECONDS = 4.0

_DASHBOARD_CACHE: Dict[str, Dict[str, Any]] = {}


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.replace(microsecond=0).isoformat() + "Z"


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _cache_get(key: str) -> Tuple[Optional[Any], bool]:
    entry = _DASHBOARD_CACHE.get(key)
    if not entry:
        return None, False
    value = entry.get("value")
    expires_at = entry.get("expires_at", 0.0)
    return value, expires_at > time.monotonic()


def _cache_set(key: str, value: Any, ttl: float = CACHE_TTL_SECONDS) -> None:
    _DASHBOARD_CACHE[key] = {
        "value": value,
        "expires_at": time.monotonic() + ttl,
    }


async def _exec_with_timeout(session: Any, stmt: Any, timeout: Optional[float]) -> Any:
    if timeout is None:
        return await session.exec(stmt)
    return await asyncio.wait_for(session.exec(stmt), timeout)


def _trim_list(values: Optional[List[Any]], limit: int) -> List[Any]:
    if not values:
        return []
    return list(values)[:limit]


def _trim_text(value: Any, limit: int = 240) -> Any:
    if not isinstance(value, str):
        return value
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 3)].rstrip() + "..."


def _lite_step(step: Any) -> Dict[str, Any]:
    if not isinstance(step, dict):
        return {"summary": _trim_text(str(step))}
    keep_keys = ("summary", "thought", "content", "name", "title", "status", "tool", "action", "result")
    trimmed = {}
    for key in keep_keys:
        value = step.get(key)
        if value is None:
            continue
        trimmed[key] = _trim_text(value) if isinstance(value, str) else value
    return trimmed


def _lite_tool(tool: Any) -> Dict[str, Any]:
    if not isinstance(tool, dict):
        return {"name": _trim_text(str(tool))}
    keep_keys = ("name", "tool_name", "tool", "label", "status", "result")
    trimmed = {}
    for key in keep_keys:
        value = tool.get(key)
        if value is None:
            continue
        trimmed[key] = _trim_text(value) if isinstance(value, str) else value
    return trimmed


def _extract_metadata_lite(metadata: Dict[str, Any]) -> Dict[str, Any]:
    lite: Dict[str, Any] = {}
    observation = metadata.get("observation_summary") or metadata.get("observation")
    if observation:
        if not isinstance(observation, str):
            observation = str(observation)
        lite["observation_summary"] = _trim_text(observation, 260)
    risk_level = metadata.get("risk_level")
    if risk_level:
        lite["risk_level"] = risk_level
    rounds = metadata.get("reasoning_rounds") or metadata.get("rounds")
    if rounds:
        lite["reasoning_rounds"] = rounds
    reasoning = metadata.get("reasoning_trace") or metadata.get("reasoning_steps")
    if isinstance(reasoning, list):
        lite["reasoning_trace"] = [_lite_step(step) for step in _trim_list(reasoning, 2)]
    tools = metadata.get("tool_calls") or metadata.get("tools")
    if isinstance(tools, list):
        lite["tool_calls"] = [_lite_tool(tool) for tool in _trim_list(tools, 2)]
    decision = metadata.get("decision")
    if decision:
        lite["decision"] = decision
    return lite


def _empty_summary(*, lite: bool, fallback: bool = True) -> Dict[str, Any]:
    return {
        "meta": {
            "generated_at": _iso(datetime.utcnow()),
            "mode": "lite" if lite else "full",
            "fallback": fallback,
        },
        "totals": {
            "decisions": 0,
            "trade_decisions": 0,
            "hold_decisions": 0,
            "executed_trades": 0,
            "risk_alerts": 0,
        },
        "confidence": {
            "average": 0.0,
            "samples": 0,
        },
        "latest_plan": None,
        "portfolio": {
            "total_equity": None,
            "cash_balance": None,
            "positions": None,
            "captured_at": None,
        },
        "models": {
            "favorite": None,
            "distribution": {},
        },
    }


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


def _parse_plan_lite(record: TradingPlanRecord, *, include_chain: bool = False) -> Dict[str, Any]:
    payload = record.plan or {}
    raw_metadata = payload.get("metadata") or {}
    trades = _trim_list(payload.get("trades") or [], 2)
    steps = _trim_list(payload.get("steps") or [], 2)
    metadata = _extract_metadata_lite(raw_metadata)
    decision = raw_metadata.get("decision") or {}
    summary = _trim_text(payload.get("summary") or record.summary, 320)

    chain_payload = {
        "summary": summary,
        "trades": trades,
        "steps": steps,
        "metadata": metadata,
    }

    return {
        "id": record.id,
        "created_at": _iso(record.created_at),
        "summary": summary,
        "trades": trades,
        "steps": steps,
        "metadata": metadata,
        "decision": {
            "action": decision.get("action") or ("TRADE" if trades else "HOLD"),
            "symbol": decision.get("symbol") or (trades[0].get("symbol") if trades else None),
            "confidence": _safe_float(decision.get("confidence")),
            "risk_level": decision.get("risk_level") or raw_metadata.get("risk_level"),
        },
        "llm": {
            "provider": raw_metadata.get("llm_provider"),
            "model": raw_metadata.get("llm_model"),
            "rounds": raw_metadata.get("reasoning_rounds") or raw_metadata.get("rounds"),
        },
        "chain": _extract_chain(chain_payload) if include_chain else {"nodes": [], "links": []},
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


def _extract_plan_metrics(record: TradingPlanRecord) -> tuple[bool, float, Optional[str]]:
    payload = record.plan or {}
    trades = payload.get("trades") or []
    metadata = payload.get("metadata") or {}
    decision = metadata.get("decision") or {}
    confidence = _safe_float(decision.get("confidence") or metadata.get("confidence"))
    return bool(trades), confidence, metadata.get("llm_model")


async def get_dashboard_summary(
    database: Database,
    *,
    lite: bool = False,
    fast: bool = False,
) -> Dict[str, Any]:
    cache_key = f"summary:{'lite' if lite else 'full'}"
    if lite:
        cached, fresh = _cache_get(cache_key)
        if fresh:
            return cached
        if fast:
            return _empty_summary(lite=True, fallback=True)

    sample_limit = LITE_SUMMARY_SAMPLE if lite else 200
    timeout = LITE_QUERY_TIMEOUT if lite else None
    try:
        async with database.session() as session:
            if lite:
                plans_for_ratio = (
                    await _exec_with_timeout(
                        session,
                        select(TradingPlanRecord)
                        .order_by(TradingPlanRecord.created_at.desc())
                        .limit(sample_limit),
                        timeout,
                    )
                ).scalars().all()
                latest_plan = plans_for_ratio[0] if plans_for_ratio else None

                latest_snapshot = (
                    await _exec_with_timeout(
                        session,
                        select(PortfolioSnapshotRecord)
                        .order_by(PortfolioSnapshotRecord.captured_at.desc())
                        .limit(1),
                        timeout,
                    )
                ).scalars().first()

                total_decisions = len(plans_for_ratio)
                total_trades = 0
                total_alerts = 0
            else:
                total_decisions = (
                    await _exec_with_timeout(session, select(func.count(TradingPlanRecord.id)), timeout)
                ).scalar_one()
                total_trades = (
                    await _exec_with_timeout(session, select(func.count(TradeLog.id)), timeout)
                ).scalar_one()
                total_alerts = (
                    await _exec_with_timeout(session, select(func.count(RiskAlertRecord.id)), timeout)
                ).scalar_one()

                latest_plan = (
                    await _exec_with_timeout(
                        session,
                        select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(1),
                        timeout,
                    )
                ).scalars().first()

                latest_snapshot = (
                    await _exec_with_timeout(
                        session,
                        select(PortfolioSnapshotRecord).order_by(PortfolioSnapshotRecord.captured_at.desc()).limit(1),
                        timeout,
                    )
                ).scalars().first()

                plans_for_ratio = (
                    await _exec_with_timeout(
                        session,
                        select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(200),
                        timeout,
                    )
                ).scalars().all()
    except (OperationalError, DatabaseError, asyncio.TimeoutError):
        if not lite:
            raise
        cached, _ = _cache_get(cache_key)
        if cached is not None:
            return cached
        return _empty_summary(lite=True, fallback=True)

    trade_decisions = 0
    hold_decisions = 0
    confidence_values: List[float] = []
    recent_models: List[str] = []

    for p in plans_for_ratio:
        has_trade, confidence, model = _extract_plan_metrics(p)
        if has_trade:
            trade_decisions += 1
        else:
            hold_decisions += 1
        if confidence:
            confidence_values.append(confidence)
        if model:
            recent_models.append(model)

    avg_confidence = sum(confidence_values) / len(confidence_values) if confidence_values else 0.0
    model_counter = Counter(recent_models)
    favorite_model = model_counter.most_common(1)[0][0] if model_counter else None

    summary = {
        "meta": {
            "generated_at": _iso(datetime.utcnow()),
            "mode": "lite" if lite else "full",
            "sample_size": len(plans_for_ratio) if lite else None,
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
        "latest_plan": _parse_plan_lite(latest_plan, include_chain=True)
        if lite and latest_plan
        else _parse_plan(latest_plan)
        if latest_plan
        else None,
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
    if lite:
        _cache_set(cache_key, summary)
    return summary


async def get_decision_timeline(
    database: Database,
    limit: int = 20,
    *,
    lite: bool = False,
    fast: bool = False,
) -> List[Dict[str, Any]]:
    max_limit = LITE_TIMELINE_LIMIT if lite else 200
    limit = max(1, min(limit, max_limit))
    cache_key = f"timeline:{'lite' if lite else 'full'}:{limit}"
    if lite:
        cached, fresh = _cache_get(cache_key)
        if fresh:
            return cached
        if fast:
            return []
    try:
        async with database.session() as session:
            timeout = LITE_QUERY_TIMEOUT if lite else None
            records = (
                await _exec_with_timeout(
                    session,
                    select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(limit),
                    timeout,
                )
            ).scalars().all()
    except (OperationalError, DatabaseError, asyncio.TimeoutError):
        if not lite:
            raise
        cached, _ = _cache_get(cache_key)
        return cached or []
    timeline = [_parse_plan_lite(r) if lite else _parse_plan(r) for r in records]
    if lite:
        _cache_set(cache_key, timeline)
    return timeline


async def get_performance_series(
    database: Database,
    limit: int = 200,
    *,
    lite: bool = False,
    fast: bool = False,
) -> Dict[str, Any]:
    max_limit = LITE_PERFORMANCE_LIMIT if lite else 1000
    limit = max(10, min(limit, max_limit))
    cache_key = f"performance:{'lite' if lite else 'full'}:{limit}"
    if lite:
        cached, fresh = _cache_get(cache_key)
        if fresh:
            return cached
        if fast:
            return {"equity_curve": [], "trades": [], "alerts": []}
    try:
        async with database.session() as session:
            timeout = LITE_QUERY_TIMEOUT if lite else None
            snapshots = (
                await _exec_with_timeout(
                    session,
                    select(PortfolioSnapshotRecord)
                    .order_by(PortfolioSnapshotRecord.captured_at.desc())
                    .limit(limit),
                    timeout,
                )
            ).scalars().all()

            trades: List[TradeLog] = []
            if not lite:
                trades = (
                    await _exec_with_timeout(
                        session,
                        select(TradeLog).order_by(TradeLog.executed_at.desc()).limit(limit),
                        timeout,
                    )
                ).scalars().all()

            alerts: List[RiskAlertRecord] = []
            if not lite:
                alerts = (
                    await _exec_with_timeout(
                        session,
                        select(RiskAlertRecord).order_by(RiskAlertRecord.created_at.desc()).limit(limit),
                        timeout,
                    )
                ).scalars().all()
    except (OperationalError, DatabaseError, asyncio.TimeoutError):
        if not lite:
            raise
        cached, _ = _cache_get(cache_key)
        return cached or {"equity_curve": [], "trades": [], "alerts": []}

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

    series = {
        "equity_curve": equity_curve,
        "trades": trade_points,
        "alerts": alert_points,
    }
    if lite:
        _cache_set(cache_key, series)
    return series


async def get_chain_snapshot(
    database: Database,
    *,
    lite: bool = False,
    fast: bool = False,
) -> Optional[Dict[str, Any]]:
    cache_key = f"chain:{'lite' if lite else 'full'}"
    if lite:
        cached, fresh = _cache_get(cache_key)
        if fresh:
            return cached
        if fast:
            return None
    try:
        async with database.session() as session:
            timeout = LITE_QUERY_TIMEOUT if lite else None
            record = (
                await _exec_with_timeout(
                    session,
                    select(TradingPlanRecord).order_by(TradingPlanRecord.created_at.desc()).limit(1),
                    timeout,
                )
            ).scalars().first()
    except (OperationalError, DatabaseError, asyncio.TimeoutError):
        if not lite:
            raise
        cached, _ = _cache_get(cache_key)
        return cached
    if not record:
        return None
    chain = _parse_plan_lite(record, include_chain=True)["chain"] if lite else _parse_plan(record)["chain"]
    if lite:
        _cache_set(cache_key, chain)
    return chain


__all__ = [
    "get_dashboard_summary",
    "get_decision_timeline",
    "get_performance_series",
    "get_chain_snapshot",
]
