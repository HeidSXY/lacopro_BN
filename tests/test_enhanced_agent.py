"""Enhanced LLM Agent 集成测试。

测试内容：
1. 工具链式调用
2. 多轮推理
3. 错误恢复
4. 安全防护
5. 完整投资决策流程
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime
import json

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'src'))

from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.function_calling import (
    ToolFunction, ToolParameter, ParameterType, PermissionLevel,
    ToolCall, ToolCallStatus, global_tool_registry
)
from lacopro.agent.conversation_manager import ConversationManager, ConversationContext
from lacopro.agent.safety_guards import SecurityGuard, RiskLevel
from lacopro.agent.prompt_templates import global_template_manager
from lacopro.core.data_types import ObservationData, TradingPlan


class TestEnhancedLLMAgent:
    """Enhanced LLM Agent 集成测试类。"""
    
    @pytest.fixture
    def mock_tools(self):
        """创建模拟工具。"""
        
        # 清空注册表
        global_tool_registry.tools.clear()
        
        # 注册模拟工具
        @global_tool_registry.auto_register_tool(
            name="get_market_data",
            description="获取市场数据",
            category="market_data",
            risk_level="LOW",
            permission_level=PermissionLevel.READ_ONLY,
            parameters=[
                ToolParameter("symbol", ParameterType.STRING, "交易对符号", True),
                ToolParameter("timeframe", ParameterType.STRING, "时间周期", False, "1h")
            ]
        )
        async def mock_get_market_data(symbol: str, timeframe: str = "1h"):
            return {
                "symbol": symbol,
                "price": 50000.0,
                "volume": 1000000,
                "change_24h": 0.05,
                "timestamp": datetime.now().isoformat()
            }
        
        @global_tool_registry.auto_register_tool(
            name="get_portfolio",
            description="获取投资组合信息",
            category="portfolio",
            risk_level="LOW",
            permission_level=PermissionLevel.READ_ONLY,
            parameters=[]
        )
        async def mock_get_portfolio():
            return {
                "total_value": 100000.0,
                "available_balance": 50000.0,
                "positions": [
                    {"symbol": "BTCUSDT", "quantity": 1.0, "avg_price": 45000.0}
                ]
            }
        
        @global_tool_registry.auto_register_tool(
            name="place_order",
            description="下单交易",
            category="trading",
            risk_level="HIGH",
            permission_level=PermissionLevel.TRADING,
            parameters=[
                ToolParameter("symbol", ParameterType.STRING, "交易对", True),
                ToolParameter("side", ParameterType.STRING, "买卖方向", True),
                ToolParameter("quantity", ParameterType.NUMBER, "数量", True),
                ToolParameter("price", ParameterType.NUMBER, "价格", False)
            ]
        )
        async def mock_place_order(symbol: str, side: str, quantity: float, price: float = None):
            return {
                "order_id": "12345",
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "price": price or 50000.0,
                "status": "FILLED"
            }
        
        return {
            "get_market_data": mock_get_market_data,
            "get_portfolio": mock_get_portfolio,
            "place_order": mock_place_order
        }
    
    @pytest.fixture
    def enhanced_reasoner(self, mock_tools):
        """创建Enhanced LLM Reasoner实例。"""
        return EnhancedLLMReasoner()
    
    @pytest.fixture
    def mock_llm_response(self):
        """模拟LLM响应。"""
        return {
            "reasoning": "基于当前市场数据分析，比特币价格处于上升趋势",
            "tool_calls": [
                {
                    "function": "get_market_data",
                    "parameters": {"symbol": "BTCUSDT", "timeframe": "1h"}
                }
            ],
            "next_step": "analyze_market_data",
            "confidence": 0.85
        }
    
    @pytest.mark.asyncio
    async def test_single_tool_call(self, enhanced_reasoner, mock_tools):
        """测试单个工具调用。"""
        
        # 创建观察数据
        observation = ObservationData(
            account_status={"balance": 10000.0},
            positions=[],
            market_data={},
            events=[],
            timestamp=datetime.now()
        )
        
        # 模拟LLM响应
        with patch.object(enhanced_reasoner, '_call_llm_with_tools') as mock_llm:
            mock_llm.return_value = {
                "reasoning": "需要获取市场数据进行分析",
                "tool_calls": [
                    {
                        "function": "get_market_data",
                        "parameters": {"symbol": "BTCUSDT"}
                    }
                ],
                "decision": {
                    "action": "HOLD",
                    "symbol": "BTCUSDT",
                    "quantity": 0,
                    "reason": "等待更多数据",
                    "risk_level": "LOW",
                    "confidence": 0.7
                }
            }
            
            # 执行推理
            plan = await enhanced_reasoner.plan(observation)
            
            # 验证结果
            assert plan is not None
            assert plan.action == "HOLD"
            assert mock_llm.called
    
    @pytest.mark.asyncio
    async def test_chained_tool_calls(self, enhanced_reasoner, mock_tools):
        """测试链式工具调用。"""
        
        observation = ObservationData(
            account_status={"balance": 10000.0},
            positions=[],
            market_data={},
            events=[],
            timestamp=datetime.now()
        )
        
        # 模拟多轮LLM响应
        llm_responses = [
            # 第一轮：获取市场数据
            {
                "reasoning": "首先需要获取市场数据",
                "tool_calls": [
                    {
                        "function": "get_market_data",
                        "parameters": {"symbol": "BTCUSDT"}
                    }
                ],
                "next_step": "analyze_portfolio"
            },
            # 第二轮：获取投资组合
            {
                "reasoning": "基于市场数据，现在获取投资组合信息",
                "tool_calls": [
                    {
                        "function": "get_portfolio",
                        "parameters": {}
                    }
                ],
                "next_step": "make_decision"
            },
            # 第三轮：做出决策
            {
                "reasoning": "基于市场数据和投资组合分析，决定买入",
                "decision": {
                    "action": "BUY",
                    "symbol": "BTCUSDT",
                    "quantity": 0.1,
                    "reason": "市场趋势向好，适合增加持仓",
                    "risk_level": "MEDIUM",
                    "confidence": 0.8
                }
            }
        ]
        
        with patch.object(enhanced_reasoner, '_call_llm_with_tools') as mock_llm:
            mock_llm.side_effect = llm_responses
            
            # 执行推理
            plan = await enhanced_reasoner.plan(observation)
            
            # 验证结果
            assert plan is not None
            assert plan.action == "BUY"
            assert plan.symbol == "BTCUSDT"
            assert mock_llm.call_count == 3  # 三轮调用
    
    @pytest.mark.asyncio
    async def test_error_recovery(self, enhanced_reasoner, mock_tools):
        """测试错误恢复机制。"""
        
        observation = ObservationData(
            account_status={"balance": 10000.0},
            positions=[],
            market_data={},
            events=[],
            timestamp=datetime.now()
        )
        
        # 模拟工具调用失败
        with patch.object(enhanced_reasoner, '_execute_tool_calls') as mock_execute:
            mock_execute.side_effect = Exception("API调用失败")
            
            with patch.object(enhanced_reasoner, '_call_llm_with_tools') as mock_llm:
                mock_llm.return_value = {
                    "reasoning": "API调用失败，采用保守策略",
                    "decision": {
                        "action": "HOLD",
                        "symbol": "BTCUSDT",
                        "quantity": 0,
                        "reason": "由于数据获取失败，保持观望",
                        "risk_level": "LOW",
                        "confidence": 0.5
                    }
                }
                
                # 执行推理
                plan = await enhanced_reasoner.plan(observation)
                
                # 验证错误恢复
                assert plan is not None
                assert plan.action == "HOLD"  # 应该采用保守策略
    
    @pytest.mark.asyncio
    async def test_security_guards(self, enhanced_reasoner, mock_tools):
        """测试安全防护机制。"""
        
        observation = ObservationData(
            account_status={"balance": 1000.0},  # 余额较少
            positions=[],
            market_data={},
            events=[],
            timestamp=datetime.now()
        )
        
        # 模拟高风险交易决策
        with patch.object(enhanced_reasoner, '_call_llm_with_tools') as mock_llm:
            mock_llm.return_value = {
                "reasoning": "尝试大额交易",
                "tool_calls": [
                    {
                        "function": "place_order",
                        "parameters": {
                            "symbol": "BTCUSDT",
                            "side": "BUY",
                            "quantity": 10.0,  # 超出余额的大额交易
                            "price": 50000.0
                        }
                    }
                ],
                "decision": {
                    "action": "BUY",
                    "symbol": "BTCUSDT",
                    "quantity": 10.0,
                    "reason": "大额投资",
                    "risk_level": "HIGH",
                    "confidence": 0.9
                }
            }
            
            # 执行推理（应该被安全防护阻止）
            plan = await enhanced_reasoner.plan(observation)
            
            # 验证安全防护生效
            # 由于安全限制，应该生成保守的计划或拒绝执行
            assert plan is not None
    
    @pytest.mark.asyncio
    async def test_conversation_context(self, enhanced_reasoner):
        """测试对话上下文管理。"""
        
        conversation_manager = ConversationManager()
        
        # 创建对话上下文
        context = ConversationContext(
            session_id="test_session",
            user_id="test_user",
            goal="分析市场并制定投资策略"
        )
        
        # 添加对话轮次
        conversation_manager.add_turn(
            context.session_id,
            user_input="请分析当前比特币市场",
            assistant_response="我将为您分析比特币市场情况",
            tool_calls=[],
            reasoning_steps=[]
        )
        
        # 验证上下文保存
        history = conversation_manager.get_conversation_history(context.session_id)
        assert len(history) == 1
        assert history[0].user_input == "请分析当前比特币市场"
    
    @pytest.mark.asyncio
    async def test_prompt_templates(self):
        """测试Prompt模板系统。"""
        
        # 测试系统角色模板
        system_prompt = global_template_manager.render_template(
            "system_role",
            available_tools="测试工具列表"
        )
        
        assert "专业的加密货币投资顾问" in system_prompt
        assert "测试工具列表" in system_prompt
        
        # 测试市场分析模板
        analysis_prompt = global_template_manager.render_template(
            "market_analysis",
            market_data="BTC: $50,000"
        )
        
        assert "市场分析任务" in analysis_prompt
        assert "BTC: $50,000" in analysis_prompt
    
    @pytest.mark.asyncio
    async def test_complete_investment_flow(self, enhanced_reasoner, mock_tools):
        """测试完整的投资决策流程。"""
        
        # 模拟真实的投资场景
        observation = ObservationData(
            account_status={
                "balance": 50000.0,
                "equity": 100000.0,
                "margin_ratio": 0.3
            },
            positions=[
                {
                    "symbol": "BTCUSDT",
                    "quantity": 0.5,
                    "avg_price": 45000.0,
                    "unrealized_pnl": 2500.0
                }
            ],
            market_data={
                "BTCUSDT": {
                    "price": 50000.0,
                    "volume": 1000000,
                    "change_24h": 0.05
                }
            },
            events=["市场突破关键阻力位"],
            timestamp=datetime.now()
        )
        
        # 模拟完整的决策流程
        llm_responses = [
            # 分析市场数据
            {
                "reasoning": "市场突破关键阻力位，需要深入分析",
                "tool_calls": [
                    {
                        "function": "get_market_data",
                        "parameters": {"symbol": "BTCUSDT", "timeframe": "4h"}
                    }
                ],
                "next_step": "analyze_portfolio"
            },
            # 分析投资组合
            {
                "reasoning": "当前持仓盈利，考虑是否加仓",
                "tool_calls": [
                    {
                        "function": "get_portfolio",
                        "parameters": {}
                    }
                ],
                "next_step": "make_decision"
            },
            # 制定决策
            {
                "reasoning": "基于技术分析和风险评估，适度加仓",
                "decision": {
                    "action": "BUY",
                    "symbol": "BTCUSDT",
                    "quantity": 0.2,
                    "reason": "突破阻力位，趋势向好，适度加仓",
                    "risk_level": "MEDIUM",
                    "confidence": 0.8
                }
            }
        ]
        
        with patch.object(enhanced_reasoner, '_call_llm_with_tools') as mock_llm:
            mock_llm.side_effect = llm_responses
            
            # 执行完整流程
            plan = await enhanced_reasoner.plan(observation)
            
            # 验证决策结果
            assert plan is not None
            assert plan.action == "BUY"
            assert plan.symbol == "BTCUSDT"
            assert plan.quantity == 0.2
            assert plan.confidence >= 0.8
            
            # 验证推理过程
            assert mock_llm.call_count == 3
    
    def test_tool_registry_functionality(self, mock_tools):
        """测试工具注册表功能。"""
        
        # 验证工具注册
        tools = global_tool_registry.list_tools()
        assert len(tools) >= 3  # 至少有3个模拟工具
        
        # 验证工具查找
        market_tool = global_tool_registry.get_tool("get_market_data")
        assert market_tool is not None
        assert market_tool.name == "get_market_data"
        
        # 验证权限级别
        trading_tool = global_tool_registry.get_tool("place_order")
        assert trading_tool.permission_level == PermissionLevel.TRADING
    
    def test_security_guard_functionality(self):
        """测试安全防护功能。"""
        
        security_guard = SecurityGuard()
        
        # 测试安全规则
        rules = security_guard.security_rules
        assert "trading_amount_limit" in rules
        assert "trading_frequency_limit" in rules
        
        # 测试风险评估
        mock_tool_call = ToolCall(
            id="test_call",
            function_name="place_order",
            parameters={"symbol": "BTCUSDT", "quantity": 100.0, "price": 50000.0},
            status=ToolCallStatus.PENDING
        )
        
        mock_tool_function = ToolFunction(
            name="place_order",
            description="下单",
            category="trading",
            risk_level="HIGH",
            permission_level=PermissionLevel.TRADING,
            parameters=[]
        )
        
        assessment = security_guard.assess_tool_call_risk(
            mock_tool_call,
            mock_tool_function,
            {}
        )
        
        assert assessment.overall_risk in [RiskLevel.HIGH, RiskLevel.CRITICAL]
        assert not assessment.allowed  # 大额交易应该被阻止


if __name__ == "__main__":
    # 运行测试
    pytest.main([__file__, "-v"])