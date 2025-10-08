#!/usr/bin/env python3
"""Enhanced LLM Agent 多轮推理演示

展示Enhanced LLM Agent如何进行多轮推理和自主决策：
1. 分析市场情况
2. 根据分析结果决定调用哪些工具
3. 基于工具结果进行进一步推理
4. 最终做出投资决策
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Dict, Any

from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.context import Observation, MarketContext
from lacopro.agent.events import AgentEvent, EventType, EventPriority
from lacopro.tools.portfolio_tool import PortfolioSnapshot, Position, Balance
from lacopro.config.settings import get_settings


class MultiRoundReasoningDemo:
    """多轮推理演示类"""
    
    def __init__(self):
        self.settings = get_settings()
        
    async def create_sample_observation(self) -> Observation:
        """创建示例观测数据"""
        
        # 创建示例事件
        event = AgentEvent(
            priority=EventPriority.HIGH,
            event_type=EventType.MANUAL_COMMAND,
            source="demo",
            payload={"command": "analyze_investment_opportunity", "symbol": "ETHUSDT"}
        )
        
        # 创建示例持仓快照
        position1 = Position(
            symbol="BTCUSDT",
            quantity=0.5,
            entry_price=45000.0,
            mark_price=46500.0,
            unrealized_pnl=750.0
        )
        
        position2 = Position(
            symbol="ETHUSDT",
            quantity=2.0,
            entry_price=3200.0,
            mark_price=3350.0,
            unrealized_pnl=300.0
        )
        
        positions = [position1, position2]
        
        # 创建示例余额
        balances = [
            Balance(asset="USDT", free=25000.0, locked=0.0),
            Balance(asset="BTC", free=0.5, locked=0.0),
            Balance(asset="ETH", free=2.0, locked=0.0)
        ]
        
        snapshot = PortfolioSnapshot(
            balances=balances,
            positions=positions,
            total_equity=50000.0,
            cash_balance=25000.0,
            unrealized_pnl=1050.0
        )
        
        # 创建市场上下文
        market = MarketContext()
        
        return Observation(
            event=event,
            snapshot=snapshot,
            market=market,
            metrics={
                "portfolio_growth": 0.07,
                "risk_score": 0.3,
                "market_volatility": 0.15
            }
        )
    
    async def demonstrate_multi_round_reasoning(self):
        """演示多轮推理过程"""
        
        print("🧠 Enhanced LLM Agent 多轮推理演示")
        print("=" * 60)
        print("这个演示将展示AI如何：")
        print("• 分析当前情况")
        print("• 自主决定需要什么信息")
        print("• 调用相应工具获取数据")
        print("• 基于结果进行进一步推理")
        print("• 最终做出投资决策")
        print("=" * 60)
        
        # 初始化Enhanced LLM Reasoner
        reasoner = EnhancedLLMReasoner(
            settings=self.settings,
            provider="yunwu",
            max_reasoning_rounds=3,
            enable_function_calling=True
        )
        
        # 创建观测数据
        observation = await self.create_sample_observation()
        
        print(f"\n📊 初始情况:")
        print(f"• 投资组合总值: ${observation.snapshot.total_equity:,.2f}")
        print(f"• 现金余额: ${observation.snapshot.cash_balance:,.2f}")
        print(f"• 未实现盈亏: ${observation.snapshot.unrealized_pnl:,.2f}")
        print(f"• 当前持仓: {len(observation.snapshot.positions)} 个")
        print(f"• 分析目标: {observation.event.payload.get('symbol', 'N/A')}")
        
        print(f"\n🔄 开始多轮推理过程...")
        print("-" * 40)
        
        try:
            # 执行推理
            result = await reasoner.plan(observation)
            
            print(f"\n✅ 推理完成!")
            print(f"📋 最终决策: {result.plan.summary}")
            print(f"🎯 操作类型: {result.plan.action}")
            print(f"💰 目标金额: ${result.plan.amount:.2f}")
            print(f"📝 决策说明:")
            for note in result.notes:
                print(f"  • {note}")
                
        except Exception as e:
            print(f"❌ 推理过程出错: {e}")
        
        finally:
            await reasoner.close()
    
    async def demonstrate_tool_selection_logic(self):
        """演示工具选择逻辑"""
        
        print(f"\n🛠️  工具选择逻辑演示")
        print("=" * 60)
        print("AI会根据当前情况自主决定调用哪些工具：")
        
        scenarios = [
            {
                "situation": "市场出现异常波动",
                "expected_tools": ["analyze_market_trend", "assess_portfolio_risk"],
                "reasoning": "需要分析市场趋势和评估风险"
            },
            {
                "situation": "发现新的投资机会", 
                "expected_tools": ["get_technical_indicators", "calculate_position_size"],
                "reasoning": "需要技术分析和仓位计算"
            },
            {
                "situation": "投资组合表现评估",
                "expected_tools": ["get_portfolio_performance", "assess_market_sentiment"],
                "reasoning": "需要绩效分析和市场情绪评估"
            }
        ]
        
        for i, scenario in enumerate(scenarios, 1):
            print(f"\n场景 {i}: {scenario['situation']}")
            print(f"  预期工具: {', '.join(scenario['expected_tools'])}")
            print(f"  推理逻辑: {scenario['reasoning']}")
    
    async def run_demo(self):
        """运行完整演示"""
        
        print("🚀 Enhanced LLM Agent 智能推理演示")
        print("=" * 80)
        
        # 演示1: 多轮推理
        await self.demonstrate_multi_round_reasoning()
        
        # 演示2: 工具选择逻辑
        await self.demonstrate_tool_selection_logic()
        
        print(f"\n🎉 演示完成!")
        print("=" * 80)
        print("Enhanced LLM Agent 的核心特点:")
        print("✅ 自主分析和推理")
        print("✅ 智能工具选择和调用")
        print("✅ 多轮迭代优化决策")
        print("✅ 基于实时数据的动态调整")
        print("✅ 完整的决策轨迹记录")


async def main():
    """主函数"""
    demo = MultiRoundReasoningDemo()
    await demo.run_demo()


if __name__ == "__main__":
    asyncio.run(main())