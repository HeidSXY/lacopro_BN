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
            confidence = decision.get("confidence", 0.0)
            risk_level = metadata.get("risk_level", "UNKNOWN")
            reason = decision.get("reason", "")

            # 增强推理信息
            reasoning_steps = metadata.get("reasoning_steps", 0)
            tool_calls = metadata.get("tool_calls", 0)

            # 【NEW】提取完整分析流程（这些字段包含详细的推理过程）
            reasoning_summary = decision.get("reasoning_summary", "")
            risk_assessment = decision.get("risk_assessment", "")
            strategy_refinement = decision.get("strategy_refinement", "")

            # 构建丰富的上下文信息（包含完整分析流程）
            context_parts = []

            # 1. 推理过程摘要（核心分析）
            if reasoning_summary:
                context_parts.append(f"【分析过程】{reasoning_summary[:200]}")

            # 2. 风险评估
            if risk_assessment:
                context_parts.append(f"【风险评估】{risk_assessment[:150]}")

            # 3. 策略思考
            if strategy_refinement:
                context_parts.append(f"【策略】{strategy_refinement[:150]}")

            # 4. 决策结论
            context_parts.append(f"【决策】{action} {symbol} (置信{confidence:.0%}, 风险{risk_level}, {reasoning_steps}轮推理, {tool_calls}次工具)")
            context_parts.append(f"【理由】{reason}")

            context = "\n".join(context_parts)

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
        # 优化提示词：要求生动有趣，像讲故事
        prompt = f"用简短生动的语言总结AI的交易决策（50字内，像给朋友讲有趣的故事）：\n{context}"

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
                    # 完全移除max_tokens限制，让nano自由生成
                },
            )

            response.raise_for_status()
            data = response.json()

            # 检查finish_reason
            first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
            finish_reason = first_choice.get("finish_reason", "unknown")

            # DEBUG: 输出完整响应以诊断问题
            logger.info(
                "nano_llm.raw_response",
                model=self.nano_model,
                finish_reason=finish_reason,
                response_keys=list(data.keys()),
                choices_count=len(data.get("choices", [])),
            )

            summary = first_choice.get("message", {}).get("content")

            # 处理finish_reason='length'情况：token不足导致生成截断
            if finish_reason == "length":
                logger.warning(
                    "nano_llm.token_limit_reached",
                    model=self.nano_model,
                    context_length=len(context),
                    message="max_tokens不足，摘要被截断为空，使用降级方案"
                )
                # 返回空字符串，让外层使用降级方案
                return ""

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
