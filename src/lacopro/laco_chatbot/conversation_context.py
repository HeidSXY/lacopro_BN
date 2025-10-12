"""对话上下文管理器 - 精简的上下文管理，控制在3K tokens内。"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Deque, List, Optional

import structlog

logger = structlog.get_logger("conversation_context")


@dataclass
class ConversationTurn:
    """单轮对话"""
    role: str  # "user" or "laco"
    message: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    username: Optional[str] = None


class ConversationContext:
    """精简的对话上下文管理。

    核心原则：
    1. 只保留最近的对话（最近8轮）
    2. 群聊上下文只保留最近5条消息
    3. 当前工具调用结果只保留摘要，不保留全部历史
    4. 总上下文控制在3000 tokens以内
    """

    def __init__(
        self,
        chat_id: int,
        max_conversation_turns: int = 8,
        max_group_context: int = 5,
    ):
        """初始化对话上下文。

        Args:
            chat_id: 聊天ID
            max_conversation_turns: 最大对话轮次
            max_group_context: 最大群聊上下文条数
        """
        self.chat_id = chat_id
        self.max_conversation_turns = max_conversation_turns
        self.max_group_context = max_group_context

        # 对话历史（Laco和用户的对话）
        self.conversation: Deque[ConversationTurn] = deque(maxlen=max_conversation_turns)

        # 群聊上下文（其他人的消息，用于理解用户消息的前后文）
        self.group_context: Deque[ConversationTurn] = deque(maxlen=max_group_context)

        # 当前工具调用摘要（不保留全部历史）
        self.current_tool_summary: Optional[str] = None

        logger.info(
            "conversation_context.initialized",
            chat_id=chat_id,
            max_turns=max_conversation_turns,
            max_group_context=max_group_context,
        )

    def add_user_message(self, message: str, username: Optional[str] = None) -> None:
        """添加用户消息到对话历史。

        Args:
            message: 用户消息内容
            username: 用户名
        """
        turn = ConversationTurn(
            role="user",
            message=message,
            username=username,
        )
        self.conversation.append(turn)

        logger.debug(
            "conversation_context.user_message_added",
            chat_id=self.chat_id,
            username=username,
            message_preview=message[:50],
            conversation_length=len(self.conversation),
        )

    def add_laco_message(self, message: str) -> None:
        """添加Laco的回复到对话历史。

        Args:
            message: Laco的回复内容
        """
        turn = ConversationTurn(
            role="laco",
            message=message,
        )
        self.conversation.append(turn)

        logger.debug(
            "conversation_context.laco_message_added",
            chat_id=self.chat_id,
            message_preview=message[:50],
            conversation_length=len(self.conversation),
        )

    def add_group_message(self, message: str, username: Optional[str] = None) -> None:
        """添加群聊消息到上下文（其他人的消息）。

        Args:
            message: 消息内容
            username: 用户名
        """
        turn = ConversationTurn(
            role="other",
            message=message,
            username=username,
        )
        self.group_context.append(turn)

        logger.debug(
            "conversation_context.group_message_added",
            chat_id=self.chat_id,
            username=username,
            message_preview=message[:50],
        )

    def set_tool_summary(self, summary: str) -> None:
        """设置工具调用结果摘要。

        Args:
            summary: 工具结果的简要摘要
        """
        self.current_tool_summary = summary
        logger.debug(
            "conversation_context.tool_summary_set",
            chat_id=self.chat_id,
            summary_preview=summary[:100],
        )

    def clear_tool_summary(self) -> None:
        """清除工具调用摘要。"""
        self.current_tool_summary = None
        logger.debug("conversation_context.tool_summary_cleared", chat_id=self.chat_id)

    def build_prompt(self) -> str:
        """构建给nano的精简prompt。

        Returns:
            精简的对话上下文（控制在3K tokens内）
        """
        sections = []

        # 1. 群聊上下文（如果有）
        if self.group_context:
            group_lines = ["【群聊上下文】（其他人的对话）"]
            for turn in self.group_context:
                username = turn.username or "某人"
                group_lines.append(f"{username}: {turn.message}")
            sections.append("\n".join(group_lines))

        # 2. 你和用户的对话
        if self.conversation:
            conv_lines = ["【你和用户的对话】"]
            for turn in self.conversation:
                if turn.role == "user":
                    username = turn.username or "用户"
                    conv_lines.append(f"{username}: {turn.message}")
                else:
                    conv_lines.append(f"Laco: {turn.message}")
            sections.append("\n".join(conv_lines))

        # 3. 工具查询结果（如果有）
        if self.current_tool_summary:
            sections.append(f"【工具查询结果】\n{self.current_tool_summary}")

        # 合并所有部分
        prompt = "\n\n".join(sections)

        # 估算token数（粗略：4个字符=1 token）
        estimated_tokens = len(prompt) // 4

        logger.debug(
            "conversation_context.prompt_built",
            chat_id=self.chat_id,
            estimated_tokens=estimated_tokens,
            has_group_context=bool(self.group_context),
            conversation_length=len(self.conversation),
            has_tool_summary=bool(self.current_tool_summary),
        )

        return prompt

    def get_recent_conversation(self, turns: int = 3) -> List[ConversationTurn]:
        """获取最近N轮对话。

        Args:
            turns: 轮次数

        Returns:
            最近的对话轮次列表
        """
        return list(self.conversation)[-turns:]

    def clear(self) -> None:
        """清空所有上下文。"""
        self.conversation.clear()
        self.group_context.clear()
        self.current_tool_summary = None
        logger.info("conversation_context.cleared", chat_id=self.chat_id)

    def get_stats(self) -> dict:
        """获取上下文统计信息。"""
        return {
            "conversation_length": len(self.conversation),
            "group_context_length": len(self.group_context),
            "has_tool_summary": bool(self.current_tool_summary),
            "estimated_tokens": len(self.build_prompt()) // 4,
        }


__all__ = ["ConversationContext", "ConversationTurn"]
