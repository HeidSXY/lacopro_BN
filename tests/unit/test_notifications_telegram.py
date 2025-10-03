"""TelegramNotifier 单元测试。"""

from __future__ import annotations

import json

import httpx
import pytest

from lacopro.notifications.base import NotificationLevel
from lacopro.notifications.telegram import TelegramNotifier


@pytest.mark.asyncio
async def test_telegram_notifier_sends_message(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["json"] = json.loads(request.content.decode())
        return httpx.Response(200, json={"ok": True, "result": {}})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://api.telegram.org") as client:
        notifier = TelegramNotifier(token="token", chat_id="123", client=client)
        await notifier.send("Test", "Hello", NotificationLevel.INFO)

    assert captured["method"] == "POST"
    assert captured["url"].endswith("/bottoken/sendMessage")
    assert captured["json"]["chat_id"] == "123"
    assert "[INFO]" in captured["json"]["text"]


@pytest.mark.asyncio
async def test_telegram_notifier_raises_on_api_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": False, "description": "error"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://api.telegram.org") as client:
        notifier = TelegramNotifier(token="token", chat_id="123", client=client)
        with pytest.raises(ValueError):
            await notifier.send("Test", "Hello", NotificationLevel.CRITICAL)
