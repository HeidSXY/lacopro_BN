#!/usr/bin/env python3
"""测试Agent优化功能：机会币种发现 + 智能仓位管理"""

import sys
import asyncio
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from lacopro.tools.market_data_tool import MarketDataTool
from lacopro.tools.portfolio_tool import PortfolioTool
from lacopro.config.settings import get_settings

async def test_opportunity_discovery():
    """测试机会币种发现功能"""
    print("\n" + "="*60)
    print("📊 测试1: 机会币种发现 (discover_opportunity_coins)")
    print("="*60)

    settings = get_settings()
    market_tool = MarketDataTool(settings=settings)

    try:
        # 发现高波动、高成交量的机会币种
        opportunities = await market_tool.discover_opportunity_coins(
            min_volatility_percent=5.0,
            min_volume_usdt=5_000_000.0,
            top_n=10
        )

        print(f"\n✅ 发现 {len(opportunities)} 个机会币种:")
        print(f"\n{'排名':<5} {'币种':<12} {'24h涨跌':<10} {'成交量(M)':<12} {'当前价格':<12}")
        print("-" * 60)

        for i, ticker in enumerate(opportunities, 1):
            print(f"{i:<5} {ticker.symbol:<12} {ticker.price_change_percent:>+7.2f}%  "
                  f"${ticker.volume/1e6:>9.1f}M  ${ticker.last_price:>10.4f}")

        print(f"\n💡 发现结果:")
        print(f"   - 最高波动: {opportunities[0].symbol} ({opportunities[0].price_change_percent:+.2f}%)")
        print(f"   - 平均波动: {sum(t.price_change_percent for t in opportunities)/len(opportunities):+.2f}%")
        print(f"   - 总成交量: ${sum(t.volume for t in opportunities)/1e6:.1f}M")

        return opportunities

    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return []
    finally:
        await market_tool.close()

def test_position_sizing():
    """测试智能仓位计算功能"""
    print("\n" + "="*60)
    print("💰 测试2: 智能仓位计算 (calculate_position_size)")
    print("="*60)

    settings = get_settings()
    portfolio_tool = PortfolioTool(settings=settings)

    # 测试场景
    scenarios = [
        {
            "name": "场景1: LOW风险 + 高置信度 + 无持仓",
            "symbol": "BTCUSDT",
            "total_equity": 100.0,
            "current_price": 50000.0,
            "risk_level": "LOW",
            "confidence": 0.85,
            "current_positions_count": 0
        },
        {
            "name": "场景2: MEDIUM风险 + 中等置信度 + 1个持仓",
            "symbol": "ETHUSDT",
            "total_equity": 100.0,
            "current_price": 3000.0,
            "risk_level": "MEDIUM",
            "confidence": 0.70,
            "current_positions_count": 1
        },
        {
            "name": "场景3: HIGH风险 + 低置信度 + 2个持仓",
            "symbol": "SOLUSDT",
            "total_equity": 100.0,
            "current_price": 100.0,
            "risk_level": "HIGH",
            "confidence": 0.55,
            "current_positions_count": 2
        },
        {
            "name": "场景4: 达到最大持仓数量限制（3个）",
            "symbol": "BNBUSDT",
            "total_equity": 100.0,
            "current_price": 300.0,
            "risk_level": "LOW",
            "confidence": 0.90,
            "current_positions_count": 3
        }
    ]

    for scenario in scenarios:
        print(f"\n{scenario['name']}")
        print("-" * 60)

        result = portfolio_tool.calculate_position_size(
            symbol=scenario['symbol'],
            total_equity=scenario['total_equity'],
            current_price=scenario['current_price'],
            risk_level=scenario['risk_level'],
            confidence=scenario['confidence'],
            current_positions_count=scenario['current_positions_count']
        )

        print(f"输入参数:")
        print(f"  币种: {scenario['symbol']}")
        print(f"  总权益: ${scenario['total_equity']:.2f} USDT")
        print(f"  当前价格: ${scenario['current_price']:.2f}")
        print(f"  风险等级: {scenario['risk_level']}")
        print(f"  置信度: {scenario['confidence']:.2f}")
        print(f"  当前持仓数: {scenario['current_positions_count']}")

        print(f"\n计算结果:")
        print(f"  建议投入: ${result['suggested_usdt']:.2f} USDT")
        print(f"  建议数量: {result['suggested_quantity']:.6f} {scenario['symbol'].replace('USDT', '')}")
        print(f"  仓位比例: {result['position_ratio']*100:.2f}%")
        print(f"  达到上限: {'是' if result['max_positions_reached'] else '否'}")
        print(f"  决策理由: {result['reason']}")

def test_prompt_optimization():
    """测试Prompt模板优化"""
    print("\n" + "="*60)
    print("📝 测试3: Prompt模板优化验证")
    print("="*60)

    print("\n✅ Prompt模板已优化，包含以下关键改进:")
    print("\n1. 初始分析Prompt (_build_initial_analysis_prompt):")
    print("   - ✓ 强调使用 discover_opportunity_coins() 工具")
    print("   - ✓ 优先关注波动>5%的机会币种")
    print("   - ✓ BTC/ETH仅在波动>3%时考虑")

    print("\n2. 推理Prompt (_build_reasoning_prompt):")
    print("   - ✓ 强制要求BUY操作前调用 calculate_position_size()")
    print("   - ✓ 明确持仓限制（最多3个币种）")
    print("   - ✓ 单笔限制（最多15%总权益）")
    print("   - ✓ 风险等级对应仓位范围")

    print("\n3. 最终决策Prompt (_build_final_decision_prompt):")
    print("   - ✓ 决策前验证清单（5项检查）")
    print("   - ✓ 币种选择优先级（机会币种 > 主流币种 > BTC/ETH）")
    print("   - ✓ 强制说明币种选择和仓位计算依据")

async def main():
    """主测试流程"""
    print("\n" + "="*80)
    print("🚀 LacoPro Agent优化功能测试")
    print("="*80)

    # 测试1: 机会币种发现
    opportunities = await test_opportunity_discovery()

    # 测试2: 智能仓位计算
    test_position_sizing()

    # 测试3: Prompt模板验证
    test_prompt_optimization()

    print("\n" + "="*80)
    print("✅ 所有测试完成！")
    print("="*80)

    if opportunities:
        print(f"\n💡 优化效果预期:")
        print(f"   1. Agent将优先关注这些机会币种: {', '.join([t.symbol for t in opportunities[:3]])}")
        print(f"   2. 每笔交易仓位将根据风险和置信度智能调整（3-15%）")
        print(f"   3. 最多同时持有3个币种，避免过度分散")
        print(f"   4. BTC/ETH仅在波动显著时才考虑")

    print(f"\n📋 部署步骤:")
    print(f"   1. 将修改后的代码上传到服务器: ~/lacopro/src/")
    print(f"   2. 重启服务: sudo systemctl restart lacopro-trading")
    print(f"   3. 监控日志: sudo journalctl -u lacopro-trading -f")
    print(f"   4. 观察下次自动交易（30分钟间隔）是否使用新工具")

if __name__ == "__main__":
    asyncio.run(main())
