# Laco聊天机器人 - 部署指南

## 📋 部署前准备

### 1. 检查环境变量配置

在服务器的 `/opt/lacopro/.env` 文件中，确保有以下配置：

```bash
# Nano模型配置 (Laco聊天机器人需要)
YUNWU_NANO_API_KEY=your_nano_api_key_here
YUNWU_API_BASE=https://api.yunwuai.com
YUNWU_NANO_DEFAULT_MODEL=gpt-5-nano-2025-08-07

# Telegram配置
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id

# 其他配置...
```

**检查方法**：
```bash
ssh root@8.222.49.26
cd /opt/lacopro
cat .env | grep -E "YUNWU_NANO|TELEGRAM"
```

如果缺少配置，请添加到`.env`文件。

---

## 🚀 方式1: 自动部署（推荐）

### 执行部署脚本

在本地项目目录执行：

```bash
cd /Users/Apple/Documents/Cur/jul/LacoBN/lacopro
./scripts/deploy_laco.sh
```

脚本会自动完成：
1. ✅ 同步代码到服务器
2. ✅ 安装依赖
3. ✅ 检查环境变量
4. ✅ 创建systemd服务
5. ✅ 启动服务
6. ✅ 显示状态和日志

---

## 🛠️ 方式2: 手动部署

### 步骤1: 同步代码

```bash
# 本地执行
cd /Users/Apple/Documents/Cur/jul/LacoBN/lacopro

rsync -avz --delete \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.venv' \
    . root@8.222.49.26:/opt/lacopro/
```

### 步骤2: 服务器安装依赖

```bash
# SSH到服务器
ssh root@8.222.49.26

# 进入目录
cd /opt/lacopro

# 安装依赖
pip3 install -e .
```

### 步骤3: 检查环境变量

```bash
# 检查.env文件
cat .env | grep -E "YUNWU_NANO|TELEGRAM"

# 如果缺少，编辑添加
nano .env
```

### 步骤4: 创建systemd服务

```bash
# 创建服务文件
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

# 重新加载systemd
systemctl daemon-reload
```

### 步骤5: 启动服务

```bash
# 停止旧服务（如果有）
systemctl stop lacopro-with-laco 2>/dev/null || true

# 启动新服务
systemctl start lacopro-with-laco

# 启用开机自启
systemctl enable lacopro-with-laco

# 检查状态
systemctl status lacopro-with-laco
```

### 步骤6: 查看日志

```bash
# 实时日志
journalctl -u lacopro-with-laco -f

# 最近100条日志
journalctl -u lacopro-with-laco -n 100
```

---

## 🧪 测试Laco聊天机器人

### 1. 在Telegram发送消息

```
@laco 你好
```

**预期反应**：
- ✅ Laco回复："嗨，有啥事？"
- ✅ 会话激活（60秒倒计时开始）

### 2. 测试工具调用

```
@laco 现在账户情况怎么样？
```

**预期反应**：
- ✅ 快速响应："等我查一下"
- ✅ 详细回复：账户信息摘要

### 3. 测试倒计时

在激活状态下（@laco后60秒内）：

```
BTC现在价格多少？
```

**预期反应**：
- ✅ 自动响应（不需要@）
- ✅ 倒计时重置

### 4. 测试对话结束

```
好的，谢谢
```

**预期反应**：
- ✅ 告别回复："不客气，有问题随时找我"

---

## 📊 监控和管理

### 查看系统状态

```bash
# 服务状态
systemctl status lacopro-with-laco

# 实时日志
journalctl -u lacopro-with-laco -f

# 查看初始化日志
journalctl -u lacopro-with-laco | grep -E "initialized|started"

# 查看Laco相关日志
journalctl -u lacopro-with-laco | grep "laco"
```

### 管理命令

```bash
# 启动服务
systemctl start lacopro-with-laco

# 停止服务
systemctl stop lacopro-with-laco

# 重启服务
systemctl restart lacopro-with-laco

# 查看状态
systemctl status lacopro-with-laco

# 禁用自启动
systemctl disable lacopro-with-laco

# 启用自启动
systemctl enable lacopro-with-laco
```

---

## 🐛 故障排查

### 问题1: 服务启动失败

**检查日志**：
```bash
journalctl -u lacopro-with-laco -n 50
```

**常见原因**：
- 环境变量缺失 → 检查`.env`文件
- 依赖未安装 → 执行`pip3 install -e .`
- 端口冲突 → 检查是否有其他服务占用

### 问题2: Laco不响应

**检查LacoAgent初始化**：
```bash
journalctl -u lacopro-with-laco | grep "laco_agent.initialized"
```

**应该看到**：
```
laco_agent.initialized status=ready
```

**如果没有**：
- 检查YUNWU_NANO_API_KEY是否配置
- 检查网络连接
- 查看完整错误日志

### 问题3: @检测不工作

**检查bot_username配置**：
```bash
journalctl -u lacopro-with-laco | grep "bot_username"
```

**确认**：
- bot_username应该是"laco"或实际Bot的用户名
- Telegram中@的是正确的Bot

### 问题4: 工具调用失败

**检查PortfolioTool和MarketDataTool**：
```bash
journalctl -u lacopro-with-laco | grep -E "portfolio|market_data"
```

**如果有错误**：
- 检查数据库连接
- 检查币安API配置
- 查看完整错误堆栈

---

## 📈 性能监控

### 关键指标

```bash
# Laco响应次数
journalctl -u lacopro-with-laco | grep "laco_agent.messages_handled" | wc -l

# 会话激活次数
journalctl -u lacopro-with-laco | grep "session_activated" | wc -l

# AI调用次数
journalctl -u lacopro-with-laco | grep "nano_client.chat_success" | wc -l

# 工具调用次数
journalctl -u lacopro-with-laco | grep "tool_called" | wc -l
```

### 预期性能

- **响应延迟**: 简单对话 < 1秒，工具调用 < 3秒
- **成本**: 每次对话 < 0.001元
- **成功率**: > 98%

---

## 🔄 更新部署

当代码有更新时：

```bash
# 方式1: 使用部署脚本（推荐）
./scripts/deploy_laco.sh

# 方式2: 手动更新
rsync -avz . root@8.222.49.26:/opt/lacopro/
ssh root@8.222.49.26 "systemctl restart lacopro-with-laco"
```

---

## 📝 日志示例

### 正常启动日志

```
system.initializing
initializing.database
initializing.event_queue
initializing.tools
initializing.laco_agent
laco_agent.initialized status=ready
initializing.orchestrator
initializing.telegram_bot
system.initialized components=['database', 'event_queue', ..., 'laco_agent ✨', ...]
system.starting
starting.telegram_bot
telegram_commands.polling_started
system.started status=running features=['投资Agent', 'Telegram命令', 'Laco聊天机器人 ✨']
```

### 对话日志示例

```
telegram_commands.session_activated chat_id=123456 message_preview="@laco 你好"
laco_agent.messages_handled chat_id=123456 message_count=1 response_count=1 used_tools=False
```

### 工具调用日志示例

```
laco_agent.tool_needed_keyword keyword="账户"
laco_agent.tool_called tool="portfolio"
readonly_portfolio_tool.get_summary_success
laco_agent.messages_handled chat_id=123456 response_count=2 used_tools=True
```

---

## 🎯 部署清单

部署前检查：
- [ ] 代码已同步到服务器
- [ ] .env文件配置完整
- [ ] 依赖已安装
- [ ] systemd服务已创建
- [ ] 服务已启动
- [ ] 日志显示正常
- [ ] Telegram测试通过

---

**部署完成！** 🎉

如有问题，请查看日志或联系技术支持。
