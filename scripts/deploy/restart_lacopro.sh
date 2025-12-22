#!/bin/bash
# LacoPro统一重启脚本 - 使用systemd服务管理

SERVER="ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26"

echo "🔄 重启LacoPro交易系统"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

echo ""
echo "🛑 1. 停止服务..."
$SERVER "sudo systemctl stop lacopro-trading.service"

echo ""
echo "🧹 2. 清理残留进程..."
$SERVER << 'REMOTE'
# 确保没有手动启动的进程残留
pkill -9 -f live_trading_config.py 2>/dev/null || true
sleep 2
ps aux | grep live_trading_config.py | grep -v grep && echo "⚠️ 还有残留进程" || echo "✅ 清理完成"
REMOTE

echo ""
echo "🚀 3. 启动服务..."
$SERVER "sudo systemctl start lacopro-trading.service"
sleep 3

echo ""
echo "📊 4. 检查服务状态..."
$SERVER << 'REMOTE'
sudo systemctl status lacopro-trading.service --no-pager | head -15

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
COUNT=$(ps aux | grep live_trading_config.py | grep -v grep | wc -l)
if [ "$COUNT" -eq 1 ]; then
    echo "✅ 成功！只有一个systemd管理的进程在运行"
    ps aux | grep live_trading_config.py | grep -v grep
else
    echo "❌ 异常！进程数量: $COUNT"
    ps aux | grep live_trading_config.py | grep -v grep
fi
REMOTE

echo ""
echo "📋 5. 最新日志..."
$SERVER "sudo journalctl -u lacopro-trading.service -n 15 --no-pager | tail -10"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 重启完成！"
echo ""
echo "常用命令:"
echo "  • 查看状态: sudo systemctl status lacopro-trading"
echo "  • 查看日志: sudo journalctl -u lacopro-trading -f"
echo "  • 停止服务: sudo systemctl stop lacopro-trading"
echo "  • 启动服务: sudo systemctl start lacopro-trading"
echo ""
