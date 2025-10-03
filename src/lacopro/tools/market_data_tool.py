"""行情数据工具。"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
import structlog
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed

from lacopro.config.settings import Settings, get_settings
from lacopro.tools.base import AsyncTool

logger = structlog.get_logger("market_data_tool")

KLINES_ENDPOINT = "/api/v3/klines"
TICKER_ENDPOINT = "/api/v3/ticker/24hr"


class MarketDataError(Exception):
    """行情数据异常。"""


@dataclass
class Kline:
    open_time: datetime
    close_time: datetime
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: float
    raw: Dict[str, Any]


@dataclass
class Ticker:
    symbol: str
    price_change_percent: float
    last_price: float
    high_price: float
    low_price: float
    volume: float
    close_time: datetime
    raw: Dict[str, Any]


@dataclass
class CacheStats:
    """缓存统计信息。"""

    ticker_hits: int = 0
    ticker_misses: int = 0
    kline_hits: int = 0
    kline_misses: int = 0
    stale_fallbacks: int = 0

    @property
    def ticker_hit_rate(self) -> float:
        total = self.ticker_hits + self.ticker_misses
        return self.ticker_hits / total if total > 0 else 0.0

    @property
    def kline_hit_rate(self) -> float:
        total = self.kline_hits + self.kline_misses
        return self.kline_hits / total if total > 0 else 0.0


class MarketDataTool(AsyncTool):
    """币安行情工具。"""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
        cache_ttl_seconds: int = 30,
        min_fetch_interval_seconds: int = 2,
        max_cache_size: int = 200,
        stale_cache_ttl_seconds: int = 300,
        enable_stale_fallback: bool = True,
    ) -> None:
        self.settings = settings or get_settings()
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=10.0, base_url="https://api.binance.com")

        # 使用 OrderedDict 实现 LRU 缓存
        self._ticker_cache: OrderedDict[str, Tuple[Ticker, datetime]] = OrderedDict()
        self._kline_cache: OrderedDict[str, Tuple[List[Kline], datetime]] = OrderedDict()

        self._cache_ttl = timedelta(seconds=max(cache_ttl_seconds, 1))
        self._stale_cache_ttl = timedelta(seconds=max(stale_cache_ttl_seconds, cache_ttl_seconds))
        self._min_fetch_interval = timedelta(seconds=max(min_fetch_interval_seconds, 0))
        self._max_cache_size = max(max_cache_size, 1)  # 至少保留1个缓存条目
        self._enable_stale_fallback = enable_stale_fallback
        self._last_bulk_fetch_at: Optional[datetime] = None

        # 缓存统计
        self._stats = CacheStats()

    async def fetch_klines(
        self,
        symbol: str,
        interval: str = "1m",
        limit: int = 100,
    ) -> List[Kline]:
        symbol = symbol.upper()
        cache_key = f"{symbol}_{interval}_{limit}"

        # 检查缓存
        cached = self._kline_cache.get(cache_key)
        now = datetime.now(timezone.utc)
        if cached and now - cached[1] < self._cache_ttl:
            self._stats.kline_hits += 1
            # 移到末尾（LRU）
            self._kline_cache.move_to_end(cache_key)
            return cached[0]

        self._stats.kline_misses += 1

        # 请求新数据
        params = {"symbol": symbol, "interval": interval, "limit": limit}
        try:
            data = await self._request_json(KLINES_ENDPOINT, params=params)
        except Exception as exc:
            # 容错：如果请求失败且有过期缓存，返回过期缓存
            if self._enable_stale_fallback and cached and now - cached[1] < self._stale_cache_ttl:
                self._stats.stale_fallbacks += 1
                logger.warning(
                    "market_data.kline.stale_fallback",
                    symbol=symbol,
                    error=str(exc),
                    age_seconds=(now - cached[1]).total_seconds(),
                )
                return cached[0]
            raise

        klines: List[Kline] = []
        for item in data:
            try:
                klines.append(
                    Kline(
                        open_time=datetime.fromtimestamp(item[0] / 1000, tz=timezone.utc),
                        close_time=datetime.fromtimestamp(item[6] / 1000, tz=timezone.utc),
                        open_price=float(item[1]),
                        high_price=float(item[2]),
                        low_price=float(item[3]),
                        close_price=float(item[4]),
                        volume=float(item[5]),
                        raw={"binance": item},
                    )
                )
            except (TypeError, ValueError) as exc:  # 不信任数据格式
                raise MarketDataError(f"Invalid kline payload: {item}") from exc

        # 更新缓存
        self._kline_cache[cache_key] = (klines, now)
        self._kline_cache.move_to_end(cache_key)

        # 限制缓存大小
        while len(self._kline_cache) > self._max_cache_size:
            self._kline_cache.popitem(last=False)

        return klines

    async def fetch_ticker(self, symbol: str) -> Ticker:
        symbol = symbol.upper()
        cached = self._ticker_cache.get(symbol)
        now = datetime.now(timezone.utc)

        # 检查新鲜缓存
        if cached and now - cached[1] < self._cache_ttl:
            self._stats.ticker_hits += 1
            # 移到末尾（LRU）
            self._ticker_cache.move_to_end(symbol)
            return cached[0]

        self._stats.ticker_misses += 1

        # 请求新数据
        params = {"symbol": symbol}
        try:
            data = await self._request_json(TICKER_ENDPOINT, params=params)
        except Exception as exc:
            # 容错：如果请求失败且有过期缓存，返回过期缓存
            if self._enable_stale_fallback and cached and now - cached[1] < self._stale_cache_ttl:
                self._stats.stale_fallbacks += 1
                logger.warning(
                    "market_data.ticker.stale_fallback",
                    symbol=symbol,
                    error=str(exc),
                    age_seconds=(now - cached[1]).total_seconds(),
                )
                return cached[0]
            raise

        ticker = self._parse_ticker(symbol, data)
        self._ticker_cache[symbol] = (ticker, now)
        self._ticker_cache.move_to_end(symbol)
        self._last_bulk_fetch_at = datetime.now(timezone.utc)

        # 限制缓存大小
        while len(self._ticker_cache) > self._max_cache_size:
            self._ticker_cache.popitem(last=False)

        return ticker

    async def _maybe_throttle(self, now: datetime) -> None:
        if self._min_fetch_interval.total_seconds() == 0:
            return
        last_fetch = self._last_bulk_fetch_at
        if last_fetch and (now - last_fetch) < self._min_fetch_interval:
            await asyncio.sleep((self._min_fetch_interval - (now - last_fetch)).total_seconds())
        self._last_bulk_fetch_at = datetime.now(timezone.utc)

    async def fetch_tickers(self, symbols: List[str]) -> Dict[str, Ticker]:
        results: Dict[str, Ticker] = {}
        now = datetime.now(timezone.utc)
        to_fetch: List[str] = []
        for symbol in symbols:
            upper_symbol = symbol.upper()
            cached = self._ticker_cache.get(upper_symbol)
            if cached and now - cached[1] < self._cache_ttl:
                self._stats.ticker_hits += 1
                self._ticker_cache.move_to_end(upper_symbol)
                results[upper_symbol] = cached[0]
            else:
                to_fetch.append(upper_symbol)

        if not to_fetch:
            return results

        await self._maybe_throttle(now)
        for symbol in to_fetch:
            try:
                ticker = await self.fetch_ticker(symbol)
            except Exception as exc:  # noqa: BLE001
                logger.warning("market_data.fetch_tickers.error", symbol=symbol, error=str(exc))
                # 尝试使用过期缓存
                cached = self._ticker_cache.get(symbol)
                if self._enable_stale_fallback and cached and now - cached[1] < self._stale_cache_ttl:
                    self._stats.stale_fallbacks += 1
                    logger.warning(
                        "market_data.fetch_tickers.stale_fallback",
                        symbol=symbol,
                        age_seconds=(now - cached[1]).total_seconds(),
                    )
                    results[symbol] = cached[0]
                continue
            results[symbol] = ticker
        return results

    def get_cache_stats(self) -> CacheStats:
        """获取缓存统计信息。"""

        return CacheStats(
            ticker_hits=self._stats.ticker_hits,
            ticker_misses=self._stats.ticker_misses,
            kline_hits=self._stats.kline_hits,
            kline_misses=self._stats.kline_misses,
            stale_fallbacks=self._stats.stale_fallbacks,
        )

    def reset_cache_stats(self) -> None:
        """重置缓存统计。"""

        self._stats = CacheStats()

    def clear_cache(self) -> None:
        """清空所有缓存。"""

        self._ticker_cache.clear()
        self._kline_cache.clear()
        logger.info("market_data.cache_cleared")

    def _parse_ticker(self, symbol: str, data: Dict[str, Any]) -> Ticker:
        try:
            close_time = datetime.fromtimestamp(int(data["closeTime"]) / 1000, tz=timezone.utc)
            return Ticker(
                symbol=symbol,
                price_change_percent=float(data["priceChangePercent"]),
                last_price=float(data["lastPrice"]),
                high_price=float(data["highPrice"]),
                low_price=float(data["lowPrice"]),
                volume=float(data["volume"]),
                close_time=close_time,
                raw=data,
            )
        except (KeyError, ValueError) as exc:
            raise MarketDataError(f"Invalid ticker payload: {data}") from exc

    async def _request_json(self, endpoint: str, *, params: Optional[Dict[str, Any]] = None) -> Any:
        async for attempt in AsyncRetrying(
            reraise=True,
            stop=stop_after_attempt(3),
            wait=wait_fixed(1),
            retry=retry_if_exception_type(httpx.HTTPError),
        ):
            with attempt:
                response = await self._client.get(endpoint, params=params)
                response.raise_for_status()
                return response.json()

    async def close(self) -> None:
        if not self._client_provided:
            await self._client.aclose()


__all__ = ["MarketDataTool", "MarketDataError", "Kline", "Ticker", "CacheStats"]
