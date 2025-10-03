#!/usr/bin/env python3
"""
LacoPro 实盘交易监控面板
提供清晰的系统状态、AI决策和交易信息展示
"""

import asyncio
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Any
import json

def print_header(title: str):
    """打印标题"""
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")

def print_section(title: str):
    """打印章节标题"""
    print(f"\n📊 {title}")
    print("-" * 40)

def format_time(timestamp_str: str) -> str:
    """格式化时间显示"""
    try:
        dt = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        return dt.strftime('%H:%M:%S')
    except:
        return timestamp_str

def get_recent_logs(db_path: str = "lacopro.db", hours: int = 1) -> List[Dict]:
    """获取最近的日志记录"""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 获取最近1小时的交易计划
        cursor.execute("""
            SELECT created_at, summary, plan, source_event_id 
            FROM trading_plans 
            WHERE created_at > datetime('now', '-{} hours')
            ORDER BY created_at DESC
            LIMIT 10
        """.format(hours))
        
        plans = []
        for row in cursor.fetchall():
            try:
                plan_data = json.loads(row[2]) if row[2] else {}
                plans.append({
                    'time': row[0],
                    'summary': row[1],
                    'plan': plan_data,
                    'event_id': row[3]
                })
            except:
                continue
        
        conn.close()
        return plans
    except Exception as e:
        print(f"❌ 无法读取数据库: {e}")
        return []

def get_recent_trades(db_path: str = "lacopro.db", hours: int = 1) -> List[Dict]:
    """获取最近的交易记录"""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT executed_at, symbol, side, quantity, price, mode, order_id, raw
            FROM trade_logs 
            WHERE executed_at > datetime('now', '-{} hours')
            ORDER BY executed_at DESC
            LIMIT 20
        """.format(hours))
        
        trades = []
        for row in cursor.fetchall():
            trades.append({
                'time': row[0],
                'symbol': row[1],
                'side': row[2],
                'quantity': row[3],
                'price': row[4],
                'mode': row[5],
                'order_id': row[6],
                'raw': row[7]
            })
        
        conn.close()
        return trades
    except Exception as e:
        print(f"❌ 无法读取交易记录: {e}")
        return []

def show_system_status():
    """显示系统状态"""
    print_section("系统运行状态")
    
    # 检查最近的交易计划
    recent_plans = get_recent_logs(hours=1)
    if recent_plans:
        print(f"✅ 系统正在运行 - 最近1小时内有 {len(recent_plans)} 个AI决策")
        latest_plan = recent_plans[0]
        print(f"🕐 最新决策时间: {latest_plan['time']}")
        print(f"📝 最新决策摘要: {latest_plan['summary']}")
    else:
        print("⚠️  最近1小时内没有AI决策记录")
    
    # 检查交易记录
    recent_trades = get_recent_trades(hours=24)
    if recent_trades:
        print(f"💰 最近24小时内有 {len(recent_trades)} 笔交易")
        real_trades = [t for t in recent_trades if t['mode'] == 'real']
        dry_trades = [t for t in recent_trades if t['mode'] == 'dry_run']
        print(f"   - 实盘交易: {len(real_trades)} 笔")
        print(f"   - 模拟交易: {len(dry_trades)} 笔")
    else:
        print("📈 最近24小时内没有交易记录")

def show_ai_decisions():
    """显示AI决策详情"""
    print_section("AI决策分析")
    
    recent_plans = get_recent_logs(hours=6)
    if not recent_plans:
        print("📭 最近6小时内没有AI决策")
        return
    
    for i, plan in enumerate(recent_plans[:5]):  # 显示最近5个决策
        print(f"\n🤖 决策 #{i+1} - {plan['time']}")
        print(f"   摘要: {plan['summary']}")
        
        plan_data = plan['plan']
        if 'metadata' in plan_data:
            metadata = plan_data['metadata']
            if 'decision' in metadata:
                decision = metadata['decision']
                print(f"   决策: {decision.get('action', 'N/A')}")
                print(f"   置信度: {decision.get('confidence', 'N/A')}")
                print(f"   原因: {decision.get('reasoning', 'N/A')}")
        
        if 'trades' in plan_data:
            trades = plan_data['trades']
            for trade in trades:
                print(f"   交易: {trade.get('side')} {trade.get('quantity')} {trade.get('symbol')}")

def show_recent_trades():
    """显示最近交易"""
    print_section("交易执行记录")
    
    recent_trades = get_recent_trades(hours=24)
    if not recent_trades:
        print("📊 最近24小时内没有交易")
        return
    
    for trade in recent_trades[:10]:  # 显示最近10笔交易
        mode_icon = "🔴" if trade['mode'] == 'real' else "🟡"
        print(f"{mode_icon} {trade['time']} | {trade['symbol']} | {trade['side']} | "
              f"{trade['quantity']} @ {trade['price']} | {trade['mode']}")
        if trade['order_id']:
            print(f"   订单ID: {trade['order_id']}")

def get_portfolio_snapshots(db_path: str = "lacopro.db", hours: int = 1) -> List[Dict]:
    """获取投资组合快照"""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT captured_at, total_equity, cash_balance, positions_count, balances_count, raw
            FROM portfolio_snapshots 
            WHERE captured_at > datetime('now', '-{} hours')
            ORDER BY captured_at DESC
            LIMIT 10
        """.format(hours))
        
        snapshots = []
        for row in cursor.fetchall():
            snapshots.append({
                'time': row[0],
                'total_equity': row[1],
                'cash_balance': row[2],
                'positions_count': row[3],
                'balances_count': row[4],
                'raw': row[5]
            })
        
        conn.close()
        return snapshots
    except Exception as e:
        print(f"❌ 无法读取投资组合快照: {e}")
        return []

def get_risk_alerts(db_path: str = "lacopro.db", hours: int = 24) -> List[Dict]:
    """获取风险告警"""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT created_at, rule_id, severity, message, details, delivered
            FROM risk_alerts 
            WHERE created_at > datetime('now', '-{} hours')
            ORDER BY created_at DESC
            LIMIT 20
        """.format(hours))
        
        alerts = []
        for row in cursor.fetchall():
            try:
                details = json.loads(row[4]) if row[4] else {}
            except:
                details = {}
            alerts.append({
                'time': row[0],
                'rule_id': row[1],
                'severity': row[2],
                'message': row[3],
                'details': details,
                'delivered': row[5]
            })
        
        conn.close()
        return alerts
    except Exception as e:
        print(f"❌ 无法读取风险告警: {e}")
        return []

def show_portfolio_summary():
    """显示投资组合摘要"""
    print_section("账户状态")
    
    # 显示最新的投资组合快照
    snapshots = get_portfolio_snapshots(hours=1)
    if snapshots:
        latest = snapshots[0]
        print(f"💰 总权益: {latest['total_equity']:.2f} USDT")
        print(f"💵 现金余额: {latest['cash_balance']:.2f} USDT")
        print(f"📊 持仓数量: {latest['positions_count']}")
        print(f"💳 余额种类: {latest['balances_count']}")
        print(f"🕐 更新时间: {latest['time']}")
        
        if len(snapshots) > 1:
            prev = snapshots[1]
            change = latest['total_equity'] - prev['total_equity']
            change_pct = (change / prev['total_equity']) * 100 if prev['total_equity'] > 0 else 0
            change_icon = "📈" if change >= 0 else "📉"
            print(f"{change_icon} 变化: {change:+.2f} USDT ({change_pct:+.2f}%)")
    else:
        print("💡 提示: 账户状态信息需要从实时日志中获取")
        print("   你可以查看终端输出中的 'total_equity' 和 'balances' 信息")

def show_risk_alerts():
    """显示风险告警"""
    print_section("风险告警")
    
    alerts = get_risk_alerts(hours=24)
    if not alerts:
        print("✅ 最近24小时内没有风险告警")
        return
    
    for alert in alerts[:5]:  # 显示最近5个告警
        severity_icon = "🔴" if alert['severity'] == 'critical' else "⚠️"
        delivered_icon = "📱" if alert['delivered'] else "❌"
        print(f"{severity_icon} {alert['time']} | {alert['rule_id']} | {alert['severity']}")
        print(f"   消息: {alert['message']}")
        print(f"   通知状态: {delivered_icon}")
        
        if alert['details']:
            details = alert['details']
            if 'ratio' in details:
                print(f"   详情: 比率 {details['ratio']:.2%}")
            if 'margin_balance' in details:
                print(f"   保证金: {details['margin_balance']:.2f}")
            if 'total_equity' in details:
                print(f"   总权益: {details['total_equity']:.2f}")
        print()

def main():
    """主函数"""
    print_header("LacoPro 实盘交易监控面板")
    print(f"🕐 更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    show_system_status()
    show_portfolio_summary()
    show_risk_alerts()
    show_ai_decisions()
    show_recent_trades()
    
    print_section("实时监控建议")
    print("1. 📺 查看终端输出: 实时查看AI推理和交易执行")
    print("2. 🔄 运行此脚本: python3 monitor_dashboard.py")
    print("3. 📱 Telegram通知: 风险告警会自动推送到Telegram")
    print("4. 📊 数据库查询: 所有决策和交易都记录在 lacopro.db 中")
    print("5. 🔍 查看实时日志: tail -f 查看系统运行日志")
    
    print(f"\n{'='*60}")

if __name__ == "__main__":
    main()