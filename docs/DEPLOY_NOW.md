# 🚀 Laco聊天机器人 - 立即部署

## 📦 准备工作已完成

✅ 所有代码已准备就绪
✅ 部署脚本已创建
✅ 文档已完成

---

## 🎯 快速部署（3步骤）

### 步骤1: 同步代码到服务器

在**本地终端**执行：

```bash
cd /Users/Apple/Documents/Cur/jul/LacoBN/lacopro

# 同步代码（排除不需要的文件）
rsync -avz --delete \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.pytest_cache' \
    --exclude='.venv' \
    --exclude='data/' \
    --exclude='logs/' \
    . root@8.222.49.26:/opt/lacopro/
```

---

### 步骤2: 配置和启动

SSH到服务器：

```bash
ssh root@8.222.49.26
```

然后执行以下命令：

```bash
# 进入目录
cd /opt/lacopro

# 检查并添加nano配置到.env（如果还没有）
echo "检查环境变量..."
if ! grep -q "YUNWU_NANO_API_KEY" .env 2>/dev/null; then
    echo "需要添加Nano配置到.env文件"
    echo ""
    echo "请在.env文件中添加以下内容："
    echo "YUNWU_NANO_API_KEY=你的API密钥"
    echo "YUNWU_API_BASE=https://api.yunwuai.com"
    echo "YUNWU_NANO_DEFAULT_MODEL=gpt-5-nano-2025-08-07"
    echo ""
    echo "编辑命令: nano .env"
    exit 1
fi

# 安装依赖
echo "安装依赖..."
pip3 install -e . --quiet

# 创建systemd服务
echo "创建systemd服务..."
cat > /etc/systemd/system/lacopro-with-laco.service << 'EOF'
[Unit]
Description=LacoPro AI Trading System with Laco Chatbot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/lacopro
Environment="PYTHONPATH=/opt/lacopro/src"
ExecStart=/usr/bin/python3 /opt/lacopro/scripts/start_with_laco.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

# 重新加载并启动
systemctl daemon-reload
systemctl stop lacopro-with-laco 2>/dev/null || true
systemctl start lacopro-with-laco
systemctl enable lacopro-with-laco

echo ""
echo "✅ 服务已启动！"
echo ""
echo "查看状态："
systemctl status lacopro-with-laco --no-pager

echo ""
echo "查看日志："
journalctl -u lacopro-with-laco -n 30 --no-pager
```

---

### 步骤3: 测试Laco

在**Telegram**中发送：

```
@laco 你好
```

**预期结果**：
- Laco回复："嗨，有啥事？"

然后测试工具调用：

```
@laco 现在账户情况怎么样？
```

**预期结果**：
- 快速回复："等我查一下"
- 详细回复：账户信息

---

## 📊 监控命令

在服务器执行：

```bash
# 查看实时日志
journalctl -u lacopro-with-laco -f

# 查看服务状态
systemctl status lacopro-with-laco

# 重启服务
systemctl restart lacopro-with-laco
```

---

## 🔍 检查关键日志

```bash
# 检查Laco是否初始化成功
journalctl -u lacopro-with-laco | grep "laco_agent.initialized"

# 应该看到:
# laco_agent.initialized status=ready

# 检查会话激活
journalctl -u lacopro-with-laco | grep "session_activated"

# 检查消息处理
journalctl -u lacopro-with-laco | grep "messages_handled"
```

---

## ⚠️ 如果遇到问题

### 问题：环境变量缺失

```bash
# 编辑.env文件
nano /opt/lacopro/.env

# 添加：
YUNWU_NANO_API_KEY=你的密钥
YUNWU_API_BASE=https://api.yunwuai.com
YUNWU_NANO_DEFAULT_MODEL=gpt-5-nano-2025-08-07

# 重启服务
systemctl restart lacopro-with-laco
```

### 问题：Laco不响应

```bash
# 查看完整错误日志
journalctl -u lacopro-with-laco -n 100

# 查看Laco相关错误
journalctl -u lacopro-with-laco | grep -i error | grep laco
```

---

## 📋 部署清单

- [ ] 代码已同步
- [ ] .env配置已添加
- [ ] 服务已启动
- [ ] 日志显示正常
- [ ] Telegram测试通过

---

## 🎉 部署完成！

现在你可以：
1. 在Telegram中@laco开始对话
2. 测试各种功能
3. 监控系统日志

如有问题，查看完整文档：
- `docs/deployment-guide.md` - 完整部署指南
- `docs/laco-code-review.md` - 代码检查报告
- `src/lacopro/laco_chatbot/README.md` - 使用文档
