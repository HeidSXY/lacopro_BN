"""分析员Agent - 基于多源数据进行深度分析决策"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

import httpx
import structlog

from lacopro.analysis.coin_researcher import CoinResearch, CoinResearcher
from lacopro.analysis.market_analyzer import MarketBrief, MarketAnalyzer
from lacopro.config.settings import Settings

logger = structlog.get_logger("analyst_agent")


@dataclass
class CoinAnalysisReport:
    """币种深度分析报告"""
    symbol: str
    timestamp: datetime

    # 基础数据
    market_data_summary: str
    news_summary: str
    rating_summary: str

    # Agent分析
    trend_analysis: str  # 趋势分析
    risk_assessment: str  # 风险评估
    opportunity_identification: str  # 机会识别
    key_insights: List[str]  # 关键洞察

    # 结论
    overall_assessment: str
    recommendation: str  # 看多/看空/观望
    confidence_level: str  # 高/中/低

    # 元数据
    data_sources: List[str]
    analysis_depth: str  # comprehensive, standard, quick


@dataclass
class MarketAnalysisReport:
    """市场整体分析报告"""
    timestamp: datetime

    # 市场概况
    market_overview: str
    sentiment_analysis: str

    # 热点分析
    top_movers_analysis: str  # 涨跌幅分析
    volume_analysis: str  # 成交量分析

    # 深度分析（由Agent生成）
    market_trend_prediction: str
    risk_factors: List[str]
    opportunities: List[str]

    # 重点币种（可选）
    featured_coin_reports: List[CoinAnalysisReport]

    # 结论
    market_outlook: str
    trading_suggestions: str


class AnalystAgent:
    """分析员Agent - 负责深度市场分析和决策"""

    def __init__(
        self,
        settings: Settings,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.settings = settings
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=60.0)

        self.coin_researcher = CoinResearcher(settings, client=self._client)
        self.market_analyzer = MarketAnalyzer(settings, client=self._client)

        # LLM配置（使用豆包AI）
        self.llm_provider = settings.doubao_api_base
        self.llm_model = settings.doubao_default_model
        self.llm_api_key = settings.doubao_api_key

    async def _call_llm(self, prompt: str) -> str:
        """调用LLM进行分析"""

        try:
            response = await self._client.post(
                f"{self.llm_provider}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.llm_api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.llm_model,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.7,
                    "max_tokens": 1500
                },
                timeout=30.0
            )

            response.raise_for_status()
            data = response.json()

            llm_output = data["choices"][0]["message"]["content"]

            logger.info(
                "analyst_agent.llm_call_success",
                model=self.llm_model,
                output_length=len(llm_output)
            )

            return llm_output

        except Exception as e:
            logger.exception("analyst_agent.llm_call_failed", error=str(e))
            raise

    async def analyze_coin_deeply(
        self,
        symbol: str,
        include_news: bool = True
    ) -> CoinAnalysisReport:
        """对单个币种进行深度分析"""

        logger.info("analyst_agent.coin_analysis_start", symbol=symbol)

        # 1. 收集数据
        research = await self.coin_researcher.research_coin(
            symbol=symbol,
            include_news=include_news,
            news_limit=5
        )

        # 2. 构建Agent分析提示词
        analysis_prompt = self._build_coin_analysis_prompt(research)

        # 3. 调用LLM Agent进行深度分析
        try:
            llm_analysis = await self._call_llm(analysis_prompt)

            # 4. 解析Agent输出
            report = self._parse_coin_analysis(symbol, research, llm_analysis)

            logger.info(
                "analyst_agent.coin_analysis_complete",
                symbol=symbol,
                recommendation=report.recommendation,
                confidence=report.confidence_level
            )

            return report

        except Exception as e:
            logger.exception("analyst_agent.coin_analysis_failed", symbol=symbol, error=str(e))

            # 降级：返回基础分析
            return self._create_fallback_coin_report(symbol, research)

    async def analyze_market_comprehensively(
        self,
        top_n: int = 5,
        featured_coins: Optional[List[str]] = None
    ) -> MarketAnalysisReport:
        """进行市场整体深度分析"""

        logger.info("analyst_agent.market_analysis_start")

        # 1. 收集市场数据
        market_brief = await self.market_analyzer.generate_market_brief(top_n=top_n)

        # 2. 可选：深度分析重点币种
        featured_reports = []
        if featured_coins:
            for symbol in featured_coins:
                try:
                    report = await self.analyze_coin_deeply(symbol, include_news=True)
                    featured_reports.append(report)
                except Exception as e:
                    logger.warning(
                        "analyst_agent.featured_coin_failed",
                        symbol=symbol,
                        error=str(e)
                    )

        # 3. 构建市场分析提示词
        market_prompt = self._build_market_analysis_prompt(market_brief, featured_reports)

        # 4. 调用LLM Agent进行深度市场分析
        try:
            llm_analysis = await self._call_llm(market_prompt)

            # 5. 解析Agent输出
            report = self._parse_market_analysis(market_brief, featured_reports, llm_analysis)

            logger.info("analyst_agent.market_analysis_complete")

            return report

        except Exception as e:
            logger.exception("analyst_agent.market_analysis_failed", error=str(e))

            # 降级：返回基础市场报告
            return self._create_fallback_market_report(market_brief, featured_reports)

    def _build_coin_analysis_prompt(self, research: CoinResearch) -> str:
        """构建币种深度分析提示词"""

        news_text = "\n".join([
            f"- [{news.source}] {news.title}: {news.summary}"
            for news in research.recent_news[:3]
        ]) if research.recent_news else "暂无相关新闻"

        rating_text = (
            f"评级: {research.rating.rating_grade} (分数: {research.rating.rating_score}/100), "
            f"风险等级: {research.rating.risk_level}"
        ) if research.rating else "暂无评级数据"

        prompt = f"""你是一位资深的加密货币分析师。请基于以下数据对{research.symbol}进行深度分析：

【市场数据】
• 当前价格: ${research.market_metrics.price:,.2f}
• 24小时涨跌: {research.market_metrics.price_change_24h:+.2f}%
• 24小时成交量: ${research.market_metrics.volume_24h/1e6:.1f}M
• 24小时最高/最低: ${research.market_metrics.high_24h:,.2f} / ${research.market_metrics.low_24h:,.2f}
• 波动率: {research.technical_summary.get('volatility_24h', 0):.2f}%

【评级信息】
{rating_text}

【最新新闻】
{news_text}

请从以下几个维度进行分析，每个维度用一段话（50-100字）概括：

1. **趋势分析**: 基于价格走势和成交量，判断当前趋势（上涨/下跌/震荡）及强度
2. **风险评估**: 识别主要风险因素（波动性、新闻面、技术面等）
3. **机会识别**: 发现潜在交易机会或投资价值
4. **关键洞察**: 3-5个最重要的观察点（用列表形式）

最后给出：
- **整体评估**: 一段话总结
- **建议**: 看多/看空/观望
- **置信度**: 高/中/低

请保持客观、专业，基于数据说话。"""

        return prompt

    def _build_market_analysis_prompt(
        self,
        market_brief,
        featured_reports: List[CoinAnalysisReport]
    ) -> str:
        """构建市场整体分析提示词"""

        sentiment_text = {
            "bullish": "看涨",
            "bearish": "看跌",
            "neutral": "中性"
        }.get(market_brief.sentiment.overall_trend, "未知")

        top_gainers = ", ".join([
            f"{r.symbol.replace('USDT', '')} (+{r.change_percent:.1f}%)"
            for r in market_brief.top_gainers[:3]
        ])

        top_losers = ", ".join([
            f"{r.symbol.replace('USDT', '')} ({r.change_percent:.1f}%)"
            for r in market_brief.top_losers[:3]
        ])

        featured_text = ""
        if featured_reports:
            featured_text = "\n\n【重点币种分析】\n" + "\n".join([
                f"• {r.symbol}: {r.recommendation} (置信度: {r.confidence_level})\n  {r.overall_assessment[:100]}..."
                for r in featured_reports
            ])

        prompt = f"""你是一位资深的加密货币市场分析师。请基于以下数据对当前加密货币市场进行深度分析：

【市场概况】
• 整体情绪: {sentiment_text}
• 上涨品种: {market_brief.sentiment.gainers_count}个
• 下跌品种: {market_brief.sentiment.losers_count}个
• 平均涨跌: {market_brief.sentiment.average_change:+.2f}%

【涨幅榜TOP3】
{top_gainers}

【跌幅榜TOP3】
{top_losers}

【关键事件】
{chr(10).join(market_brief.key_events) if market_brief.key_events else "暂无重大事件"}
{featured_text}

请从以下几个维度进行分析：

1. **市场趋势预测**: 基于当前数据，预测短期（1-3天）市场走向
2. **风险因素**: 识别3-5个主要风险点
3. **机会发现**: 识别3-5个潜在机会

最后给出：
- **市场展望**: 一段话（100-150字）总结市场状态和预期
- **交易建议**: 针对当前市场环境的操作建议

请保持客观、专业，避免过度乐观或悲观。"""

        return prompt

    def _parse_coin_analysis(
        self,
        symbol: str,
        research: CoinResearch,
        llm_output: str
    ) -> CoinAnalysisReport:
        """解析LLM分析输出为结构化报告"""

        # 简化解析：直接使用LLM输出的文本
        # 在实际应用中，可以使用更复杂的解析逻辑或要求LLM输出JSON格式

        lines = llm_output.strip().split("\n")

        # 基础数据总结
        market_summary = (
            f"价格: ${research.market_metrics.price:,.2f}, "
            f"24h涨跌: {research.market_metrics.price_change_24h:+.2f}%, "
            f"成交量: ${research.market_metrics.volume_24h/1e6:.1f}M"
        )

        news_summary = f"{len(research.recent_news)}条相关新闻" if research.recent_news else "暂无新闻"
        rating_summary = (
            f"{research.rating.rating_grade} 评级"
            if research.rating else "暂无评级"
        )

        # 从LLM输出中提取关键部分（简化版）
        report = CoinAnalysisReport(
            symbol=symbol,
            timestamp=datetime.now(),
            market_data_summary=market_summary,
            news_summary=news_summary,
            rating_summary=rating_summary,
            trend_analysis=llm_output[:200],  # 简化：取前200字作为趋势分析
            risk_assessment="详见完整报告",
            opportunity_identification="详见完整报告",
            key_insights=["基于LLM分析", "详见完整报告"],
            overall_assessment=llm_output,  # 完整LLM输出
            recommendation="观望",  # 默认
            confidence_level="中",
            data_sources=research.metadata.get("data_sources", []),
            analysis_depth="comprehensive"
        )

        return report

    def _parse_market_analysis(
        self,
        market_brief,
        featured_reports: List[CoinAnalysisReport],
        llm_output: str
    ) -> MarketAnalysisReport:
        """解析市场分析输出"""

        sentiment_text = {
            "bullish": "市场整体偏多",
            "bearish": "市场整体偏空",
            "neutral": "市场整体中性"
        }.get(market_brief.sentiment.overall_trend, "市场情绪不明")

        report = MarketAnalysisReport(
            timestamp=datetime.now(),
            market_overview=f"{sentiment_text}，上涨{market_brief.sentiment.gainers_count}个，下跌{market_brief.sentiment.losers_count}个",
            sentiment_analysis=sentiment_text,
            top_movers_analysis="详见完整报告",
            volume_analysis="详见完整报告",
            market_trend_prediction=llm_output[:300],
            risk_factors=["详见LLM分析"],
            opportunities=["详见LLM分析"],
            featured_coin_reports=featured_reports,
            market_outlook=llm_output,  # 完整LLM输出
            trading_suggestions="详见完整报告"
        )

        return report

    def _create_fallback_coin_report(
        self,
        symbol: str,
        research: CoinResearch
    ) -> CoinAnalysisReport:
        """创建降级币种报告（当LLM不可用时）"""

        trend = "上涨" if research.market_metrics.price_change_24h > 0 else "下跌"

        return CoinAnalysisReport(
            symbol=symbol,
            timestamp=datetime.now(),
            market_data_summary=f"价格${research.market_metrics.price:,.2f}，24h{trend}{abs(research.market_metrics.price_change_24h):.2f}%",
            news_summary=f"{len(research.recent_news)}条新闻",
            rating_summary=research.rating.rating_grade if research.rating else "无评级",
            trend_analysis=f"当前呈{trend}趋势",
            risk_assessment="数据收集中",
            opportunity_identification="数据收集中",
            key_insights=[f"24h{trend}", f"成交量${research.market_metrics.volume_24h/1e6:.1f}M"],
            overall_assessment="基础数据分析",
            recommendation="观望",
            confidence_level="低",
            data_sources=research.metadata.get("data_sources", []),
            analysis_depth="standard"
        )

    def _create_fallback_market_report(
        self,
        market_brief,
        featured_reports: List[CoinAnalysisReport]
    ) -> MarketAnalysisReport:
        """创建降级市场报告（当LLM不可用时）"""

        return MarketAnalysisReport(
            timestamp=datetime.now(),
            market_overview=f"市场情绪{market_brief.sentiment.overall_trend}",
            sentiment_analysis="基础数据分析",
            top_movers_analysis="详见榜单",
            volume_analysis="详见榜单",
            market_trend_prediction="数据收集中",
            risk_factors=["市场波动"],
            opportunities=["待分析"],
            featured_coin_reports=featured_reports,
            market_outlook="基础市场概览",
            trading_suggestions="保持观望"
        )

    async def close(self) -> None:
        """关闭资源"""
        await self.coin_researcher.close()
        await self.market_analyzer.close()
        if not self._client_provided:
            await self._client.aclose()


__all__ = [
    "AnalystAgent",
    "CoinAnalysisReport",
    "MarketAnalysisReport",
]
