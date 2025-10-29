"""Agent决策诊断模块 - 让Agent自我反思自己的决策"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

import structlog

from lacopro.memory.store import Database
from lacopro.llm.client import LLMClient

logger = structlog.get_logger("decision_diagnostic")


class DecisionDiagnostic:
    """诊断Agent的决策质量和思维过程"""

    def __init__(self, llm_client: LLMClient, database: Database):
        self.llm_client = llm_client
        self.database = database

    async def diagnose_decision(
        self,
        decision_id: int,
        decision_result: Dict[str, Any],
        market_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        诊断刚才做出的决策

        Args:
            decision_id: 决策ID
            decision_result: 决策结果
            market_context: 市场背景信息

        Returns:
            诊断结果，包含决策重复性、约束分析、替代方案等
        """

        try:
            decision_summary = decision_result.get("summary", "")
            action = decision_result.get("metadata", {}).get("decision", {}).get("action", "UNKNOWN")
            confidence = decision_result.get("metadata", {}).get("decision", {}).get("confidence", 0)

            diagnosis_prompt = f"""
你刚才做出了这个决策：
【决策ID】{decision_id}
【行动】{action}
【信心度】{confidence:.1%}
【摘要】{decision_summary[:200]}...

现在请作为一个观察者，用JSON格式诊断这个决策：

{{
  "decision_repetition": {{
    "is_repeated": true/false,
    "reason": "是否与之前的决策重复，以及原因"
  }},
  "constraints_binding": {{
    "main_constraint": "主要限制因素是什么",
    "is_constraint_necessary": true/false,
    "without_constraint_would": "如果没有这个限制，会如何决策"
  }},
  "alternative_possibilities": [
    {{"name": "替代方案1名称", "why_not_chosen": "为什么没选"}},
    {{"name": "替代方案2名称", "why_not_chosen": "为什么没选"}}
  ],
  "self_assessment": {{
    "confidence_is_reasonable": true/false,
    "is_in_pattern": "是否陷入某种重复模式",
    "should_try_different_strategy": true/false,
    "recommendation": "建议"
  }},
  "decision_quality": {{
    "score": 1-10,
    "reasoning": "评分理由"
  }}
}}

注意：
- 这是自我反思，要诚实
- 不需要改变决策，只是分析
- 用中文返回
            """

            diagnosis = await self.llm_client.call_llm(
                prompt=diagnosis_prompt,
                temperature=0.5,
                timeout=10
            )

            # 解析诊断结果
            diagnosis_dict = self._parse_diagnosis(diagnosis)

            # 保存诊断结果
            await self.database.save_diagnosis(
                decision_id=decision_id,
                diagnosis=diagnosis_dict or {"raw": diagnosis}
            )

            logger.info(
                "decision.diagnosed",
                decision_id=decision_id,
                action=action,
                is_repeated=diagnosis_dict.get("decision_repetition", {}).get("is_repeated") if diagnosis_dict else None
            )

            return diagnosis_dict

        except Exception as e:
            logger.warning(
                "diagnosis.failed",
                decision_id=decision_id,
                error=str(e)
            )
            return None

    def _parse_diagnosis(self, response: str) -> Optional[Dict[str, Any]]:
        """从LLM响应中解析诊断结果"""
        try:
            # 尝试从响应中提取JSON
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]
            else:
                json_str = response

            return json.loads(json_str.strip())
        except (json.JSONDecodeError, IndexError):
            logger.warning("diagnosis.parse_failed", response=response[:200])
            return None
