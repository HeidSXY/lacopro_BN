#!/bin/bash
# 部署脚本 - 新增Telegram命令功能

set -e

echo "🚀 开始部署新增Telegram命令功能..."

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

# 停止旧的独立Telegram服务（如果在运行）
echo "⏹️  停止旧的Telegram独立服务..."
sudo systemctl stop lacopro-telegram 2>/dev/null || true
sudo systemctl disable lacopro-telegram 2>/dev/null || true

# 重启主交易服务（现在包含Telegram命令处理器）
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
echo "🎯 新增Telegram命令："
echo ""
echo "   📊 **查看状态**"
echo "   • /status           - 系统状态总览"
echo "   • /portfolio        - 账户详情和持仓"
echo "   • /model_status     - 当前LLM模型"
echo ""
echo "   🚀 **执行操作**"
echo "   • /trigger          - 手动触发交易流程"
echo "   • /switch_model     - 切换LLM模型"
echo ""
echo "   💡 **帮助**"
echo "   • /help             - 查看完整命令列表"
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
echo "   # 查看触发日志"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 \"sudo journalctl -u lacopro-trading -f | grep 'event.received'\""
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "💡 现在可以在Telegram群组中测试新命令了！"
echo "   建议先测试: /help → /status → /portfolio → /trigger"
echo ""
