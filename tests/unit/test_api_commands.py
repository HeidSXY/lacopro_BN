from __future__ import annotations

import asyncio

import httpx
import pytest

from lacopro.agent.events import EventPriority, EventQueue
from lacopro.api.app import create_app


@pytest.mark.asyncio
async def test_manual_command_endpoint_enqueue_event() -> None:
    queue = EventQueue()
    app = create_app(event_queue=queue)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/commands/manual",
            json={
                "command": "demo_trade",
                "parameters": {"symbol": "BTCUSDT", "quantity": 1},
                "priority": "HIGH",
            },
        )
        assert response.status_code == 202
        body = response.json()
        assert body["queued"] is True
        assert body["priority"] == int(EventPriority.HIGH)

    event = await asyncio.wait_for(queue.get(), timeout=0.1)
    assert event.payload["command"] == "demo_trade"
    assert event.payload["symbol"] == "BTCUSDT"
    assert int(event.priority) == EventPriority.HIGH


@pytest.mark.asyncio
async def test_manual_command_endpoint_requires_queue() -> None:
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/commands/manual",
            json={"command": "demo"},
        )
        assert response.status_code == 503


@pytest.mark.asyncio
async def test_manual_command_endpoint_rejects_invalid_priority() -> None:
    queue = EventQueue()
    app = create_app(event_queue=queue)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/commands/manual",
            json={"command": "demo", "priority": "INVALID"},
        )
        assert response.status_code == 422
