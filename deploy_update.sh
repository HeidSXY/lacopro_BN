#!/bin/bash
# 快速部署更新脚本

if [ -z "$1" ]; then
    echo "用法: ./deploy_update.sh <文件路径>"
    echo "示例: ./deploy_update.sh src/lacopro/notifications/telegram_commands.py"
    exit 1
fi

FILE_PATH="$1"
SERVER="ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26"

echo "🚀 部署更新: $FILE_PATH"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

echo ""
echo "📤 上传文件..."
scp -i /Users/Apple/Downloads/cooooin.pem \
    "$FILE_PATH" \
    "ecs-user@8.222.49.26:/home/ecs-user/lacopro/$FILE_PATH"

if [ $? -ne 0 ]; then
    echo "❌ 上传失败！"
    exit 1
fi

echo ""
echo "🔄 重启服务..."
$SERVER << 'REMOTE'
# 停止服务
sudo systemctl stop lacopro-trading.service
sleep 1

# 清理残留
pkill -9 -f live_trading_config.py 2>/dev/null || true
sleep 1

# 启动服务
sudo systemctl start lacopro-trading.service
sleep 3

# 检查
COUNT=$(ps aux | grep live_trading_config.py | grep -v grep | wc -l)
if [ "$COUNT" -eq 1 ]; then
    echo "✅ 服务启动成功（单实例）"
else
    echo "⚠️ 进程数量异常: $COUNT"
fi
REMOTE

echo ""
echo "📋 服务日志..."
$SERVER "sudo journalctl -u lacopro-trading.service -n 20 --no-pager | tail -15"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
