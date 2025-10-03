"""Telegram 通知实现。"""

from __future__ import annotations

from typing import Optional

import httpx
import structlog

from lacopro.notifications.base import NotificationLevel, Notifier

logger = structlog.get_logger("telegram_notifier")

LEVEL_PREFIX = {
    NotificationLevel.CRITICAL: "[CRITICAL]",
    NotificationLevel.WARNING: "[WARNING]",
    NotificationLevel.INFO: "[INFO]",
}


class TelegramNotifier(Notifier):
    """基于 Telegram Bot API 的通知通道。"""

    def __init__(
        self,
        *,
        token: str,
        chat_id: str,
        client: Optional[httpx.AsyncClient] = None,
        base_url: str = "https://api.telegram.org",
        parse_mode: Optional[str] = None,
    ) -> None:
        if not token:
            raise ValueError("telegram bot token is required")
        if not chat_id:
            raise ValueError("telegram chat id is required")
        self.token = token
        self.chat_id = chat_id
        self.parse_mode = parse_mode
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(base_url=base_url, timeout=10.0)

    async def send(self, subject: str, content: str, level: NotificationLevel) -> None:
        payload = {
            "chat_id": self.chat_id,
            "text": self._format_message(subject, content, level),
        }
        if self.parse_mode:
            payload["parse_mode"] = self.parse_mode

        url = f"/bot{self.token}/sendMessage"
        try:
            response = await self._client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            logger.exception("telegram.send_failed", error=str(exc))
            raise

        if not data.get("ok"):
            logger.error("telegram.api_error", response=data)
            raise ValueError(f"Telegram API error: {data}")

        logger.info("telegram.sent", level=level.value, subject=subject)

    def _format_message(self, subject: str, content: str, level: NotificationLevel) -> str:
        prefix = LEVEL_PREFIX.get(level, "[INFO]")
        subject_line = subject.strip() if subject else "Notification"
        body = content.strip() if content else ""
        return f"{prefix} {subject_line}\n{body}".strip()

    async def close(self) -> None:
        if not self._client_provided:
            await self._client.aclose()


__all__ = ["TelegramNotifier"]
