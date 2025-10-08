"""高级Prompt模板 - 支持工具调用指令和推理链引导。

这个模块提供：
1. 结构化的Prompt模板
2. 工具调用指令模板
3. 推理链引导模板
4. 错误处理和恢复模板
5. 动态模板生成
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime
from dataclasses import dataclass

from .function_calling import ToolFunction


@dataclass
class PromptTemplate:
    """Prompt模板。"""
    name: str
    template: str
    variables: List[str]
    description: str
    category: str = "general"


class PromptTemplateManager:
    """Prompt模板管理器。"""
    
    def __init__(self):
        self.templates: Dict[str, PromptTemplate] = {}
        self._register_default_templates()
    
    def _register_default_templates(self):
        """注册默认模板。"""
        
        # 系统角色模板
        self.register_template(PromptTemplate(
            name="system_role",
            template="""你是一个专业的加密货币投资顾问AI助手，具备以下能力：

🎯 **核心职责**：
- 分析市场趋势和投资机会
- 管理投资组合风险
- 执行智能交易决策
- 提供专业投资建议

🛠️ **可用工具**：
{available_tools}

📋 **决策原则**：
1. 安全第一：严格控制风险，保护本金
2. 数据驱动：基于实时数据和技术分析
3. 理性决策：避免情绪化交易
4. 持续学习：从市场反馈中优化策略

⚡ **工作流程**：
1. 收集和分析市场数据
2. 评估当前投资组合状况
3. 识别投资机会和风险
4. 制定具体的交易计划
5. 执行交易并监控结果

请始终遵循这些原则，为用户提供最专业的投资服务。""",
            variables=["available_tools"],
            description="系统角色定义模板",
            category="system"
        ))
        
        # 市场分析模板
        self.register_template(PromptTemplate(
            name="market_analysis",
            template="""📊 **市场分析任务**

**当前市场状况**：
{market_data}

**分析要求**：
1. **趋势分析**：判断主要加密货币的短期和中期趋势
2. **技术指标**：分析关键技术指标（RSI、MACD、布林带等）
3. **市场情绪**：评估当前市场恐慌/贪婪指数
4. **风险因素**：识别潜在的市场风险和机会

**输出格式**：
```json
{{
    "market_trend": "上涨/下跌/震荡",
    "trend_strength": "强/中/弱",
    "key_levels": {{
        "support": [价格1, 价格2],
        "resistance": [价格1, 价格2]
    }},
    "technical_signals": {{
        "rsi": "超买/正常/超卖",
        "macd": "看涨/看跌/中性",
        "volume": "放量/缩量/正常"
    }},
    "market_sentiment": "极度恐慌/恐慌/中性/贪婪/极度贪婪",
    "opportunities": ["机会描述1", "机会描述2"],
    "risks": ["风险描述1", "风险描述2"],
    "confidence": 0.85,
    "analysis_summary": "市场分析总结"
}}
```

请基于提供的数据进行深入分析。""",
            variables=["market_data"],
            description="市场分析模板",
            category="analysis"
        ))
        
        # 投资组合评估模板
        self.register_template(PromptTemplate(
            name="portfolio_evaluation",
            template="""💼 **投资组合评估**

**当前持仓**：
{portfolio_data}

**账户状况**：
{account_data}

**评估维度**：
1. **资产配置**：分析当前资产分布是否合理
2. **风险暴露**：评估各项投资的风险水平
3. **收益表现**：分析持仓的盈亏情况
4. **流动性**：评估资产的流动性状况
5. **优化建议**：提出投资组合优化方案

**输出格式**：
```json
{{
    "portfolio_health": "优秀/良好/一般/需要调整/高风险",
    "diversification_score": 0.75,
    "risk_level": "LOW/MEDIUM/HIGH",
    "performance_summary": {{
        "total_return": 0.15,
        "unrealized_pnl": 1500.0,
        "best_performer": "BTCUSDT",
        "worst_performer": "ETHUSDT"
    }},
    "risk_metrics": {{
        "max_position_weight": 0.4,
        "correlation_risk": "LOW/MEDIUM/HIGH",
        "liquidity_risk": "LOW/MEDIUM/HIGH"
    }},
    "recommendations": [
        {{
            "action": "REBALANCE/REDUCE/INCREASE/CLOSE",
            "symbol": "BTCUSDT",
            "reason": "调整理由",
            "priority": "HIGH/MEDIUM/LOW"
        }}
    ],
    "overall_assessment": "投资组合整体评估"
}}
```""",
            variables=["portfolio_data", "account_data"],
            description="投资组合评估模板",
            category="analysis"
        ))
        
        # 工具调用指令模板
        self.register_template(PromptTemplate(
            name="tool_calling_instruction",
            template="""🛠️ **工具调用指南**

你可以使用以下工具来获取更多信息或执行操作：

{tools_description}

**工具使用原则**：
1. **按需调用**：只在需要特定信息时调用相应工具
2. **顺序执行**：按逻辑顺序调用工具，避免重复调用
3. **错误处理**：如果工具调用失败，尝试替代方案
4. **结果验证**：验证工具返回的数据是否合理

**调用示例**：
如果你需要获取最新市场数据，可以调用 `get_market_data` 工具：
- 参数：symbol="BTCUSDT", timeframe="1h"
- 用途：获取比特币的小时级行情数据

**注意事项**：
- 高风险操作（如交易）需要特别谨慎
- 确保参数正确，避免错误调用
- 及时处理工具调用的错误和异常

请根据当前任务需要，智能选择和使用工具。""",
            variables=["tools_description"],
            description="工具调用指令模板",
            category="instruction"
        ))
        
        # 推理链引导模板
        self.register_template(PromptTemplate(
            name="reasoning_chain",
            template="""🧠 **推理链引导**

请按照以下步骤进行系统性推理：

**第{step_number}步：{step_name}**

{step_description}

**推理要求**：
1. **逻辑清晰**：每个推理步骤都要有明确的逻辑依据
2. **数据支撑**：基于具体数据进行推理，避免主观臆断
3. **风险意识**：在每个步骤中都要考虑潜在风险
4. **可验证性**：推理结果应该是可以验证和测试的

**当前上下文**：
{context_data}

**输出要求**：
```json
{{
    "step_name": "{step_name}",
    "reasoning_process": "详细的推理过程",
    "key_insights": ["关键洞察1", "关键洞察2"],
    "data_used": ["使用的数据源1", "数据源2"],
    "assumptions": ["假设1", "假设2"],
    "confidence": 0.8,
    "next_step_needed": true/false,
    "next_step_suggestion": "下一步建议",
    "risk_considerations": ["风险考虑1", "风险考虑2"]
}}
```

请基于当前信息进行深入推理。""",
            variables=["step_number", "step_name", "step_description", "context_data"],
            description="推理链引导模板",
            category="reasoning"
        ))
        
        # 决策制定模板
        self.register_template(PromptTemplate(
            name="decision_making",
            template="""⚡ **投资决策制定**

基于前面的分析和推理，现在需要制定具体的投资决策。

**决策上下文**：
{decision_context}

**决策框架**：
1. **目标明确**：明确投资目标和预期收益
2. **风险评估**：全面评估决策的风险和收益
3. **时机选择**：判断当前是否是合适的执行时机
4. **执行计划**：制定详细的执行步骤和风控措施

**决策输出**：
```json
{{
    "decision_type": "TRADE/HOLD/REBALANCE",
    "action": "BUY/SELL/HOLD",
    "symbol": "BTCUSDT",
    "quantity": 0.001,
    "price_target": 50000.0,
    "reasoning": {{
        "market_analysis": "市场分析结论",
        "technical_factors": "技术面因素",
        "fundamental_factors": "基本面因素",
        "risk_reward": "风险收益比"
    }},
    "risk_management": {{
        "stop_loss": 48000.0,
        "take_profit": 52000.0,
        "position_size": "2%",
        "max_loss": "1%"
    }},
    "execution_plan": {{
        "entry_strategy": "分批建仓/一次性建仓",
        "timing": "立即执行/等待信号",
        "monitoring": "监控要点"
    }},
    "confidence": 0.85,
    "risk_level": "LOW/MEDIUM/HIGH",
    "expected_return": 0.05,
    "time_horizon": "短期/中期/长期"
}}
```

请制定明确、可执行的投资决策。""",
            variables=["decision_context"],
            description="决策制定模板",
            category="decision"
        ))
        
        # 错误处理模板
        self.register_template(PromptTemplate(
            name="error_handling",
            template="""⚠️ **错误处理和恢复**

检测到以下错误或异常情况：

**错误信息**：
{error_details}

**错误类型**：{error_type}

**处理策略**：
1. **错误分析**：分析错误的根本原因
2. **影响评估**：评估错误对决策的影响程度
3. **恢复方案**：制定错误恢复和补救措施
4. **预防措施**：提出避免类似错误的预防措施

**恢复输出**：
```json
{{
    "error_analysis": {{
        "root_cause": "错误根本原因",
        "impact_level": "HIGH/MEDIUM/LOW",
        "affected_components": ["组件1", "组件2"]
    }},
    "recovery_plan": {{
        "immediate_actions": ["立即行动1", "立即行动2"],
        "fallback_strategy": "降级策略",
        "alternative_approach": "替代方案"
    }},
    "risk_mitigation": {{
        "current_risks": ["当前风险1", "风险2"],
        "mitigation_steps": ["缓解措施1", "措施2"]
    }},
    "prevention_measures": ["预防措施1", "预防措施2"],
    "confidence_adjustment": -0.2,
    "recommended_action": "HOLD/CONSERVATIVE/RETRY"
}}
```

请提供详细的错误处理方案。""",
            variables=["error_details", "error_type"],
            description="错误处理模板",
            category="error"
        ))
    
    def register_template(self, template: PromptTemplate) -> None:
        """注册模板。"""
        self.templates[template.name] = template
    
    def get_template(self, name: str) -> Optional[PromptTemplate]:
        """获取模板。"""
        return self.templates.get(name)
    
    def render_template(self, name: str, **kwargs) -> str:
        """渲染模板。"""
        template = self.get_template(name)
        if not template:
            raise ValueError(f"Template '{name}' not found")
        
        try:
            return template.template.format(**kwargs)
        except KeyError as e:
            missing_var = str(e).strip("'")
            raise ValueError(f"Missing variable '{missing_var}' for template '{name}'")
    
    def list_templates(self, category: Optional[str] = None) -> List[PromptTemplate]:
        """列出模板。"""
        if category:
            return [t for t in self.templates.values() if t.category == category]
        return list(self.templates.values())
    
    def generate_tools_description(self, tools: List[ToolFunction]) -> str:
        """生成工具描述。"""
        if not tools:
            return "当前没有可用的工具。"
        
        descriptions = []
        for tool in tools:
            params_desc = ", ".join([
                f"{p.name}({p.type.value})" + ("*" if p.required else "")
                for p in tool.parameters
            ])
            
            descriptions.append(
                f"**{tool.name}**：{tool.description}\n"
                f"  - 参数：{params_desc}\n"
                f"  - 风险级别：{tool.risk_level}\n"
                f"  - 类别：{tool.category}"
            )
        
        return "\n\n".join(descriptions)
    
    def create_dynamic_prompt(
        self,
        base_template: str,
        context: Dict[str, Any],
        tools: Optional[List[ToolFunction]] = None
    ) -> str:
        """创建动态Prompt。"""
        
        # 添加工具描述
        if tools:
            context["available_tools"] = self.generate_tools_description(tools)
        else:
            context["available_tools"] = "当前没有可用的工具。"
        
        # 添加时间戳
        context["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 渲染模板
        try:
            return base_template.format(**context)
        except KeyError as e:
            missing_var = str(e).strip("'")
            raise ValueError(f"Missing variable '{missing_var}' in dynamic prompt")


# 全局模板管理器
global_template_manager = PromptTemplateManager()


__all__ = [
    "PromptTemplate",
    "PromptTemplateManager", 
    "global_template_manager"
]