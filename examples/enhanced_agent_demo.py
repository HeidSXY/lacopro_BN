"""Enhanced LLM Agent 功能演示。

这个演示脚本展示：
1. 工具链式调用
2. 多轮推理
3. 智能决策制定
4. 安全防护
5. 完整投资流程
"""

import asyncio
import json
from datetime import datetime
from typing import Dict, Any

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'src'))

from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.function_calling import (
    ToolFunction, ToolParameter, ParameterType, PermissionLevel,
    global_registry as global_tool_registry, auto_register_tool
)
from lacopro.agent.conversation_manager import ConversationManager, ConversationContext
from lacopro.agent.safety_guards import global_security_guard
from lacopro.agent.prompt_templates import global_template_manager
from lacopro.agent.context import Observation


class DemoTools:
    """演示工具集合。"""
    
    def __init__(self):
        self.market_data = {
            "BTCUSDT": {"price": 50000.0, "volume": 1000000, "change_24h": 0.05},
            "ETHUSDT": {"price": 3000.0, "volume": 500000, "change_24h": 0.03},
            "ADAUSDT": {"price": 0.5, "volume": 100000, "change_24h": -0.02}
        }
        
        self.portfolio = {
            "total_value": 100000.0,
            "available_balance": 50000.0,
            "positions": [
                {"symbol": "BTCUSDT", "quantity": 1.0, "avg_price": 45000.0, "unrealized_pnl": 5000.0}
            ]
        }
        
        self.news_data = [
            "比特币突破50000美元关键阻力位",
            "以太坊2.0升级进展顺利",
            "机构投资者持续增持加密货币"
        ]
        
        self._register_tools()
    
    def _register_tools(self):
        """注册演示工具。"""
        
        @auto_register_tool(
            name="get_market_data",
            description="获取实时市场数据，包括价格、成交量、24小时涨跌幅",
            category="market_data",
            risk_level="LOW"
        )
        async def get_market_data(symbol: str, timeframe: str = "1h") -> Dict[str, Any]:
            """获取市场数据。"""
            print(f"📊 获取市场数据: {symbol} ({timeframe})")
            
            if symbol in self.market_data:
                data = self.market_data[symbol].copy()
                data.update({
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "timestamp": datetime.now().isoformat(),
                    "technical_indicators": {
                        "rsi": 65.5,
                        "macd": "bullish",
                        "support": data["price"] * 0.95,
                        "resistance": data["price"] * 1.05
                    }
                })
                return data
            else:
                raise ValueError(f"未找到交易对 {symbol} 的数据")
        
        @auto_register_tool(
            name="get_portfolio",
            description="获取当前投资组合信息，包括持仓、余额、盈亏情况",
            category="portfolio",
            risk_level="LOW"
        )
        async def get_portfolio() -> Dict[str, Any]:
            """获取投资组合。"""
            print("💼 获取投资组合信息")
            
            portfolio_data = self.portfolio.copy()
            portfolio_data.update({
                "timestamp": datetime.now().isoformat(),
                "performance": {
                    "total_return": 0.15,
                    "daily_pnl": 1500.0,
                    "win_rate": 0.65
                }
            })
            return portfolio_data
        
        @auto_register_tool(
            name="get_news",
            description="获取最新的加密货币相关新闻和市场动态",
            category="research",
            risk_level="LOW"
        )
        async def get_news(category: str = "crypto", limit: int = 5) -> Dict[str, Any]:
            """获取新闻。"""
            print(f"📰 获取新闻: {category} (限制: {limit}条)")
            
            return {
                "category": category,
                "news": self.news_data[:limit],
                "timestamp": datetime.now().isoformat(),
                "sentiment": "positive"
            }
        
        @auto_register_tool(
            name="analyze_risk",
            description="分析投资风险，包括市场风险、流动性风险等",
            category="risk",
            risk_level="MEDIUM"
        )
        async def analyze_risk(symbol: str, position_size: float = 0.0) -> Dict[str, Any]:
            """分析风险。"""
            print(f"⚠️ 分析风险: {symbol} (持仓: {position_size})")
            
            return {
                "symbol": symbol,
                "position_size": position_size,
                "risk_metrics": {
                    "volatility": 0.25,
                    "var_95": 0.05,
                    "max_drawdown": 0.15,
                    "correlation_risk": "medium"
                },
                "risk_level": "MEDIUM",
                "recommendations": [
                    "建议设置止损位",
                    "控制仓位规模",
                    "分散投资降低风险"
                ]
            }
        
        @auto_register_tool(
            name="place_order",
            description="执行交易订单，需要谨慎操作",
            category="trading",
            risk_level="HIGH"
        )
        async def place_order(
            symbol: str,
            side: str,
            quantity: float,
            price: float = None,
            order_type: str = "MARKET"
        ) -> Dict[str, Any]:
            """下单交易。"""
            print(f"🔄 执行交易: {side} {quantity} {symbol} @ {price or '市价'}")
            
            # 模拟订单执行
            executed_price = price or self.market_data.get(symbol, {}).get("price", 50000.0)
            
            return {
                "order_id": f"ORDER_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "price": executed_price,
                "order_type": order_type,
                "status": "FILLED",
                "timestamp": datetime.now().isoformat()
            }


class EnhancedAgentDemo:
    """Enhanced Agent 演示类。"""
    
    def __init__(self):
        self.tools = DemoTools()
        self.reasoner = EnhancedLLMReasoner()
        self.conversation_manager = ConversationManager()
        
        # 创建演示会话
        self.session_id = "demo_session"
        self.context = ConversationContext(
            user_intent="演示智能投资助手的完整功能",
            current_task="投资决策演示"
        )
    
    async def demo_basic_tool_calling(self):
        """演示基础工具调用。"""
        print("\n" + "="*60)
        print("🛠️  演示1: 基础工具调用")
        print("="*60)
        
        # 模拟简单的市场数据查询
        observation = Observation(
            account_status={"balance": 10000.0},
            positions=[],
            market_data={},
            events=["用户请求查看比特币价格"],
            timestamp=datetime.now()
        )
        
        # 模拟LLM响应
        mock_response = {
            "reasoning": "用户想了解比特币价格，我需要获取最新的市场数据",
            "tool_calls": [
                {
                    "function": "get_market_data",
                    "parameters": {"symbol": "BTCUSDT", "timeframe": "1h"}
                }
            ],
            "decision": {
                "action": "HOLD",
                "symbol": "BTCUSDT",
                "quantity": 0,
                "reason": "仅查询价格，不执行交易",
                "risk_level": "LOW",
                "confidence": 0.9
            }
        }
        
        print("🤖 AI分析:", mock_response["reasoning"])
        
        # 执行工具调用
        for tool_call in mock_response["tool_calls"]:
            tool = global_tool_registry.get_tool(tool_call["function"])
            if tool:
                result = await tool.function(**tool_call["parameters"])
                print(f"📊 工具结果: {json.dumps(result, indent=2, ensure_ascii=False)}")
        
        print(f"💡 决策: {mock_response['decision']['action']} - {mock_response['decision']['reason']}")
    
    async def demo_chained_reasoning(self):
        """演示链式推理。"""
        print("\n" + "="*60)
        print("🧠 演示2: 链式推理和多轮对话")
        print("="*60)
        
        # 模拟复杂的投资决策场景
        observation = Observation(
            account_status={"balance": 50000.0, "equity": 100000.0},
            positions=[{"symbol": "BTCUSDT", "quantity": 1.0, "avg_price": 45000.0}],
            market_data={},
            events=["市场出现重要突破信号"],
            timestamp=datetime.now()
        )
        
        # 模拟多轮推理过程
        reasoning_steps = [
            {
                "step": 1,
                "reasoning": "市场出现突破信号，需要先分析当前市场状况",
                "tool_calls": [
                    {"function": "get_market_data", "parameters": {"symbol": "BTCUSDT"}}
                ]
            },
            {
                "step": 2,
                "reasoning": "市场数据显示上涨趋势，现在检查投资组合状况",
                "tool_calls": [
                    {"function": "get_portfolio", "parameters": {}}
                ]
            },
            {
                "step": 3,
                "reasoning": "投资组合表现良好，获取最新新闻确认市场情绪",
                "tool_calls": [
                    {"function": "get_news", "parameters": {"category": "crypto", "limit": 3}}
                ]
            },
            {
                "step": 4,
                "reasoning": "新闻偏向积极，进行风险分析评估加仓可行性",
                "tool_calls": [
                    {"function": "analyze_risk", "parameters": {"symbol": "BTCUSDT", "position_size": 0.5}}
                ]
            }
        ]
        
        # 执行推理链
        for step in reasoning_steps:
            print(f"\n🔍 推理步骤 {step['step']}: {step['reasoning']}")
            
            for tool_call in step["tool_calls"]:
                tool = global_tool_registry.get_tool(tool_call["function"])
                if tool:
                    result = await tool.function(**tool_call["parameters"])
                    print(f"   📊 {tool_call['function']}: {self._format_result(result)}")
        
        # 最终决策
        final_decision = {
            "action": "BUY",
            "symbol": "BTCUSDT",
            "quantity": 0.3,
            "reason": "基于技术分析、投资组合状况和市场情绪，适度加仓",
            "risk_level": "MEDIUM",
            "confidence": 0.85
        }
        
        print(f"\n💡 最终决策: {final_decision['action']} {final_decision['quantity']} {final_decision['symbol']}")
        print(f"   理由: {final_decision['reason']}")
        print(f"   风险级别: {final_decision['risk_level']}")
        print(f"   信心度: {final_decision['confidence']}")
    
    async def demo_safety_guards(self):
        """演示安全防护机制。"""
        print("\n" + "="*60)
        print("🛡️  演示3: 安全防护机制")
        print("="*60)
        
        # 测试正常交易
        print("📋 测试1: 正常规模交易")
        normal_order = {
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": 0.1,
            "price": 50000.0
        }
        
        # 评估风险
        from lacopro.agent.function_calling import ToolCall, ToolCallStatus
        tool_call = ToolCall(
            id="normal_trade",
            function_name="place_order",
            parameters=normal_order,
            status=ToolCallStatus.PENDING
        )
        
        tool_function = global_tool_registry.get_tool("place_order")
        assessment = global_security_guard.assess_tool_call_risk(tool_call, tool_function, {})
        
        print(f"   风险评估: {assessment.overall_risk.value}")
        print(f"   是否允许: {'✅' if assessment.allowed else '❌'}")
        print(f"   风险因素: {', '.join(assessment.risk_factors)}")
        
        if assessment.allowed:
            result = await self.tools._DemoTools__dict__['place_order'](
                normal_order["symbol"],
                normal_order["side"], 
                normal_order["quantity"],
                normal_order["price"]
            )
            print(f"   执行结果: 订单 {result['order_id']} 已成交")
        
        # 测试高风险交易
        print("\n📋 测试2: 高风险大额交易")
        risky_order = {
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": 10.0,  # 大额交易
            "price": 50000.0
        }
        
        risky_tool_call = ToolCall(
            id="risky_trade",
            function_name="place_order",
            parameters=risky_order,
            status=ToolCallStatus.PENDING
        )
        
        risky_assessment = global_security_guard.assess_tool_call_risk(
            risky_tool_call, tool_function, {}
        )
        
        print(f"   风险评估: {risky_assessment.overall_risk.value}")
        print(f"   是否允许: {'✅' if risky_assessment.allowed else '❌'}")
        print(f"   风险因素: {', '.join(risky_assessment.risk_factors)}")
        print(f"   限制条件: {', '.join(risky_assessment.restrictions)}")
        
        if not risky_assessment.allowed:
            print("   🚫 交易被安全系统阻止")
    
    async def demo_complete_workflow(self):
        """演示完整的投资决策工作流程。"""
        print("\n" + "="*60)
        print("🎯 演示4: 完整投资决策工作流程")
        print("="*60)
        
        # 模拟真实投资场景
        print("📈 场景: 用户询问'现在是否适合买入以太坊？'")
        
        user_query = "现在是否适合买入以太坊？"
        
        # 第一步：分析市场
        print("\n🔍 步骤1: 市场分析")
        eth_data = await self.tools._DemoTools__dict__['get_market_data']("ETHUSDT", "4h")
        print(f"   ETH价格: ${eth_data['price']}")
        print(f"   24h涨跌: {eth_data['change_24h']*100:.2f}%")
        print(f"   技术指标: RSI={eth_data['technical_indicators']['rsi']}")
        
        # 第二步：检查投资组合
        print("\n💼 步骤2: 投资组合分析")
        portfolio = await self.tools._DemoTools__dict__['get_portfolio']()
        print(f"   可用余额: ${portfolio['available_balance']:,.2f}")
        print(f"   总价值: ${portfolio['total_value']:,.2f}")
        print(f"   当前收益率: {portfolio['performance']['total_return']*100:.1f}%")
        
        # 第三步：获取市场情绪
        print("\n📰 步骤3: 市场情绪分析")
        news = await self.tools._DemoTools__dict__['get_news']("ethereum", 3)
        print(f"   市场情绪: {news['sentiment']}")
        for i, headline in enumerate(news['news'][:2], 1):
            print(f"   新闻{i}: {headline}")
        
        # 第四步：风险评估
        print("\n⚠️ 步骤4: 风险评估")
        risk_analysis = await self.tools._DemoTools__dict__['analyze_risk']("ETHUSDT", 1.0)
        print(f"   风险级别: {risk_analysis['risk_level']}")
        print(f"   波动率: {risk_analysis['risk_metrics']['volatility']*100:.1f}%")
        print(f"   建议: {risk_analysis['recommendations'][0]}")
        
        # 第五步：制定决策
        print("\n💡 步骤5: 投资决策")
        
        # 综合分析
        decision_factors = {
            "market_trend": "positive" if eth_data['change_24h'] > 0 else "negative",
            "technical_signal": "bullish" if eth_data['technical_indicators']['rsi'] < 70 else "overbought",
            "portfolio_capacity": portfolio['available_balance'] > 10000,
            "risk_acceptable": risk_analysis['risk_level'] in ["LOW", "MEDIUM"],
            "market_sentiment": news['sentiment'] == "positive"
        }
        
        positive_factors = sum(1 for v in decision_factors.values() if v in [True, "positive", "bullish"])
        confidence = positive_factors / len(decision_factors)
        
        if confidence >= 0.6:
            decision = {
                "action": "BUY",
                "symbol": "ETHUSDT",
                "quantity": min(1.0, portfolio['available_balance'] / eth_data['price'] * 0.1),
                "reason": f"综合分析显示{positive_factors}/{len(decision_factors)}个积极因素",
                "confidence": confidence
            }
        else:
            decision = {
                "action": "HOLD",
                "symbol": "ETHUSDT", 
                "quantity": 0,
                "reason": "当前市场条件不够理想，建议观望",
                "confidence": 1 - confidence
            }
        
        print(f"   决策: {decision['action']}")
        if decision['quantity'] > 0:
            print(f"   数量: {decision['quantity']:.4f} ETH")
        print(f"   理由: {decision['reason']}")
        print(f"   信心度: {decision['confidence']:.1%}")
        
        # 第六步：执行决策（如果是买入）
        if decision['action'] == "BUY" and decision['quantity'] > 0:
            print(f"\n🔄 步骤6: 执行交易")
            
            # 安全检查
            tool_call = ToolCall(
                id="eth_purchase",
                function_name="place_order",
                parameters={
                    "symbol": decision['symbol'],
                    "side": "BUY",
                    "quantity": decision['quantity'],
                    "price": eth_data['price']
                },
                status=ToolCallStatus.PENDING
            )
            
            tool_function = global_tool_registry.get_tool("place_order")
            safety_check = global_security_guard.assess_tool_call_risk(tool_call, tool_function, {})
            
            if safety_check.allowed:
                order_result = await self.tools._DemoTools__dict__['place_order'](
                    decision['symbol'],
                    "BUY",
                    decision['quantity'],
                    eth_data['price']
                )
                print(f"   ✅ 订单执行成功: {order_result['order_id']}")
                print(f"   成交价格: ${order_result['price']}")
            else:
                print(f"   ❌ 安全系统阻止交易: {', '.join(safety_check.restrictions)}")
    
    def _format_result(self, result: Dict[str, Any]) -> str:
        """格式化工具结果显示。"""
        if isinstance(result, dict):
            if "price" in result:
                return f"价格: ${result['price']:,.2f}"
            elif "total_value" in result:
                return f"总价值: ${result['total_value']:,.2f}"
            elif "news" in result:
                return f"获取到 {len(result['news'])} 条新闻"
            elif "risk_level" in result:
                return f"风险级别: {result['risk_level']}"
            elif "order_id" in result:
                return f"订单: {result['order_id']}"
        return str(result)[:100] + "..." if len(str(result)) > 100 else str(result)
    
    async def run_all_demos(self):
        """运行所有演示。"""
        print("🚀 Enhanced LLM Agent 功能演示")
        print("=" * 60)
        print("这个演示将展示智能投资助手的核心功能：")
        print("• 工具链式调用")
        print("• 多轮推理")
        print("• 安全防护")
        print("• 完整投资决策流程")
        
        await self.demo_basic_tool_calling()
        await self.demo_chained_reasoning()
        await self.demo_safety_guards()
        await self.demo_complete_workflow()
        
        print("\n" + "="*60)
        print("✨ 演示完成！Enhanced LLM Agent 已准备就绪")
        print("="*60)
        
        # 显示系统状态
        print("\n📊 系统状态:")
        print(f"   注册工具数量: {len(global_tool_registry.list_tools())}")
        print(f"   安全规则数量: {len(global_security_guard.security_rules)}")
        print(f"   模板数量: {len(global_template_manager.templates)}")


async def main():
    """主函数。"""
    demo = EnhancedAgentDemo()
    await demo.run_all_demos()


if __name__ == "__main__":
    asyncio.run(main())