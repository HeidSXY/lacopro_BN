#!/usr/bin/env python3
"""
简化的 Orchestrator 与 EnhancedLLMReasoner 集成测试

不依赖外部 API，专注测试核心集成功能。
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

from lacopro.agent.context import Observation, MarketContext
from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.events import AgentEvent, EventQueue, EventPriority, EventType
from lacopro.agent.orchestrator import Orchestrator
from lacopro.config.settings import get_settings
from lacopro.tools.portfolio_tool import PortfolioSnapshot, Balance, Position


class SimpleOrchestatorTest:
    """简化的 Orchestrator 测试类"""
    
    def __init__(self):
        self.settings = get_settings()
        self.reasoner = None
        self.orchestrator = None
        self.queue = EventQueue()
    
    async def setup(self):
        """初始化测试环境"""
        print("🔧 初始化测试环境...")
        
        # 初始化 EnhancedLLMReasoner
        self.reasoner = EnhancedLLMReasoner(
            settings=self.settings,
            provider="yunwu"
        )
        
        # 初始化简化的 Orchestrator（不包含外部依赖）
        self.orchestrator = Orchestrator(
            queue=self.queue,
            reasoner=self.reasoner,
        )
        
        print("✅ 测试环境初始化完成")
    
    async def test_reasoner_creation(self):
        """测试推理器创建"""
        print("\n🧠 测试 EnhancedLLMReasoner 创建...")
        
        try:
            # 检查推理器是否正确创建
            assert self.reasoner is not None
            assert hasattr(self.reasoner, 'plan')
            print("✅ EnhancedLLMReasoner 创建成功")
            print(f"📊 提供商: {self.reasoner.provider}")
            return True
        except Exception as e:
            print(f"❌ 推理器创建失败: {e}")
            import traceback
            print(f"详细错误信息: {traceback.format_exc()}")
            return False
    
    async def test_orchestrator_creation(self):
        """测试 Orchestrator 创建"""
        print("\n🔄 测试 Orchestrator 创建...")
        
        try:
            # 检查 Orchestrator 是否正确创建
            assert self.orchestrator is not None
            assert hasattr(self.orchestrator, 'handle_event')
            assert self.orchestrator._reasoner is not None
            assert isinstance(self.orchestrator._reasoner, EnhancedLLMReasoner)
            print("✅ Orchestrator 创建成功")
            print("✅ EnhancedLLMReasoner 正确集成到 Orchestrator")
            return True
        except Exception as e:
            print(f"❌ Orchestrator 创建失败: {e}")
            return False
    
    async def test_event_handling(self):
        """测试事件处理（不触发外部调用）"""
        print("\n📨 测试事件处理...")
        
        try:
            # 创建测试事件
            event = AgentEvent.create(
                EventType.MANUAL_COMMAND,
                source="test",
                payload={"command": "shutdown"},  # 使用 shutdown 命令避免触发管道
                priority=EventPriority.HIGH,
            )
            
            # 测试事件处理
            await self.orchestrator.handle_event(event)
            print("✅ 事件处理成功")
            return True
        except Exception as e:
            print(f"❌ 事件处理失败: {e}")
            return False
    
    async def test_reasoner_interface(self):
        """测试推理器接口（模拟调用）"""
        print("\n🎯 测试推理器接口...")
        
        try:
            # 创建模拟事件
            event = AgentEvent.create(
                EventType.MANUAL_COMMAND,
                source="test",
                payload={"command": "test"}
            )
            
            # 创建模拟投资组合快照
            snapshot = PortfolioSnapshot(
                balances=[Balance(asset="USDT", free=10000.0, locked=0.0)],
                positions=[],
                total_equity=10000.0,
                cash_balance=10000.0,
                margin_balance=0.0,
                unrealized_pnl=0.0,
                spot_equity=10000.0,
            )
            
            # 创建模拟观察数据
            observation = Observation(
                event=event,
                snapshot=snapshot,
                market=MarketContext(),
                metrics={
                    "test_metric": 100.0,
                    "portfolio_value": 10000.0,
                }
            )
            
            # 测试推理器接口
            result = await self.reasoner.plan(observation)
            print(f"✅ 推理器接口测试成功: {type(result)}")
            
            return True
            
        except Exception as e:
            print(f"❌ 推理器接口测试失败: {e}")
            return False
    
    async def run_tests(self):
        """运行所有测试"""
        print("🚀 开始简化 Orchestrator 集成测试")
        print("=" * 60)
        
        await self.setup()
        
        tests = [
            ("推理器创建", self.test_reasoner_creation),
            ("Orchestrator 创建", self.test_orchestrator_creation),
            ("事件处理", self.test_event_handling),
            ("推理器接口", self.test_reasoner_interface),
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
            print("🎉 所有集成测试通过！")
            print("✨ EnhancedLLMReasoner 已成功集成到 Orchestrator")
            print("🔧 系统已准备好进行高级投资决策")
        else:
            print("⚠️ 部分测试失败，请检查配置")
        
        return passed == len(results)


async def main():
    """主函数"""
    test = SimpleOrchestatorTest()
    try:
        success = await test.run_tests()
        return 0 if success else 1
    except Exception as e:
        print(f"💥 测试执行异常: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)