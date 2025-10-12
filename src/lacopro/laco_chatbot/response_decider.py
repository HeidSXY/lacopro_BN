"""回复判断器 - 决定Laco是否应该回复群内消息。"""

from __future__ import annotations

from typing import List

import structlog

from lacopro.laco_chatbot.message_batcher import Message
from lacopro.laco_chatbot.nano_client import NanoClient

logger = structlog.get_logger("response_decider")


class ResponseDecider:
    """回复判断器 - 使用nano模型快速判断是否需要回复。

    在激活状态下，Laco会收到群内所有消息。
    但不是每条消息都需要回复，这个类负责判断。
    """

    def __init__(self, nano_client: NanoClient):
        """初始化回复判断器。

        Args:
            nano_client: Nano模型客户端
        """
        self.nano_client = nano_client
        logger.info("response_decider.initialized")

    async def should_respond(
        self,
        messages: List[Message],
        group_context: List[str] = None,
    ) -> bool:
        """判断Laco是否应该回复这批消息。

        Args:
            messages: 消息列表
            group_context: 群聊上下文（可选）

        Returns:
            True表示应该回复，False表示不回复
        """
        if not messages:
            return False

        # 如果有消息@了Laco，一定回复
        for msg in messages:
            if msg.is_mention:
                logger.info(
                    "response_decider.should_respond_mention",
                    message_id=msg.message_id,
                )
                return True

        # 合并最近3条消息作为判断依据
        recent_texts = [msg.text for msg in messages[-3:]]
        recent_context = "\n".join(recent_texts)

        # 构建判断prompt
        prompt = self._build_decision_prompt(recent_context, group_context or [])

        # 调用nano快速判断
        response = await self.nano_client.quick_ask(prompt, max_tokens=10)

        # 解析结果
        should_reply = "是" in response or "要" in response or "需要" in response

        logger.info(
            "response_decider.decision_made",
            should_respond=should_reply,
            message_count=len(messages),
            nano_response=response,
        )

        return should_reply

    def _build_decision_prompt(
        self,
        recent_messages: str,
        group_context: List[str],
    ) -> str:
        """构建判断prompt。

        Args:
            recent_messages: 最近的消息
            group_context: 群聊上下文

        Returns:
            判断prompt
        """
        context_text = ""
        if group_context:
            context_text = f"\n之前的对话：\n" + "\n".join(group_context[-3:])

        prompt = f"""判断Laco是否应该回复（只回答"是"或"否"）：

{context_text}

最近消息：
{recent_messages}

回复"是"的情况：
- 有人在问问题
- 在和Laco对话
- 提到投资/行情/交易相关

回复"否"的情况：
- 群友在闲聊其他话题
- 不相关的对话
- 重复的消息

判断："""

        return prompt


__all__ = ["ResponseDecider"]
