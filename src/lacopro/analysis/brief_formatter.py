"""市场简报格式化器"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from lacopro.analysis.market_analyzer import MarketBrief


try:
    from lacopro.analysis.analyst_agent import MarketAnalysisReport
except ImportError:
    MarketAnalysisReport = None


class BriefFormatter:
    """市场简报格式化器"""

    @staticmethod
    def format_telegram_brief(brief: MarketBrief) -> str:
        """格式化为Telegram消息"""

        # 标题和时间
        time_str = brief.timestamp.strftime("%Y-%m-%d %H:%M UTC")

        # 情绪emoji
        sentiment_emoji = {
            "bullish": "🐂",
            "bearish": "🐻",
            "neutral": "⚖️"
        }.get(brief.sentiment.overall_trend, "❓")

        sentiment_text = {
            "bullish": "看涨",
            "bearish": "看跌",
            "neutral": "中性"
        }.get(brief.sentiment.overall_trend, "未知")

        message = f"""
📊 **市场分析简报** 📊

━━━━━━━━━━━━━━━━━━━━
⏰ **报告时间**
{time_str}

━━━━━━━━━━━━━━━━━━━━
🎯 **市场情绪** {sentiment_emoji}
• 整体趋势: {sentiment_text}
• 上涨品种: {brief.sentiment.gainers_count} 个
• 下跌品种: {brief.sentiment.losers_count} 个
• 平均涨跌: {brief.sentiment.average_change:+.2f}%
"""

        # 关键事件
        if brief.key_events:
            message += "\n━━━━━━━━━━━━━━━━━━━━\n"
            message += "🔔 **关键事件**\n"
            for event in brief.key_events:
                message += f"{event}\n"

        # 涨幅榜
        if brief.top_gainers:
            message += "\n━━━━━━━━━━━━━━━━━━━━\n"
            message += "📈 **24h涨幅榜 TOP 5**\n"
            for r in brief.top_gainers[:5]:
                symbol_clean = r.symbol.replace('USDT', '')
                volume_m = r.volume_24h / 1e6
                message += f"{r.rank}. {symbol_clean}: {r.change_percent:+.2f}%"
                message += f" (Vol: ${volume_m:.1f}M)\n"

        # 跌幅榜
        if brief.top_losers:
            message += "\n━━━━━━━━━━━━━━━━━━━━\n"
            message += "📉 **24h跌幅榜 TOP 5**\n"
            for r in brief.top_losers[:5]:
                symbol_clean = r.symbol.replace('USDT', '')
                volume_m = r.volume_24h / 1e6
                message += f"{r.rank}. {symbol_clean}: {r.change_percent:+.2f}%"
                message += f" (Vol: ${volume_m:.1f}M)\n"

        # 成交量榜
        if brief.top_volume:
            message += "\n━━━━━━━━━━━━━━━━━━━━\n"
            message += "💹 **24h成交量榜 TOP 5**\n"
            for r in brief.top_volume[:5]:
                symbol_clean = r.symbol.replace('USDT', '')
                volume_m = r.volume_24h / 1e6
                change_emoji = "📈" if r.change_percent > 0 else "📉"
                message += f"{r.rank}. {symbol_clean}: ${volume_m:.0f}M"
                message += f" {change_emoji} {r.change_percent:+.2f}%\n"

        # AI洞察
        if brief.ai_insights:
            message += "\n━━━━━━━━━━━━━━━━━━━━\n"
            message += "🤖 **AI市场洞察**\n"
            message += brief.ai_insights
            message += "\n"

        # 底部标识
        message += "\n━━━━━━━━━━━━━━━━━━━━\n"
        message += "🔍 **分析员模式** | LacoPro Market Analyzer\n"
        message += "💡 仅供参考，不构成投资建议"

        return message.strip()

    @staticmethod
    def format_concise_brief(brief: MarketBrief) -> str:
        """格式化为精简版简报"""

        sentiment_emoji = {
            "bullish": "🐂",
            "bearish": "🐻",
            "neutral": "⚖️"
        }.get(brief.sentiment.overall_trend, "❓")

        # 只显示TOP 3
        top3_gainers = ", ".join([
            f"{r.symbol.replace('USDT', '')} {r.change_percent:+.1f}%"
            for r in brief.top_gainers[:3]
        ])

        top3_losers = ", ".join([
            f"{r.symbol.replace('USDT', '')} {r.change_percent:+.1f}%"
            for r in brief.top_losers[:3]
        ])

        message = f"""
📊 市场快报 {sentiment_emoji}

涨幅TOP3: {top3_gainers}
跌幅TOP3: {top3_losers}

市场情绪: {brief.sentiment.gainers_count}涨/{brief.sentiment.losers_count}跌
平均涨跌: {brief.sentiment.average_change:+.2f}%
"""

        if brief.key_events:
            message += "\n🔔 " + "; ".join(brief.key_events[:2])

        return message.strip()

    @staticmethod
    def format_agent_market_brief(report: "MarketAnalysisReport") -> str:
        """格式化Agent驱动的市场分析简报"""

        if MarketAnalysisReport is None:
            return "Agent模块未加载"

        message = f"""
📊 **AI分析员市场简报** 📊

━━━━━━━━━━━━━━━━━━━━
⏰ **报告时间**
{report.timestamp.strftime("%Y-%m-%d %H:%M UTC")}

━━━━━━━━━━━━━━━━━━━━
🎯 **市场概况**
{report.market_overview}

━━━━━━━━━━━━━━━━━━━━
🤖 **AI深度分析**

**📈 趋势预测**
{report.market_trend_prediction}

**⚠️ 风险因素**
"""

        for idx, risk in enumerate(report.risk_factors[:5], 1):
            message += f"{idx}. {risk}\n"

        message += "\n**💡 机会识别**\n"
        for idx, opp in enumerate(report.opportunities[:5], 1):
            message += f"{idx}. {opp}\n"

        # 重点币种分析
        if report.featured_coin_reports:
            message += "\n━━━━━━━━━━━━━━━━━━━━\n"
            message += "🔍 **重点币种深度分析**\n\n"

            for coin_report in report.featured_coin_reports:
                rec_emoji = {"看多": "🟢", "看空": "🔴", "观望": "🟡"}.get(
                    coin_report.recommendation, "⚪"
                )

                message += f"{rec_emoji} **{coin_report.symbol}** - {coin_report.recommendation}\n"
                message += f"• {coin_report.market_data_summary}\n"
                message += f"• 评级: {coin_report.rating_summary}\n"
                message += f"• 新闻: {coin_report.news_summary}\n"
                message += f"• 置信度: {coin_report.confidence_level}\n"
                message += f"• 核心洞察: {coin_report.trend_analysis[:100]}...\n\n"

        # 市场展望和建议
        message += "━━━━━━━━━━━━━━━━━━━━\n"
        message += "🔮 **市场展望**\n"
        message += f"{report.market_outlook[:300]}\n\n"

        message += "💼 **交易建议**\n"
        message += f"{report.trading_suggestions}\n"

        # 底部标识
        message += "\n━━━━━━━━━━━━━━━━━━━━\n"
        message += "🤖 **AI分析员模式** | LacoPro Analyst Agent\n"
        message += "💡 本报告由AI深度分析生成，仅供参考，不构成投资建议"

        return message.strip()


__all__ = ["BriefFormatter"]
