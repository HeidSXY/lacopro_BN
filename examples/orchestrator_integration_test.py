#!/usr/bin/env python3
"""
Orchestrator 与 EnhancedLLMReasoner 集成测试

测试 Orchestrator 是否能正确使用 EnhancedLLMReasoner 进行决策。
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from lacopro.agent.context import ContextBuilder, Observation
from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.events import AgentEvent, EventQueue, EventPriority, EventType
from lacopro.agent.orchestrator import Orchestrator
from lacopro.config.settings import get_settings
from lacopro.memory.store import Database
from lacopro.tools.portfolio_tool import PortfolioTool


class OrchestatorIntegrationTest:
    """Orchestrator 集成测试类"""
    
    def __init__(self):
        self.settings = get_settings()
        self.database = None
        self.portfolio_tool = None
        self.context_builder = None
        self.reasoner = None
        self.orchestrator = None
        self.queue = EventQueue()
    
    async def setup(self):
        """初始化测试环境"""
        print("🔧 初始化测试环境...")
        
        # 初始化数据库
        self.database = Database()
        await self.database.init_db()
        
        # 初始化投资组合工具
        self.portfolio_tool = PortfolioTool(
            settings=self.settings,
            database=self.database,
        )
        
        # 初始化上下文构建器
        self.context_builder = ContextBuilder(self.portfolio_tool)
        
        # 初始化 EnhancedLLMReasoner
        self.reasoner = EnhancedLLMReasoner(
            settings=self.settings,
            provider="yunwu"
        )
        
        # 初始化 Orchestrator
        self.orchestrator = Orchestrator(
            queue=self.queue,
            database=self.database,
            context_builder=self.context_builder,
            reasoner=self.reasoner,
        )
        
        print("✅ 测试环境初始化完成")
    
    async def test_reasoner_integration(self):
        """测试推理器集成"""
        print("\n📊 测试 EnhancedLLMReasoner 集成...")
        
        # 创建测试观察数据
        observation = Observation(
            metrics={
                "btc_price": 45000.0,
                "portfolio_value": 10000.0,
                "cash_ratio": 0.2,
                "total_positions": 3
            },
            market_data={
                "symbol": "BTCUSDT",
                "price": 45000.0,
                "volume": 1000000,
                "change_24h": 0.05
            }
        )
        
        # 直接测试推理器
        try:
            result = await self.reasoner.plan(observation)
            print(f"✅ 推理器响应: {result.plan.summary if result.plan else '无交易计划'}")
            print(f"📝 推理笔记: {len(result.notes)} 条")
            for note in result.notes[:3]:  # 显示前3条笔记
                print(f"   • {note}")
            return True
        except Exception as e:
            print(f"❌ 推理器测试失败: {e}")
            return False
    
    async def test_orchestrator_pipeline(self):
        """测试 Orchestrator 管道"""
        print("\n🔄 测试 Orchestrator 决策管道...")
        
        # 创建测试事件
        event = AgentEvent.create(
            EventType.MANUAL_COMMAND,
            source="test",
            payload={
                "command": "analyze_market",
                "symbol": "BTCUSDT",
                "action": "evaluate"
            },
            priority=EventPriority.HIGH,
        )
        
        try:
            # 测试事件处理
            await self.orchestrator.handle_event(event)
            print("✅ Orchestrator 事件处理成功")
            return True
        except Exception as e:
            print(f"❌ Orchestrator 测试失败: {e}")
            return False
    
    async def test_context_building(self):
        """测试上下文构建"""
        print("\n🏗️ 测试上下文构建...")
        
        # 创建测试事件
        event = AgentEvent.create(
            EventType.AUTO_SIGNAL,
            source="market",
            payload={"signal": "price_alert", "symbol": "BTCUSDT"},
            priority=EventPriority.MEDIUM,
        )
        
        try:
            # 构建上下文
            observation = await self.context_builder.build(event)
            print(f"✅ 上下文构建成功")
            print(f"📊 指标数量: {len(observation.metrics) if observation.metrics else 0}")
            print(f"📈 市场数据: {'有' if observation.market_data else '无'}")
            return True
        except Exception as e:
            print(f"❌ 上下文构建失败: {e}")
            return False
    
    async def run_integration_tests(self):
        """运行所有集成测试"""
        print("🚀 开始 Orchestrator 集成测试")
        print("=" * 60)
        
        await self.setup()
        
        tests = [
            ("上下文构建", self.test_context_building),
            ("推理器集成", self.test_reasoner_integration),
            ("Orchestrator 管道", self.test_orchestrator_pipeline),
        ]
        
        results = []
        for test_name, test_func in tests:
            try:
                result = await test_func()
                results.append((test_name, result))
            except Exception as e:
                print(f"❌ {test_name} 测试异常: {e}")
                results.append((test_name, False))
        
        # 输出测试结果
        print("\n" + "=" * 60)
        print("📋 测试结果汇总:")
        
        passed = 0
        for test_name, result in results:
            status = "✅ 通过" if result else "❌ 失败"
            print(f"   {test_name}: {status}")
            if result:
                passed += 1
        
        print(f"\n🎯 总体结果: {passed}/{len(results)} 测试通过")
        
        if passed == len(results):
            print("🎉 所有集成测试通过！EnhancedLLMReasoner 已成功集成到 Orchestrator")
        else:
            print("⚠️ 部分测试失败，请检查配置和依赖")
        
        return passed == len(results)
    
    async def cleanup(self):
        """清理测试环境"""
        if self.database:
            # Database 类可能没有 close 方法，跳过清理
            pass


async def main():
    """主函数"""
    test = OrchestatorIntegrationTest()
    try:
        success = await test.run_integration_tests()
        return 0 if success else 1
    except Exception as e:
        print(f"💥 测试执行异常: {e}")
        return 1
    finally:
        await test.cleanup()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)