"""币种深度调研工具 - 集成多源数据进行AI分析"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

import httpx
import structlog

from lacopro.config.settings import Settings

logger = structlog.get_logger("coin_researcher")


@dataclass
class NewsItem:
    """新闻条目"""
    title: str
    summary: str
    source: str
    published_at: datetime
    url: Optional[str] = None
    sentiment: Optional[str] = None  # positive, negative, neutral


@dataclass
class CoinRating:
    """币种评级"""
    coin_id: str
    rating_score: Optional[float]  # 0-100
    rating_grade: Optional[str]  # A+, A, B, etc.
    market_cap_rank: Optional[int]
    risk_level: Optional[str]  # high, medium, low


@dataclass
class MarketMetrics:
    """市场指标"""
    symbol: str
    price: float
    price_change_24h: float
    volume_24h: float
    market_cap: Optional[float]
    volume_rank: Optional[int]
    price_change_7d: Optional[float]
    high_24h: float
    low_24h: float


@dataclass
class CoinResearch:
    """币种调研报告数据"""
    symbol: str
    timestamp: datetime
    market_metrics: MarketMetrics
    rating: Optional[CoinRating]
    recent_news: List[NewsItem]
    technical_summary: Dict[str, Any]
    metadata: Dict[str, Any]


class CoinResearcher:
    """币种深度调研工具"""

    def __init__(
        self,
        settings: Settings,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.settings = settings
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=30.0)

        # TokenInsight API配置
        self.ti_api_key = settings.TOKENINSIGHT_API_KEY if hasattr(settings, 'TOKENINSIGHT_API_KEY') else None
        self.ti_base_url = "https://api.tokeninsight.com/api/v1"

    async def fetch_market_metrics(self, symbol: str) -> MarketMetrics:
        """获取市场指标数据（币安API）"""

        try:
            # 24小时价格变动
            response = await self._client.get(
                f"https://api.binance.com/api/v3/ticker/24hr",
                params={"symbol": symbol}
            )
            response.raise_for_status()
            data = response.json()

            metrics = MarketMetrics(
                symbol=symbol,
                price=float(data['lastPrice']),
                price_change_24h=float(data['priceChangePercent']),
                volume_24h=float(data['quoteVolume']),
                market_cap=None,  # 币安API不直接提供
                volume_rank=None,
                price_change_7d=None,
                high_24h=float(data['highPrice']),
                low_24h=float(data['lowPrice'])
            )

            logger.info(
                "coin_researcher.market_metrics_fetched",
                symbol=symbol,
                price=metrics.price,
                change_24h=metrics.price_change_24h
            )

            return metrics

        except Exception as e:
            logger.exception("coin_researcher.market_metrics_failed", symbol=symbol, error=str(e))
            raise

    async def fetch_tokeninsight_news(
        self,
        coin_symbol: Optional[str] = None,
        limit: int = 10
    ) -> List[NewsItem]:
        """获取TokenInsight新闻"""

        if not self.ti_api_key:
            logger.warning("coin_researcher.no_ti_api_key")
            return []

        try:
            headers = {"TI_API_KEY": self.ti_api_key}
            params = {"limit": limit}

            if coin_symbol:
                params["coin"] = coin_symbol.replace("USDT", "").lower()

            response = await self._client.get(
                f"{self.ti_base_url}/news/list",
                headers=headers,
                params=params
            )

            if response.status_code != 200:
                logger.warning(
                    "coin_researcher.ti_news_failed",
                    status=response.status_code,
                    response=response.text[:200]
                )
                return []

            data = response.json()
            news_items = []

            for item in data.get("data", [])[:limit]:
                news_items.append(NewsItem(
                    title=item.get("title", ""),
                    summary=item.get("summary", item.get("content", "")[:200]),
                    source=item.get("source", "TokenInsight"),
                    published_at=datetime.fromisoformat(item.get("published_at", datetime.now(timezone.utc).isoformat())),
                    url=item.get("url"),
                    sentiment=item.get("sentiment")
                ))

            logger.info(
                "coin_researcher.ti_news_fetched",
                coin=coin_symbol,
                count=len(news_items)
            )

            return news_items

        except Exception as e:
            logger.exception("coin_researcher.ti_news_error", error=str(e))
            return []

    async def fetch_tokeninsight_rating(self, coin_id: str) -> Optional[CoinRating]:
        """获取TokenInsight评级"""

        if not self.ti_api_key:
            logger.warning("coin_researcher.no_ti_api_key")
            return None

        try:
            headers = {"TI_API_KEY": self.ti_api_key}

            response = await self._client.get(
                f"{self.ti_base_url}/rating/{coin_id}",
                headers=headers
            )

            if response.status_code != 200:
                logger.warning(
                    "coin_researcher.ti_rating_failed",
                    coin_id=coin_id,
                    status=response.status_code
                )
                return None

            data = response.json().get("data", {})

            rating = CoinRating(
                coin_id=coin_id,
                rating_score=data.get("rating_score"),
                rating_grade=data.get("rating_grade"),
                market_cap_rank=data.get("market_cap_rank"),
                risk_level=data.get("risk_level")
            )

            logger.info(
                "coin_researcher.ti_rating_fetched",
                coin_id=coin_id,
                grade=rating.rating_grade
            )

            return rating

        except Exception as e:
            logger.exception("coin_researcher.ti_rating_error", coin_id=coin_id, error=str(e))
            return None

    async def research_coin(
        self,
        symbol: str,
        include_news: bool = True,
        news_limit: int = 5
    ) -> CoinResearch:
        """执行币种深度调研"""

        logger.info("coin_researcher.research_start", symbol=symbol)

        # 并行获取数据
        market_metrics = await self.fetch_market_metrics(symbol)

        # TokenInsight数据（可选）
        coin_id = symbol.replace("USDT", "").lower()
        rating = await self.fetch_tokeninsight_rating(coin_id)

        recent_news = []
        if include_news:
            recent_news = await self.fetch_tokeninsight_news(symbol, limit=news_limit)

        # 技术面总结
        technical_summary = {
            "price_trend_24h": "上涨" if market_metrics.price_change_24h > 0 else "下跌",
            "volatility_24h": ((market_metrics.high_24h - market_metrics.low_24h) / market_metrics.low_24h) * 100,
            "volume_status": "活跃" if market_metrics.volume_24h > 10_000_000 else "一般"
        }

        research = CoinResearch(
            symbol=symbol,
            timestamp=datetime.now(timezone.utc),
            market_metrics=market_metrics,
            rating=rating,
            recent_news=recent_news,
            technical_summary=technical_summary,
            metadata={
                "data_sources": ["Binance API", "TokenInsight API"] if self.ti_api_key else ["Binance API"]
            }
        )

        logger.info(
            "coin_researcher.research_complete",
            symbol=symbol,
            news_count=len(recent_news),
            has_rating=rating is not None
        )

        return research

    async def close(self) -> None:
        """关闭HTTP客户端"""
        if not self._client_provided:
            await self._client.aclose()


__all__ = [
    "CoinResearcher",
    "CoinResearch",
    "MarketMetrics",
    "CoinRating",
    "NewsItem",
]
