"""最小可运行的策略 Reasoner。

当前版本实现一个简单的规则：
- 当收到 `manual_command` 且 command == "demo_trade" 时，生成一笔 dry-run 交易计划；
- 其他事件暂不执行交易，仅返回说明。

后续可替换为基于 LLM 或复杂策略的 Reasoner。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

import structlog

from lacopro.agent.context import Observation
from lacopro.agent.events import EventType
from lacopro.tools.trading_tool import OrderSide, OrderType, TradingRequest

logger = structlog.get_logger("reasoner.simple")


@dataclass
class PlanStep:
    """交易计划中的具体步骤。"""

    name: str
    action: str
    status: str = "pending"
    preconditions: Dict[str, str] = field(default_factory=dict)
    result: Optional[str] = None


@dataclass
class TradingPlan:
    """Reasoner 输出的交易计划。"""

    summary: str
    trades: List[TradingRequest] = field(default_factory=list)
    steps: List[PlanStep] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    preconditions: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "summary": self.summary,
            "trades": [
                {
                    "symbol": trade.symbol,
                    "side": trade.side.value,
                    "order_type": trade.order_type.value,
                    "quantity": trade.quantity,
                    "price": trade.price,
                    "extra": trade.extra,
                }
                for trade in self.trades
            ],
            "steps": [
                {
                    "name": step.name,
                    "action": step.action,
                    "status": step.status,
                    "preconditions": step.preconditions,
                    "result": step.result,
                }
                for step in self.steps
            ],
            "metadata": self.metadata,
            "preconditions": self.preconditions,
        }


@dataclass
class ReasonerResult:
    """Reasoner 返回的综合结果。"""

    plan: Optional[TradingPlan] = None
    notes: List[str] = field(default_factory=list)

    @property
    def trades(self) -> List[TradingRequest]:
        return self.plan.trades if self.plan else []


class Reasoner(Protocol):
    """Reasoner 协议，用于后续扩展不同实现。"""

    async def plan(self, observation: Observation) -> ReasonerResult:
        ...


class SimpleRuleReasoner:
    """基于简单规则的占位 Reasoner。"""

    def __init__(
        self,
        *,
        default_symbol: str = "BTCUSDT",
        default_quantity: float = 0.001,
        default_side: OrderSide = OrderSide.BUY,
    ) -> None:
        self._default_symbol = default_symbol.upper()
        self._default_quantity = max(default_quantity, 0.0)
        self._default_side = default_side

    async def plan(self, observation: Observation) -> ReasonerResult:
        event = observation.event
        payload = event.payload or {}

        if event.event_type is not EventType.MANUAL_COMMAND:
            return ReasonerResult(notes=["非人工指令事件，暂不执行交易"])

        command = str(payload.get("command", "")).strip().lower()
        if command == "demo_trade":
            return ReasonerResult(plan=self._build_demo_trade(payload, observation))
        if command:
            note = f"未识别的命令: {command}"
        else:
            note = "未提供命令"
        return ReasonerResult(notes=[note])

    def _build_demo_trade(self, payload: dict, observation: Observation) -> TradingPlan:
        symbol = str(payload.get("symbol", self._default_symbol)).upper()
        side_value = str(payload.get("side", self._default_side.value)).upper()
        try:
            side = OrderSide(side_value)
        except ValueError:
            logger.warning("reasoner.invalid_side", side=side_value)
            side = self._default_side

        try:
            quantity = float(payload.get("quantity", self._default_quantity))
        except (TypeError, ValueError):
            logger.warning("reasoner.invalid_quantity", raw=payload.get("quantity"))
            quantity = self._default_quantity

        price = payload.get("price")
        try:
            price_value = float(price) if price is not None else None
        except (TypeError, ValueError):
            logger.warning("reasoner.invalid_price", raw=price)
            price_value = None

        estimated_price = price_value
        if estimated_price is None:
            ticker = observation.market.tickers.get(symbol) if observation.market else None
            if ticker:
                estimated_price = ticker.last_price
        notional = (estimated_price or 0.0) * quantity

        request = TradingRequest(
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET if price_value is None else OrderType.LIMIT,
            quantity=quantity,
            price=price_value,
            extra={"source": "demo_trade"},
        )
        summary = f"demo 交易计划: {side.value} {quantity} {symbol}"
        metadata = {
            "side": side.value,
            "quantity": f"{quantity}",
            "symbol": symbol,
            "mode": "demo",
        }
        preconditions: Dict[str, str] = {}
        if notional:
            preconditions["cash_balance"] = f">= {notional:.6f}"
        margin_ratio = observation.metrics.get("margin_ratio") if observation.metrics else None
        if margin_ratio is not None:
            preconditions.setdefault("margin_ratio", ">= 0.05")

        steps = [
            PlanStep(
                name="validate_preconditions",
                action="check account metrics",
                preconditions=preconditions,
            ),
            PlanStep(
                name="submit_order",
                action=f"{side.value} {quantity} {symbol}",
                preconditions={"mode": "dry_run"},
            ),
        ]
        return TradingPlan(
            summary=summary,
            trades=[request],
            steps=steps,
            metadata=metadata,
            preconditions=preconditions,
        )


__all__ = ["Reasoner", "ReasonerResult", "SimpleRuleReasoner", "TradingPlan", "PlanStep", "RuleBasedReasoner"]



class RuleBasedReasoner(SimpleRuleReasoner):
    """基于简单阈值规则的 Reasoner 示例。"""

    def __init__(self, *, price_drop_threshold: float = 0.02) -> None:
        super().__init__()
        self.price_drop_threshold = max(price_drop_threshold, 0.0)

    async def plan(self, observation: Observation) -> ReasonerResult:
        event = observation.event
        payload = event.payload or {}
        if event.event_type is EventType.AUTO_SIGNAL:
            symbol = str(payload.get("symbol", self._default_symbol)).upper()
            change = payload.get("price_change_percent")
            try:
                change_value = float(change)
            except (TypeError, ValueError):
                change_value = None
            if change_value is not None and change_value <= -self.price_drop_threshold * 100:
                quantity = payload.get("quantity", self._default_quantity)
                try:
                    quantity_value = float(quantity)
                except (TypeError, ValueError):
                    quantity_value = self._default_quantity
                side_value = str(payload.get("side", "BUY")).upper()
                try:
                    side = OrderSide(side_value)
                except ValueError:
                    side = OrderSide.BUY
                trade_payload = {
                    "command": "demo_trade",
                    "symbol": symbol,
                    "side": side.value,
                    "quantity": quantity_value,
                }
                if payload.get("price") is not None:
                    trade_payload["price"] = payload.get("price")
                return ReasonerResult(plan=self._build_demo_trade(trade_payload, observation))
            return ReasonerResult(notes=["auto_signal.no_rule_matched"])
        market = observation.market.tickers if observation.market else {}
        symbol = "BTCUSDT"
        ticker = market.get(symbol)
        if ticker and ticker.price_change_percent <= -self.price_drop_threshold * 100:
            trade_payload = {
                "command": "demo_trade",
                "symbol": symbol,
                "side": "BUY",
                "quantity": self._default_quantity,
            }
            return ReasonerResult(plan=self._build_demo_trade(trade_payload, observation))
        return await super().plan(observation)
