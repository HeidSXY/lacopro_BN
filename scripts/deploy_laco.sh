#!/bin/bash
# LacoPro + Laco 部署脚本

set -e  # 遇到错误立即退出

echo "================================"
echo "🚀 LacoPro + Laco 部署脚本"
echo "================================"

# 服务器配置
SERVER="8.222.49.26"
USER="ecs-user"
SSH_KEY="/Users/Apple/Downloads/cooooin.pem"
REMOTE_DIR="/home/ecs-user/lacopro"
LOCAL_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo ""
echo "📦 步骤1: 同步代码到服务器"
echo "----------------------------"
rsync -avz --delete \
    -e "ssh -i $SSH_KEY" \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.pytest_cache' \
    --exclude='.venv' \
    --exclude='data/' \
    --exclude='logs/' \
    --exclude='lacopro.db' \
    --exclude='lacopro.log' \
    "$LOCAL_DIR/" "$USER@$SERVER:$REMOTE_DIR/"

echo "✅ 代码同步完成"

echo ""
echo "🔧 步骤2: 服务器环境检查和依赖安装"
echo "----------------------------"
ssh -i "$SSH_KEY" "$USER@$SERVER" << 'ENDSSH'
cd /home/ecs-user/lacopro

# 检查Python版本
echo "检查Python版本..."
python3 --version

# 检查并安装依赖
echo "安装Python依赖..."
pip3 install -e . --quiet || echo "⚠️  依赖安装可能有警告，但继续执行"

echo "✅ 环境准备完成"
ENDSSH

echo ""
echo "📝 步骤3: 检查环境变量配置"
echo "----------------------------"
ssh -i "$SSH_KEY" "$USER@$SERVER" << 'ENDSSH'
cd /home/ecs-user/lacopro

if [ ! -f .env ]; then
    echo "❌ 错误：.env文件不存在！"
    echo "请先创建.env文件并配置以下变量："
    echo "  - YUNWU_NANO_API_KEY"
    echo "  - YUNWU_API_BASE"
    echo "  - YUNWU_NANO_DEFAULT_MODEL"
    echo "  - TELEGRAM_BOT_TOKEN"
    echo "  - TELEGRAM_CHAT_ID"
    exit 1
fi

# 检查关键配置
echo "检查关键环境变量..."
if grep -q "YUNWU_NANO_API_KEY" .env && \
   grep -q "TELEGRAM_BOT_TOKEN" .env; then
    echo "✅ 环境变量配置完整"
else
    echo "⚠️  警告：部分环境变量可能缺失"
    echo "请确保.env包含所有必要配置"
fi
ENDSSH

echo ""
echo "🛠️  步骤4: 创建systemd服务"
echo "----------------------------"
ssh -i "$SSH_KEY" "$USER@$SERVER" << 'ENDSSH'
# 创建systemd服务文件
sudo bash -c 'cat > /etc/systemd/system/lacopro-with-laco.service << '\''EOF'\''
[Unit]
Description=LacoPro AI Trading System with Laco Chatbot
After=network.target

[Service]
Type=simple
User=ecs-user
WorkingDirectory=/home/ecs-user/lacopro
Environment="PYTHONPATH=/home/ecs-user/lacopro/src"
ExecStart=/usr/bin/python3 /home/ecs-user/lacopro/scripts/start_with_laco.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF'

# 重新加载systemd
sudo systemctl daemon-reload

echo "✅ systemd服务创建完成"
ENDSSH

echo ""
echo "🔄 步骤5: 重启服务"
echo "----------------------------"
ssh -i "$SSH_KEY" "$USER@$SERVER" << 'ENDSSH'
# 停止旧服务（如果存在）
sudo systemctl stop lacopro-with-laco 2>/dev/null || true

# 启动新服务
sudo systemctl start lacopro-with-laco

# 启用开机自启
sudo systemctl enable lacopro-with-laco

echo "✅ 服务已启动"
ENDSSH

echo ""
echo "📊 步骤6: 检查服务状态"
echo "----------------------------"
ssh -i "$SSH_KEY" "$USER@$SERVER" << 'ENDSSH'
# 等待服务启动
sleep 3

# 检查服务状态
sudo systemctl status lacopro-with-laco --no-pager || true

echo ""
echo "📝 查看最近日志:"
sudo journalctl -u lacopro-with-laco -n 20 --no-pager
ENDSSH

echo ""
echo "================================"
echo "✅ 部署完成！"
echo "================================"
echo ""
echo "📋 后续操作："
echo "  1. 在Telegram发送消息测试Laco"
echo "  2. @laco 激活聊天机器人"
echo "  3. 查看日志："
echo "     ssh $USER@$SERVER"
echo "     journalctl -u lacopro-with-laco -f"
echo ""
echo "🔧 管理命令："
echo "  启动: systemctl start lacopro-with-laco"
echo "  停止: systemctl stop lacopro-with-laco"
echo "  重启: systemctl restart lacopro-with-laco"
echo "  状态: systemctl status lacopro-with-laco"
echo "  日志: journalctl -u lacopro-with-laco -f"
echo ""
