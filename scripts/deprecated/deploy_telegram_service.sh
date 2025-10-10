#!/bin/bash
# 一键部署Telegram命令处理器服务

set -e

echo "🚀 开始部署Telegram命令处理器服务..."

SERVER="ecs-user@8.222.49.26"
KEY="/Users/Apple/Downloads/cooooin.pem"
REMOTE_DIR="~/lacopro"

# 上传启动脚本
echo "📤 上传启动脚本..."
scp -i $KEY start_telegram_commands.py $SERVER:$REMOTE_DIR/

# 创建systemd服务并启动
echo "🔧 配置systemd服务..."
ssh -i $KEY $SERVER << 'EOF'
cd ~/lacopro

# 给启动脚本添加执行权限
chmod +x start_telegram_commands.py

# 创建systemd服务
sudo tee /etc/systemd/system/lacopro-telegram.service > /dev/null << 'SERVICEEOF'
[Unit]
Description=LacoPro Telegram Command Handler
After=network.target lacopro-trading.service

[Service]
Type=simple
User=ecs-user
WorkingDirectory=/home/ecs-user/lacopro
Environment="PYTHONPATH=/home/ecs-user/lacopro"
ExecStart=/usr/bin/python3 /home/ecs-user/lacopro/start_telegram_commands.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
SERVICEEOF

# 重载systemd配置
echo "🔄 重载systemd配置..."
sudo systemctl daemon-reload

# 启用开机自启
echo "✅ 启用开机自启..."
sudo systemctl enable lacopro-telegram

# 启动服务
echo "🚀 启动Telegram命令处理器..."
sudo systemctl start lacopro-telegram

# 等待服务启动
sleep 2

# 检查服务状态
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📊 服务状态:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
sudo systemctl status lacopro-telegram --no-pager -l

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📋 最新日志 (最近20行):"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
sudo journalctl -u lacopro-telegram -n 20 --no-pager
EOF

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 部署完成！"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "🔧 可用的Telegram命令："
echo "   /switch_model           - 查看可用模型列表"
echo "   /switch_model doubao-flash  - 切换到Flash模型"
echo "   /switch_model deepseek-v3   - 切换到DeepSeek V3"
echo "   /model_status (或 /ms)  - 查看当前模型状态"
echo "   /help                   - 查看帮助信息"
echo ""
echo "📊 监控命令："
echo "   # 查看Telegram服务日志"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 'sudo journalctl -u lacopro-telegram -f'"
echo ""
echo "   # 查看模型切换日志"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 \"sudo journalctl -u lacopro-trading -f | grep -E 'model_manager|using_dynamic_model'\""
echo ""
echo "   # 查看模型状态文件"
echo "   ssh -i /Users/Apple/Downloads/cooooin.pem ecs-user@8.222.49.26 'cat ~/.lacopro/model_state.json'"
echo ""
echo "💡 现在可以在Telegram群组中发送 /help 测试功能了！"
echo ""
