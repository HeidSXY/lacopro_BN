#!/bin/bash
KEY="/Users/Apple/Downloads/cooooin.pem"
SERVER="ecs-user@8.222.49.26"
REMOTE_DIR="/home/ecs-user/lacopro"

echo "🔧 修复ToolCall属性错误..."
echo "上传修复后的文件..."

scp -i $KEY src/lacopro/agent/enhanced_llm_reasoner.py $SERVER:$REMOTE_DIR/src/lacopro/agent/

echo "重启服务..."
ssh -i $KEY $SERVER << 'ENDSSH'
cd /home/ecs-user/lacopro
echo "✅ 检查Python语法..."
python3 -m py_compile src/lacopro/agent/enhanced_llm_reasoner.py
echo "🔄 重启lacopro-trading服务..."
sudo systemctl restart lacopro-trading
sleep 3
sudo systemctl status lacopro-trading --no-pager -l
echo ""
echo "📋 最新日志:"
sudo journalctl -u lacopro-trading -n 30 --no-pager
ENDSSH

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 修复完成！"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "修复内容: tool_call.name → tool_call.function_name"
echo ""
echo "现在可以发送 /trigger 测试Function Calling是否正常"
