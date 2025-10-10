#!/bin/bash
KEY="/Users/Apple/Downloads/cooooin.pem"
SERVER="ecs-user@8.222.49.26"
REMOTE_DIR="/home/ecs-user/lacopro"

echo "🚀 部署云雾AI新模型配置..."
echo ""
echo "📋 新增模型:"
echo "  - gpt-5-mini-2025-08-07 (默认)"
echo "  - grok-4-fast"
echo ""

# 1. 上传更新的文件
echo "📤 上传配置文件..."
scp -i $KEY src/lacopro/config/model_manager.py $SERVER:$REMOTE_DIR/src/lacopro/config/
scp -i $KEY src/lacopro/config/.env $SERVER:$REMOTE_DIR/src/lacopro/config/

# 2. 在服务器上执行
ssh -i $KEY $SERVER << 'ENDSSH'
cd /home/ecs-user/lacopro

echo "✅ 检查Python语法..."
python3 -m py_compile src/lacopro/config/model_manager.py

echo "🗑️ 删除旧的模型状态（强制使用新默认模型）..."
rm -f /home/ecs-user/.lacopro/model_state.json

echo "🔄 重启lacopro-trading服务..."
sudo systemctl restart lacopro-trading
sleep 3

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📊 服务状态"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
sudo systemctl status lacopro-trading --no-pager -l | head -20

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📋 关键日志 (查找模型信息)"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
sudo journalctl -u lacopro-trading -n 50 --no-pager | grep -E "model|llm|enhanced"

ENDSSH

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "📝 后续操作:"
echo "1. 在Telegram发送 /model_status 查看当前模型"
echo "2. 在Telegram发送 /switch_model 查看可用模型列表"
echo "3. 在Telegram发送 /trigger 测试新模型的Function Calling"
echo ""
echo "🎯 可用模型:"
echo "  - gpt-5-mini (GPT-5 Mini - 默认)"
echo "  - grok-4-fast (Grok 4 Fast)"
echo "  - doubao-1.6 (豆包1.6)"
echo "  - doubao-flash (豆包Flash)"
echo "  - deepseek-v3 (DeepSeek V3.1)"

