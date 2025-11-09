"""增强版LLM推理器 - 支持Function Calling和多轮推理。

这个模块扩展了原有的LLMReasoner，增加了：
1. Function Calling能力
2. 多轮对话和推理
3. 工具链式调用
4. 智能决策流程
5. 错误恢复机制
"""

from __future__ import annotations

import json
import asyncio
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timezone

import httpx
import structlog

from lacopro.agent.context import Observation
from lacopro.agent.events import EventType
from lacopro.agent.reasoner import PlanStep, Reasoner, ReasonerResult, TradingPlan
from lacopro.config.settings import Settings, get_settings
from lacopro.memory.store import Database
from lacopro.services.decision_enhancement import DecisionEnhancer

from .function_calling import ToolCall, ToolCallStatus, global_registry
from .tool_executor import ToolExecutor, PermissionLevel
from .conversation_manager import ConversationManager, ReasoningStep
from lacopro.config.model_manager import get_model_manager

logger = structlog.get_logger("enhanced_llm_reasoner")


class EnhancedLLMReasoner(Reasoner):
    """增强版LLM推理器，支持Function Calling和多轮推理。"""
    
    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
        database: Optional[Database] = None,
        provider: str = "yunwu",
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2000,
        timeout: float = 60.0,
        max_reasoning_rounds: int = 5,
        enable_function_calling: bool = True,
        permissions: Optional[set] = None,
        # 容错配置
        max_retries: int = 3,
        retry_delay: float = 0.5,
        enable_fallback: bool = True
    ) -> None:
        self.settings = settings or get_settings()
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=timeout)
        self._database = database
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_reasoning_rounds = max_reasoning_rounds

        # 模型管理器（支持动态切换）
        self.model_manager = get_model_manager()
        self.enable_function_calling = enable_function_calling

        # 容错配置
        self.max_retries = max_retries  # 单个provider重试次数
        self.retry_delay = retry_delay  # 重试延迟（秒）
        self.enable_fallback = enable_fallback  # 是否启用provider切换

        # 配置主LLM提供商（self.provider会在_configure_provider中被设置）
        self._configure_provider(provider, model)

        # 配置备用provider（用于fallback）
        self.fallback_provider = None
        self.fallback_config = {}
        if self.enable_fallback:
            # 如果主provider是yunwu，备用是doubao；反之亦然
            self.fallback_provider = "doubao" if self.provider == "yunwu" else "yunwu"
            self.fallback_config = self._get_provider_config(self.fallback_provider)

        # 初始化组件
        self.conversation_manager = ConversationManager()
        self.tool_executor = ToolExecutor(
            registry=global_registry,
            permissions=permissions or {
                PermissionLevel.MARKET_DATA,
                PermissionLevel.PORTFOLIO,
                PermissionLevel.RISK
            }
        )

        logger.info(
            "enhanced_llm_reasoner.initialized",
            provider=self.provider,
            model=self.model,
            enable_function_calling=self.enable_function_calling,
            max_reasoning_rounds=self.max_reasoning_rounds,
            max_retries=self.max_retries,
            fallback_provider=self.fallback_provider,
            database_enabled=database is not None
        )

    def _configure_provider(self, provider: str, model: Optional[str] = None) -> None:
        """配置指定的LLM提供商（支持ModelManager动态模型）。"""
        # 优先使用ModelManager的当前模型配置
        current_model_config = self.model_manager.get_current_model()
        model_provider = current_model_config["provider"]
        model_name = current_model_config["name"]

        logger.info(
            "llm_reasoner.using_model_manager",
            model_key=current_model_config["key"],
            model_name=model_name,
            provider=model_provider,
            requested_provider=provider
        )

        # 使用ModelManager指定的provider（覆盖传入的provider参数）
        provider = model_provider.lower()

        if provider == "yunwu":
            self.api_base = self.settings.yunwu_api_base
            self.api_key = self.settings.yunwu_api_key
            self.model = model_name  # 使用ModelManager的模型名
            self.endpoint = f"{self.api_base}/v1/chat/completions"
        elif provider == "doubao":
            self.api_base = self.settings.doubao_api_base
            self.api_key = self.settings.doubao_api_key
            self.model = model_name  # 使用ModelManager的模型名
            self.endpoint = f"{self.api_base}/chat/completions"
        else:
            raise ValueError(f"不支持的LLM提供商: {provider}")

        # 设置当前provider（用于fallback逻辑）
        self.provider = provider

    def _get_provider_config(self, provider: str) -> Dict[str, str]:
        """获取provider配置（支持动态模型切换）。"""
        provider = provider.lower()

        if provider == "yunwu":
            return {
                "api_base": self.settings.yunwu_api_base,
                "api_key": self.settings.yunwu_api_key,
                "model": self.settings.yunwu_primary_model,
                "endpoint": f"{self.settings.yunwu_api_base}/v1/chat/completions"
            }
        elif provider == "doubao":
            # 使用ModelManager获取当前动态模型
            current_model_config = self.model_manager.get_current_model()
            model_name = current_model_config["name"]

            logger.info(
                "llm_reasoner.using_dynamic_model",
                model_key=current_model_config["key"],
                model_name=model_name
            )

            return {
                "api_base": self.settings.doubao_api_base,
                "api_key": self.settings.doubao_api_key,
                "model": model_name,
                "endpoint": f"{self.settings.doubao_api_base}/chat/completions"
            }
        else:
            raise ValueError(f"不支持的LLM提供商: {provider}")

    async def plan(self, observation: Observation) -> ReasonerResult:
        """基于观测数据，使用增强LLM进行多轮推理和决策。"""

        # 🔄 在每次决策前，从ModelManager重新读取最新的模型配置
        # 这样用户通过/switch_model切换模型后，立即生效
        self._configure_provider(self.provider)

        logger.info(
            "enhanced_llm_reasoner.planning_started",
            event_type=observation.event.event_type.value,
            total_equity=observation.snapshot.total_equity,
            positions_count=len(observation.snapshot.positions),
            current_model=self.model,
            current_provider=self.provider
        )
        
        # 开始新的对话
        initial_context = {
            "market_context": self._extract_market_context(observation),
            "portfolio_context": self._extract_portfolio_context(observation),
            "risk_context": self._extract_risk_context(observation)
        }

        # 如果是重试，添加失败历史信息
        if observation.metadata.get("previous_failures"):
            initial_context["previous_failures"] = observation.metadata["previous_failures"]
            initial_context["retry_attempt"] = observation.metadata.get("retry_attempt", 1)
            logger.info(
                "enhanced_llm_reasoner.retry_with_failures",
                failures_count=len(observation.metadata["previous_failures"]),
                retry_attempt=observation.metadata.get("retry_attempt", 1)
            )

        conversation_id = self.conversation_manager.start_conversation(
            user_intent="投资决策分析",
            initial_context=initial_context
        )
        
        try:
            # 执行多轮推理
            final_decision = await self._multi_round_reasoning(observation, conversation_id)

            # 转换为交易计划
            trading_plan = await self._create_plan_from_enhanced_decision(
                observation, final_decision, conversation_id
            )

            # 生成结果
            reasoning_chain = self.conversation_manager.get_reasoning_chain(conversation_id=conversation_id)
            notes = self._generate_notes(final_decision, reasoning_chain)

            # 🚀 集成DecisionEnhancer：诊断和方案生成
            if self._database:
                try:
                    # 首先保存交易计划到数据库以获得decision_id
                    # （这里我们使用trading_plan的ID作为decision_id）
                    plan_record = await self._database.log_trading_plan(
                        summary=trading_plan.summary,
                        plan=trading_plan.to_dict(),
                        source_event_id=observation.event.event_id,
                    )
                    decision_id = plan_record.id

                    # 将decision_id添加到final_decision，供enhance_decision使用
                    final_decision_with_id = {**final_decision, "id": decision_id}

                    enhancer = DecisionEnhancer(
                        llm_client=self,
                        database=self._database
                    )
                    # 提取初始上下文中的市场和投资组合信息
                    market_state = initial_context.get("market_context", {})
                    portfolio_state = initial_context.get("portfolio_context", {})

                    enhanced_decision = await enhancer.enhance_decision(
                        decision=final_decision_with_id,
                        market_state=market_state,
                        portfolio_state=portfolio_state
                    )

                    logger.info(
                        "decision_enhancement.completed",
                        conversation_id=conversation_id,
                        enhanced=True,
                        decision_id=decision_id,
                        proposals_count=3
                    )
                except Exception as exc:
                    logger.warning(
                        "decision_enhancement.failed",
                        error=str(exc),
                        conversation_id=conversation_id
                    )
                    # 如果增强失败，继续使用原始决策

            logger.info(
                "enhanced_llm_reasoner.planning_completed",
                conversation_id=conversation_id,
                final_action=final_decision.get("action"),
                reasoning_steps=len(reasoning_chain),
                tool_calls=len(self.conversation_manager.get_tool_call_history(conversation_id))
            )

            return ReasonerResult(plan=trading_plan, notes=notes)
            
        except Exception as exc:
            logger.error(
                "enhanced_llm_reasoner.planning_failed",
                conversation_id=conversation_id,
                error=str(exc)
            )
            # 返回保守决策
            fallback_plan = self._create_fallback_plan(observation, str(exc))
            return ReasonerResult(
                plan=fallback_plan,
                notes=[f"增强推理失败，使用保守决策: {str(exc)}"]
            )
    
    async def _multi_round_reasoning(
        self, 
        observation: Observation, 
        conversation_id: str
    ) -> Dict[str, Any]:
        """执行多轮推理过程。"""
        
        # 第一轮：初始分析
        self.conversation_manager.add_reasoning_step(
            "analysis",
            "开始市场和投资组合分析",
            confidence=1.0,
            conversation_id=conversation_id
        )
        
        initial_prompt = self._build_initial_analysis_prompt(observation)
        analysis_result = await self._call_llm_with_tools(initial_prompt, conversation_id)
        
        # 记录分析结果
        self.conversation_manager.add_reasoning_step(
            "analysis",
            f"市场分析完成: {analysis_result.get('analysis_summary', '')}",
            confidence=analysis_result.get('confidence', 0.5),
            metadata={"analysis": analysis_result},
            conversation_id=conversation_id
        )
        
        # 多轮推理循环
        current_context = analysis_result
        for round_num in range(self.max_reasoning_rounds):
            logger.debug(
                "enhanced_llm_reasoner.reasoning_round",
                round=round_num + 1,
                conversation_id=conversation_id
            )
            
            # 构建推理prompt
            reasoning_prompt = self._build_reasoning_prompt(
                observation, current_context, round_num + 1
            )
            
            # 执行推理
            reasoning_result = await self._call_llm_with_tools(reasoning_prompt, conversation_id)
            
            # 记录推理步骤
            self.conversation_manager.add_reasoning_step(
                "planning",
                f"第{round_num + 1}轮推理: {reasoning_result.get('reasoning_summary', '')}",
                confidence=reasoning_result.get('confidence', 0.5),
                metadata={"reasoning": reasoning_result, "round": round_num + 1},
                conversation_id=conversation_id
            )
            
            # 检查是否达到最终决策
            if reasoning_result.get("is_final_decision", False):
                logger.info(
                    "enhanced_llm_reasoner.final_decision_reached",
                    round=round_num + 1,
                    conversation_id=conversation_id
                )
                return reasoning_result
            
            # 更新上下文
            current_context.update(reasoning_result)
        
        # 如果达到最大轮次，强制做出决策
        logger.warning(
            "enhanced_llm_reasoner.max_rounds_reached",
            conversation_id=conversation_id
        )
        
        final_prompt = self._build_final_decision_prompt(observation, current_context)
        final_decision = await self._call_llm_with_tools(final_prompt, conversation_id)
        
        self.conversation_manager.add_reasoning_step(
            "execution",
            f"强制最终决策: {final_decision.get('action', 'HOLD')}",
            confidence=final_decision.get('confidence', 0.3),
            metadata={"final_decision": final_decision, "forced": True},
            conversation_id=conversation_id
        )
        
        return final_decision
    
    async def _call_llm_with_tools(
        self, 
        prompt: str, 
        conversation_id: str
    ) -> Dict[str, Any]:
        """调用LLM，支持工具调用。"""
        
        # 构建消息历史
        messages = self._build_message_history(prompt, conversation_id)
        
        # 准备工具定义（如果启用Function Calling）
        tools = None
        if self.enable_function_calling:
            tools = global_registry.get_openai_tools()

        # 调用LLM（带重试和fallback）
        response = await self._call_llm_with_retry_and_fallback(messages, tools)
        
        # 处理响应
        if response.get("tool_calls"):
            # 执行工具调用
            tool_results = await self._execute_tool_calls(response["tool_calls"], conversation_id)
            
            # 将工具结果反馈给LLM
            tool_response = await self._process_tool_results(
                messages, response, tool_results, conversation_id
            )
            return tool_response
        else:
            # 直接返回LLM响应
            return self._parse_llm_content(response["content"])
    
    async def _execute_tool_calls(
        self,
        tool_calls_data: List[Dict],
        conversation_id: str
    ) -> List[ToolCall]:
        """执行工具调用。"""

        tool_calls = []
        for call_data in tool_calls_data:
            # 保留原始的tool_call_id
            tool_call = ToolCall(
                id=call_data["id"],  # 使用LLM返回的原始ID
                function_name=call_data["function"]["name"],
                arguments=json.loads(call_data["function"]["arguments"])
            )
            tool_calls.append(tool_call)

        # 执行工具调用
        executed_calls = await self.tool_executor.execute_tool_calls(tool_calls)

        # 记录到对话历史
        self.conversation_manager.add_assistant_message(
            content="执行工具调用",
            tool_calls=executed_calls,
            conversation_id=conversation_id
        )

        return executed_calls
    
    def _build_initial_analysis_prompt(self, observation: Observation) -> str:
        """构建初始分析prompt。"""

        return f"""
你是一个专业的加密货币投资顾问，拥有完全的自主决策权。

**核心目标**：在风险可控的情况下，最大化长期收益。

**当前情况**：
{self._format_observation(observation)}

**决策流程（每次必须按顺序执行）**：

**第一步：市场机会扫描（必须执行）**
⚠️ 无论过去是否有交易记录，每次决策前都必须主动发现市场机会：
1. **必须调用** discover_opportunity_coins() 发现当前市场机会
   - 不要因为"过去无交易记录"就跳过市场扫描
   - 历史数据为空意味着这是全新开始，更需要主动发现机会
   - 不要局限于任何特定币种（BTC/ETH/小币种都可以考虑）

2. **现有持仓审视**（如有持仓）：
   - 使用 analyze_position_status(symbol) 获取持仓详细状态
   - 从多个维度评估：盈亏、趋势、技术指标、时间
   - 思考：继续持有 vs 卖出调仓，哪个更优？

**第二步：自我反思（强烈建议）**
了解你过去的表现，避免重复错误：
1. 调用 analyze_trading_performance(days=7) 查看最近的交易统计
   - 你的交易频率是否合理？
   - 手续费消耗是否过高？
   - 策略收益是否跑赢BTC持有策略？
   - 是否存在过度交易或主流币缺失问题？

**自我反思维度**（每次决策前思考）：

1. **交易成本意识**
   - 币安手续费：0.1%/次（买+卖 = 0.2%）
   - 问自己：这次交易的预期收益能否覆盖成本？
   - 过去7天我的交易频率和手续费消耗如何？

2. **策略一致性**
   - 如果我30分钟前刚卖出这个币，现在又想买入，理由是什么变了？
   - 我的决策是基于新信息，还是在追涨杀跌？

3. **投资组合健康度**
   - 我当前的持仓过于集中在高波动小币吗？
   - 主流币（BTC/ETH/BNB）的配置是否合理？
   - 如果市场整体上涨，我的组合能否跟上？

4. **策略表现评估**
   - 我的策略相比持有BTC的表现如何？
   - 哪些决策是成功的？哪些需要改进？
   - 我是否在重复同样的错误？

**决策自由**：
你有完全的自主权，可以：
- 选择任何币种（包括主流币或小币种）
- 决定持仓时间（短线或长线）
- 调整交易频率（频繁或保守）

但请确保你的决策是**深思熟虑的，而不是机械反应**。

请以JSON格式返回你的分析结果：
{{
    "performance_review": "最近表现回顾（如已调用分析工具）",
    "market_trend": "上涨/下跌/震荡",
    "risk_level": "LOW/MEDIUM/HIGH",
    "portfolio_health": "良好/一般/需要调整",
    "opportunities": ["机会1", "机会2"],
    "risks": ["风险1", "风险2"],
    "self_reflection": "基于过往数据的自我反思",
    "analysis_summary": "简要分析总结",
    "confidence": 0.8,
    "needs_more_data": false,
    "recommended_tools": ["discover_opportunity_coins", "analyze_trading_performance", "analyze_position_status"]
}}

如果需要更多数据，请设置needs_more_data为true，并在recommended_tools中列出需要的工具。
"""
    
    def _build_reasoning_prompt(
        self,
        observation: Observation,
        context: Dict[str, Any],
        round_num: int
    ) -> str:
        """构建推理prompt。"""

        return f"""
基于之前的分析结果，继续深入推理和决策。

**当前分析结果**：
{json.dumps(context, ensure_ascii=False, indent=2)}

**推理任务（第{round_num}轮）**：

**如果考虑BUY**：
思考维度：
- 这个机会值得投入多少资金？（可调用 calculate_position_size() 参考）
- 当前资金是否充足？如不足，是否需要卖出某个持仓来腾出资金？
- 这个新机会相比现有持仓，哪个更有潜力？
- 如果我已经有多个持仓，再加一个会不会过于分散？
- 我对这个决策的置信度有多高？

**如果考虑SELL**：
思考维度（从数据而非感觉）：
- **盈亏状态**：当前盈亏如何？是否符合我的预期？
- **趋势逻辑**：入场时的理由是否还成立？市场环境有何变化？
- **机会成本**：是否有更好的机会需要这笔资金？
- **风险回报**：继续持有的潜在收益 vs 风险如何？
- **时间合理性**：持有时间是否合理？需要更多耐心还是应果断退出？

记住：
- 止盈不是贪婪不足，是保护利润
- 止损不是认输，是控制风险
- 部分卖出是灵活策略，可以平衡确定性和潜力

**如果考虑HOLD**：
- 市场是否缺乏明确机会？
- 现有持仓是否处于合理状态？
- 是否需要更多时间观察和等待？

**自我检查**（避免机械决策）：
- 我是否查看了最近的交易表现数据？（analyze_trading_performance）
- 我是否从过往成功/失败案例中学习？（reflect_on_recent_decisions）
- 这个决策是基于新信息，还是在重复过去的错误？
- 如果30分钟前刚操作过同一个币种，现在的决策逻辑变化了什么？

**资金管理智慧**：
- 现金不足≠拒绝机会，可以优化持仓结构
- 满仓≠不能调整，可以换仓
- 浮盈≠必须持有或卖出，看当前市场
- 每次决策基于当前状况，不被历史束缚

**参考数据**（非强制）：
- calculate_position_size()工具会根据风险和置信度给出建议仓位
- 持仓数量越多，风险分散效果越好，但单仓位会相应降低
- 所有工具都可随时调用，没有先决条件

请以JSON格式返回推理结果：
{{
    "reasoning_summary": "本轮推理总结",
    "strategy_refinement": "策略细化",
    "self_check": "基于过往数据的自我检查结果",
    "risk_assessment": "风险评估更新",
    "position_size_calculated": true,
    "suggested_quantity": 0.001,
    "position_ratio": 0.10,
    "confidence": 0.8,
    "is_final_decision": false,
    "action": "BUY/SELL/HOLD",
    "symbol": "XXXUSDT",
    "quantity": 0.001,
    "reason": "决策理由（需说明是深思熟虑而非机械反应）",
    "needs_more_analysis": false
}}

如果你认为可以做出最终决策，请设置is_final_decision为true。
"""
    
    def _build_final_decision_prompt(
        self,
        observation: Observation,
        context: Dict[str, Any]
    ) -> str:
        """构建最终决策prompt。"""

        return f"""
基于所有分析和推理，现在必须做出最终的投资决策。

**完整分析上下文**：
{json.dumps(context, ensure_ascii=False, indent=2)}

**最终决策要求**：
必须给出明确的投资行动（BUY/SELL/HOLD），基于你的全面分析。

**最后确认检查**：

1. **我是否了解自己的表现？**
   - 查看了最近交易统计吗？（analyze_trading_performance）
   - 回顾了过往成功/失败案例吗？（reflect_on_recent_decisions）
   - 如果没有，现在调用还来得及

2. **这个决策是深思熟虑的吗？**
   - 是基于新信息，还是机械反应？
   - 是否考虑了交易成本（0.2%手续费）？
   - 是否参考了过往的成功经验？

3. **我是否在重复错误？**
   - 如果30分钟前刚操作过，逻辑变化了吗？
   - 如果过去在这个币种上失败过，这次有何不同？
   - 如果交易过于频繁，我是否意识到了？

**决策哲学**：
- **不要被数字绑架**：盈亏百分比不决定行动，市场逻辑才决定
- **不要被时间绑架**：持有1小时或7天都可以，关键是逻辑是否成立
- **不要被成本绑架**：入场价是历史，只看当前和未来
- **信任数据而非直觉**：用工具分析，用数据说话
- **灵活应对**：部分买入/卖出都是有效策略

**自主决策空间**：
你有完全的自主权：
- BUY/SELL/HOLD都是有效选择
- 可以选择任何币种（主流或小币）
- 可以决定任何仓位大小（在合理范围内）
- 可以选择任何持仓时间（短线或长线）

但请确保决策是**基于分析和反思，而非机械反应**。

**如果你不确定**：
- 选择HOLD，等待更清晰的信号
- 或者部分操作，降低决策风险
- 记住：不做决策也是一种决策

请以JSON格式返回最终决策：
{{
    "action": "BUY/SELL/HOLD",
    "symbol": "XXXUSDT",
    "quantity": 0.001,
    "reason": "基于你的全面分析的详细决策理由（如果是SELL，说明为什么现在是合适的退出时机；如果是HOLD，说明为什么不卖）",
    "risk_level": "LOW/MEDIUM/HIGH",
    "confidence": 0.8,
    "stop_loss": 48000.0,
    "take_profit": 52000.0,
    "is_final_decision": true,
    "decision_summary": "决策总结"
}}
"""
    
    def _format_observation(self, observation: Observation) -> str:
        """格式化观测数据（包含记忆上下文）。"""

        snapshot = observation.snapshot
        metrics = observation.metrics

        # 添加记忆上下文
        memory_section = ""
        if observation.memory_context:
            memory_section = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
## 📚 历史记忆与上下文

{observation.memory_context}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

"""

        return f"""
{memory_section}**账户状态**：
- 总权益：{snapshot.total_equity:.2f} USDT
- 现金余额：{snapshot.cash_balance:.2f} USDT
- 未实现盈亏：{snapshot.unrealized_pnl:.2f} USDT
- 保证金率：{metrics.get('margin_ratio', 0.0):.2%}

**持仓情况**：
{self._format_positions(snapshot.positions)}

**市场行情**：
{self._format_market(observation.market)}

**触发事件**：
{self._format_event_context(observation.event)}
"""
    
    def _format_positions(self, positions) -> str:
        """格式化持仓信息（复用原有逻辑）。"""
        if not positions:
            return "无持仓"
        
        lines = []
        for pos in positions:
            pnl_pct = (
                (pos.mark_price - pos.entry_price) / pos.entry_price * 100
                if pos.entry_price > 0 else 0.0
            )
            lines.append(
                f"- {pos.symbol}: {pos.quantity:.4f}, "
                f"入场价 {pos.entry_price:.2f}, 当前价 {pos.mark_price:.2f}, "
                f"盈亏 {pos.unrealized_pnl:.2f} USDT ({pnl_pct:+.2f}%)"
            )
        return "\n".join(lines)
    
    def _format_market(self, market) -> str:
        """格式化市场行情（复用原有逻辑）。"""
        if not market or not market.tickers:
            return "暂无行情数据"
        
        lines = []
        for symbol, ticker in market.tickers.items():
            lines.append(
                f"- {symbol}: {ticker.last_price:.2f}, "
                f"24h涨跌 {ticker.price_change_percent:+.2f}%, "
                f"成交量 {ticker.volume:.2f}"
            )
        return "\n".join(lines)
    
    def _format_event_context(self, event) -> str:
        """格式化事件上下文（复用原有逻辑）。"""
        if event.event_type == EventType.MANUAL_COMMAND:
            return "手动命令触发"
        elif event.event_type == EventType.SCHEDULED_TICK:
            return "定时巡检"
        elif event.event_type == EventType.AUTO_SIGNAL:
            payload = event.payload or {}
            return f"自动信号触发 - {payload.get('reason', '未知')}"
        else:
            return f"{event.event_type.value}"
    
    def _extract_market_context(self, observation: Observation) -> Dict[str, Any]:
        """提取市场上下文。"""
        return {
            "tickers": observation.market.tickers if observation.market else {},
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    def _extract_portfolio_context(self, observation: Observation) -> Dict[str, Any]:
        """提取投资组合上下文。"""
        return {
            "total_equity": observation.snapshot.total_equity,
            "cash_balance": observation.snapshot.cash_balance,
            "positions_count": len(observation.snapshot.positions),
            "unrealized_pnl": observation.snapshot.unrealized_pnl
        }
    
    def _extract_risk_context(self, observation: Observation) -> Dict[str, Any]:
        """提取风险上下文。"""
        return {
            "margin_ratio": observation.metrics.get("margin_ratio", 0.0),
            "risk_metrics": observation.metrics
        }
    
    async def _call_llm_with_retry_and_fallback(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """带重试和fallback的LLM调用。

        容错策略：
        1. 主provider重试max_retries次
        2. 如果都失败且enable_fallback=True，切换到备用provider
        3. 备用provider重试max_retries次
        4. 所有尝试都失败才抛出异常
        """
        errors = []

        # 尝试主provider
        for attempt in range(1, self.max_retries + 1):
            try:
                logger.debug(
                    "llm_api.attempt",
                    provider=self.provider,
                    attempt=attempt,
                    max_retries=self.max_retries
                )

                result = await self._call_llm_api(messages, tools)

                if attempt > 1:
                    logger.info(
                        "llm_api.retry_success",
                        provider=self.provider,
                        attempt=attempt
                    )

                return result

            except Exception as exc:
                error_msg = str(exc)
                errors.append(f"{self.provider}(尝试{attempt}): {error_msg}")

                logger.warning(
                    "llm_api.attempt_failed",
                    provider=self.provider,
                    attempt=attempt,
                    max_retries=self.max_retries,
                    error=error_msg
                )

                # 最后一次尝试不需要延迟
                if attempt < self.max_retries:
                    # 指数退避：0.5s, 1s, 2s...
                    delay = self.retry_delay * (2 ** (attempt - 1))
                    logger.debug("llm_api.retry_delay", delay=delay)
                    await asyncio.sleep(delay)

        # 主provider全部失败，尝试fallback
        if self.enable_fallback and self.fallback_provider:
            logger.warning(
                "llm_api.switching_to_fallback",
                from_provider=self.provider,
                to_provider=self.fallback_provider,
                reason=f"{self.provider}所有{self.max_retries}次尝试都失败"
            )

            # 临时切换到fallback provider
            original_config = {
                "api_base": self.api_base,
                "api_key": self.api_key,
                "model": self.model,
                "endpoint": self.endpoint,
                "provider": self.provider
            }

            try:
                # 应用fallback配置
                self.api_base = self.fallback_config["api_base"]
                self.api_key = self.fallback_config["api_key"]
                self.model = self.fallback_config["model"]
                self.endpoint = self.fallback_config["endpoint"]

                # 尝试fallback provider
                for attempt in range(1, self.max_retries + 1):
                    try:
                        logger.debug(
                            "llm_api.fallback_attempt",
                            provider=self.fallback_provider,
                            attempt=attempt,
                            max_retries=self.max_retries
                        )

                        result = await self._call_llm_api(messages, tools)

                        logger.info(
                            "llm_api.fallback_success",
                            provider=self.fallback_provider,
                            attempt=attempt
                        )

                        return result

                    except Exception as exc:
                        error_msg = str(exc)
                        errors.append(f"{self.fallback_provider}(尝试{attempt}): {error_msg}")

                        logger.warning(
                            "llm_api.fallback_attempt_failed",
                            provider=self.fallback_provider,
                            attempt=attempt,
                            error=error_msg
                        )

                        if attempt < self.max_retries:
                            delay = self.retry_delay * (2 ** (attempt - 1))
                            await asyncio.sleep(delay)

            finally:
                # 恢复原始配置
                self.api_base = original_config["api_base"]
                self.api_key = original_config["api_key"]
                self.model = original_config["model"]
                self.endpoint = original_config["endpoint"]
                self.provider = original_config["provider"]

        # 所有尝试都失败
        all_errors = "\n".join(errors)
        logger.error(
            "llm_api.all_attempts_failed",
            total_attempts=len(errors),
            errors=all_errors
        )

        raise Exception(f"所有LLM调用尝试都失败:\n{all_errors}")

    async def _call_llm_api(
        self,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """调用LLM API（底层方法，不含重试逻辑）。"""
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens
        }
        
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        
        response = await self._client.post(self.endpoint, headers=headers, json=payload)
        
        if response.status_code != 200:
            raise Exception(f"LLM API错误: {response.status_code} - {response.text}")
        
        data = response.json()
        choice = data["choices"][0]
        message = choice["message"]

        content = message.get("content", "")
        tool_calls = message.get("tool_calls")

        # 检测空响应（既没有content也没有tool_calls视为错误）
        if not content and not tool_calls:
            logger.warning(
                "llm_api.empty_response",
                provider=self.provider,
                model=self.model,
                message="LLM返回空content且无tool_calls"
            )
            raise Exception("LLM返回空响应（无content且无tool_calls）")

        result = {"content": content}
        if tool_calls:
            result["tool_calls"] = tool_calls

        return result
    
    def _build_message_history(self, prompt: str, conversation_id: str) -> List[Dict]:
        """构建消息历史。"""
        messages = [{"role": "user", "content": prompt}]
        
        # 添加最近的对话历史
        recent_turns = self.conversation_manager.get_recent_turns(5, conversation_id)
        for turn in recent_turns[:-1]:  # 排除当前轮次
            messages.append({
                "role": turn.role,
                "content": turn.content
            })
        
        return messages
    
    def _parse_llm_content(self, content: str) -> Dict[str, Any]:
        """解析LLM返回的内容。"""
        try:
            # 尝试解析JSON
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                json_str = content.split("```")[1].split("```")[0].strip()
            else:
                json_str = content.strip()

            result = json.loads(json_str)

            # 验证必需字段
            required_fields = ["action"]
            if all(field in result for field in required_fields):
                return result
            else:
                missing = [f for f in required_fields if f not in result]
                logger.warning(
                    "llm_content.missing_fields",
                    missing_fields=missing,
                    content_preview=content[:200]
                )
                raise ValueError(f"缺少必需字段: {missing}")

        except json.JSONDecodeError as exc:
            logger.error(
                "llm_content.json_decode_error",
                error=str(exc),
                content_length=len(content),
                content_preview=content[:500]  # 记录前500字符用于debug
            )
        except Exception as exc:
            logger.error(
                "llm_content.parse_error",
                error_type=type(exc).__name__,
                error=str(exc),
                content_preview=content[:500]
            )

        # 如果解析失败，返回基本结构
        logger.warning(
            "llm_content.using_fallback_decision",
            reason="解析失败，使用默认HOLD决策"
        )
        return {
            "action": "HOLD",
            "symbol": "BTCUSDT",
            "quantity": 0.0,
            "reason": f"LLM输出解析失败（内容长度: {len(content)}字符）",
            "confidence": 0.1,
            "is_final_decision": True
        }
    
    async def _process_tool_results(
        self,
        messages: List[Dict],
        llm_response: Dict,
        tool_results: List[ToolCall],
        conversation_id: str
    ) -> Dict[str, Any]:
        """处理工具调用结果。"""

        # 构建工具结果消息
        tool_messages = []
        for tool_call in tool_results:
            tool_messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps({
                    "status": tool_call.status.value,
                    "result": tool_call.result,
                    "error": tool_call.error
                }, ensure_ascii=False)
            })

        # 构建assistant消息（包含tool_calls信息）
        # OpenAI格式要求：当有tool_calls时，content可以为null
        assistant_msg = {
            "role": "assistant",
            "content": llm_response.get("content") or None
        }

        if llm_response.get("tool_calls"):
            assistant_msg["tool_calls"] = llm_response["tool_calls"]
            logger.debug(
                "assistant_msg_with_tool_calls",
                tool_calls_count=len(llm_response["tool_calls"]),
                has_content=bool(llm_response.get("content"))
            )

        # 重新调用LLM处理工具结果（不带tools参数，因为已经执行完了）
        # 添加明确指令：告诉LLM基于工具结果返回JSON决策
        follow_up_instruction = {
            "role": "user",
            "content": """
现在你已经获得了所有工具调用的结果。

**重要**：请基于这些工具结果，立即给出你的最终投资决策。

**必须以JSON格式返回**：
```json
{
    "action": "BUY/SELL/HOLD",
    "symbol": "BTCUSDT",
    "quantity": 0.001,
    "reason": "基于工具结果的详细决策理由",
    "risk_level": "LOW/MEDIUM/HIGH",
    "confidence": 0.8,
    "stop_loss": 48000.0,
    "take_profit": 52000.0,
    "is_final_decision": true
}
```

注意：
1. 不要再调用工具
2. 必须返回JSON格式
3. 只返回JSON，不要其他文字
"""
        }

        new_messages = messages + [assistant_msg, *tool_messages, follow_up_instruction]

        logger.debug(
            "calling_llm_with_tool_results",
            messages_count=len(new_messages),
            tool_results_count=len(tool_results)
        )

        # 调用LLM处理工具结果（带重试和fallback）
        # tools=None 确保不会再调用工具
        final_response = await self._call_llm_with_retry_and_fallback(new_messages, tools=None)

        # 记录LLM返回内容用于debug
        logger.debug(
            "llm_response_after_tools",
            has_content=bool(final_response.get("content")),
            content_length=len(final_response.get("content", "")),
            has_tool_calls=bool(final_response.get("tool_calls")),
            response_keys=list(final_response.keys())
        )

        content = final_response.get("content", "")
        if not content:
            logger.error(
                "llm_response_empty_content",
                message="LLM处理工具结果后返回空content",
                full_response=final_response
            )

        return self._parse_llm_content(content)
    
    async def _create_plan_from_enhanced_decision(
        self,
        observation: Observation,
        decision: Dict[str, Any],
        conversation_id: str
    ) -> TradingPlan:
        """从增强决策创建交易计划。"""
        
        # 获取推理链和工具调用历史
        reasoning_chain = self.conversation_manager.get_reasoning_chain(conversation_id=conversation_id)
        tool_history = self.conversation_manager.get_tool_call_history(conversation_id=conversation_id)

        # 从工具调用历史中提取关键信息
        opportunity_coins = []
        position_calculation = None

        for tool_call in tool_history:
            # 提取机会币种发现结果
            if tool_call.function_name == "discover_opportunity_coins":
                try:
                    result = json.loads(tool_call.result) if isinstance(tool_call.result, str) else tool_call.result
                    if isinstance(result, list):
                        # 只保存前5个机会币种的关键信息
                        opportunity_coins = [
                            {
                                "symbol": item.get("symbol"),
                                "volatility": item.get("price_change_percent")
                            }
                            for item in result[:5]
                            if isinstance(item, dict)
                        ]
                except (json.JSONDecodeError, AttributeError):
                    pass

            # 提取仓位计算结果
            if tool_call.function_name == "calculate_position_size":
                try:
                    result = json.loads(tool_call.result) if isinstance(tool_call.result, str) else tool_call.result
                    if isinstance(result, dict):
                        position_calculation = {
                            "suggested_usdt": result.get("suggested_usdt", 0.0),
                            "suggested_quantity": result.get("suggested_quantity", 0.0),
                            "position_ratio": result.get("position_ratio", 0.0),
                            "max_positions_reached": result.get("max_positions_reached", False),
                            "reason": result.get("reason", ""),  # 向后兼容（中文）
                            "reason_zh": result.get("reason_zh", result.get("reason", "")),  # 中文
                            "reason_en": result.get("reason_en", result.get("reason", ""))   # 英文
                        }
                except (json.JSONDecodeError, AttributeError):
                    pass

        # 构建计划元数据
        metadata = {
            "enhanced_reasoning": True,
            "conversation_id": conversation_id,
            "reasoning_steps": len(reasoning_chain),
            "tool_calls": len(tool_history),
            "decision": decision,
            "llm_provider": self.provider,
            "llm_model": self.model
        }

        # 添加新功能信息到metadata
        if opportunity_coins:
            metadata["opportunity_coins"] = opportunity_coins
        if position_calculation:
            metadata["position_calculation"] = position_calculation
        
        # 复用原有的计划创建逻辑，但增加元数据
        from .llm_reasoner import LLMReasoner
        base_reasoner = LLMReasoner(
            settings=self.settings,
            provider=self.provider,
            model=self.model
        )
        
        plan = base_reasoner._create_plan_from_decision(observation, decision)
        plan.metadata.update(metadata)
        
        return plan
    
    def _create_fallback_plan(self, observation: Observation, error_msg: str) -> TradingPlan:
        """创建保守的降级决策。"""

        return TradingPlan(
            summary=f"[增强推理降级] HOLD - {error_msg}",
            trades=[],
            steps=[
                PlanStep(
                    name="hold",
                    action="增强推理失败，保持观望"
                )
            ],
            preconditions={},
            metadata={
                "enhanced_reasoning": True,
                "fallback": True,
                "error": error_msg,
                "llm_provider": self.provider,
                "llm_model": self.model,
                "reasoning_steps": 0,
                "tool_calls": 0,
                # 添加完整的decision字典，避免Telegram通知显示UNKNOWN
                "decision": {
                    "action": "HOLD",
                    "symbol": "BTCUSDT",
                    "quantity": 0,
                    "reason": f"增强推理失败: {error_msg[:100]}",  # 截断错误信息
                    "risk_level": "UNKNOWN",
                    "confidence": 0.0,
                    "stop_loss": None,
                    "take_profit": None
                },
                "confidence": 0.0,
                "risk_level": "UNKNOWN"
            }
        )
    
    def _generate_notes(
        self, 
        decision: Dict[str, Any], 
        reasoning_chain: List[ReasoningStep]
    ) -> List[str]:
        """生成决策说明。"""
        
        notes = [
            f"[增强LLM决策] {decision.get('action')} {decision.get('symbol')}",
            f"置信度: {decision.get('confidence', 0.0):.2%}",
            f"推理步骤: {len(reasoning_chain)}轮",
            f"决策理由: {decision.get('reason', '未知')}"
        ]
        
        if decision.get('decision_summary'):
            notes.append(f"决策总结: {decision['decision_summary']}")
        
        return notes
    
    async def call_llm(
        self,
        prompt: str,
        temperature: Optional[float] = None,
        timeout: Optional[float] = None
    ) -> str:
        """简化的LLM调用接口（用于决策增强模块）。

        这个方法提供了一个简化的接口，供DecisionDiagnostic和ProposalGenerator使用。
        """
        # 保存原始temperature并临时切换
        original_temp = self.temperature
        if temperature is not None:
            self.temperature = temperature

        # 构建消息
        messages = [{"role": "user", "content": prompt}]

        try:
            # 调用LLM API（带重试和fallback）
            response = await self._call_llm_with_retry_and_fallback(messages, tools=None)
            content = response.get("content", "")

            if not content:
                logger.warning("call_llm.empty_response")
                return ""

            return content

        except Exception as exc:
            logger.error(
                "call_llm.failed",
                error=str(exc),
                prompt_length=len(prompt)
            )
            raise
        finally:
            # 恢复原始temperature
            self.temperature = original_temp

    async def close(self) -> None:
        """关闭客户端。"""
        if not self._client_provided:
            await self._client.aclose()


__all__ = ["EnhancedLLMReasoner"]