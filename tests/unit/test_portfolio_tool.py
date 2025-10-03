"""PortfolioTool 单元测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest
from sqlmodel import select

from lacopro.memory.models import PortfolioSnapshotRecord
from lacopro.memory.store import Database
from lacopro.tools.portfolio_tool import PortfolioTool


class _DummySettings:
    binance_api_key = "key"
    binance_secret_key = "secret"


@pytest.mark.asyncio
async def test_fetch_snapshot_with_futures(monkeypatch: pytest.MonkeyPatch) -> None:
    tool = PortfolioTool(settings=_DummySettings())

    responses: Dict[str, Any] = {
        "/api/v3/account": {
            "balances": [
                {"asset": "USDT", "free": "100.0", "locked": "0"},
                {"asset": "BTC", "free": "0.1", "locked": "0"},
            ]
        },
        "/fapi/v2/account": {
            "totalWalletBalance": "50",
            "totalMarginBalance": "55",
            "totalUnrealizedProfit": "5",
        },
        "/fapi/v2/positionRisk": [
            {
                "symbol": "BTCUSDT",
                "positionAmt": "0.1",
                "entryPrice": "60000",
                "markPrice": "60500",
                "unRealizedProfit": "50",
                "leverage": "10",
            },
            {
                "symbol": "ETHUSDT",
                "positionAmt": "0",
                "entryPrice": "3000",
                "markPrice": "3100",
                "unRealizedProfit": "0",
                "leverage": "5",
            },
        ],
    }

    async def fake_signed_get(self, client, endpoint: str, params=None):  # type: ignore[override]
        return responses[endpoint]

    monkeypatch.setattr(PortfolioTool, "_signed_get", fake_signed_get, raising=False)

    # 模拟行情估值
    async def fake_price(self, asset: str) -> float:  # type: ignore[override]
        return 20000.0 if asset == "BTC" else 0.0

    tool._market_data_tool = object()  # truthy 占位
    monkeypatch.setattr(tool, "_fetch_asset_price", fake_price.__get__(tool, PortfolioTool), raising=False)

    snapshot = await tool.fetch_snapshot()

    assert snapshot.cash_balance == pytest.approx(100.0)
    assert snapshot.margin_balance == pytest.approx(55.0)
    assert snapshot.spot_equity == pytest.approx(2100.0)
    assert snapshot.total_equity == pytest.approx(2155.0)
    assert snapshot.unrealized_pnl == pytest.approx(5.0)
    assert len(snapshot.positions) == 1
    assert snapshot.positions[0].symbol == "BTCUSDT"
    assert snapshot.raw["spot_account"]["balances"][0]["asset"] == "USDT"

    await tool.close()


@pytest.mark.asyncio
async def test_portfolio_tool_persists_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(url=f"sqlite+aiosqlite:///{tmp_path / 'snapshot.db'}")
    await database.init_db()

    tool = PortfolioTool(settings=_DummySettings(), database=database)

    responses: Dict[str, Any] = {
        "/api/v3/account": {"balances": []},
        "/fapi/v2/account": {
            "totalWalletBalance": "10",
            "totalMarginBalance": "12",
            "totalUnrealizedProfit": "2",
        },
        "/fapi/v2/positionRisk": [],
    }

    async def fake_signed_get(self, client, endpoint: str, params=None):  # type: ignore[override]
        return responses[endpoint]

    monkeypatch.setattr(PortfolioTool, "_signed_get", fake_signed_get, raising=False)

    await tool.fetch_snapshot()
    await tool.close()

    async with database.session() as session:
        rows = await session.exec(select(PortfolioSnapshotRecord))
        records = rows.all()

    assert len(records) == 1
    record = records[0]
    assert record.total_equity == pytest.approx(12.0)
    assert record.cash_balance == pytest.approx(0.0)
