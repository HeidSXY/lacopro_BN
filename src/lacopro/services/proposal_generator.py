"""Agent提案生成模块 - 生成多个不同的决策方案"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import structlog

from lacopro.memory.store import Database

logger = structlog.get_logger("proposal_generator")


class ProposalGenerator:
    """生成多个完全不同的决策方案"""

    def __init__(self, llm_client: Any, database: Database):
        self.llm_client = llm_client
        self.database = database

    async def generate_proposals(
        self,
        market_state: Dict[str, Any],
        portfolio_state: Dict[str, Any],
        num_proposals: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        为当前市场和投资组合生成多个决策方案

        Args:
            market_state: 市场状态（价格、趋势等）
            portfolio_state: 投资组合状态（现金、头寸等）
            num_proposals: 要生成的方案数

        Returns:
            方案列表，每个方案包含详细信息
        """

        try:
            # 格式化cash_ratio，处理可能为字符串的情况
            cash_ratio_value = portfolio_state.get('cash_ratio', 'N/A')
            if isinstance(cash_ratio_value, (int, float)):
                cash_ratio_str = f"{cash_ratio_value:.1%}"
            else:
                cash_ratio_str = str(cash_ratio_value)

            prompt = f"""
【当前市场状态】
- 主资产: BTC, 价格: ${market_state.get('btc_price', 'N/A')}
- 24h变化: {market_state.get('btc_change_24h', 'N/A')}%
- 市场趋势: {market_state.get('trend', 'N/A')}
- 波动率: {market_state.get('volatility', 'N/A')}

【当前投资组合】
- 总权益: ${portfolio_state.get('total_equity', 'N/A')}
- BTC持仓: {portfolio_state.get('btc_position', 'N/A')} BTC
- 现金: ${portfolio_state.get('cash', 'N/A')}
- 现金占比: {cash_ratio_str}
- 浮盈亏: {portfolio_state.get('pnl', 'N/A')}

请为我生成{num_proposals}个**完全不同思路**的决策方案。
（注意：不是优化同一个方案，而是完全不同的策略思路）

对每个方案，输出以下JSON格式：
{{
  "proposal_id": 1,
  "name": "方案名称（简短）",
  "action": "BUY/SELL/HOLD/REBALANCE",
  "description": "具体描述（100字内）",
  "expected_outcome": "预期结果",
  "key_assumption": "关键假设",
  "risk_level": "HIGH/MEDIUM/LOW",
  "upside_potential": "最好情况（简短）",
  "downside_risk": "最坏情况（简短）",
  "feasibility": true/false,
  "why_feasible_or_not": "理由"
}}

返回一个JSON数组，包含{num_proposals}个方案。只返回JSON，不要其他文本。
            """

            response = await self.llm_client.call_llm(
                prompt=prompt,
                temperature=0.7,
                timeout=15
            )

            proposals = self._parse_proposals(response)

            if not proposals:
                logger.warning("proposal_generation.empty_result")
                proposals = self._get_default_proposals()

            logger.info(
                "proposals.generated",
                count=len(proposals),
                actions=[p.get("action") for p in proposals]
            )

            return proposals

        except Exception as e:
            logger.warning("proposal_generation.failed", error=str(e))
            return self._get_default_proposals()

    def _parse_proposals(self, response: str) -> List[Dict[str, Any]]:
        """从LLM响应中解析方案列表"""
        try:
            # 尝试从响应中提取JSON数组
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]
            else:
                json_str = response

            parsed = json.loads(json_str.strip())

            # 确保返回的是列表
            if isinstance(parsed, list):
                return parsed
            elif isinstance(parsed, dict) and "proposals" in parsed:
                return parsed["proposals"]
            else:
                return [parsed] if isinstance(parsed, dict) else []

        except (json.JSONDecodeError, IndexError):
            logger.warning("proposal_parsing.failed", response=response[:200])
            return []

    def _get_default_proposals(self) -> List[Dict[str, Any]]:
        """如果生成失败，返回默认方案"""
        return [
            {
                "proposal_id": 1,
                "name": "保持现状",
                "action": "HOLD",
                "description": "继续持有当前头寸",
                "expected_outcome": "稳定持有",
                "key_assumption": "市场继续下跌风险",
                "risk_level": "MEDIUM",
                "upside_potential": "等待反弹",
                "downside_risk": "继续下跌",
                "feasibility": True,
                "why_feasible_or_not": "总是可以选择持有"
            }
        ]


class ProposalEvaluator:
    """评估多个方案并选择最佳方案"""

    def __init__(self, database: Database):
        self.database = database

    async def evaluate_and_select(
        self,
        proposals: List[Dict[str, Any]],
        portfolio_state: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        评估所有方案并选择最佳方案

        Args:
            proposals: 方案列表
            portfolio_state: 投资组合状态

        Returns:
            选中的方案及评估详情
        """

        # 使用原有的评估标准对每个方案评分
        for proposal in proposals:
            proposal["score"] = self._score_proposal(proposal, portfolio_state)

        # 选择分数最高的
        selected = max(proposals, key=lambda p: p.get("score", -100))

        logger.info(
            "proposal.selected",
            selected_action=selected.get("action"),
            score=selected.get("score"),
            total_proposals=len(proposals)
        )

        return selected

    def _score_proposal(
        self,
        proposal: Dict[str, Any],
        portfolio_state: Dict[str, Any],
    ) -> float:
        """
        使用原有标准对方案打分

        这确保了新系统和旧系统的行为兼容
        """

        score = 0.0

        # 可行性（最重要）
        if proposal.get("feasibility"):
            score += 10.0
        else:
            score -= 100.0  # 不可行的方案评分极低

        # 风险等级（优先保守）
        risk_level = proposal.get("risk_level", "MEDIUM")
        if risk_level == "LOW":
            score += 5.0
        elif risk_level == "MEDIUM":
            score += 0.0
        else:
            score -= 10.0

        # 与约束的一致性
        action = proposal.get("action", "")
        cash = portfolio_state.get("cash", 0)
        cash_ratio = portfolio_state.get("cash_ratio", 0)

        # 如果现金极少，BUY方案应该减分
        if action == "BUY" and cash_ratio < 0.05:
            score -= 5.0

        # 如果持仓很高，REBALANCE应该加分
        if action == "REBALANCE" and cash_ratio < 0.05:
            score += 3.0

        # HOLD通常是安全选择
        if action == "HOLD":
            score += 2.0

        return score
