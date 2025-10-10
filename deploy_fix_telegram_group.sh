#!/bin/bash
# 修复Telegram群组命令识别问题

SERVER="ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26"

echo "🚀 修复Telegram群组命令识别问题 (@botname后缀)"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

echo ""
echo "📤 1. 上传修复后的文件..."
scp -i /Users/Apple/Downloads/cooooin.pem \
    src/lacopro/notifications/telegram_commands.py \
    ecs-user@8.222.49.26:/home/ecs-user/lacopro/src/lacopro/notifications/

echo ""
echo "🔄 2. 重启lacopro服务..."
$SERVER << 'REMOTE'
cd /home/ecs-user/lacopro
# 杀掉旧进程
pkill -f live_trading_config.py
sleep 2
# 启动新进程
nohup python3 live_trading_config.py > lacopro.log 2>&1 &
echo "⏳ 等待服务启动..."
sleep 3
ps aux | grep -i "live_trading_config.py" | grep -v grep
REMOTE

echo ""
echo "📋 3. 查看最新日志..."
$SERVER "tail -30 /home/ecs-user/lacopro/lacopro.log"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
echo ""
echo "修复内容:"
echo "  • 支持群组命令格式: /status@laco_aibot"
echo "  • 自动去除@botname后缀进行命令匹配"
echo ""
echo "测试步骤:"
echo "  1. 在LACO_repo群组发送 /status@laco_aibot"
echo "  2. 应该能看到系统状态回复"
echo ""
