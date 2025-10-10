#!/usr/bin/env python3
"""
LacoPro 实时监控工具
解析终端输出，提供清晰的系统状态展示
"""

import re
import time
from datetime import datetime
from typing import Dict, Any, Optional

class LogParser:
    """日志解析器"""
    
    def __init__(self):
        self.patterns = {
            'portfolio': re.compile(r'balances=(\d+).*?positions=(\d+).*?total_equity=([\d.]+)'),
            'risk_alert': re.compile(r'message=risk\.alerts_detected.*?rules=\[\'([^\']+)\'\]'),
            'telegram': re.compile(r'message=telegram\.sent subject=\'([^\']+)\''),
            'llm_reasoning': re.compile(r'message=llm_reasoner\.reasoning.*?positions_count=(\d+).*?total_equity=([\d.]+)'),
            'http_request': re.compile(r'HTTP Request: (GET|POST) ([^\s]+).*?"HTTP/1\.1 (\d+)'),
            'event_received': re.compile(r'event_type=([^\s]+).*?message=event\.received.*?priority=(\d+)'),
            'autosignal': re.compile(r'message=autosignal\.trigger.*?payload=({.*?})'),
        }
        
        self.last_status = {
            'total_equity': 0,
            'balances': 0,
            'positions': 0,
            'last_update': None,
            'risk_alerts': [],
            'api_calls': 0,
            'llm_decisions': 0
        }
    
    def parse_line(self, line: str) -> Optional[Dict[str, Any]]:
        """解析单行日志"""
        timestamp_match = re.match(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z)', line)
        if not timestamp_match:
            return None
        
        timestamp = timestamp_match.group(1)
        
        # 解析投资组合信息
        portfolio_match = self.patterns['portfolio'].search(line)
        if portfolio_match:
            return {
                'type': 'portfolio',
                'timestamp': timestamp,
                'balances': int(portfolio_match.group(1)),
                'positions': int(portfolio_match.group(2)),
                'total_equity': float(portfolio_match.group(3))
            }
        
        # 解析风险告警
        risk_match = self.patterns['risk_alert'].search(line)
        if risk_match:
            return {
                'type': 'risk_alert',
                'timestamp': timestamp,
                'rule': risk_match.group(1)
            }
        
        # 解析Telegram通知
        telegram_match = self.patterns['telegram'].search(line)
        if telegram_match:
            return {
                'type': 'telegram',
                'timestamp': timestamp,
                'subject': telegram_match.group(1)
            }
        
        # 解析LLM推理
        llm_match = self.patterns['llm_reasoning'].search(line)
        if llm_match:
            return {
                'type': 'llm_reasoning',
                'timestamp': timestamp,
                'positions_count': int(llm_match.group(1)),
                'total_equity': float(llm_match.group(2))
            }
        
        # 解析HTTP请求
        http_match = self.patterns['http_request'].search(line)
        if http_match:
            return {
                'type': 'http_request',
                'timestamp': timestamp,
                'method': http_match.group(1),
                'url': http_match.group(2),
                'status': int(http_match.group(3))
            }
        
        # 解析事件接收
        event_match = self.patterns['event_received'].search(line)
        if event_match:
            return {
                'type': 'event',
                'timestamp': timestamp,
                'event_type': event_match.group(1),
                'priority': int(event_match.group(2))
            }
        
        return None
    
    def update_status(self, parsed_data: Dict[str, Any]):
        """更新系统状态"""
        if parsed_data['type'] == 'portfolio':
            self.last_status['total_equity'] = parsed_data['total_equity']
            self.last_status['balances'] = parsed_data['balances']
            self.last_status['positions'] = parsed_data['positions']
            self.last_status['last_update'] = parsed_data['timestamp']
        
        elif parsed_data['type'] == 'risk_alert':
            self.last_status['risk_alerts'].append({
                'rule': parsed_data['rule'],
                'time': parsed_data['timestamp']
            })
            # 只保留最近10个告警
            self.last_status['risk_alerts'] = self.last_status['risk_alerts'][-10:]
        
        elif parsed_data['type'] == 'http_request':
            self.last_status['api_calls'] += 1
        
        elif parsed_data['type'] == 'llm_reasoning':
            self.last_status['llm_decisions'] += 1
    
    def get_status_summary(self) -> str:
        """获取状态摘要"""
        status = self.last_status
        
        summary = f"""
🔄 实时系统状态 - {datetime.now().strftime('%H:%M:%S')}
{'='*50}
💰 总权益: {status['total_equity']:.2f} USDT
💳 余额种类: {status['balances']}
📊 持仓数量: {status['positions']}
🕐 最后更新: {status['last_update'] or 'N/A'}

📈 活动统计:
  🌐 API调用: {status['api_calls']}
  🤖 AI决策: {status['llm_decisions']}
  ⚠️  风险告警: {len(status['risk_alerts'])}

"""
        
        if status['risk_alerts']:
            summary += "🚨 最近风险告警:\n"
            for alert in status['risk_alerts'][-3:]:  # 显示最近3个
                summary += f"  - {alert['rule']} ({alert['time'][-8:-1]})\n"
        
        return summary

def print_colored_log(parsed_data: Dict[str, Any]):
    """打印彩色日志"""
    timestamp = parsed_data['timestamp'][-8:-1]  # 只显示时间部分
    
    if parsed_data['type'] == 'portfolio':
        print(f"💰 {timestamp} | 投资组合更新 | 权益: {parsed_data['total_equity']:.2f} USDT | 余额: {parsed_data['balances']} | 持仓: {parsed_data['positions']}")
    
    elif parsed_data['type'] == 'risk_alert':
        print(f"⚠️  {timestamp} | 风险告警 | 规则: {parsed_data['rule']}")
    
    elif parsed_data['type'] == 'telegram':
        print(f"📱 {timestamp} | Telegram通知 | {parsed_data['subject']}")
    
    elif parsed_data['type'] == 'llm_reasoning':
        print(f"🤖 {timestamp} | AI推理 | 权益: {parsed_data['total_equity']:.2f} USDT | 持仓: {parsed_data['positions_count']}")
    
    elif parsed_data['type'] == 'http_request':
        status_icon = "✅" if parsed_data['status'] == 200 else "❌"
        url_short = parsed_data['url'].split('/')[-1][:30]
        print(f"🌐 {timestamp} | API调用 {status_icon} | {parsed_data['method']} {url_short}")
    
    elif parsed_data['type'] == 'event':
        print(f"📨 {timestamp} | 事件接收 | {parsed_data['event_type']} (优先级: {parsed_data['priority']})")

def main():
    """主函数 - 实时监控模式"""
    print("🚀 LacoPro 实时监控启动")
    print("📺 正在监控系统日志...")
    print("💡 提示: 按 Ctrl+C 退出监控")
    print("="*60)
    
    parser = LogParser()
    
    try:
        # 模拟从终端输出读取日志
        print("⚠️  注意: 这是一个日志解析演示")
        print("📋 实际使用时，你需要:")
        print("   1. 查看运行中的终端输出")
        print("   2. 运行 python3 monitor_dashboard.py 查看数据库记录")
        print("   3. 使用 tail -f 命令查看日志文件（如果有的话）")
        print()
        
        # 显示当前状态摘要
        print(parser.get_status_summary())
        
        print("🔍 监控建议:")
        print("1. 在另一个终端运行: python3 monitor_dashboard.py")
        print("2. 查看实时终端输出以获取最新信息")
        print("3. 检查Telegram是否收到风险告警通知")
        
    except KeyboardInterrupt:
        print("\n👋 监控已停止")

if __name__ == "__main__":
    main()