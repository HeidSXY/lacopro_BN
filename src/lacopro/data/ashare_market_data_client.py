"""A 股行情数据客户端封装。

该模块围绕 Tushare `pro_api` 构建，提供统一的限流、重试、
缓存能力，供上层工具在无阻塞的异步环境中安全调用。
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, Hashable, Optional

import structlog
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from lacopro.config.settings import Settings, get_settings

try:  # pragma: no cover - 运行时才真正导入
    import tushare as ts  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - 测试环境可通过注入替代
    ts = None  # type: ignore

logger = structlog.get_logger("ashare_market_data_client")

__all__ = ["AshareMarketDataClient", "AshareMarketDataError"]


class AshareMarketDataError(RuntimeError):
    """行情客户端统一异常。"""


class TushareNotInstalledError(AshareMarketDataError):
    """缺少 Tushare 依赖。"""


class TushareTokenMissingError(AshareMarketDataError):
    """缺少 Tushare Token。"""


CacheKey = Hashable


@dataclass(frozen=True)
class CachePolicy:
    """缓存策略定义。"""

    ttl: timedelta
    maxsize: int


@dataclass
class CacheEntry:
    """缓存条目。"""

    data: Any
    expires_at: datetime

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at


class TTLCache:
    """简单的异步安全 TTL 缓存。"""

    def __init__(self, policy: CachePolicy) -> None:
        self._policy = policy
        self._entries: "OrderedDict[CacheKey, CacheEntry]" = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, key: CacheKey) -> Optional[Any]:
        now = datetime.now(timezone.utc)
        async with self._lock:
            entry = self._entries.get(key)
            if not entry:
                return None
            if entry.is_expired(now):
                self._entries.pop(key, None)
                return None
            self._entries.move_to_end(key)
            return entry.data

    async def set(self, key: CacheKey, value: Any) -> None:
        expires = datetime.now(timezone.utc) + self._policy.ttl
        async with self._lock:
            self._entries[key] = CacheEntry(data=value, expires_at=expires)
            self._entries.move_to_end(key)
            while len(self._entries) > self._policy.maxsize:
                self._entries.popitem(last=False)

    async def clear(self) -> None:
        async with self._lock:
            self._entries.clear()


class TokenBucketRateLimiter:
    """基于滑动窗口的限流器。"""

    def __init__(self, max_calls: int, period: timedelta) -> None:
        self._max_calls = max_calls
        self._period = period
        self._timestamps: deque[datetime] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = datetime.now(timezone.utc)
                window_start = now - self._period

                while self._timestamps and self._timestamps[0] < window_start:
                    self._timestamps.popleft()

                if len(self._timestamps) < self._max_calls:
                    self._timestamps.append(now)
                    return

                wait_seconds = (self._timestamps[0] + self._period - now).total_seconds()

            await asyncio.sleep(max(wait_seconds, 0.0))


def _clone_if_possible(data: Any) -> Any:
    """如果对象支持 `copy`，则返回其拷贝。"""

    copy_method = getattr(data, "copy", None)
    if callable(copy_method):
        try:
            return copy_method(deep=True)  # pandas DataFrame 支持 deep 参数
        except TypeError:
            return copy_method()
    return data


class AshareMarketDataClient:
    """面向 Tushare 的统一行情客户端。"""

    DEFAULT_CACHE_POLICIES: Dict[str, CachePolicy] = {
        "intraday": CachePolicy(ttl=timedelta(seconds=30), maxsize=256),
        "daily": CachePolicy(ttl=timedelta(minutes=15), maxsize=256),
        "limit": CachePolicy(ttl=timedelta(minutes=5), maxsize=256),
        "stock_basic": CachePolicy(ttl=timedelta(hours=12), maxsize=8),
        "suspend": CachePolicy(ttl=timedelta(minutes=10), maxsize=256),
        "moneyflow": CachePolicy(ttl=timedelta(minutes=15), maxsize=256),
        "northbound": CachePolicy(ttl=timedelta(minutes=10), maxsize=128),
    }

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        token: Optional[str] = None,
        pro_client: Optional[Any] = None,
        max_calls_per_minute: int = 80,
        rate_limit_period_seconds: float = 60.0,
        concurrency_limit: int = 4,
        retry_attempts: int = 3,
        retry_base_wait_seconds: float = 0.5,
        cache_policies: Optional[Dict[str, CachePolicy]] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._token = token or self._settings.tushare_api_token

        if not pro_client:
            if ts is None:
                raise TushareNotInstalledError(
                    "未安装 tushare，请先在环境中安装后再使用 AshareMarketDataClient"
                )
            if not self._token:
                raise TushareTokenMissingError("缺少 Tushare Token，无法初始化 pro_api")
            self._pro_client = ts.pro_api(self._token)
        else:
            self._pro_client = pro_client

        if max_calls_per_minute <= 0:
            raise ValueError("max_calls_per_minute 必须大于 0")
        if rate_limit_period_seconds <= 0:
            raise ValueError("rate_limit_period_seconds 必须大于 0")
        if concurrency_limit <= 0:
            raise ValueError("concurrency_limit 必须大于 0")

        self._rate_limiter = TokenBucketRateLimiter(
            max_calls=max_calls_per_minute,
            period=timedelta(seconds=rate_limit_period_seconds),
        )
        self._concurrency_semaphore = asyncio.Semaphore(concurrency_limit)

        self._retry_attempts = retry_attempts
        self._retry_base_wait = retry_base_wait_seconds

        policies = dict(self.DEFAULT_CACHE_POLICIES)
        if cache_policies:
            policies.update(cache_policies)
        self._caches: Dict[str, TTLCache] = {name: TTLCache(policy) for name, policy in policies.items()}

    async def get_intraday(
        self,
        ts_code: str,
        *,
        freq: str = "1min",
        start: Optional[str] = None,
        end: Optional[str] = None,
        asset: str = "E",
        adj: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params = {"ts_code": ts_code, "freq": freq, "asset": asset, **extra}
        if start:
            params["start_date"] = start
        if end:
            params["end_date"] = end
        if adj:
            params["adj"] = adj
        return await self._execute(
            method_name="bar",
            params=params,
            cache_group="intraday",
            force_refresh=force_refresh,
        )

    async def get_daily(
        self,
        ts_code: str,
        *,
        start: Optional[str] = None,
        end: Optional[str] = None,
        adj: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params = {"ts_code": ts_code, **extra}
        if start:
            params["start_date"] = start
        if end:
            params["end_date"] = end
        if adj:
            params["adj"] = adj
        return await self._execute(
            method_name="daily",
            params=params,
            cache_group="daily",
            force_refresh=force_refresh,
        )

    async def get_limit_price(
        self,
        ts_code: str,
        *,
        trade_date: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params = {"ts_code": ts_code, **extra}
        if trade_date:
            params["trade_date"] = trade_date
        return await self._execute(
            method_name="stk_limit",
            params=params,
            cache_group="limit",
            force_refresh=force_refresh,
        )

    async def get_stock_basic(
        self,
        *,
        list_status: str = "L",
        exchange: str = "",
        fields: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params = {"list_status": list_status, "exchange": exchange, **extra}
        if fields:
            params["fields"] = fields
        return await self._execute(
            method_name="stock_basic",
            params=params,
            cache_group="stock_basic",
            force_refresh=force_refresh,
        )

    async def get_suspended(
        self,
        ts_code: Optional[str] = None,
        *,
        trade_date: Optional[str] = None,
        suspend_type: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params: Dict[str, Any] = {**extra}
        if ts_code:
            params["ts_code"] = ts_code
        if trade_date:
            params["trade_date"] = trade_date
        if suspend_type:
            params["suspend_type"] = suspend_type
        return await self._execute(
            method_name="suspend_d",
            params=params,
            cache_group="suspend",
            force_refresh=force_refresh,
        )

    async def get_moneyflow(
        self,
        ts_code: str,
        *,
        start: Optional[str] = None,
        end: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params = {"ts_code": ts_code, **extra}
        if start:
            params["start_date"] = start
        if end:
            params["end_date"] = end
        return await self._execute(
            method_name="moneyflow",
            params=params,
            cache_group="moneyflow",
            force_refresh=force_refresh,
        )

    async def get_northbound(
        self,
        *,
        trade_date: Optional[str] = None,
        start: Optional[str] = None,
        end: Optional[str] = None,
        force_refresh: bool = False,
        **extra: Any,
    ) -> Any:
        params = {**extra}
        if trade_date:
            params["trade_date"] = trade_date
        if start:
            params["start_date"] = start
        if end:
            params["end_date"] = end
        return await self._execute(
            method_name="moneyflow_hsgt",
            params=params,
            cache_group="northbound",
            force_refresh=force_refresh,
        )

    async def clear_cache(self, cache_group: Optional[str] = None) -> None:
        """清空指定或全部缓存。"""

        if cache_group:
            cache = self._caches.get(cache_group)
            if cache:
                await cache.clear()
        else:
            await asyncio.gather(*(cache.clear() for cache in self._caches.values()))

    async def _execute(
        self,
        *,
        method_name: str,
        params: Dict[str, Any],
        cache_group: Optional[str],
        force_refresh: bool,
    ) -> Any:
        cache_key = self._build_cache_key(method_name, params)
        cache = self._caches.get(cache_group or "") if cache_group else None

        if cache and not force_refresh:
            cached = await cache.get(cache_key)
            if cached is not None:
                logger.debug(
                    "ashare_market_data.cache_hit",
                    method=method_name,
                    params=params,
                )
                return _clone_if_possible(cached)

        result = await self._run_with_limits(lambda: self._call_pro_method(method_name, params))

        if cache:
            await cache.set(cache_key, _clone_if_possible(result))

        return result

    def _build_cache_key(self, method_name: str, params: Dict[str, Any]) -> CacheKey:
        items = tuple(sorted(params.items()))
        return method_name, items

    async def _run_with_limits(self, func: Callable[[], Awaitable[Any]]) -> Any:
        async with self._concurrency_semaphore:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(self._retry_attempts),
                wait=wait_exponential(multiplier=self._retry_base_wait, min=self._retry_base_wait, max=5),
                retry=retry_if_exception_type(Exception),
                reraise=True,
            ):
                with attempt:
                    await self._rate_limiter.acquire()
                    return await func()
        raise AshareMarketDataError("Unexpected execution path in _run_with_limits")

    async def _call_pro_method(self, method_name: str, params: Dict[str, Any]) -> Any:
        bound_params = {k: v for k, v in params.items() if v is not None}
        try:
            method = getattr(self._pro_client, method_name)
        except AttributeError as exc:  # pragma: no cover - 明确配置错误
            raise AshareMarketDataError(f"Tushare 客户端不支持方法 {method_name}") from exc

        logger.debug("ashare_market_data.request", method=method_name, params=bound_params)
        return await asyncio.to_thread(method, **bound_params)
