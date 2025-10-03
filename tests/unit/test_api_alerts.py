"""风险告警 API 测试。"""

from __future__ import annotations

from pathlib import Path

import pytest
import httpx

from lacopro.api.app import create_app
from lacopro.api.routers.alerts import get_database
from lacopro.memory.store import Database


@pytest.mark.asyncio
async def test_alerts_endpoint_returns_records(tmp_path: Path) -> None:
    db_path = tmp_path / "alerts.db"
    database = Database(url=f"sqlite+aiosqlite:///{db_path}")
    await database.init_db()
    await database.log_risk_alert(
        rule_id="rule",
        severity="warning",
        message="test",
    )

    app = create_app(database=database)
    app.dependency_overrides[get_database] = lambda: database

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/alerts?limit=5")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["rule_id"] == "rule"


@pytest.mark.asyncio
async def test_alerts_endpoint_rejects_invalid_limit() -> None:
    app = create_app()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/alerts?limit=0")
        assert response.status_code == 400
