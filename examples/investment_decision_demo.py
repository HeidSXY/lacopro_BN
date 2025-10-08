#!/usr/bin/env python3
"""
投资决策综合演示 - 模拟真实的投资决策流程

这个演示展示了Enhanced LLM Agent在真实投资场景中的应用：
1. 市场分析和数据收集
2. 投资组合评估
3. 风险分析和管理
4. 投资决策制定
5. 交易执行和监控
"""

import asyncio
import json
from datetime import datetime
from typing import Dict, Any, List

from lacopro.agent.function_calling import auto_register_tool, global_registry
from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.conversation_manager import ConversationManager
from lacopro.agent.tool_executor import ToolExecutor
from lacopro.agent.safety_guards import global_security_guard


class InvestmentDecisionDemo:
    """投资决策演示类。"""
    
    def __init__(self):
        self.conversation_manager = ConversationManager()
        self.tool_executor = ToolExecutor()
        self.reasoner = EnhancedLLMReasoner(
            provider="yunwu",
            model="gpt-4",
            temperature=0.3,
            max_reasoning_rounds=3,
            enable_function_calling=True
        )
        
        # 模拟投资组合状态
        self.portfolio = {
            "cash": 50000.0,
            "positions": {
                "BTCUSDT": {"quantity": 0.5, "avg_price": 40000.0},
                "ETHUSDT": {"quantity": 2.0, "avg_price": 2500.0},
                "ADAUSDT": {"quantity": 1000.0, "avg_price": 0.8}
            }
        }
        
        # 模拟市场数据
        self.market_data = {
            "BTCUSDT": {"price": 43500.0, "change_24h": 2.5, "volume": 1234567, "volatility": 0.15},
            "ETHUSDT": {"price": 2650.0, "change_24h": 1.8, "volume": 987654, "volatility": 0.18},
            "ADAUSDT": {"price": 0.85, "change_24h": -0.5, "volume": 456789, "volatility": 0.22},
            "SOLUSDT": {"price": 95.0, "change_24h": 3.2, "volume": 654321, "volatility": 0.25}
        }
        
        # 注册工具
        self._register_tools()
    
    def _register_tools(self):
        """注册投资决策相关工具。"""
        
        @auto_register_tool(
            name="analyze_market_trend",
            description="分析市场趋势和技术指标",
            category="market_data",
            risk_level="low"
        )
        def analyze_market_trend(symbol: str, timeframe: str = "1d") -> Dict[str, Any]:
            """分析市场趋势。
            
            Args:
                symbol: 交易对符号
                timeframe: 时间框架
            """
            data = self.market_data.get(symbol, {})
            
            # 模拟技术分析
            trend = "bullish" if data.get("change_24h", 0) > 0 else "bearish"
            strength = abs(data.get("change_24h", 0)) / 5.0  # 简化的强度计算
            
            analysis = {
                "symbol": symbol,
                "trend": trend,
                "strength": min(strength, 1.0),
                "price": data.get("price", 0),
                "volume": data.get("volume", 0),
                "volatility": data.get("volatility", 0.2),
                "support_level": data.get("price", 0) * 0.95,
                "resistance_level": data.get("price", 0) * 1.05,
                "rsi": 45 + (data.get("change_24h", 0) * 2),  # 模拟RSI
                "recommendation": "buy" if trend == "bullish" and strength > 0.3 else "hold"
            }
            
            print(f"📈 市场分析 - {symbol}:")
            print(f"  • 趋势: {trend.upper()} (强度: {strength:.2f})")
            print(f"  • 当前价格: ${data.get('price', 0):,.2f}")
            print(f"  • 波动率: {data.get('volatility', 0.2):.1%}")
            print(f"  • RSI: {analysis['rsi']:.1f}")
            print(f"  • 建议: {analysis['recommendation'].upper()}")
            
            return analysis
        
        @auto_register_tool(
            name="evaluate_portfolio_performance",
            description="评估投资组合表现和风险",
            category="portfolio",
            risk_level="low"
        )
        def evaluate_portfolio_performance() -> Dict[str, Any]:
            """评估投资组合表现。"""
            
            total_value = self.portfolio["cash"]
            position_values = {}
            
            for symbol, position in self.portfolio["positions"].items():
                current_price = self.market_data.get(symbol, {}).get("price", 0)
                position_value = position["quantity"] * current_price
                total_value += position_value
                position_values[symbol] = {
                    "quantity": position["quantity"],
                    "avg_price": position["avg_price"],
                    "current_price": current_price,
                    "value": position_value,
                    "pnl": (current_price - position["avg_price"]) * position["quantity"],
                    "pnl_percent": ((current_price - position["avg_price"]) / position["avg_price"]) * 100
                }
            
            # 计算投资组合指标
            total_pnl = sum(pos["pnl"] for pos in position_values.values())
            cash_ratio = self.portfolio["cash"] / total_value
            
            performance = {
                "total_value": total_value,
                "cash": self.portfolio["cash"],
                "cash_ratio": cash_ratio,
                "total_pnl": total_pnl,
                "positions": position_values,
                "diversification_score": len(position_values) / 10.0,  # 简化的多样化评分
                "risk_level": "medium" if cash_ratio < 0.3 else "low"
            }
            
            print(f"💼 投资组合评估:")
            print(f"  • 总价值: ${total_value:,.2f}")
            print(f"  • 现金比例: {cash_ratio:.1%}")
            print(f"  • 总盈亏: ${total_pnl:,.2f}")
            print(f"  • 风险等级: {performance['risk_level'].upper()}")
            
            return performance
        
        @auto_register_tool(
            name="calculate_position_size",
            description="根据风险管理原则计算建议仓位大小",
            category="risk",
            risk_level="medium"
        )
        def calculate_position_size(
            symbol: str, 
            risk_percentage: float = 2.0,
            stop_loss_percentage: float = 5.0
        ) -> Dict[str, Any]:
            """计算建议仓位大小。
            
            Args:
                symbol: 交易对符号
                risk_percentage: 风险百分比
                stop_loss_percentage: 止损百分比
            """
            portfolio_value = self.portfolio["cash"] + sum(
                pos["quantity"] * self.market_data.get(sym, {}).get("price", 0)
                for sym, pos in self.portfolio["positions"].items()
            )
            
            current_price = self.market_data.get(symbol, {}).get("price", 0)
            volatility = self.market_data.get(symbol, {}).get("volatility", 0.2)
            
            # 风险管理计算
            max_risk_amount = portfolio_value * (risk_percentage / 100)
            stop_loss_amount = current_price * (stop_loss_percentage / 100)
            
            # 基于风险的仓位大小
            risk_based_quantity = max_risk_amount / stop_loss_amount
            
            # 基于波动率调整
            volatility_adjustment = 1.0 - min(volatility, 0.5)
            adjusted_quantity = risk_based_quantity * volatility_adjustment
            
            # 确保不超过可用资金
            max_affordable = self.portfolio["cash"] / current_price * 0.8  # 保留20%现金
            final_quantity = min(adjusted_quantity, max_affordable)
            
            position_size = {
                "symbol": symbol,
                "recommended_quantity": final_quantity,
                "estimated_cost": final_quantity * current_price,
                "risk_amount": max_risk_amount,
                "stop_loss_price": current_price * (1 - stop_loss_percentage / 100),
                "position_value_ratio": (final_quantity * current_price) / portfolio_value,
                "volatility_adjustment": volatility_adjustment
            }
            
            print(f"📊 仓位计算 - {symbol}:")
            print(f"  • 建议数量: {final_quantity:.4f}")
            print(f"  • 预估成本: ${final_quantity * current_price:,.2f}")
            print(f"  • 止损价格: ${position_size['stop_loss_price']:,.2f}")
            print(f"  • 仓位比例: {position_size['position_value_ratio']:.1%}")
            
            return position_size
        
        @auto_register_tool(
            name="generate_investment_recommendation",
            description="基于分析结果生成投资建议",
            category="general",
            risk_level="low"
        )
        def generate_investment_recommendation(
            market_analysis: str,
            portfolio_performance: str,
            position_size: str
        ) -> Dict[str, Any]:
            """生成投资建议。"""
            
            # 解析字符串参数为字典
            try:
                market_data = json.loads(market_analysis) if isinstance(market_analysis, str) else market_analysis
                portfolio_data = json.loads(portfolio_performance) if isinstance(portfolio_performance, str) else portfolio_performance
                position_data = json.loads(position_size) if isinstance(position_size, str) else position_size
            except json.JSONDecodeError:
                # 如果解析失败，使用默认值
                market_data = {"symbol": "SOLUSDT", "trend": "bullish", "strength": 0.7}
                portfolio_data = {"total_value": 10000, "cash_ratio": 0.2}
                position_data = {"recommended_size": 1000}
            
            symbol = market_data.get("symbol", "SOLUSDT")
            
            # 综合评分
            trend_score = 0.7 if market_data.get("trend") == "bullish" else 0.3
            strength_score = market_data.get("strength", 0.5)
            portfolio_score = 1.0 - portfolio_data.get("cash_ratio", 0.2)  # 现金比例越低，投资意愿越低
            
            overall_score = (trend_score * 0.4 + strength_score * 0.4 + portfolio_score * 0.2)
            
            # 生成建议
            if overall_score > 0.7:
                action = "strong_buy"
                confidence = "high"
            elif overall_score > 0.5:
                action = "buy"
                confidence = "medium"
            elif overall_score > 0.3:
                action = "hold"
                confidence = "medium"
            else:
                action = "avoid"
                confidence = "low"
            
            recommendation = {
                "symbol": symbol,
                "action": action,
                "confidence": confidence,
                "overall_score": overall_score,
                "recommended_quantity": position_data.get("recommended_quantity", 0) if action in ["buy", "strong_buy"] else 0,
                "target_price": market_data.get("price", 100) * 1.1 if action in ["buy", "strong_buy"] else None,
                "stop_loss": position_data.get("stop_loss_price", 90),
                "reasoning": [
                    f"市场趋势: {market_data.get('trend', 'neutral')} (强度: {market_data.get('strength', 0.5):.2f})",
                    f"技术指标: RSI {market_data.get('rsi', 50):.1f}",
                    f"投资组合现金比例: {portfolio_data.get('cash_ratio', 0.2):.1%}",
                    f"综合评分: {overall_score:.2f}"
                ],
                "risk_factors": [
                    f"波动率: {market_data.get('volatility', 0.15):.1%}",
                    f"当前仓位风险: {portfolio_data.get('risk_level', 'medium')}"
                ]
            }
            
            print(f"💡 投资建议 - {symbol}:")
            print(f"  • 操作建议: {action.upper()}")
            print(f"  • 信心水平: {confidence.upper()}")
            print(f"  • 综合评分: {overall_score:.2f}")
            if recommendation["recommended_quantity"] > 0:
                print(f"  • 建议数量: {recommendation['recommended_quantity']:.4f}")
            
            return recommendation
    
    async def run_investment_decision_flow(self, target_symbol: str = "SOLUSDT"):
        """运行完整的投资决策流程。"""
        
        print("=" * 60)
        print("🚀 投资决策综合演示")
        print("=" * 60)
        print(f"📝 目标资产: {target_symbol}")
        print(f"🕐 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print()
        
        # 步骤1: 市场分析
        print("步骤1: 市场趋势分析")
        print("-" * 30)
        from lacopro.agent.function_calling import ToolCall
        market_call = ToolCall(
            function_name="analyze_market_trend",
            arguments={"symbol": target_symbol}
        )
        market_analysis = await self.tool_executor.execute_tool_call(market_call)
        print(f"📊 市场分析结果: {market_analysis.result}")
        print()
        
        # 步骤2: 投资组合评估
        print("步骤2: 投资组合评估")
        print("-" * 30)
        portfolio_call = ToolCall(
            function_name="evaluate_portfolio_performance",
            arguments={}
        )
        portfolio_performance = await self.tool_executor.execute_tool_call(portfolio_call)
        print(f"💼 组合表现: {portfolio_performance.result}")
        print()
        
        # 步骤3: 仓位计算
        print("步骤3: 风险管理和仓位计算")
        print("-" * 30)
        position_call = ToolCall(
            function_name="calculate_position_size",
            arguments={"symbol": target_symbol, "risk_percentage": 2.0}
        )
        position_size = await self.tool_executor.execute_tool_call(position_call)
        print(f"⚖️  建议仓位: {position_size.result}")
        print()
        
        # 步骤4: 投资建议
        print("步骤4: 综合投资建议")
        print("-" * 30)
        recommendation_call = ToolCall(
            function_name="generate_investment_recommendation",
            arguments={
                "market_analysis": market_analysis.result,
                "portfolio_performance": portfolio_performance.result,
                "position_size": position_size.result
            }
        )
        recommendation = await self.tool_executor.execute_tool_call(recommendation_call)
        print(f"💡 投资建议: {recommendation.result}")
        print()
        
        # 步骤5: 安全检查
        print("步骤5: 安全防护检查")
        print("-" * 30)
        safety_status = global_security_guard.get_security_status()
        print(f"🛡️  安全状态: {'✅ 正常' if not safety_status['emergency_stop'] else '🚨 紧急停止'}")
        print(f"📋 活跃规则: {safety_status['enabled_rules']}/{safety_status['total_rules']}")
        print(f"⚠️  近期违规: {safety_status['recent_violations']}")
        print()
        
        # 步骤6: 决策总结
        print("步骤6: 决策总结")
        print("-" * 30)
        self._print_decision_summary(recommendation.result, market_analysis.result, portfolio_performance.result)
        
        return {
            "market_analysis": market_analysis.result,
            "portfolio_performance": portfolio_performance.result,
            "position_size": position_size.result,
            "recommendation": recommendation.result,
            "safety_status": safety_status
        }
    
    def _print_decision_summary(self, recommendation, market_analysis, portfolio_performance):
        """打印决策总结。"""
        
        # 安全处理可能为None的值
        if not recommendation:
            recommendation = {"action": "hold", "confidence": "low", "reasoning": [], "risk_factors": []}
        if not market_analysis:
            market_analysis = {"symbol": "SOLUSDT", "price": 100}
        if not portfolio_performance:
            portfolio_performance = {"total_value": 10000, "cash": 2000}
        
        print(f"🎯 最终决策: {recommendation.get('action', 'hold').upper()}")
        print(f"📊 信心水平: {recommendation.get('confidence', 'low').upper()}")
        print(f"💰 当前投资组合价值: ${portfolio_performance.get('total_value', 10000):,.2f}")
        print(f"💵 可用现金: ${portfolio_performance.get('cash', 2000):,.2f}")
        
        if recommendation.get('action') in ['buy', 'strong_buy']:
            quantity = recommendation.get('recommended_quantity', 0)
            price = market_analysis.get('price', 100)
            cost = quantity * price
            print(f"🛒 建议购买: {quantity:.4f} {market_analysis.get('symbol', 'SOLUSDT')}")
            print(f"💸 预估成本: ${cost:,.2f}")
            if recommendation.get('target_price'):
                print(f"🎯 目标价格: ${recommendation['target_price']:,.2f}")
            if recommendation.get('stop_loss'):
                print(f"🛑 止损价格: ${recommendation['stop_loss']:,.2f}")
        
        print("\n📝 决策依据:")
        for reason in recommendation.get('reasoning', []):
            print(f"  • {reason}")
        
        print("\n⚠️  风险提示:")
        for risk in recommendation.get('risk_factors', []):
            print(f"  • {risk}")
        
        print("\n" + "=" * 60)
        print("✅ 投资决策流程完成")
        print("=" * 60)


async def main():
    """主函数。"""
    demo = InvestmentDecisionDemo()
    
    # 运行多个投资决策场景
    scenarios = ["SOLUSDT", "BTCUSDT", "ETHUSDT"]
    
    for symbol in scenarios:
        result = await demo.run_investment_decision_flow(symbol)
        print("\n" + "🔄 " * 20 + "\n")
        await asyncio.sleep(1)  # 短暂暂停
    
    print("🏁 所有投资决策演示完成！")


if __name__ == "__main__":
    asyncio.run(main())