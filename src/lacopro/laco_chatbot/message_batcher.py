"""消息批处理器 - 合并短时间内的多条消息，一次性处理。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Coroutine, List, Optional

import structlog

logger = structlog.get_logger("message_batcher")


@dataclass
class Message:
    """消息数据类"""
    message_id: int
    chat_id: int
    user_id: int
    username: Optional[str]
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_mention: bool = False  # 是否@了Laco
    language: str = "zh"  # 消息语言（zh=中文, en=英文）


class MessageBatcher:
    """消息批处理器。

    核心功能：
    1. 短时间内接收到多条消息时，不立即处理
    2. 等待一个批量窗口（300ms）后，合并处理
    3. 避免对每条消息都触发AI推理，节省成本
    """

    def __init__(
        self,
        batch_delay: float = 0.3,
        max_batch_size: int = 10,
        callback: Optional[Callable[[List[Message]], Coroutine]] = None,
    ):
        """初始化消息批处理器。

        Args:
            batch_delay: 批量窗口时长（秒），默认300ms
            max_batch_size: 最大批量大小，超过则立即处理
            callback: 批量处理回调函数（可选）
        """
        self.batch_delay = batch_delay
        self.max_batch_size = max_batch_size
        self.buffer: List[Message] = []
        self.flush_timer: Optional[asyncio.Task] = None
        self.process_callback = callback

        logger.info(
            "message_batcher.initialized",
            batch_delay=batch_delay,
            max_batch_size=max_batch_size,
            has_callback=callback is not None,
        )

    def set_callback(
        self,
        callback: Callable[[List[Message]], Coroutine]
    ) -> None:
        """设置批量处理回调函数。

        Args:
            callback: 异步回调函数，接收消息列表
        """
        self.process_callback = callback
        logger.debug("message_batcher.callback_set")

    async def add_message(self, message: Message) -> None:
        """添加消息到批处理器。

        Args:
            message: 要处理的消息
        """
        self.buffer.append(message)

        logger.debug(
            "message_batcher.message_added",
            message_id=message.message_id,
            chat_id=message.chat_id,
            buffer_size=len(self.buffer),
            text_preview=message.text[:50],
        )

        # 检查是否达到最大批量大小
        if len(self.buffer) >= self.max_batch_size:
            logger.info(
                "message_batcher.max_batch_reached",
                buffer_size=len(self.buffer),
            )
            await self._flush_now()
            return

        # 如果没有定时器，启动批量窗口
        if not self.flush_timer or self.flush_timer.done():
            self.flush_timer = asyncio.create_task(self._delayed_flush())

    async def _delayed_flush(self) -> None:
        """延迟刷新 - 等待批量窗口后处理消息。"""
        try:
            await asyncio.sleep(self.batch_delay)
            await self._flush_now()
        except asyncio.CancelledError:
            logger.debug("message_batcher.flush_cancelled")
            raise

    async def _flush_now(self) -> None:
        """立即刷新 - 处理缓冲区中的所有消息。"""
        if not self.buffer:
            return

        # 取出消息
        messages = self.buffer.copy()
        self.buffer.clear()

        # 取消定时器
        if self.flush_timer and not self.flush_timer.done():
            self.flush_timer.cancel()
        self.flush_timer = None

        logger.info(
            "message_batcher.flushing",
            batch_size=len(messages),
            first_message_id=messages[0].message_id if messages else None,
            last_message_id=messages[-1].message_id if messages else None,
        )

        # 调用处理回调
        if self.process_callback:
            try:
                await self.process_callback(messages)
            except Exception as exc:  # noqa: BLE001
                logger.exception(
                    "message_batcher.process_failed",
                    error=str(exc),
                    batch_size=len(messages),
                )
        else:
            logger.warning("message_batcher.no_callback_set")

    async def force_flush(self) -> None:
        """强制刷新 - 立即处理所有待处理消息。"""
        logger.info("message_batcher.force_flush", buffer_size=len(self.buffer))
        await self._flush_now()

    def get_stats(self) -> dict:
        """获取批处理器统计信息。"""
        return {
            "buffer_size": len(self.buffer),
            "has_pending_flush": self.flush_timer is not None and not self.flush_timer.done(),
        }


__all__ = ["MessageBatcher", "Message"]
