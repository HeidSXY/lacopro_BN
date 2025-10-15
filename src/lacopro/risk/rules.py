"""风控规则集合。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Protocol

from lacopro.tools.portfolio_tool import PortfolioSnapshot

from .models import RiskAlert, RiskSeverity


class RiskRule(Protocol):
    """风控规则协议。"""

    rule_id: str

    async def evaluate(self, snapshot: PortfolioSnapshot) -> List[RiskAlert]:
        """返回命中的风险告警列表。"""


@dataclass
class PositionLossRule:
    """单仓亏损阈值规则。"""

    rule_id: str = "position_loss"
    max_loss_pct: float = 0.05

    async def evaluate(self, snapshot: PortfolioSnapshot) -> List[RiskAlert]:
        alerts: List[RiskAlert] = []
        for position in snapshot.positions:
            notional = abs(position.quantity) * max(position.entry_price, 0.0)
            if notional == 0:
                continue
            loss_pct = position.unrealized_pnl / notional if notional else 0.0
            if loss_pct <= -self.max_loss_pct:
                alerts.append(
                    RiskAlert(
                        rule_id=self.rule_id,
                        severity=RiskSeverity.CRITICAL,
                        message=f"{position.symbol} 浮亏达到 {loss_pct:.2%}",
                        details={
                            "symbol": position.symbol,
                            "loss_pct": loss_pct,
                            "unrealized_pnl": position.unrealized_pnl,
                            "quantity": position.quantity,
                        },
                    )
                )
        return alerts


@dataclass
class MarginSafetyRule:
    """账户保证金健康度规则。
    
    只在有期货持仓时才检查保证金比例，避免在无持仓时误报。
    保证金比例 = 保证金余额 / 期货账户权益（而非总权益）
    """

    rule_id: str = "margin_safety"
    min_margin_ratio: float = 0.25

    async def evaluate(self, snapshot: PortfolioSnapshot) -> List[RiskAlert]:
        alerts: List[RiskAlert] = []

        # 检查是否有合约持仓（区分现货和合约）
        has_futures_positions = any(
            pos.raw and pos.raw.get("type") != "spot"
            for pos in snapshot.positions
        )

        # 如果没有合约持仓，则不需要检查保证金比例
        if not has_futures_positions:
            return alerts

        # 计算期货账户的总价值（保证金余额 + 未实现盈亏）
        futures_equity = snapshot.margin_balance + snapshot.unrealized_pnl
        
        # 如果期货账户权益为0或负数，发出严重警告
        if futures_equity <= 0:
            alerts.append(
                RiskAlert(
                    rule_id=self.rule_id,
                    severity=RiskSeverity.CRITICAL,
                    message=f"期货账户权益为 {futures_equity:.2f} USDT，存在爆仓风险",
                    details={
                        "margin_balance": snapshot.margin_balance,
                        "unrealized_pnl": snapshot.unrealized_pnl,
                        "futures_equity": futures_equity,
                        "positions_count": len(snapshot.positions),
                    },
                )
            )
            return alerts

        # 计算保证金比例（基于期货账户权益，而非总权益）
        ratio = snapshot.margin_balance / futures_equity
        
        if ratio < self.min_margin_ratio:
            alerts.append(
                RiskAlert(
                    rule_id=self.rule_id,
                    severity=RiskSeverity.WARNING,
                    message=f"期货保证金占比 {ratio:.2%} 低于阈值 {self.min_margin_ratio:.2%}",
                    details={
                        "margin_balance": snapshot.margin_balance,
                        "futures_equity": futures_equity,
                        "unrealized_pnl": snapshot.unrealized_pnl,
                        "ratio": ratio,
                        "positions_count": len(snapshot.positions),
                    },
                )
            )
        return alerts


__all__ = ["RiskRule", "PositionLossRule", "MarginSafetyRule"]
