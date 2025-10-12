"""会话管理器 - 管理Laco的激活状态和倒计时。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Optional

import structlog

logger = structlog.get_logger("session_manager")


class SessionState(str, Enum):
    """会话状态枚举"""
    IDLE = "idle"              # 未激活（需要@才响应）
    ACTIVE = "active"          # 激活中（自动响应群内消息）
    COOLING_DOWN = "cooling"   # 冷却中（即将退出激活状态）


@dataclass
class Session:
    """单个聊天会话"""
    chat_id: int
    state: SessionState = SessionState.IDLE
    last_interaction: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    countdown_task: Optional[asyncio.Task] = None
    activation_count: int = 0  # 激活次数统计


class SessionManager:
    """会话管理器 - 管理Laco的激活状态和倒计时机制。

    核心功能：
    1. 用户@Laco时激活会话，启动60秒倒计时
    2. Laco回复消息时重置倒计时
    3. 60秒内无Laco回复则自动退出激活状态
    """

    def __init__(self, countdown_duration: int = 60):
        """初始化会话管理器。

        Args:
            countdown_duration: 倒计时时长（秒），默认60秒
        """
        self.sessions: Dict[int, Session] = {}
        self.countdown_duration = countdown_duration
        logger.info(
            "session_manager.initialized",
            countdown_duration=countdown_duration,
        )

    def get_session(self, chat_id: int) -> Session:
        """获取或创建会话。"""
        if chat_id not in self.sessions:
            self.sessions[chat_id] = Session(chat_id=chat_id)
            logger.info("session.created", chat_id=chat_id)
        return self.sessions[chat_id]

    def is_active(self, chat_id: int) -> bool:
        """检查会话是否处于激活状态。"""
        session = self.get_session(chat_id)
        return session.state == SessionState.ACTIVE

    async def activate(self, chat_id: int) -> None:
        """激活会话，启动倒计时。

        当用户@Laco时调用此方法。
        """
        session = self.get_session(chat_id)

        # 如果已经激活，取消旧的倒计时
        if session.countdown_task and not session.countdown_task.done():
            session.countdown_task.cancel()

        # 更新状态
        session.state = SessionState.ACTIVE
        session.last_interaction = datetime.now(timezone.utc)
        session.activation_count += 1

        # 启动倒计时
        session.countdown_task = asyncio.create_task(
            self._countdown(chat_id, self.countdown_duration)
        )

        logger.info(
            "session.activated",
            chat_id=chat_id,
            countdown_duration=self.countdown_duration,
            activation_count=session.activation_count,
        )

    async def reset_countdown(self, chat_id: int) -> None:
        """重置倒计时。

        当Laco发送消息后调用此方法。
        """
        session = self.get_session(chat_id)

        # 修复：允许在COOLING_DOWN状态下重置（倒计时启动时就进入COOLING状态）
        if session.state not in [SessionState.ACTIVE, SessionState.COOLING_DOWN]:
            logger.warning(
                "session.reset_countdown_while_inactive",
                chat_id=chat_id,
                state=session.state.value,
            )
            return

        # 取消旧的倒计时
        if session.countdown_task and not session.countdown_task.done():
            session.countdown_task.cancel()

        # 恢复ACTIVE状态（从COOLING_DOWN恢复）
        session.state = SessionState.ACTIVE

        # 更新时间
        session.last_interaction = datetime.now(timezone.utc)

        # 启动新的倒计时
        session.countdown_task = asyncio.create_task(
            self._countdown(chat_id, self.countdown_duration)
        )

        logger.debug(
            "session.countdown_reset",
            chat_id=chat_id,
            countdown_duration=self.countdown_duration,
        )

    def deactivate(self, chat_id: int) -> None:
        """手动退出激活状态。"""
        session = self.get_session(chat_id)

        # 取消倒计时
        if session.countdown_task and not session.countdown_task.done():
            session.countdown_task.cancel()

        session.state = SessionState.IDLE
        logger.info("session.deactivated", chat_id=chat_id)

    async def _countdown(self, chat_id: int, duration: int) -> None:
        """倒计时协程。

        倒计时结束后自动退出激活状态。
        """
        try:
            session = self.get_session(chat_id)

            # 进入冷却状态
            session.state = SessionState.COOLING_DOWN
            logger.debug("session.cooling_down", chat_id=chat_id, duration=duration)

            await asyncio.sleep(duration)

            # 倒计时结束，退出激活状态
            session.state = SessionState.IDLE
            logger.info(
                "session.countdown_expired",
                chat_id=chat_id,
                duration=duration,
            )
        except asyncio.CancelledError:
            # 倒计时被重置
            logger.debug("session.countdown_cancelled", chat_id=chat_id)
            raise

    def get_stats(self) -> Dict[str, int]:
        """获取会话统计信息。"""
        active_count = sum(
            1 for s in self.sessions.values() if s.state == SessionState.ACTIVE
        )
        total_activations = sum(s.activation_count for s in self.sessions.values())

        return {
            "total_sessions": len(self.sessions),
            "active_sessions": active_count,
            "total_activations": total_activations,
        }


__all__ = ["SessionManager", "SessionState", "Session"]
