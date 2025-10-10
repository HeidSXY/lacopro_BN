#!/bin/bash
# 部署脚本 - 模型切换功能 (Model Switching Feature)

set -e

echo "🚀 开始部署模型切换功能..."

# 服务器配置
SERVER="ecs-user@8.222.49.26"
KEY="/Users/Apple/Downloads/cooooin.pem"
REMOTE_DIR="~/lacopro"

# 上传新增文件
echo "📤 上传新增的模型管理文件..."
scp -i $KEY src/lacopro/config/model_manager.py $SERVER:$REMOTE_DIR/src/lacopro/config/
scp -i $KEY src/lacopro/notifications/telegram_commands.py $SERVER:$REMOTE_DIR/src/lacopro/notifications/

# 上传修改的文件
echo "📤 上传修改的文件..."
scp -i $KEY src/lacopro/agent/orchestrator.py $SERVER:$REMOTE_DIR/src/lacopro/agent/
scp -i $KEY src/lacopro/agent/enhanced_llm_reasoner.py $SERVER:$REMOTE_DIR/src/lacopro/agent/

# 重启服务
echo "🔄 重启交易服务..."
ssh -i $KEY $SERVER << 'EOF'
cd ~/lacopro

# 检查Python语法
echo "🔍 检查Python语法..."
python3 -m py_compile src/lacopro/config/model_manager.py
python3 -m py_compile src/lacopro/notifications/telegram_commands.py
python3 -m py_compile src/lacopro/agent/orchestrator.py
python3 -m py_compile src/lacopro/agent/enhanced_llm_reasoner.py

# 重启服务
echo "🔄 重启lacopro-trading服务..."
sudo systemctl restart lacopro-trading

# 等待服务启动
sleep 3

# 检查服务状态
echo "✅ 检查服务状态..."
sudo systemctl status lacopro-trading --no-pager -l

# 查看最新日志
echo "📋 最新日志 (最近20行):"
sudo journalctl -u lacopro-trading -n 20 --no-pager
EOF

echo ""
echo "✅ 部署完成！"
echo ""
echo "📋 功能说明："
echo "   - 模型配置管理: model_manager.py"
echo "   - Telegram命令: telegram_commands.py"
echo "   - 动态模型切换: enhanced_llm_reasoner.py"
echo "   - 通知模板增强: orchestrator.py"
echo ""
echo "🔧 Telegram命令使用："
echo "   /switch_model           - 查看可用模型列表"
echo "   /switch_model doubao-flash  - 切换到Flash模型"
echo "   /switch_model deepseek-v3   - 切换到DeepSeek V3"
echo "   /model_status           - 查看当前模型状态"
echo "   /help                   - 查看帮助信息"
echo ""
echo "⚠️  注意: Telegram命令处理器需要手动启动或集成到orchestrator中"
echo "   下一步需要配置Telegram Bot Token和Chat ID"
echo ""
