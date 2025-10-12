"""对话结束判断器 - 检测对话是否自然结束。"""

from __future__ import annotations

from typing import List, Optional

import structlog

from lacopro.laco_chatbot.conversation_context import ConversationContext
from lacopro.laco_chatbot.nano_client import NanoClient

logger = structlog.get_logger("conversation_ender")


class ConversationEnder:
    """对话结束判断器 - 智能检测对话是否应该结束。

    功能：
    1. 关键词检测：识别明确的结束语（再见、谢谢等）
    2. AI判断：使用nano模型判断对话是否自然结束
    3. 结束语生成：提供合适的告别回复
    """

    # 明确的结束关键词
    ENDING_KEYWORDS = [
        "再见", "拜拜", "886", "88", "bye", "goodbye",
        "谢谢", "多谢", "thanks", "thank you",
        "好的知道了", "明白了", "了解了", "收到",
        "不用了", "没事了", "可以了", "行了",
        "晚安", "睡了", "休息了",
    ]

    # 可能的结束短语（需要AI二次判断）
    MAYBE_ENDING_PHRASES = [
        "好", "ok", "嗯", "哦", "行", "可以",
        "知道", "明白", "了解", "收到",
    ]

    def __init__(self, nano_client: NanoClient):
        """初始化对话结束判断器。

        Args:
            nano_client: Nano模型客户端
        """
        self.nano_client = nano_client
        logger.info("conversation_ender.initialized")

    def is_definite_ending(self, user_message: str) -> bool:
        """检测是否是明确的结束语。

        Args:
            user_message: 用户消息

        Returns:
            True表示明确的结束语
        """
        message_lower = user_message.lower().strip()

        for keyword in self.ENDING_KEYWORDS:
            if keyword in message_lower:
                logger.info(
                    "conversation_ender.definite_ending_detected",
                    keyword=keyword,
                    message_preview=user_message[:50],
                )
                return True

        return False

    def is_possible_ending(self, user_message: str) -> bool:
        """检测是否是可能的结束短语。

        Args:
            user_message: 用户消息

        Returns:
            True表示可能是结束语（需要AI二次判断）
        """
        message_lower = user_message.lower().strip()

        # 如果消息很短（<5字符）且包含结束短语
        if len(message_lower) <= 5:
            for phrase in self.MAYBE_ENDING_PHRASES:
                if phrase in message_lower:
                    return True

        return False

    async def should_end_conversation(
        self,
        user_message: str,
        context: ConversationContext,
    ) -> bool:
        """综合判断对话是否应该结束。

        Args:
            user_message: 用户最新消息
            context: 对话上下文

        Returns:
            True表示对话应该结束
        """
        logger.info("conversation_ender.checking", step="start", message_preview=user_message[:50])

        # 1. 明确的结束语 → 直接结束
        logger.info("conversation_ender.checking", step="1_definite_ending")
        if self.is_definite_ending(user_message):
            logger.info("conversation_ender.checking", step="1_is_definite", result=True)
            return True
        logger.info("conversation_ender.checking", step="1_not_definite")

        # 2. 可能的结束短语 → AI判断
        logger.info("conversation_ender.checking", step="2_possible_ending")
        if self.is_possible_ending(user_message):
            logger.info("conversation_ender.checking", step="2_is_possible", calling_ai=True)
            should_end = await self._ai_judge_ending(user_message, context)
            logger.info("conversation_ender.checking", step="2_ai_returned", should_end=should_end)
            if should_end:
                logger.info(
                    "conversation_ender.ai_confirmed_ending",
                    message=user_message,
                )
                return True
        logger.info("conversation_ender.checking", step="2_not_possible")

        # 3. 对话已经很长，检查是否自然结束点
        logger.info("conversation_ender.checking", step="3_natural_ending", conversation_length=len(context.conversation))
        if len(context.conversation) >= 6:
            logger.info("conversation_ender.checking", step="3_calling_natural_check")
            should_end = await self._check_natural_ending(user_message, context)
            logger.info("conversation_ender.checking", step="3_natural_check_returned", should_end=should_end)
            if should_end:
                logger.info(
                    "conversation_ender.natural_ending_detected",
                    conversation_length=len(context.conversation),
                )
                return True
        logger.info("conversation_ender.checking", step="3_skip_natural_check")

        logger.info("conversation_ender.checking", step="done", result=False)
        return False

    async def _ai_judge_ending(
        self,
        user_message: str,
        context: ConversationContext,
    ) -> bool:
        """使用AI判断短语是否表示对话结束。

        Args:
            user_message: 用户消息
            context: 对话上下文

        Returns:
            True表示应该结束
        """
        # 获取最近的对话
        recent_turns = context.get_recent_conversation(turns=3)

        if not recent_turns:
            return False

        # 构建判断prompt
        recent_context = "\n".join([
            f"{turn.username if turn.role == 'user' else 'Laco'}: {turn.message}"
            for turn in recent_turns
        ])

        prompt = f"""判断用户是否想结束对话（只回答"是"或"否"）：

最近对话：
{recent_context}

用户刚才说：{user_message}

回答"是"的情况：
- 用户说完"好"、"嗯"等简短词后，话题已经讲完
- 用户得到想要的信息，表示满意
- 对话已经自然结束

回答"否"的情况：
- 还有问题要问
- 话题还在继续
- 只是简单的确认，会继续聊

判断："""

        try:
            response = await self.nano_client.quick_ask(prompt, max_tokens=10)
            should_end = "是" in response

            logger.debug(
                "conversation_ender.ai_judgment",
                user_message=user_message,
                nano_response=response,
                should_end=should_end,
            )

            return should_end

        except Exception as exc:  # noqa: BLE001
            logger.error(
                "conversation_ender.ai_judgment_failed",
                error=str(exc),
            )
            return False

    async def _check_natural_ending(
        self,
        user_message: str,
        context: ConversationContext,
    ) -> bool:
        """检查是否到达自然结束点（对话已经很长时）。

        Args:
            user_message: 用户消息
            context: 对话上下文

        Returns:
            True表示可以自然结束
        """
        # 获取最近的对话
        recent_turns = context.get_recent_conversation(turns=4)

        if len(recent_turns) < 4:
            return False

        # 构建判断prompt
        recent_context = "\n".join([
            f"{turn.username if turn.role == 'user' else 'Laco'}: {turn.message}"
            for turn in recent_turns
        ])

        prompt = f"""判断对话是否已经自然结束（只回答"是"或"否"）：

最近对话：
{recent_context}

用户刚才说：{user_message}

回答"是"的情况：
- 话题已经讲完，没有新问题
- 用户的疑问都已经解答
- 对话进入收尾阶段

回答"否"的情况：
- 还有新问题或新话题
- 之前的问题还需要深入讨论
- 对话还在进行中

判断："""

        try:
            response = await self.nano_client.quick_ask(prompt, max_tokens=10)
            should_end = "是" in response

            logger.debug(
                "conversation_ender.natural_ending_check",
                user_message=user_message,
                nano_response=response,
                should_end=should_end,
            )

            return should_end

        except Exception as exc:  # noqa: BLE001
            logger.error(
                "conversation_ender.natural_ending_check_failed",
                error=str(exc),
            )
            return False

    def get_ending_response(self, user_message: str) -> Optional[str]:
        """根据用户的结束语，生成合适的告别回复。

        Args:
            user_message: 用户的结束语

        Returns:
            告别回复，如果不是结束语则返回None
        """
        message_lower = user_message.lower().strip()

        # 根据不同的结束语，返回不同的告别
        if any(word in message_lower for word in ["再见", "拜拜", "bye", "886", "88"]):
            responses = [
                "好的，拜拜👋",
                "嗯，再见~",
                "886，有问题随时@我",
                "好嘞，回见",
            ]
            import random
            return random.choice(responses)

        if any(word in message_lower for word in ["谢谢", "多谢", "thanks"]):
            responses = [
                "不客气，有问题随时找我",
                "小事儿，别客气",
                "嗯，应该的",
                "没事儿，帮得上忙就好",
            ]
            import random
            return random.choice(responses)

        if any(word in message_lower for word in ["晚安", "睡了", "休息"]):
            responses = [
                "晚安，好好休息",
                "嗯，早点睡",
                "好的，睡个好觉",
                "晚安~",
            ]
            import random
            return random.choice(responses)

        if any(word in message_lower for word in ["明白了", "知道了", "了解", "收到"]):
            responses = [
                "好的👌",
                "嗯，有问题再说",
                "行，那就这样",
                "好嘞",
            ]
            import random
            return random.choice(responses)

        return None


__all__ = ["ConversationEnder"]
