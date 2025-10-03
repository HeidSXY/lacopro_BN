from pathlib import Path

import pytest
from sqlmodel import select

from lacopro.memory.store import Database
from lacopro.memory.models import TradeLog
from lacopro.tools.trading_tool import (
    OrderSide,
    OrderType,
    TradingMode,
    TradingRequest,
    TradingTool,
)


class _DummySettings:
    binance_api_key = "key"
    binance_secret_key = "secret"


@pytest.mark.asyncio
async def test_trading_tool_dry_run_places_order():
    tool = TradingTool(mode=TradingMode.DRY_RUN, settings=_DummySettings())
    request = TradingRequest(
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.1,
    )

    result = await tool.place_order(request)
    await tool.close()

    assert result.success is True
    assert result.executed is True
    assert result.filled_quantity == pytest.approx(0.1)
    assert result.order_id.startswith("dry-")


@pytest.mark.asyncio
async def test_trading_tool_persists_to_database(tmp_path: Path) -> None:
    db_path = tmp_path / "lacopro.db"
    database = Database(url=f"sqlite+aiosqlite:///{db_path}")
    await database.init_db()

    tool = TradingTool(
        mode=TradingMode.DRY_RUN,
        settings=_DummySettings(),
        database=database,
    )
    request = TradingRequest(
        symbol="ETHUSDT",
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=1.5,
        price=3500.0,
    )

    result = await tool.place_order(request)
    await tool.close()

    assert result.order_id is not None

    async with database.session() as session:
        rows = await session.exec(select(TradeLog))
        records = rows.all()

    assert len(records) == 1
    record = records[0]
    assert record.symbol == "ETHUSDT"
    assert record.mode == TradingMode.DRY_RUN.value
    assert record.quantity == pytest.approx(1.5)
