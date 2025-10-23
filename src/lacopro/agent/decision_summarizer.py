"""AI决策摘要生成器 - 使用低成本LLM生成可读性强的决策摘要（支持双语输出）。"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, Optional

import httpx
import structlog

from lacopro.config.settings import Settings, get_settings

logger = structlog.get_logger("decision_summarizer")


class DecisionSummarizer:
    """使用豆包Flash + Yunwu Nano双模型生成AI决策摘要（支持中英双语）。

    功能：
    - 接收完整的决策上下文（工具调用、推理过程、结论）
    - 主模型：豆包Flash (更稳定)
    - 容错备选：Yunwu Nano
    - 生成双语摘要（中文 + 英文）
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

        # 主模型配置 - 豆包Flash
        self.flash_api_key = self.settings.doubao_api_key
        self.flash_model = "doubao-seed-1-6-flash-250615"  # 固定使用Flash模型
        self.flash_api_base = self.settings.doubao_api_base

        # 备选模型配置 - Yunwu Nano
        self.nano_api_key = self.settings.yunwu_nano_api_key
        self.nano_model = self.settings.yunwu_nano_default_model
        self.nano_api_base = self.settings.yunwu_api_base

        logger.info(
            "decision_summarizer.initialized",
            primary_model=self.flash_model,
            fallback_model=self.nano_model,
            flash_api_base=self.flash_api_base,
            nano_api_base=self.nano_api_base,
        )

    async def close(self) -> None:
        """关闭HTTP客户端"""
        if not self._client_provided:
            await self._client.aclose()

    async def generate_summary(
        self,
        metadata: Dict[str, Any],
        max_length: int = 200,
    ) -> Dict[str, str]:
        """生成双语决策摘要（中文+英文）。

        Args:
            metadata: 决策元数据（包含decision, reasoning_steps, tool_calls等）
            max_length: 摘要最大长度（字符数）

        Returns:
            双语摘要字典: {"zh": "中文摘要", "en": "English summary"}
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

            # 三层容错机制：Flash → Nano → 硬编码默认值
            bilingual_summary = None

            # 尝试1：使用豆包Flash（主模型，更稳定）
            try:
                bilingual_summary = await self._call_flash_llm(context, max_length)
                logger.info(
                    "decision_summarizer.flash_success",
                    action=action,
                    symbol=symbol,
                    zh_length=len(bilingual_summary.get("zh", "")),
                    en_length=len(bilingual_summary.get("en", "")),
                )
            except Exception as flash_error:
                logger.warning(
                    "decision_summarizer.flash_failed",
                    error=str(flash_error),
                    fallback="trying nano"
                )

            # 尝试2：使用Yunwu Nano（备选模型）
            if not bilingual_summary:
                try:
                    bilingual_summary = await self._call_nano_llm(context, max_length)
                    logger.info(
                        "decision_summarizer.nano_fallback_success",
                        action=action,
                        symbol=symbol,
                    )
                except Exception as nano_error:
                    logger.warning(
                        "decision_summarizer.nano_failed",
                        error=str(nano_error),
                        fallback="using hardcoded default"
                    )

            # 尝试3：硬编码默认值（最终保底）
            if not bilingual_summary:
                short_reason = reason[:100] + "..." if len(reason) > 100 else reason
                bilingual_summary = {
                    "zh": f"{action} {symbol}: {short_reason}",
                    "en": f"{action} {symbol}: {short_reason}"  # 简单保底，都用原文
                }
                logger.warning(
                    "decision_summarizer.using_hardcoded_default",
                    action=action,
                    symbol=symbol,
                )

            return bilingual_summary

        except Exception as exc:
            logger.exception("decision_summarizer.generate_failed", error=str(exc))
            # 最终降级方案：返回简化的双语摘要
            decision = metadata.get("decision", {})
            action = decision.get("action", "UNKNOWN")
            symbol = decision.get("symbol", "N/A")
            reason = decision.get("reason", "")
            short = f"{action} {symbol}: {reason[:100]}{'...' if len(reason) > 100 else ''}"
            return {"zh": short, "en": short}

    async def _call_flash_llm(self, context: str, max_length: int) -> Dict[str, str]:
        """调用豆包Flash模型生成双语摘要（主模型）。

        Args:
            context: 完整决策上下文
            max_length: 摘要最大长度

        Returns:
            双语摘要字典: {"zh": "中文摘要", "en": "English summary"}
        """
        # 双语提示词：要求生成JSON格式的中英文摘要
        prompt = f"""用简短生动的语言总结AI的交易决策（每个语言50字内，像给朋友讲有趣的故事）。

决策上下文：
{context}

请生成JSON格式的双语摘要（严格遵循JSON格式）：
{{"zh": "中文摘要（50字内，生动有趣）", "en": "English summary (within 50 words, vivid and engaging)"}}"""

        try:
            response = await self._client.post(
                f"{self.flash_api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.flash_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.flash_model,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.3,
                },
                timeout=10.0,  # Flash模型超时设置为10秒
            )

            response.raise_for_status()
            data = response.json()

            # 提取生成的内容
            first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
            finish_reason = first_choice.get("finish_reason", "unknown")
            content = first_choice.get("message", {}).get("content", "").strip()

            if not content:
                logger.warning("flash_llm.empty_content", model=self.flash_model)
                raise ValueError("Flash返回空内容")

            # 解析JSON格式的双语摘要
            try:
                bilingual = json.loads(content)
                if not isinstance(bilingual, dict) or "zh" not in bilingual or "en" not in bilingual:
                    raise ValueError("Flash返回的JSON格式不正确")

                # 确保长度不超限
                zh_summary = bilingual["zh"].strip()
                en_summary = bilingual["en"].strip()

                if len(zh_summary) > max_length:
                    zh_summary = zh_summary[:max_length - 3] + "..."
                if len(en_summary) > max_length:
                    en_summary = en_summary[:max_length - 3] + "..."

                logger.debug(
                    "flash_llm.bilingual_summary_generated",
                    model=self.flash_model,
                    zh_length=len(zh_summary),
                    en_length=len(en_summary),
                    finish_reason=finish_reason,
                )

                return {"zh": zh_summary, "en": en_summary}

            except json.JSONDecodeError as json_err:
                logger.warning(
                    "flash_llm.json_parse_failed",
                    model=self.flash_model,
                    content=content[:200],
                    error=str(json_err),
                )
                raise ValueError(f"Flash返回的不是有效JSON: {content[:100]}")

        except Exception as exc:
            logger.error(
                "flash_llm.call_failed",
                model=self.flash_model,
                error=str(exc),
            )
            raise

    async def _call_nano_llm(self, context: str, max_length: int) -> Dict[str, str]:
        """调用Yunwu Nano模型生成双语摘要（备选模型）。

        Args:
            context: 完整决策上下文
            max_length: 摘要最大长度

        Returns:
            双语摘要字典: {"zh": "中文摘要", "en": "English summary"}
        """
        # 双语提示词：要求生成JSON格式的中英文摘要
        prompt = f"""用简短生动的语言总结AI的交易决策（每个语言50字内，像给朋友讲有趣的故事）。

决策上下文：
{context}

请生成JSON格式的双语摘要（严格遵循JSON格式）：
{{"zh": "中文摘要（50字内，生动有趣）", "en": "English summary (within 50 words, vivid and engaging)"}}"""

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
                },
                timeout=10.0,  # Nano模型超时设置为10秒
            )

            response.raise_for_status()
            data = response.json()

            # 提取生成的内容
            first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
            finish_reason = first_choice.get("finish_reason", "unknown")
            content = first_choice.get("message", {}).get("content", "").strip()

            # 处理finish_reason='length'情况：token不足导致生成截断
            if finish_reason == "length" or not content:
                logger.warning(
                    "nano_llm.insufficient_output",
                    model=self.nano_model,
                    finish_reason=finish_reason,
                )
                raise ValueError("Nano返回不完整或空内容")

            # 解析JSON格式的双语摘要
            try:
                bilingual = json.loads(content)
                if not isinstance(bilingual, dict) or "zh" not in bilingual or "en" not in bilingual:
                    raise ValueError("Nano返回的JSON格式不正确")

                # 确保长度不超限
                zh_summary = bilingual["zh"].strip()
                en_summary = bilingual["en"].strip()

                if len(zh_summary) > max_length:
                    zh_summary = zh_summary[:max_length - 3] + "..."
                if len(en_summary) > max_length:
                    en_summary = en_summary[:max_length - 3] + "..."

                logger.debug(
                    "nano_llm.bilingual_summary_generated",
                    model=self.nano_model,
                    zh_length=len(zh_summary),
                    en_length=len(en_summary),
                    finish_reason=finish_reason,
                )

                return {"zh": zh_summary, "en": en_summary}

            except json.JSONDecodeError as json_err:
                logger.warning(
                    "nano_llm.json_parse_failed",
                    model=self.nano_model,
                    content=content[:200],
                    error=str(json_err),
                )
                raise ValueError(f"Nano返回的不是有效JSON: {content[:100]}")

        except Exception as exc:
            logger.error(
                "nano_llm.call_failed",
                model=self.nano_model,
                error=str(exc),
            )
            raise


__all__ = ["DecisionSummarizer"]
