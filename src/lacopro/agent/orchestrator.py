"""代理编排器最小实现（带决策链占位）。

当前版本串联事件队列、上下文构建、简单 Reasoner 与交易执行，
用于演示 `manual_command` → 决策 → dry-run 交易 → 风控巡检 的基本流程。
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from typing import Any, Optional

import structlog

from lacopro.agent.context import ContextBuilder, Observation
from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.llm_reasoner import LLMReasoner
from lacopro.agent.reasoner import Reasoner, ReasonerResult, RuleBasedReasoner, SimpleRuleReasoner
from lacopro.config.logging import configure_logging
from lacopro.config.settings import get_settings
from lacopro.memory.store import Database
from lacopro.notifications import TelegramNotifier
from lacopro.notifications.base import NotificationLevel
from lacopro.risk import MarginSafetyRule, PositionLossRule, RiskEngine
from lacopro.services.risk_service import RiskService
from lacopro.services.scheduler import SchedulerService
from lacopro.tools.portfolio_tool import PortfolioTool
from lacopro.tools.trading_tool import TradingResult, TradingTool

from .events import AgentEvent, EventQueue, EventPriority, EventType

logger = structlog.get_logger("orchestrator")


class Orchestrator:
    """事件驱动的编排器骨架。"""

    def __init__(
        self,
        queue: Optional[EventQueue] = None,
        risk_service: Optional[RiskService] = None,
        database: Optional[Database] = None,
        context_builder: Optional[ContextBuilder] = None,
        reasoner: Optional[Reasoner] = None,
        trading_tool: Optional[TradingTool] = None,
        notifier: Optional[Any] = None,
    ) -> None:
        self.queue = queue or EventQueue()
        self._running = False
        self._exit_stack = AsyncExitStack()
        self._risk_service = risk_service
        self._database = database
        self._context_builder = context_builder
        self._reasoner = reasoner
        self._trading_tool = trading_tool
        self._notifier = notifier

    async def start(self) -> None:
        if self._running:
            logger.warning("orchestrator.already_running")
            return

        self._running = True
        logger.info("orchestrator.start")

        if self._risk_service:
            self._exit_stack.push_async_callback(self._risk_service.close)
        if self._trading_tool:
            self._exit_stack.push_async_callback(self._trading_tool.close)

        async with self._exit_stack:
            while self._running:
                event = await self.queue.get()
                logger.info(
                    "event.received",
                    event_type=event.event_type.value,
                    priority=int(event.priority),
                    source=event.source,
                )
                try:
                    await self.handle_event(event)
                except Exception as exc:  # noqa: BLE001
                    logger.exception("event.error", error=str(exc), event_id=event.event_id)
                finally:
                    self.queue.task_done()

    async def stop(self) -> None:
        if not self._running:
            logger.warning("orchestrator.not_running")
            return

        logger.info("orchestrator.stop")
        self._running = False
        await self.queue.put(
            AgentEvent.create(
                EventType.MANUAL_COMMAND,
                source="system",
                payload={"command": "shutdown"},
                priority=EventPriority.CRITICAL,
            )
        )

    async def handle_event(self, event: AgentEvent) -> None:
        if event.event_type is EventType.SCHEDULED_TICK:
            await self._handle_tick(event)
        elif event.event_type is EventType.MANUAL_COMMAND:
            await self._handle_manual(event)
        elif event.event_type is EventType.AUTO_SIGNAL:
            await self._handle_auto_signal(event)
        else:
            logger.warning("event.unsupported", event_type=event.event_type.value)

    async def _handle_tick(self, event: AgentEvent) -> None:
        logger.info("tick.process", payload=event.payload)
        if self._risk_service:
            await self._risk_service.run_health_check()
        # 在tick事件中也运行LLM决策pipeline
        await self._run_pipeline(event)
        await asyncio.sleep(0)

    async def _handle_manual(self, event: AgentEvent) -> None:
        command = event.payload.get("command") if event.payload else None
        if command == "shutdown":
            logger.info("manual.shutdown_ack")
            return
        if command == "alerts":
            await self._handle_show_alerts(event)
            return
        logger.info("manual.process", payload=event.payload)
        await self._run_pipeline(event)

    async def _handle_auto_signal(self, event: AgentEvent) -> None:
        if not self._context_builder or not self._reasoner:
            logger.warning("autosignal.no_pipeline")
            return
        logger.info("autosignal.trigger", payload=event.payload)
        await self._run_pipeline(event)

    async def _handle_show_alerts(self, event: AgentEvent) -> None:
        if not self._database:
            logger.warning("manual.alerts.no_database")
            return
        limit = event.payload.get("limit", 5) if event.payload else 5
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = 5
        records = await self._database.fetch_recent_risk_alerts(limit=limit)
        if not records:
            logger.info("manual.alerts.empty", limit=limit)
            return
        for record in records:
            logger.info(
                "manual.alerts.record",
                rule_id=record.rule_id,
                severity=record.severity,
                message=record.message,
                created_at=record.created_at.isoformat(),
            )

    def _check_preconditions(self, plan, observation: Observation) -> bool:
        metrics = observation.metrics or {}
        for key, expression in plan.preconditions.items():
            value = metrics.get(key)
            if value is None:
                logger.warning("plan.precondition.missing_metric", key=key)
                return False
            if not self._evaluate_condition(value, expression):
                logger.warning(
                    "plan.precondition.failed",
                    key=key,
                    condition=expression,
                    actual=value,
                )
                return False
        return True

    @staticmethod
    def _evaluate_condition(value: Any, expression: str) -> bool:
        expr = (expression or "").strip()
        try:
            if expr.startswith(">="):
                return float(value) >= float(expr[2:].strip())
            if expr.startswith("<="):
                return float(value) <= float(expr[2:].strip())
            if expr.startswith(">"):
                return float(value) > float(expr[1:].strip())
            if expr.startswith("<"):
                return float(value) < float(expr[1:].strip())
            if expr.startswith("=="):
                return float(value) == float(expr[2:].strip())
        except (ValueError, TypeError):
            logger.warning("plan.precondition.parse_failed", expression=expression, value=value)
            return False
        return str(value).lower() == expr.lower()

    @staticmethod
    def _mark_step(plan, name: str, *, status: str, result: Optional[str] = None) -> None:
        for step in plan.steps:
            if step.name == name:
                step.status = status
                step.result = result
                break

    async def _send_decision_notification(self, plan, observation: Observation) -> None:
        """发送GPT决策通知到Telegram。"""
        if not self._notifier:
            return

        try:
            # 提取决策信息
            metadata = plan.metadata or {}
            decision = metadata.get("decision", {})
            action = decision.get("action", "UNKNOWN")
            symbol = decision.get("symbol", "N/A")
            confidence = decision.get("confidence", 0.0)
            risk_level = decision.get("risk_level", "UNKNOWN")
            reason = decision.get("reason", "无详细理由")

            # 账户信息
            snapshot = observation.snapshot
            equity = snapshot.total_equity
            cash = snapshot.cash_balance

            # 构建消息
            has_trades = bool(plan.trades)
            emoji = "🔄" if has_trades else "⏸️"
            action_desc = f"{action} {symbol}" if has_trades else f"{action} (观望)"

            message = f"""
{emoji} **GPT交易决策报告**

**决策**: {action_desc}
**置信度**: {confidence:.1%}
**风险等级**: {risk_level}

**理由**:
{reason}

**账户状态**:
• 总权益: {equity:.2f} USDT
• 现金: {cash:.2f} USDT
• 持仓数: {len(snapshot.positions)}

**交易数量**: {len(plan.trades)}
**LLM**: {metadata.get('llm_provider', 'unknown')}/{metadata.get('llm_model', 'unknown')}
"""

            # 如果有交易，添加交易详情
            if has_trades:
                message += "\n**交易详情**:\n"
                for trade in plan.trades:
                    message += f"• {trade.side.value} {trade.symbol} x{trade.quantity}\n"

            await self._notifier.send(
                subject=f"GPT决策: {action_desc}",
                content=message,
                level=NotificationLevel.INFO
            )
            logger.info("decision.notification_sent", action=action)

        except Exception as exc:  # noqa: BLE001
            logger.exception("decision.notification_failed", error=str(exc))

    async def _run_pipeline(self, event: AgentEvent) -> None:
        if not self._context_builder or not self._reasoner:
            logger.warning("pipeline.unavailable")
            return

        observation = await self._context_builder.build(event)
        plan_result: ReasonerResult = await self._reasoner.plan(observation)

        for note in plan_result.notes:
            logger.info("reasoner.note", note=note)

        plan = plan_result.plan
        if not plan:
            logger.warning("reasoner.no_plan_generated")
            return

        # 记录决策详情（包括HOLD）
        has_trades = bool(plan.trades)
        action_type = "TRADE" if has_trades else "HOLD"

        logger.info(
            "reasoner.decision",
            action_type=action_type,
            summary=plan.summary,
            trades_count=len(plan.trades),
            metadata=plan.metadata,
        )

        # 始终记录到数据库（包括HOLD决策）
        if self._database:
            try:
                await self._database.log_trading_plan(
                    summary=plan.summary,
                    plan=plan.to_dict(),
                    source_event_id=event.event_id,
                )
                logger.info("plan.persisted", action_type=action_type)
            except Exception as exc:  # noqa: BLE001
                logger.exception("plan.persist_failed", error=str(exc))

        # 发送Telegram通知
        await self._send_decision_notification(plan, observation)

        # 如果没有实际交易，流程结束
        if not has_trades:
            logger.info("reasoner.no_trades_to_execute")
            return

        # 以下是交易执行逻辑
        if plan.preconditions and not self._check_preconditions(plan, observation):
            self._mark_step(plan, "validate_preconditions", status="blocked", result="precondition_failed")
            logger.warning("plan.preconditions_failed")
            return
        if plan.preconditions:
            self._mark_step(plan, "validate_preconditions", status="satisfied")

        logger.info(
            "reasoner.plan.executing",
            summary=plan.summary,
            steps=len(plan.steps),
        )

        if not self._trading_tool:
            logger.warning("pipeline.no_trading_tool")
            return

        for request in plan.trades:
            try:
                result: TradingResult = await self._trading_tool.place_order(request)
            except Exception as exc:  # noqa: BLE001
                logger.exception(
                    "trading.execution_failed",
                    symbol=request.symbol,
                    error=str(exc),
                )
                self._mark_step(plan, "submit_order", status="failed", result=str(exc))
                continue

            self._mark_step(
                plan,
                "submit_order",
                status="completed",
                result=result.order_id or "dry-run",
            )

            logger.info(
                "trading.order_result",
                symbol=request.symbol,
                side=request.side.value,
                quantity=request.quantity,
                mode=self._trading_tool.mode.value,
                order_id=result.order_id,
                executed=result.executed,
            )

async def _demo_bootstrap() -> None:
    """当模块直接运行时，启动一个简单的演示循环。"""

    configure_logging("INFO")

    settings = get_settings()
    database = Database()
    await database.init_db()

    portfolio_tool = PortfolioTool(
        settings=settings,
        database=database,
    )
    trading_tool = TradingTool(
        settings=settings,
        database=database,
    )
    notifier = TelegramNotifier(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
    )
    risk_engine = RiskEngine(
        [
            PositionLossRule(),
            MarginSafetyRule(),
        ],
        notifier=notifier,
    )

    queue = EventQueue()
    risk_service = RiskService(
        portfolio_tool=portfolio_tool,
        risk_engine=risk_engine,
        queue=queue,
        database=database,
    )

    context_builder = ContextBuilder(portfolio_tool)
    reasoner = EnhancedLLMReasoner(settings=settings, provider="yunwu")

    orchestrator = Orchestrator(
        queue=queue,
        risk_service=risk_service,
        database=database,
        context_builder=context_builder,
        reasoner=reasoner,
        trading_tool=trading_tool,
        notifier=notifier,
    )
    scheduler = SchedulerService(orchestrator.queue)
    scheduler.schedule_tick(1, payload={"note": "demo tick every 1s"})
    scheduler.start()

    async def produce_events() -> None:
        await asyncio.sleep(0.2)
        await orchestrator.queue.put(
            AgentEvent.create(
                EventType.MANUAL_COMMAND,
                source="cli",
                payload={"command": "status"},
                priority=EventPriority.HIGH,
            )
        )
        await asyncio.sleep(0.3)
        await orchestrator.queue.put(
            AgentEvent.create(
                EventType.MANUAL_COMMAND,
                source="cli",
                payload={
                    "command": "demo_trade",
                    "symbol": "BTCUSDT",
                    "quantity": 0.001,
                    "side": "BUY",
                },
                priority=EventPriority.HIGH,
            )
        )
        await asyncio.sleep(2.5)
        await orchestrator.stop()
        await scheduler.shutdown()

    await asyncio.gather(orchestrator.start(), produce_events())


if __name__ == "__main__":
    asyncio.run(_demo_bootstrap())
