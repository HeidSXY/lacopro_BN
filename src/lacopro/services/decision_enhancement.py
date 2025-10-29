"""决策增强模块 - 集成诊断、方案生成和选择到决策流程"""

from __future__ import annotations

from typing import Any, Dict, Optional

import structlog

from lacopro.llm.client import LLMClient
from lacopro.memory.store import Database
from lacopro.agent.reasoner import TradingPlan
from .decision_diagnostic import DecisionDiagnostic
from .proposal_generator import ProposalGenerator, ProposalEvaluator

logger = structlog.get_logger("decision_enhancement")


class DecisionEnhancer:
    """增强决策流程：诊断 + 方案生成 + 方案评估 + 选择"""

    def __init__(self, llm_client: LLMClient, database: Database):
        self.llm_client = llm_client
        self.database = database
        self.diagnostic = DecisionDiagnostic(llm_client, database)
        self.proposal_generator = ProposalGenerator(llm_client, database)
        self.proposal_evaluator = ProposalEvaluator(database)

    async def enhance_decision(
        self,
        decision: Dict[str, Any],
        market_state: Dict[str, Any],
        portfolio_state: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        增强决策流程：
        1. 生成多个方案
        2. 评估和选择最佳方案
        3. 诊断选择过程
        """

        try:
            # 如果决策已保存到数据库，获取其ID
            decision_id = decision.get("id")

            # 步骤1：生成多个方案
            proposals = await self.proposal_generator.generate_proposals(
                market_state=market_state,
                portfolio_state=portfolio_state,
                num_proposals=3
            )

            # 步骤2：评估并选择最佳方案
            selected_proposal = await self.proposal_evaluator.evaluate_and_select(
                proposals=proposals,
                portfolio_state=portfolio_state
            )

            # 步骤3：保存方案评估结果到数据库
            if decision_id:
                await self.database.save_proposal_evaluation(
                    decision_id=decision_id,
                    proposals=proposals,
                    selected_id=selected_proposal.get("proposal_id", 1)
                )

            # 步骤4：诊断这个决策
            if decision_id:
                diagnosis = await self.diagnostic.diagnose_decision(
                    decision_id=decision_id,
                    decision_result=decision,
                    market_context=market_state
                )

                # 如果有诊断结果，可以添加到决策中
                if diagnosis:
                    decision["_diagnosis"] = diagnosis
                    decision["_proposals"] = proposals
                    decision["_selected_proposal"] = selected_proposal

            logger.info(
                "decision.enhanced",
                decision_id=decision_id,
                proposals_count=len(proposals),
                selected_action=selected_proposal.get("action")
            )

            return decision

        except Exception as e:
            logger.warning(
                "decision_enhancement.failed",
                error=str(e)
            )
            # 失败时返回原始决策，不影响系统
            return decision

    async def post_decision_analysis(
        self,
        decision_id: int,
        decision: Dict[str, Any],
    ) -> None:
        """
        决策执行后的分析（可选）
        用于后续的学习和反馈
        """

        try:
            # 这个方法可以在交易执行后调用
            # 用来记录决策的实际执行结果和反馈
            logger.info(
                "post_decision_analysis.requested",
                decision_id=decision_id
            )

        except Exception as e:
            logger.warning(
                "post_decision_analysis.failed",
                decision_id=decision_id,
                error=str(e)
            )
