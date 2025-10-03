"""风险服务，负责从持仓工具获取快照并触发风控。"""

from __future__ import annotations

import inspect
from datetime import datetime, timezone
from typing import Dict, Optional, Sequence, Tuple

import structlog

from lacopro.agent.events import EventQueue
from lacopro.memory.store import Database
from lacopro.tools.portfolio_tool import PortfolioSnapshot, PortfolioTool
from lacopro.risk import RiskAlert, RiskEngine

logger = structlog.get_logger("risk_service")


class RiskService:
    """聚合 PortfolioTool 与 RiskEngine 的业务服务。"""

    def __init__(
        self,
        *,
        portfolio_tool: PortfolioTool,
        risk_engine: RiskEngine,
        queue: EventQueue,
        alert_cooldown_seconds: int = 300,
        database: Optional[Database] = None,
    ) -> None:
        self._portfolio_tool = portfolio_tool
        self._risk_engine = risk_engine
        self._queue = queue
        self._alert_cooldown_seconds = max(alert_cooldown_seconds, 0)
        self._recent_alerts: Dict[Tuple[str, str, str], datetime] = {}
        self._database = database

    async def run_health_check(self) -> Optional[PortfolioSnapshot]:
        """执行风控巡检，必要时推送事件与通知。"""

        snapshot = await self._portfolio_tool.fetch_snapshot()
        alerts = await self._risk_engine.evaluate(snapshot)
        if not alerts:
            logger.debug("risk.no_alert", balances=len(snapshot.balances), positions=len(snapshot.positions))
            return snapshot

        filtered = self._filter_alerts(alerts)
        if not filtered:
            logger.debug("risk.alert_suppressed", original=len(alerts))
            return snapshot

        await self._handle_alerts(filtered)
        return snapshot

    async def close(self) -> None:
        await self._portfolio_tool.close()
        notifier = getattr(self._risk_engine, "notifier", None)
        close_callable = getattr(notifier, "close", None)
        if close_callable:
            if inspect.iscoroutinefunction(close_callable):
                await close_callable()
            else:
                close_callable()

    async def _handle_alerts(self, alerts: Sequence[RiskAlert]) -> None:
        logger.warning("risk.alerts", count=len(alerts))
        await self._risk_engine.dispatch_notifications(alerts)
        await self._log_alerts(alerts)
        events = await self._risk_engine.build_auto_events(alerts)
        for event in events:
            await self._queue.put(event)
            logger.info(
                "risk.event_enqueued",
                event_id=event.event_id,
                priority=int(event.priority),
                event_type=event.event_type.value,
            )

    def _filter_alerts(self, alerts: Sequence[RiskAlert]) -> Sequence[RiskAlert]:
        if self._alert_cooldown_seconds == 0:
            return list(alerts)

        now = datetime.now(timezone.utc)
        filtered = []
        for alert in alerts:
            key = (alert.rule_id, alert.severity.value, alert.message)
            last_seen = self._recent_alerts.get(key)
            if last_seen and (now - last_seen).total_seconds() < self._alert_cooldown_seconds:
                continue
            filtered.append(alert)
            self._recent_alerts[key] = now

        # 清理过期条目，保持字典精简
        expiry = now.timestamp() - self._alert_cooldown_seconds
        self._recent_alerts = {
            key: ts for key, ts in self._recent_alerts.items() if ts.timestamp() >= expiry
        }
        return filtered

    async def _log_alerts(self, alerts: Sequence[RiskAlert]) -> None:
        if not self._database:
            return
        for alert in alerts:
            try:
                await self._database.log_risk_alert(
                    rule_id=alert.rule_id,
                    severity=alert.severity.value,
                    message=alert.message,
                    details=alert.details,
                    delivered=True,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("risk.alert_log_failed", error=str(exc), rule_id=alert.rule_id)


__all__ = ["RiskService"]
