#!/bin/bash
# 修复账户显示和双进程问题

SERVER="ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26"

echo "🚀 修复账户显示和双进程问题"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

echo ""
echo "📤 1. 上传修复后的文件..."
scp -i /Users/Apple/Downloads/cooooin.pem \
    src/lacopro/notifications/telegram_commands.py \
    ecs-user@8.222.49.26:/home/ecs-user/lacopro/src/lacopro/notifications/

echo ""
echo "🔪 2. 杀掉所有旧进程..."
$SERVER << 'REMOTE'
# 确保彻底杀掉所有实例
pkill -9 -f live_trading_config.py
sleep 3
# 确认已清理
ps aux | grep live_trading_config.py | grep -v grep && echo "⚠️ 还有进程残留！" || echo "✅ 所有进程已清理"
REMOTE

echo ""
echo "🚀 3. 启动单个新进程..."
$SERVER << 'REMOTE'
cd /home/ecs-user/lacopro
nohup python3 live_trading_config.py > lacopro.log 2>&1 &
echo "⏳ 等待服务启动..."
sleep 5
# 检查只有一个进程
PROC_COUNT=$(ps aux | grep live_trading_config.py | grep -v grep | wc -l)
if [ "$PROC_COUNT" -eq 1 ]; then
    echo "✅ 成功启动单个进程"
    ps aux | grep live_trading_config.py | grep -v grep
else
    echo "⚠️ 进程数量异常: $PROC_COUNT"
    ps aux | grep live_trading_config.py | grep -v grep
fi
REMOTE

echo ""
echo "📋 4. 查看最新日志..."
$SERVER "tail -30 /home/ecs-user/lacopro/lacopro.log"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
echo ""
echo "修复内容:"
echo "  • 显示现货和合约账户余额明细"
echo "  • 清晰区分现货余额、合约钱包和持仓"
echo "  • 杀掉所有重复进程，确保只运行一个实例"
echo ""
echo "测试步骤:"
echo "  1. 在LACO_repo群组发送 /portfolio@laco_aibot"
echo "  2. 应该只收到一条完整的账户明细回复"
echo "  3. 能看到现货和合约账户的详细信息"
echo ""
