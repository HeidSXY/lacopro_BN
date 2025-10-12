"""Nano模型客户端 - 封装对云雾AI nano模型的调用。"""

from __future__ import annotations

from typing import Optional

import httpx
import structlog

from lacopro.config.settings import Settings, get_settings
from lacopro.laco_chatbot.laco_personality import get_personality_prompt

logger = structlog.get_logger("nano_client")


class NanoClient:
    """Nano模型客户端 - 用于Laco的对话生成。

    使用云雾AI的nano模型（gpt-5-nano-2025-08-07）：
    - 低成本（每次<0.001元）
    - 快速响应（<1秒）
    - 适合对话场景
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
    ):
        """初始化Nano客户端。

        Args:
            settings: 配置对象
            client: HTTP客户端（可选）
        """
        self.settings = settings or get_settings()
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=15.0)

        # Nano模型配置
        self.api_key = self.settings.yunwu_nano_api_key
        self.model = self.settings.yunwu_nano_default_model
        self.api_base = self.settings.yunwu_api_base

        # Laco人设
        self.personality = get_personality_prompt()

        logger.info(
            "nano_client.initialized",
            model=self.model,
            api_base=self.api_base,
        )

    async def close(self) -> None:
        """关闭HTTP客户端。"""
        if not self._client_provided:
            await self._client.aclose()

    async def chat(
        self,
        user_message: str,
        context: str = "",
        temperature: float = 0.7,
    ) -> str:
        """发送聊天消息，获取Laco的回复。

        Args:
            user_message: 用户的消息
            context: 对话上下文（可选）
            temperature: 生成温度（0-1），默认0.7

        Returns:
            Laco的回复
        """
        # 构建完整prompt
        full_prompt = self._build_prompt(user_message, context)

        try:
            response = await self._client.post(
                f"{self.api_base}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "user", "content": full_prompt}
                    ],
                    "temperature": temperature,
                },
            )

            response.raise_for_status()
            data = response.json()

            # 提取回复
            first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
            finish_reason = first_choice.get("finish_reason", "unknown")
            reply = first_choice.get("message", {}).get("content", "")

            if not reply or not reply.strip():
                logger.warning(
                    "nano_client.empty_response",
                    finish_reason=finish_reason,
                )
                return "额...我好像卡住了，再说一次？"

            reply = reply.strip()

            logger.info(
                "nano_client.chat_success",
                user_message_preview=user_message[:50],
                reply_length=len(reply),
                finish_reason=finish_reason,
            )

            return reply

        except httpx.HTTPError as exc:
            logger.error(
                "nano_client.http_error",
                error=str(exc),
                status_code=getattr(exc.response, "status_code", None) if hasattr(exc, "response") else None,
            )
            return "抱歉，我这边网络有点问题，稍后再试吧"
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "nano_client.unexpected_error",
                error=str(exc),
            )
            return "出了点问题，稍后再说吧"

    async def quick_ask(
        self,
        question: str,
        max_tokens: int = 50,
    ) -> str:
        """快速提问（用于判断逻辑，返回简短答案）。

        Args:
            question: 问题
            max_tokens: 最大token数

        Returns:
            简短答案
        """
        try:
            response = await self._client.post(
                f"{self.api_base}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "user", "content": question}
                    ],
                    "temperature": 0.3,
                },
            )

            response.raise_for_status()
            data = response.json()

            first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
            answer = first_choice.get("message", {}).get("content", "").strip()

            logger.debug(
                "nano_client.quick_ask_success",
                question_preview=question[:50],
                answer=answer,
            )

            return answer

        except Exception as exc:  # noqa: BLE001
            logger.error(
                "nano_client.quick_ask_failed",
                error=str(exc),
            )
            return ""

    def _build_prompt(self, user_message: str, context: str) -> str:
        """构建完整的prompt。

        Args:
            user_message: 用户消息
            context: 对话上下文

        Returns:
            完整prompt
        """
        parts = [self.personality]

        if context:
            parts.append(context)

        parts.append(f"\n用户刚才说: {user_message}\n\n你会怎么回复？")

        return "\n\n".join(parts)


__all__ = ["NanoClient"]
