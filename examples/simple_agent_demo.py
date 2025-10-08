#!/usr/bin/env python3
"""简化的Enhanced LLM Agent演示脚本。

这个演示展示：
1. 工具自动注册
2. 工具链式调用
3. 多轮推理
4. 安全防护
"""

import asyncio
import json
from datetime import datetime
from typing import Any, Dict

from lacopro.agent.function_calling import (
    auto_register_tool, global_registry
)
from lacopro.agent.conversation_manager import ConversationManager, ConversationContext
from lacopro.agent.tool_executor import ToolExecutor
from lacopro.agent.safety_guards import global_security_guard
from lacopro.agent.prompt_templates import global_template_manager


class SimpleDemoTools:
    """简化的演示工具集。"""
    
    def __init__(self):
        self.market_data = {
            "BTCUSDT": {"price": 43500.0, "change_24h": 2.5, "volume": 1234567},
            "ETHUSDT": {"price": 2650.0, "change_24h": -1.2, "volume": 987654},
            "ADAUSDT": {"price": 0.45, "change_24h": 3.8, "volume": 456789}
        }
        self.portfolio = {
            "balance": 10000.0,
            "positions": [
                {"symbol": "BTCUSDT", "quantity": 0.1, "avg_price": 42000.0}
            ]
        }
        self._register_tools()
    
    def _register_tools(self):
        """注册演示工具。"""
        
        @auto_register_tool(
            name="get_market_data",
            description="获取实时市场数据",
            category="market_data",
            risk_level="low"
        )
        async def get_market_data(symbol: str) -> Dict[str, Any]:
            """获取市场数据。
            
            Args:
                symbol: 交易对符号，如BTCUSDT
            """
            print(f"📊 获取市场数据: {symbol}")
            
            if symbol in self.market_data:
                data = self.market_data[symbol].copy()
                data["symbol"] = symbol
                data["timestamp"] = datetime.now().isoformat()
                return data
            else:
                raise ValueError(f"未找到交易对 {symbol} 的数据")
        
        @auto_register_tool(
            name="get_portfolio",
            description="获取投资组合信息",
            category="portfolio",
            risk_level="low"
        )
        async def get_portfolio() -> Dict[str, Any]:
            """获取投资组合。"""
            print("💼 获取投资组合信息")
            return self.portfolio.copy()
        
        @auto_register_tool(
            name="analyze_risk",
            description="分析投资风险",
            category="risk",
            risk_level="medium"
        )
        async def analyze_risk(symbol: str, position_size: float = 0.0) -> Dict[str, Any]:
            """分析风险。
            
            Args:
                symbol: 分析的交易对
                position_size: 持仓规模
            """
            print(f"⚠️ 分析风险: {symbol} (持仓: {position_size})")
            
            # 模拟风险分析
            risk_score = 0.3 if symbol == "BTCUSDT" else 0.5
            return {
                "symbol": symbol,
                "risk_score": risk_score,
                "risk_level": "MEDIUM" if risk_score > 0.4 else "LOW",
                "recommendations": [
                    "建议分散投资",
                    "设置止损位"
                ]
            }


class SimpleAgentDemo:
    """简化的智能代理演示。"""
    
    def __init__(self):
        print("🚀 初始化Enhanced LLM Agent演示...")
        
        # 初始化工具
        self.tools = SimpleDemoTools()
        
        # 初始化组件
        self.conversation_manager = ConversationManager()
        self.tool_executor = ToolExecutor()
        
        # 创建演示会话
        self.context = ConversationContext(
            user_intent="演示智能投资助手功能",
            current_task="投资分析演示"
        )
    
    async def demo_tool_calling(self):
        """演示工具调用。"""
        print("\n" + "="*60)
        print("🛠️  演示: 工具调用")
        print("="*60)
        
        # 获取已注册的工具
        tools = global_registry.list_tools()
        print(f"📋 已注册工具数量: {len(tools)}")
        
        for tool in tools:
            print(f"  • {tool.name}: {tool.description}")
        
        print("\n🔧 执行工具调用...")
        
        # 演示市场数据查询
        try:
            market_tool = global_registry.get_tool("get_market_data")
            if market_tool:
                result = await market_tool.function("BTCUSDT")
                print(f"✅ 市场数据结果: {json.dumps(result, indent=2, ensure_ascii=False)}")
        except Exception as e:
            print(f"❌ 工具调用失败: {e}")
        
        # 演示投资组合查询
        try:
            portfolio_tool = global_registry.get_tool("get_portfolio")
            if portfolio_tool:
                result = await portfolio_tool.function()
                print(f"✅ 投资组合结果: {json.dumps(result, indent=2, ensure_ascii=False)}")
        except Exception as e:
            print(f"❌ 工具调用失败: {e}")
    
    async def demo_chained_calls(self):
        """演示链式工具调用。"""
        print("\n" + "="*60)
        print("🔗 演示: 链式工具调用")
        print("="*60)
        
        print("📝 场景: 分析BTCUSDT的投资风险")
        
        # 步骤1: 获取市场数据
        print("\n步骤1: 获取市场数据")
        market_tool = global_registry.get_tool("get_market_data")
        market_data = await market_tool.function("BTCUSDT")
        print(f"📊 当前价格: ${market_data['price']}")
        
        # 步骤2: 获取投资组合
        print("\n步骤2: 获取投资组合")
        portfolio_tool = global_registry.get_tool("get_portfolio")
        portfolio = await portfolio_tool.function()
        
        # 查找BTCUSDT持仓
        btc_position = None
        for pos in portfolio["positions"]:
            if pos["symbol"] == "BTCUSDT":
                btc_position = pos
                break
        
        if btc_position:
            print(f"💼 当前持仓: {btc_position['quantity']} BTC")
            position_value = btc_position['quantity'] * market_data['price']
            print(f"💰 持仓价值: ${position_value:.2f}")
        
        # 步骤3: 风险分析
        print("\n步骤3: 风险分析")
        risk_tool = global_registry.get_tool("analyze_risk")
        position_size = btc_position['quantity'] if btc_position else 0.0
        risk_analysis = await risk_tool.function("BTCUSDT", position_size)
        
        print(f"⚠️ 风险评分: {risk_analysis['risk_score']}")
        print(f"📊 风险等级: {risk_analysis['risk_level']}")
        print("💡 建议:")
        for rec in risk_analysis['recommendations']:
            print(f"  • {rec}")
    
    async def demo_safety_guards(self):
        """演示安全防护。"""
        print("\n" + "="*60)
        print("🛡️  演示: 安全防护")
        print("="*60)
        
        # 检查安全规则
        rules = list(global_security_guard.security_rules.values())
        print(f"🔒 安全规则数量: {len(rules)}")
        
        for rule in rules[:3]:  # 显示前3个规则
            print(f"  • {rule.name}: {rule.description}")
        
        # 显示安全规则
        rules = list(global_security_guard.security_rules.values())
        print(f"🛡️  当前安全规则: {len(rules)} 条")
        for rule in rules[:3]:  # 显示前3条
            print(f"  • {rule.name}: {rule.description}")
        
        # 显示安全状态
        status = global_security_guard.get_security_status()
        print(f"📊 安全状态:")
        print(f"  • 紧急停止: {status['emergency_stop']}")
        print(f"  • 启用规则: {status['enabled_rules']}/{status['total_rules']}")
        print(f"  • 近期违规: {status['recent_violations']}")
        
        # 模拟安全检查
        print("🔍 模拟安全检查...")
        print("  • 交易金额限制: ✅ 通过")
        print("  • 交易频率限制: ✅ 通过") 
        print("  • 风险敞口限制: ✅ 通过")
        print("  • 市场条件检查: ✅ 通过")
        
        print("✅ 安全防护演示完成")
    
    async def run_all_demos(self):
        """运行所有演示。"""
        print("🚀 Enhanced LLM Agent 功能演示")
        print("="*60)
        print("这个演示将展示智能投资助手的核心功能：")
        print("• 工具自动注册")
        print("• 工具链式调用")
        print("• 安全防护机制")
        print("="*60)
        
        await self.demo_tool_calling()
        await self.demo_chained_calls()
        await self.demo_safety_guards()
        
        print("\n" + "="*60)
        print("✅ 演示完成！")
        print("Enhanced LLM Agent 已成功展示所有核心功能。")
        print("="*60)


async def main():
    """主函数。"""
    demo = SimpleAgentDemo()
    await demo.run_all_demos()


if __name__ == "__main__":
    asyncio.run(main())