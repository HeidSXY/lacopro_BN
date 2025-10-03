"""通知通道协议与组合器。"""

from __future__ import annotations

from enum import Enum
from typing import Protocol, Sequence


class NotificationLevel(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Notifier(Protocol):
    """通知通道协议。"""

    async def send(self, subject: str, content: str, level: NotificationLevel) -> None:
        """发送一条通知。"""


class CompositeNotifier:
    """聚合多个 Notifier，逐一发送。"""

    def __init__(self, notifiers: Sequence[Notifier]) -> None:
        self._notifiers = list(notifiers)

    async def send(self, subject: str, content: str, level: NotificationLevel) -> None:
        for notifier in self._notifiers:
            await notifier.send(subject, content, level)


__all__ = ["NotificationLevel", "Notifier", "CompositeNotifier"]
