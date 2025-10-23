import time
from collections import Counter
from types import SimpleNamespace
from threading import Lock

import asyncio

import pytest

from lacopro.data.ashare_market_data_client import AshareMarketDataClient


class DummyFrame:
    """模拟 pandas.DataFrame 的最小实现。"""

    def __init__(self, payload):
        self.payload = payload

    def copy(self, deep=True):
        # 返回新的实例，模拟 pandas 的 copy 行为
        return DummyFrame(dict(self.payload))


class DummyProClient:
    """可配置的同步伪造 Tushare 客户端。"""

    def __init__(self):
        self._counters = Counter()
        self.call_log = []
        self._lock = Lock()

    def _record(self, method: str, params):
        with self._lock:
            self._counters[method] += 1
            self.call_log.append((method, time.perf_counter(), params))

    def daily(self, **kwargs):
        self._record("daily", kwargs)
        return DummyFrame({"method": "daily", "kwargs": kwargs})

    def call_count(self, method: str) -> int:
        with self._lock:
            return self._counters[method]


def _fake_settings():
    return SimpleNamespace(tushare_api_token="fake-token")


@pytest.mark.asyncio
async def test_get_daily_uses_cache():
    pro = DummyProClient()
    client = AshareMarketDataClient(
        settings=_fake_settings(),
        pro_client=pro,
        max_calls_per_minute=10,
        rate_limit_period_seconds=0.1,
    )

    first = await client.get_daily("000001.SZ")
    second = await client.get_daily("000001.SZ")

    assert pro.call_count("daily") == 1
    assert first.payload == second.payload
    assert first is not second


@pytest.mark.asyncio
async def test_force_refresh_bypasses_cache():
    pro = DummyProClient()
    client = AshareMarketDataClient(
        settings=_fake_settings(),
        pro_client=pro,
        max_calls_per_minute=10,
        rate_limit_period_seconds=0.1,
    )

    await client.get_daily("000001.SZ", force_refresh=True)
    await client.get_daily("000001.SZ", force_refresh=True)

    assert pro.call_count("daily") == 2


@pytest.mark.asyncio
async def test_rate_limiter_enforces_spacing():
    pro = DummyProClient()
    client = AshareMarketDataClient(
        settings=_fake_settings(),
        pro_client=pro,
        max_calls_per_minute=1,
        rate_limit_period_seconds=0.2,
        concurrency_limit=2,
        retry_attempts=1,
    )

    async def invoke():
        await client.get_daily("000001.SZ", force_refresh=True)

    await asyncio.gather(invoke(), invoke())

    assert pro.call_count("daily") == 2
    _, first_ts, _ = pro.call_log[0]
    _, second_ts, _ = pro.call_log[1]
    assert second_ts - first_ts >= 0.18
