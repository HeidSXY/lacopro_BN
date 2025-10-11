"""AI决策摘要生成器 - 使用低成本LLM生成可读性强的决策摘要。"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

import httpx
import structlog

from lacopro.config.settings import Settings, get_settings

logger = structlog.get_logger("decision_summarizer")


class DecisionSummarizer:
    """使用nano模型生成AI决策摘要。

    功能：
    - 接收完整的决策上下文（工具调用、推理过程、结论）
    - 使用低成本nano模型生成精炼摘要
    - 控制摘要长度（150-250字符），信息完整且可读性强
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=15.0)

        # Nano模型配置
        self.nano_api_key = self.settings.yunwu_nano_api_key
        self.nano_model = self.settings.yunwu_nano_default_model
        self.nano_api_base = self.settings.yunwu_api_base

        logger.info(
            "decision_summarizer.initialized",
            model=self.nano_model,
            api_base=self.nano_api_base,
        )

    async def close(self) -> None:
        """关闭HTTP客户端"""
        if not self._client_provided:
            await self._client.aclose()

    async def generate_summary(
        self,
        metadata: Dict[str, Any],
        max_length: int = 200,
    ) -> str:
        """生成决策摘要。

        Args:
            metadata: 决策元数据（包含decision, reasoning_steps, tool_calls等）
            max_length: 摘要最大长度（字符数）

        Returns:
            精炼的决策摘要文本
        """
        try:
            # 提取决策信息
            decision = metadata.get("decision", {})
            action = decision.get("action", "UNKNOWN")
            symbol = decision.get("symbol", "N/A")
            quantity = decision.get("quantity", 0.0)
            confidence = decision.get("confidence", 0.0)
            risk_level = decision.get("risk_level", "UNKNOWN")
            reason = decision.get("reason", "")

            # 增强推理信息
            reasoning_steps = metadata.get("reasoning_steps", 0)
            tool_calls = metadata.get("tool_calls", 0)
            conversation_id = metadata.get("conversation_id", "")

            # 仓位计算信息
            position_calculation = metadata.get("position_calculation", {})
            suggested_usdt = position_calculation.get("suggested_usdt", 0.0)
            position_ratio = position_calculation.get("position_ratio", 0.0)

            # 构建上下文信息
            context = f"""
【AI决策完整信息】
动作: {action} {symbol}
数量: {quantity}
置信度: {confidence:.0%}
风险: {risk_level}
推理轮次: {reasoning_steps}轮
工具调用: {tool_calls}次
建议仓位: {suggested_usdt:.2f} USDT ({position_ratio:.1%})
决策理由: {reason}
"""

            # 调用nano模型生成摘要
            summary = await self._call_nano_llm(context, max_length)

            logger.info(
                "decision_summarizer.summary_generated",
                action=action,
                symbol=symbol,
                original_length=len(reason),
                summary_length=len(summary),
            )

            return summary

        except Exception as exc:
            logger.exception("decision_summarizer.generate_failed", error=str(exc))
            # 降级方案：返回简化摘要
            decision = metadata.get("decision", {})
            action = decision.get("action", "UNKNOWN")
            symbol = decision.get("symbol", "N/A")
            reason = decision.get("reason", "")
            return f"{action} {symbol}: {reason[:150]}{'...' if len(reason) > 150 else ''}"

    async def _call_nano_llm(self, context: str, max_length: int) -> str:
        """调用nano模型生成摘要。

        Args:
            context: 完整决策上下文
            max_length: 摘要最大长度

        Returns:
            生成的摘要文本
        """
        prompt = f"""你是一个AI决策摘要助手，负责将详细的交易决策信息总结为简洁易读的摘要。

**输入信息**：
{context}

**摘要要求**：
1. 长度：{max_length}字符以内
2. 包含：动作(BUY/SELL/HOLD)、标的、核心理由
3. 风格：简洁、专业、可读性强
4. 格式：一段话，不要分点列举
5. 重点：说明"为什么做这个决策"，而不是罗列参数

**摘要示例**：
"基于SCRTUSDT日内+14.84%波动和34M高成交量，以5%仓位(25 USDT)入场，风险MEDIUM但流动性充足，设置-10%止损和+20%止盈，符合3仓分散策略。"

请直接输出摘要，不要加任何前缀或解释："""

        try:
            response = await self._client.post(
                f"{self.nano_api_base}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.nano_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.nano_model,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 300,
                },
            )

            response.raise_for_status()
            data = response.json()

            # DEBUG: 输出完整响应以诊断问题
            logger.info(
                "nano_llm.raw_response",
                model=self.nano_model,
                response_keys=list(data.keys()),
                choices_count=len(data.get("choices", [])),
                first_choice=data.get("choices", [{}])[0] if data.get("choices") else None,
            )

            summary = data["choices"][0]["message"]["content"]

            # 处理None或空content
            if summary is None:
                logger.warning("nano_llm.content_is_null", model=self.nano_model)
                summary = ""
            else:
                summary = summary.strip()

            # 确保长度不超限
            if len(summary) > max_length:
                summary = summary[:max_length - 3] + "..."

            logger.debug(
                "nano_llm.summary_generated",
                model=self.nano_model,
                input_length=len(context),
                output_length=len(summary),
            )

            return summary

        except Exception as exc:
            logger.error(
                "nano_llm.call_failed",
                model=self.nano_model,
                error=str(exc),
            )
            raise


__all__ = ["DecisionSummarizer"]
