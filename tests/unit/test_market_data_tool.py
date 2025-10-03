"""MarketDataTool 缓存与批量测试。"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from lacopro.tools.market_data_tool import MarketDataTool, MarketDataError


@pytest.mark.asyncio
async def test_fetch_ticker_uses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = {
        "/api/v3/ticker/24hr": {
            "closeTime": str(int(datetime.now(tz=timezone.utc).timestamp()) * 1000),
            "priceChangePercent": "1.0",
            "lastPrice": "100",
            "highPrice": "110",
            "lowPrice": "90",
            "volume": "1000",
            "symbol": "BTCUSDT",
        }
    }

    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        return responses[endpoint]

    tool = MarketDataTool(min_fetch_interval_seconds=0)
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    ticker1 = await tool.fetch_ticker("BTCUSDT")
    assert ticker1.last_price == 100.0

    responses["/api/v3/ticker/24hr"]["lastPrice"] = "200"
    ticker2 = await tool.fetch_ticker("BTCUSDT")
    assert ticker2.last_price == 100.0  # 缓存命中


@pytest.mark.asyncio
async def test_fetch_tickers_respects_cache_and_throttle(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = {
        "BTCUSDT": {
            "symbol": "BTCUSDT",
            "closeTime": "1723334400000",
            "priceChangePercent": "1.0",
            "lastPrice": "100",
            "highPrice": "110",
            "lowPrice": "90",
            "volume": "1000",
        },
        "ETHUSDT": {
            "symbol": "ETHUSDT",
            "closeTime": "1723334400000",
            "priceChangePercent": "2.0",
            "lastPrice": "200",
            "highPrice": "220",
            "lowPrice": "180",
            "volume": "2000",
        },
    }
    call_order: list[str] = []

    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        assert params and params.get("symbol"), "批量请求应拆分为单个 symbol"
        symbol = params["symbol"].upper()
        call_order.append(symbol)
        return responses[symbol]

    tool = MarketDataTool(min_fetch_interval_seconds=0)
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    symbols = ["BTCUSDT", "ETHUSDT"]
    tickers = await tool.fetch_tickers(symbols)
    assert call_order == symbols
    assert tickers["BTCUSDT"].last_price == 100.0
    assert tickers["ETHUSDT"].last_price == 200.0

    # 第二次调用应命中缓存
    call_order.clear()
    tickers_cached = await tool.fetch_tickers(symbols)
    assert not call_order
    assert tickers_cached["BTCUSDT"].last_price == 100.0
@pytest.mark.asyncio
async def test_parse_ticker_invalid_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        return {"symbol": "BTCUSDT"}

    tool = MarketDataTool()
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    with pytest.raises(MarketDataError):
        await tool.fetch_ticker("BTCUSDT")


@pytest.mark.asyncio
async def test_cache_stats_tracking(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试缓存统计功能。"""

    responses = {
        "BTCUSDT": {
            "symbol": "BTCUSDT",
            "closeTime": str(int(datetime.now(tz=timezone.utc).timestamp()) * 1000),
            "priceChangePercent": "1.0",
            "lastPrice": "100",
            "highPrice": "110",
            "lowPrice": "90",
            "volume": "1000",
        }
    }

    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        symbol = params["symbol"]
        return responses[symbol]

    tool = MarketDataTool(min_fetch_interval_seconds=0)
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    # 初始状态
    stats = tool.get_cache_stats()
    assert stats.ticker_hits == 0
    assert stats.ticker_misses == 0

    # 第一次请求（未命中）
    await tool.fetch_ticker("BTCUSDT")
    stats = tool.get_cache_stats()
    assert stats.ticker_hits == 0
    assert stats.ticker_misses == 1

    # 第二次请求（命中）
    await tool.fetch_ticker("BTCUSDT")
    stats = tool.get_cache_stats()
    assert stats.ticker_hits == 1
    assert stats.ticker_misses == 1
    assert stats.ticker_hit_rate == 0.5


@pytest.mark.asyncio
async def test_stale_fallback_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试API失败时的降级策略。"""

    call_count = 0

    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # 第一次成功
            return {
                "symbol": "BTCUSDT",
                "closeTime": str(int(datetime.now(tz=timezone.utc).timestamp()) * 1000),
                "priceChangePercent": "1.0",
                "lastPrice": "100",
                "highPrice": "110",
                "lowPrice": "90",
                "volume": "1000",
            }
        # 第二次失败
        raise httpx.HTTPError("API error")

    tool = MarketDataTool(
        cache_ttl_seconds=1,
        stale_cache_ttl_seconds=10,
        enable_stale_fallback=True,
        min_fetch_interval_seconds=0,
    )
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    # 第一次成功
    ticker1 = await tool.fetch_ticker("BTCUSDT")
    assert ticker1.last_price == 100.0

    # 等待缓存过期
    import asyncio

    await asyncio.sleep(1.5)

    # 第二次失败，但返回过期缓存
    ticker2 = await tool.fetch_ticker("BTCUSDT")
    assert ticker2.last_price == 100.0

    stats = tool.get_cache_stats()
    assert stats.stale_fallbacks == 1


@pytest.mark.asyncio
async def test_kline_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试K线缓存功能。"""

    call_count = 0

    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        nonlocal call_count
        call_count += 1
        return [
            [
                1723334400000,
                "100.0",
                "110.0",
                "90.0",
                "105.0",
                "1000.0",
                1723334460000,
                "100000",
                100,
                "500.0",
                "50000",
                "0",
            ]
        ]

    tool = MarketDataTool(min_fetch_interval_seconds=0)
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    # 第一次请求
    klines1 = await tool.fetch_klines("BTCUSDT", interval="1m", limit=1)
    assert len(klines1) == 1
    assert call_count == 1

    # 第二次请求（应命中缓存）
    klines2 = await tool.fetch_klines("BTCUSDT", interval="1m", limit=1)
    assert len(klines2) == 1
    assert call_count == 1  # 没有新请求

    stats = tool.get_cache_stats()
    assert stats.kline_hits == 1
    assert stats.kline_misses == 1


@pytest.mark.asyncio
async def test_cache_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试缓存容量限制（LRU）。"""

    async def fake_get(self, endpoint, params=None):  # type: ignore[override]
        symbol = params["symbol"]
        return {
            "symbol": symbol,
            "closeTime": str(int(datetime.now(tz=timezone.utc).timestamp()) * 1000),
            "priceChangePercent": "1.0",
            "lastPrice": str(100 + len(symbol)),  # 不同symbol返回不同价格
            "highPrice": "110",
            "lowPrice": "90",
            "volume": "1000",
        }

    tool = MarketDataTool(max_cache_size=3, min_fetch_interval_seconds=0)
    monkeypatch.setattr(MarketDataTool, "_request_json", fake_get, raising=False)

    # 添加3个ticker，不超过缓存容量
    ticker1 = await tool.fetch_ticker("BTCUSDT")
    ticker2 = await tool.fetch_ticker("ETHUSDT")
    ticker3 = await tool.fetch_ticker("BNBUSDT")

    stats = tool.get_cache_stats()
    assert stats.ticker_misses == 3  # 3次未命中
    assert stats.ticker_hits == 0

    # 再次请求前2个，应该命中缓存
    ticker1_cached = await tool.fetch_ticker("BTCUSDT")
    ticker2_cached = await tool.fetch_ticker("ETHUSDT")
    assert ticker1.last_price == ticker1_cached.last_price

    stats = tool.get_cache_stats()
    assert stats.ticker_hits == 2

    # 添加第4个ticker，会导致BNBUSDT被驱逐（因为BTC和ETH刚被访问过）
    await tool.fetch_ticker("ADAUSDT")

    # 再次请求BNBUSDT，应该未命中（已被驱逐）
    await tool.fetch_ticker("BNBUSDT")

    stats = tool.get_cache_stats()
    assert stats.ticker_misses == 5  # 原来3次 + ADA 1次 + BNB被驱逐后重新请求1次
