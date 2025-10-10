#!/bin/bash
# 完整功能部署脚本 - Pause/Resume + 所有Telegram命令

set -e

echo "🚀 开始部署完整功能..."

SERVER="ecs-user@8.222.49.26"
KEY="/Users/Apple/Downloads/cooooin.pem"
REMOTE_DIR="~/lacopro"

# 上传所有修改的文件
echo "📤 上传修改的文件..."
echo "  - trading_state.py (新增)"
echo "  - scheduler.py (pause功能集成)"
echo "  - telegram_commands.py (完整命令)"
echo "  - live_trading_config.py (配置更新)"

scp -i $KEY src/lacopro/agent/trading_state.py $SERVER:$REMOTE_DIR/src/lacopro/agent/
scp -i $KEY src/lacopro/services/scheduler.py $SERVER:$REMOTE_DIR/src/lacopro/services/
scp -i $KEY src/lacopro/notifications/telegram_commands.py $SERVER:$REMOTE_DIR/src/lacopro/notifications/
scp -i $KEY live_trading_config.py $SERVER:$REMOTE_DIR/

# 重启服务
echo "🔄 重启交易服务..."
ssh -i $KEY $SERVER << 'EOF'
cd ~/lacopro

# 检查Python语法
echo "🔍 检查Python语法..."
python3 -m py_compile src/lacopro/agent/trading_state.py
python3 -m py_compile src/lacopro/services/scheduler.py
python3 -m py_compile src/lacopro/notifications/telegram_commands.py
python3 -m py_compile live_trading_config.py

echo "✅ 语法检查通过"

# 重启主交易服务
echo "🔄 重启lacopro-trading服务..."
sudo systemctl restart lacopro-trading

# 等待服务启动
sleep 3

# 检查服务状态
echo ""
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
echo "🎯 完整Telegram命令列表："
echo ""
echo "   📊 **查看状态**"
echo "   • /status           - 系统状态总览"
echo "   • /portfolio        - 账户详情和持仓"
echo "   • /positions        - 持仓详细信息"
echo "   • /opportunities    - 当前机会币种"
echo "   • /history [条数]    - 交易历史记录"
echo ""
echo "   🚀 **执行操作**"
echo "   • /trigger          - 手动触发交易流程"
echo "   • /pause            - 完全暂停系统 (不触发、不推理、不交易)"
echo "   • /resume           - 恢复正常交易"
echo ""
echo "   🤖 **模型管理**"
echo "   • /switch_model     - 查看和切换LLM模型"
echo "   • /model_status     - 查看当前模型状态"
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
echo "   # 查看暂停/恢复日志"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 \"sudo journalctl -u lacopro-trading -f | grep -E 'trading_state|paused|resumed'\""
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "💡 现在可以在Telegram群组中测试所有命令了！"
echo "   建议测试顺序: /help → /status → /pause → /resume → /trigger"
echo ""
