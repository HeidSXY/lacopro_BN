"""市场分析引擎 - 分析员模式核心模块"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

import httpx
import structlog

from lacopro.config.settings import Settings

logger = structlog.get_logger("market_analyzer")


@dataclass
class MarketRanking:
    """市场排行数据"""
    symbol: str
    price: float
    change_percent: float
    volume_24h: float
    rank: int


@dataclass
class MarketSentiment:
    """市场情绪分析"""
    overall_trend: str  # "bullish", "bearish", "neutral"
    fear_greed_index: Optional[float]  # 0-100
    gainers_count: int
    losers_count: int
    average_change: float
    volume_trend: str  # "increasing", "decreasing", "stable"


@dataclass
class MarketBrief:
    """市场简报"""
    timestamp: datetime
    top_gainers: List[MarketRanking]
    top_losers: List[MarketRanking]
    top_volume: List[MarketRanking]
    sentiment: MarketSentiment
    key_events: List[str]
    ai_insights: Optional[str] = None
    metadata: Dict[str, Any] = None


class MarketAnalyzer:
    """市场分析引擎"""

    def __init__(
        self,
        settings: Settings,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.settings = settings
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=30.0)

    async def fetch_24h_rankings(
        self,
        top_n: int = 10,
        min_volume: float = 1000000.0  # 最小成交量1M USDT
    ) -> tuple[List[MarketRanking], List[MarketRanking], List[MarketRanking]]:
        """获取24小时涨跌幅和成交量排行"""

        try:
            response = await self._client.get("https://api.binance.com/api/v3/ticker/24hr")
            response.raise_for_status()
            tickers = response.json()

            # 过滤USDT交易对和低成交量币种
            usdt_pairs = [
                t for t in tickers
                if t['symbol'].endswith('USDT')
                and float(t['quoteVolume']) > min_volume
                and t['symbol'] not in ['USDCUSDT', 'FDUSDUSDT', 'TUSDUSDT']  # 排除稳定币
            ]

            # 涨幅榜
            gainers_data = sorted(
                usdt_pairs,
                key=lambda x: float(x['priceChangePercent']),
                reverse=True
            )[:top_n]

            gainers = [
                MarketRanking(
                    symbol=t['symbol'],
                    price=float(t['lastPrice']),
                    change_percent=float(t['priceChangePercent']),
                    volume_24h=float(t['quoteVolume']),
                    rank=i+1
                )
                for i, t in enumerate(gainers_data)
            ]

            # 跌幅榜
            losers_data = sorted(
                usdt_pairs,
                key=lambda x: float(x['priceChangePercent'])
            )[:top_n]

            losers = [
                MarketRanking(
                    symbol=t['symbol'],
                    price=float(t['lastPrice']),
                    change_percent=float(t['priceChangePercent']),
                    volume_24h=float(t['quoteVolume']),
                    rank=i+1
                )
                for i, t in enumerate(losers_data)
            ]

            # 成交量榜
            volume_data = sorted(
                usdt_pairs,
                key=lambda x: float(x['quoteVolume']),
                reverse=True
            )[:top_n]

            volume_leaders = [
                MarketRanking(
                    symbol=t['symbol'],
                    price=float(t['lastPrice']),
                    change_percent=float(t['priceChangePercent']),
                    volume_24h=float(t['quoteVolume']),
                    rank=i+1
                )
                for i, t in enumerate(volume_data)
            ]

            logger.info(
                "market_rankings.fetched",
                gainers=len(gainers),
                losers=len(losers),
                volume_leaders=len(volume_leaders)
            )

            return gainers, losers, volume_leaders

        except Exception as e:
            logger.exception("market_rankings.fetch_failed", error=str(e))
            raise

    async def analyze_market_sentiment(self) -> MarketSentiment:
        """分析市场整体情绪"""

        try:
            response = await self._client.get("https://api.binance.com/api/v3/ticker/24hr")
            response.raise_for_status()
            tickers = response.json()

            # 过滤USDT交易对
            usdt_pairs = [
                t for t in tickers
                if t['symbol'].endswith('USDT')
                and float(t['quoteVolume']) > 100000  # 最小10万USDT成交量
                and t['symbol'] not in ['USDCUSDT', 'FDUSDUSDT', 'TUSDUSDT']
            ]

            # 统计涨跌分布
            gainers = [t for t in usdt_pairs if float(t['priceChangePercent']) > 0]
            losers = [t for t in usdt_pairs if float(t['priceChangePercent']) < 0]

            # 计算平均涨跌幅
            all_changes = [float(t['priceChangePercent']) for t in usdt_pairs]
            avg_change = sum(all_changes) / len(all_changes) if all_changes else 0

            # 判断整体趋势
            if avg_change > 2:
                overall_trend = "bullish"
            elif avg_change < -2:
                overall_trend = "bearish"
            else:
                overall_trend = "neutral"

            # 计算总成交量趋势（简化版）
            total_volume = sum(float(t['quoteVolume']) for t in usdt_pairs)
            volume_trend = "stable"  # 需要历史数据对比，这里简化处理

            sentiment = MarketSentiment(
                overall_trend=overall_trend,
                fear_greed_index=None,  # TokensInsight可能提供
                gainers_count=len(gainers),
                losers_count=len(losers),
                average_change=avg_change,
                volume_trend=volume_trend
            )

            logger.info(
                "market_sentiment.analyzed",
                trend=overall_trend,
                avg_change=avg_change,
                gainers=len(gainers),
                losers=len(losers)
            )

            return sentiment

        except Exception as e:
            logger.exception("market_sentiment.analysis_failed", error=str(e))
            raise

    async def generate_market_brief(self, top_n: int = 5) -> MarketBrief:
        """生成市场简报"""

        logger.info("market_brief.generating", top_n=top_n)

        # 获取排行数据
        gainers, losers, volume_leaders = await self.fetch_24h_rankings(top_n=top_n)

        # 分析市场情绪
        sentiment = await self.analyze_market_sentiment()

        # 识别关键事件（基于异常波动）
        key_events = []

        # 检查大幅波动
        extreme_gainers = [g for g in gainers if g.change_percent > 20]
        if extreme_gainers:
            key_events.append(
                f"🚀 {len(extreme_gainers)}个币种涨幅超过20%，市场情绪活跃"
            )

        extreme_losers = [l for l in losers if l.change_percent < -20]
        if extreme_losers:
            key_events.append(
                f"⚠️ {len(extreme_losers)}个币种跌幅超过20%，注意风险控制"
            )

        # 检查主流币表现
        btc_data = next((r for r in volume_leaders if r.symbol == 'BTCUSDT'), None)
        if btc_data:
            if abs(btc_data.change_percent) > 5:
                direction = "上涨" if btc_data.change_percent > 0 else "下跌"
                key_events.append(
                    f"₿ BTC {direction} {abs(btc_data.change_percent):.2f}%，引领市场走势"
                )

        brief = MarketBrief(
            timestamp=datetime.now(timezone.utc),
            top_gainers=gainers,
            top_losers=losers,
            top_volume=volume_leaders,
            sentiment=sentiment,
            key_events=key_events
        )

        logger.info("market_brief.generated", events_count=len(key_events))

        return brief

    async def close(self) -> None:
        """关闭HTTP客户端"""
        if not self._client_provided:
            await self._client.aclose()


__all__ = [
    "MarketAnalyzer",
    "MarketBrief",
    "MarketRanking",
    "MarketSentiment",
]
