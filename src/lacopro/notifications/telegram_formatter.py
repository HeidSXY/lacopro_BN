"""Telegram消息格式化 - 清晰简洁的决策和状态通知"""

from __future__ import annotations

from typing import Any, Dict, Optional

import structlog

logger = structlog.get_logger("telegram_formatter")


class TelegramMessageFormatter:
    """格式化Telegram通知消息，优化可读性和简洁性"""

    @staticmethod
    def format_decision_notification(
        decision: Dict[str, Any],
        is_chinese: bool = True
    ) -> str:
        """
        格式化决策通知

        极简格式：
        🤖 AI决策: [ACTION]
        📊 [SYMBOL] | 信心: [CONFIDENCE]% | 风险: [RISK]

        💡 理由: [BRIEF_REASON]
        """

        action = decision.get("action", "UNKNOWN")
        symbol = decision.get("symbol", "")
        confidence = decision.get("confidence", 0)
        risk_level = decision.get("risk_level", "UNKNOWN")
        reason = decision.get("reason", "")[:80]  # 限制长度

        # 图标映射
        action_icon = {
            "BUY": "📈",
            "SELL": "📉",
            "HOLD": "⏸️",
            "REBALANCE": "⚖️"
        }.get(action, "❓")

        risk_icon = {
            "LOW": "🟢",
            "MEDIUM": "🟡",
            "HIGH": "🔴",
            "UNKNOWN": "⚪"
        }.get(risk_level, "⚪")

        if is_chinese:
            message = f"""
🤖 **AI决策**

{action_icon} {action}
📊 {symbol} | 信心: {confidence:.0%} | 风险: {risk_icon} {risk_level}

💡 理由: {reason}

⏰ 自动交易系统
            """.strip()
        else:
            message = f"""
🤖 **AI Decision**

{action_icon} {action}
📊 {symbol} | Confidence: {confidence:.0%} | Risk: {risk_icon} {risk_level}

💡 Reason: {reason}

⏰ Automated Trading System
            """.strip()

        return message

    @staticmethod
    def format_status_notification(
        portfolio: Dict[str, Any],
        snapshot: Dict[str, Any],
        is_chinese: bool = True
    ) -> str:
        """
        格式化投资组合状态通知

        格式：
        💼 组合状态
        权益: $XXX | 现金: $XXX | 持仓: N
        涨跌: +X% (日收益)
        """

        equity = portfolio.get("total_equity", 0)
        cash = portfolio.get("cash_balance", 0)
        positions = portfolio.get("positions_count", 0)
        daily_pnl = portfolio.get("daily_pnl", 0)
        daily_pnl_pct = portfolio.get("daily_pnl_pct", 0)

        pnl_icon = "📈" if daily_pnl >= 0 else "📉"
        pnl_sign = "+" if daily_pnl >= 0 else ""

        if is_chinese:
            message = f"""
💼 **组合状态**

💰 权益: ${equity:,.2f}
💵 现金: ${cash:,.2f} ({cash/equity*100:.1f}%)
📦 持仓: {positions}

{pnl_icon} 日收益: {pnl_sign}${daily_pnl:,.2f} ({pnl_sign}{daily_pnl_pct:.1%})

⏰ {snapshot.get('timestamp', '')}
            """.strip()
        else:
            message = f"""
💼 **Portfolio Status**

💰 Equity: ${equity:,.2f}
💵 Cash: ${cash:,.2f} ({cash/equity*100:.1f}%)
📦 Positions: {positions}

{pnl_icon} Daily P&L: {pnl_sign}${daily_pnl:,.2f} ({pnl_sign}{daily_pnl_pct:.1%})

⏰ {snapshot.get('timestamp', '')}
            """.strip()

        return message

    @staticmethod
    def format_trade_notification(
        trade: Dict[str, Any],
        is_chinese: bool = True
    ) -> str:
        """
        格式化交易通知

        格式：
        ✅ 交易成功
        [SIDE] [SYMBOL] x [QTY] @ [PRICE]
        """

        symbol = trade.get("symbol", "")
        side = trade.get("side", "").upper()
        qty = trade.get("quantity", 0)
        price = trade.get("price", 0)
        timestamp = trade.get("executed_at", "")

        side_icon = "📈" if side == "BUY" else "📉"

        if is_chinese:
            side_text = "买入" if side == "BUY" else "卖出"
            message = f"""
✅ **交易成功**

{side_icon} {side_text} {symbol}
数量: {qty:.4f}
价格: ${price:,.2f}

⏰ {timestamp}
            """.strip()
        else:
            message = f"""
✅ **Trade Executed**

{side_icon} {side} {symbol}
Qty: {qty:.4f}
Price: ${price:,.2f}

⏰ {timestamp}
            """.strip()

        return message

    @staticmethod
    def format_alert_notification(
        alert: Dict[str, Any],
        is_chinese: bool = True
    ) -> str:
        """
        格式化风险警告通知

        格式：
        ⚠️ 风险警告
        [SEVERITY] | [MESSAGE]
        """

        severity = alert.get("severity", "UNKNOWN")
        message_text = alert.get("message", "")

        severity_icon = {
            "CRITICAL": "🚨",
            "HIGH": "⚠️",
            "MEDIUM": "⚡",
            "LOW": "ℹ️"
        }.get(severity, "❓")

        if is_chinese:
            severity_text = {
                "CRITICAL": "严重",
                "HIGH": "高",
                "MEDIUM": "中",
                "LOW": "低"
            }.get(severity, "未知")

            message = f"""
{severity_icon} **风险警告** [{severity_text}]

⚠️ {message_text}
            """.strip()
        else:
            message = f"""
{severity_icon} **Risk Alert** [{severity}]

⚠️ {message_text}
            """.strip()

        return message

    @staticmethod
    def format_diagnostic_summary(
        diagnosis: Dict[str, Any],
        is_chinese: bool = True
    ) -> str:
        """
        格式化诊断总结
        用于展示Agent的自我反思
        """

        if not diagnosis:
            return ""

        is_repeated = diagnosis.get("decision_repetition", {}).get("is_repeated", False)
        main_constraint = diagnosis.get("constraints_binding", {}).get("main_constraint", "")
        should_try_different = diagnosis.get("self_assessment", {}).get("should_try_different_strategy", False)

        if is_chinese:
            message = f"""
🔍 **诊断反思**

重复决策: {'是' if is_repeated else '否'}
主要约束: {main_constraint}
建议尝试不同策略: {'是' if should_try_different else '否'}
            """.strip()
        else:
            message = f"""
🔍 **Diagnostic Summary**

Repeated Decision: {'Yes' if is_repeated else 'No'}
Main Constraint: {main_constraint}
Try Different Strategy: {'Yes' if should_try_different else 'No'}
            """.strip()

        return message

    @staticmethod
    def format_proposal_summary(
        proposals: list,
        selected: Dict[str, Any],
        is_chinese: bool = True
    ) -> str:
        """
        格式化方案总结
        展示考虑过的其他选项
        """

        if not proposals:
            return ""

        selected_id = selected.get("proposal_id", 1)

        if is_chinese:
            lines = ["🎯 **方案评估**"]
            for p in proposals:
                pid = p.get("proposal_id", 0)
                name = p.get("name", "")
                action = p.get("action", "")
                score = p.get("score", 0)
                selected_mark = "✅" if pid == selected_id else "  "

                lines.append(f"{selected_mark} {pid}. {name} ({action}) - 分数: {score:.1f}")

            return "\n".join(lines)
        else:
            lines = ["🎯 **Proposals Evaluation**"]
            for p in proposals:
                pid = p.get("proposal_id", 0)
                name = p.get("name", "")
                action = p.get("action", "")
                score = p.get("score", 0)
                selected_mark = "✅" if pid == selected_id else "  "

                lines.append(f"{selected_mark} {pid}. {name} ({action}) - Score: {score:.1f}")

            return "\n".join(lines)
