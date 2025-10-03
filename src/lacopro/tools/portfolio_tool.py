"""账户与持仓工具。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx
import structlog
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_fixed

from lacopro.config.settings import Settings, get_settings
from lacopro.memory.store import Database
from lacopro.tools.base import AsyncTool
from lacopro.tools.market_data_tool import MarketDataTool, MarketDataError

logger = structlog.get_logger("portfolio_tool")

BINANCE_API_BASE = "https://api.binance.com"
BINANCE_FUTURES_API_BASE = "https://fapi.binance.com"


class PortfolioError(Exception):
    """Portfolio 工具异常。"""


@dataclass
class Balance:
    asset: str
    free: float
    locked: float
    raw: Dict[str, object] = field(default_factory=dict)

    @property
    def total(self) -> float:
        return self.free + self.locked


@dataclass
class Position:
    symbol: str
    quantity: float
    entry_price: float
    mark_price: float
    unrealized_pnl: float
    leverage: Optional[float] = None
    raw: Dict[str, object] = field(default_factory=dict)


@dataclass
class PortfolioSnapshot:
    balances: List[Balance]
    positions: List[Position]
    total_equity: float
    cash_balance: float
    last_updated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    margin_balance: float = 0.0
    unrealized_pnl: float = 0.0
    spot_equity: float = 0.0
    raw: Dict[str, object] = field(default_factory=dict)


class PortfolioTool(AsyncTool):
    """持仓管理工具，当前实现 Spot 账户快照获取。"""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spot_client: Optional[httpx.AsyncClient] = None,
        futures_client: Optional[httpx.AsyncClient] = None,
        market_data_tool: Optional[MarketDataTool] = None,
        database: Optional[Database] = None,
        recv_window: int = 5000,
        quote_asset: str = "USDT",
    ) -> None:
        self.settings = settings or get_settings()
        self.recv_window = recv_window
        self._spot_client_provided = spot_client is not None
        self._futures_client_provided = futures_client is not None
        self._spot_client = spot_client or httpx.AsyncClient(
            timeout=10.0, base_url=BINANCE_API_BASE
        )
        self._futures_client = futures_client or httpx.AsyncClient(
            timeout=10.0, base_url=BINANCE_FUTURES_API_BASE
        )
        self._market_data_tool = market_data_tool or None
        self._market_data_tool_provided = market_data_tool is not None
        self._database = database
        self._quote_asset = quote_asset.upper()

    async def fetch_snapshot(self) -> PortfolioSnapshot:
        """获取现货账户快照。"""

        spot_task = self._signed_get(self._spot_client, "/api/v3/account")
        futures_task = self._signed_get(self._futures_client, "/fapi/v2/account")
        position_task = self._signed_get(self._futures_client, "/fapi/v2/positionRisk")

        account, futures_account, position_risks = await asyncio.gather(
            spot_task, futures_task, position_task
        )

        balances: List[Balance] = []
        for item in account.get("balances", []):
            try:
                free = float(item["free"])
                locked = float(item["locked"])
            except (KeyError, ValueError) as exc:
                raise ValueError(f"Invalid balance payload: {item}") from exc

            if free == 0 and locked == 0:
                continue

            balances.append(
                Balance(asset=item["asset"], free=free, locked=locked, raw=item)
            )

        positions: List[Position] = []
        total_unrealized = 0.0
        for item in position_risks:
            try:
                quantity = float(item["positionAmt"])
                if quantity == 0.0:
                    continue
                entry_price = float(item["entryPrice"])
                mark_price = float(item["markPrice"])
                unrealized_pnl = float(item["unRealizedProfit"])
                leverage = float(item.get("leverage", 0.0)) or None
            except (KeyError, ValueError) as exc:
                raise PortfolioError(f"Invalid futures position payload: {item}") from exc

            positions.append(
                Position(
                    symbol=item.get("symbol", ""),
                    quantity=quantity,
                    entry_price=entry_price,
                    mark_price=mark_price,
                    unrealized_pnl=unrealized_pnl,
                    leverage=leverage,
                    raw=item,
                )
            )
            total_unrealized += unrealized_pnl

        # 先将 USDT 余额作为 cash_balance；总权益待引入估值逻辑。
        cash_balance = next(
            (b.total for b in balances if b.asset.upper() in {"USDT", "BUSD"}),
            0.0,
        )
        spot_equity = cash_balance + await self._estimate_spot_equity(balances)
        futures_wallet = float(futures_account.get("totalWalletBalance", 0.0))
        margin_balance = float(futures_account.get("totalMarginBalance", futures_wallet))
        total_unrealized = float(futures_account.get("totalUnrealizedProfit", total_unrealized))
        total_equity = spot_equity + futures_wallet + total_unrealized

        snapshot = PortfolioSnapshot(
            balances=balances,
            positions=positions,
            total_equity=total_equity,
            cash_balance=cash_balance,
            margin_balance=margin_balance,
            unrealized_pnl=total_unrealized,
            spot_equity=spot_equity,
            raw={
                "spot_account": account,
                "futures_account": futures_account,
                "position_risk": position_risks,
            },
        )

        logger.info(
            "portfolio.snapshot.retrieved",
            balances=len(balances),
            positions=len(positions),
            total_equity=total_equity,
        )

        await self._persist_snapshot(snapshot)
        return snapshot

    async def _signed_get(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if params is None:
            params = {}
        params.update({
            "timestamp": int(time.time() * 1000),
            "recvWindow": self.recv_window,
        })

        query = urlencode(params)
        signature = hmac.new(
            self.settings.binance_secret_key.encode("utf-8"),
            query.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        signed_params = dict(params)
        signed_params["signature"] = signature

        async for attempt in AsyncRetrying(
            reraise=True,
            stop=stop_after_attempt(3),
            wait=wait_fixed(1),
            retry=retry_if_exception_type(httpx.HTTPError),
        ):
            with attempt:
                response = await client.get(
                    endpoint,
                    params=signed_params,
                    headers={"X-MBX-APIKEY": self.settings.binance_api_key},
                )
                response.raise_for_status()
                data = response.json()
                if isinstance(data, dict) and data.get("code"):
                    raise PortfolioError(f"Binance error: {data}")
                return data

    async def close(self) -> None:
        if not self._spot_client_provided:
            await self._spot_client.aclose()
        if not self._futures_client_provided:
            await self._futures_client.aclose()
        if self._market_data_tool and not self._market_data_tool_provided:
            close_callable = getattr(self._market_data_tool, "close", None)
            if close_callable:
                await close_callable()

    async def _persist_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        if not self._database:
            return
        try:
            await self._database.record_snapshot(
                total_equity=snapshot.total_equity,
                cash_balance=snapshot.cash_balance,
                positions_count=len(snapshot.positions),
                balances_count=len(snapshot.balances),
                raw=snapshot.raw,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("portfolio.snapshot.persist_failed", error=str(exc))

    async def _estimate_spot_equity(self, balances: List[Balance]) -> float:
        tool = self._ensure_market_data_tool()
        if not tool:
            return 0.0

        total = 0.0
        tasks = []
        assets = []
        for balance in balances:
            asset = balance.asset.upper()
            if asset == self._quote_asset:
                continue
            assets.append((asset, balance.total))
            tasks.append(self._fetch_asset_price(asset))

        if not tasks:
            return 0.0

        prices = await asyncio.gather(*tasks, return_exceptions=True)
        for (asset, amount), price in zip(assets, prices):
            if isinstance(price, Exception):
                logger.warning("portfolio.price_fetch_failed", asset=asset, error=str(price))
                continue
            total += amount * price
        return total

    async def _fetch_asset_price(self, asset: str) -> float:
        if not self._market_data_tool:
            return 0.0
        symbol = f"{asset}{self._quote_asset}"
        tool = self._ensure_market_data_tool()
        if not tool:
            raise MarketDataError("market data tool unavailable")
        ticker = await tool.fetch_ticker(symbol)
        return ticker.last_price

    def _ensure_market_data_tool(self) -> Optional[MarketDataTool]:
        if self._market_data_tool is None:
            try:
                self._market_data_tool = MarketDataTool(settings=self.settings)
                self._market_data_tool_provided = False
            except Exception as exc:  # noqa: BLE001
                logger.warning("portfolio.market_tool_init_failed", error=str(exc))
                return None
        return self._market_data_tool


__all__ = [
    "PortfolioTool",
    "PortfolioSnapshot",
    "Position",
    "Balance",
    "PortfolioError",
]
