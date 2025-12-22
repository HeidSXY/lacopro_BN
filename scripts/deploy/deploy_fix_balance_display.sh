#!/bin/bash
# 修复余额显示 - 显示所有币种及USDT等值

SERVER="ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26"

echo "🚀 修复余额显示问题"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

echo ""
echo "📤 1. 上传修复后的文件..."
scp -i /Users/Apple/Downloads/cooooin.pem \
    src/lacopro/notifications/telegram_commands.py \
    ecs-user@8.222.49.26:/home/ecs-user/lacopro/src/lacopro/notifications/

echo ""
echo "🔄 2. 重启服务（确保单实例）..."
$SERVER << 'REMOTE'
# 杀掉所有进程
pkill -9 -f live_trading_config.py
sleep 3

# 启动新进程
cd /home/ecs-user/lacopro
nohup python3 -u live_trading_config.py > lacopro.log 2>&1 &

# 等待启动
sleep 5

# 验证
COUNT=$(ps aux | grep live_trading_config.py | grep -v grep | wc -l)
if [ "$COUNT" -eq 1 ]; then
    echo "✅ 成功启动单个进程"
else
    echo "⚠️ 进程数量: $COUNT"
fi
ps aux | grep live_trading_config.py | grep -v grep
REMOTE

echo ""
echo "📋 3. 查看最新日志..."
$SERVER "tail -20 /home/ecs-user/lacopro/lacopro.log"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
echo ""
echo "修复内容:"
echo "  • 显示所有非零余额币种（移除0.01阈值限制）"
echo "  • 自动计算并显示每个币种的USDT等值"
echo "  • 显示现货账户总值（所有币种USDT等值之和）"
echo "  • 清晰显示BTC等小数位币种"
echo ""
echo "测试步骤:"
echo "  1. 在LACO_repo群组发送 /portfolio@laco_aibot"
echo "  2. 应该能看到所有币种（包括BTC）及其USDT等值"
echo "  3. 现货总值应该等于所有币种的USDT等值之和"
echo ""
