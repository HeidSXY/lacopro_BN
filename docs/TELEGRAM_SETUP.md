# Telegram Bot 配置

## 快速配置

### 1. 环境变量
```bash
# 生产环境 (已配置)
TELEGRAM_BOT_TOKEN=***REDACTED_TOKEN***
TELEGRAM_CHAT_ID=-4830588952  # LACO_repo 群组
```

### 2. BotFather 命令配置

在 Telegram 中找到 [@BotFather](https://t.me/BotFather)，发送以下内容：

```
/setcommands
```

选择你的bot，然后粘贴以下命令列表：

```
status - 系统状态总览
portfolio - 账户详情和持仓
positions - 持仓详细信息
opportunities - 当前机会币种
history - 交易历史记录
trigger - 手动触发交易流程
pause - 完全暂停系统
resume - 恢复正常交易
switch_model - 切换LLM模型
model_status - 当前模型状态
```

### 3. 测试

在你的Telegram群组中发送 `/help` 测试是否正常工作。

## 故障排查

```bash
# 查看Telegram日志
sudo journalctl -u lacopro-trading -f | grep 'telegram_commands'

# 测试Bot连接
curl -s https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getMe
```

---

**注意**: 系统已在生产环境部署，环境变量已配置，直接在BotFather配置命令即可使用。
