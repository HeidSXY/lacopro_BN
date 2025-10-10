#!/bin/bash
# 部署脚本 - 第二批Telegram命令功能

set -e

echo "🚀 开始部署第二批Telegram命令功能..."

SERVER="ecs-user@8.222.49.26"
KEY="/Users/Apple/Downloads/cooooin.pem"
REMOTE_DIR="~/lacopro"

# 上传修改的文件
echo "📤 上传修改的文件..."
scp -i $KEY src/lacopro/notifications/telegram_commands.py $SERVER:$REMOTE_DIR/src/lacopro/notifications/
scp -i $KEY live_trading_config.py $SERVER:$REMOTE_DIR/

# 重启服务
echo "🔄 重启交易服务..."
ssh -i $KEY $SERVER << 'EOF'
cd ~/lacopro

# 检查Python语法
echo "🔍 检查Python语法..."
python3 -m py_compile src/lacopro/notifications/telegram_commands.py
python3 -m py_compile live_trading_config.py

# 重启主交易服务
echo "🔄 重启lacopro-trading服务..."
sudo systemctl restart lacopro-trading

# 等待服务启动
sleep 3

# 检查服务状态
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 检查服务状态..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
sudo systemctl status lacopro-trading --no-pager -l

# 查看最新日志
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📋 最新日志 (最近30行):"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
sudo journalctl -u lacopro-trading -n 30 --no-pager
EOF

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "🎯 新增Telegram命令（第二批）："
echo ""
echo "   📊 **查看信息**"
echo "   • /opportunities (或 /机会)  - 查看当前机会币种"
echo "   • /positions (或 /持仓)       - 查看持仓详情"
echo "   • /history [条数] (或 /历史)   - 查看交易历史"
echo ""
echo "   🚀 **交易控制**"
echo "   • /pause (或 /暂停)            - 暂停自动交易"
echo "   • /resume (或 /恢复)           - 恢复自动交易"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📊 监控命令："
echo ""
echo "   # 查看实时日志"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 'sudo journalctl -u lacopro-trading -f'"
echo ""
echo "   # 查看Telegram命令日志"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 \"sudo journalctl -u lacopro-trading -f | grep 'telegram_commands'\""
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "💡 现在可以在Telegram群组中测试新命令了！"
echo "   建议先测试: /help → /opportunities → /positions → /history"
echo ""
