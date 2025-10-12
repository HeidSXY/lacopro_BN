# Laco聊天机器人系统 - 完整使用文档

## 📖 概述

Laco是一个**完全独立**的AI聊天机器人系统，与投资Agent并行运行。即使Laco崩溃，也不会影响交易系统的正常运作。

### 核心特性

- ✅ **完全独立**: 故障隔离，不影响投资系统
- ✅ **智能对话**: 基于云雾AI nano模型的自然对话
- ✅ **只读访问**: 可查询投资系统状态，但无法执行交易
- ✅ **智能激活**: @Laco激活60秒倒计时，期间自动响应
- ✅ **两段式回复**: 快速响应 + 详细回答
- ✅ **多轮对话**: 支持10+轮持续对话
- ✅ **批量处理**: 300ms窗口内的消息批量处理
- ✅ **上下文管理**: 智能上下文管理，控制在3K tokens内

### Laco的人设

Laco是一个30岁左右的币圈老炮儿，程序员出身：

- **经历**: 17年入场，赚过几百万U，也爆仓过百万U
- **风格**: 口语化、接地气，不装逼，不说教
- **原则**:
  - 只回答问题，不帮用户操作系统（让他们用/命令）
  - 需要查数据时先说"等我看看"
  - 不懂就说不懂，不瞎编
  - 聊天自然，不问"还有什么问题吗"

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                    TelegramCommandHandler                    │
│  (处理所有Telegram消息，路由命令和聊天消息)                     │
└─────────────┬───────────────────────────────────────────────┘
              │
              ├─ 命令消息 (/) → 原有命令处理逻辑
              │
              └─ 聊天消息 → Laco系统
                    │
       ┌────────────┼────────────┐
       │            │            │
┌──────▼──────┐ ┌──▼───────┐ ┌─▼────────────┐
│ SessionMgr  │ │  Batcher  │ │  LacoAgent   │
│ (会话管理)   │ │ (批处理)   │ │ (核心Agent)   │
└─────────────┘ └───────────┘ └──────────────┘
                                      │
                    ┌─────────────────┼─────────────────┐
                    │                 │                 │
              ┌─────▼─────┐    ┌─────▼──────┐   ┌─────▼─────┐
              │  Context  │    │ NanoClient │   │  Tools    │
              │ (上下文)   │    │ (AI模型)    │   │ (只读)     │
              └───────────┘    └────────────┘   └───────────┘
```

### 组件说明

#### 1. SessionManager (会话管理器)
- **功能**: 管理会话激活状态和60秒倒计时
- **状态**: IDLE (闲置), ACTIVE (激活), COOLING_DOWN (倒计时中)
- **触发**: @Laco激活，Laco每次回复重置倒计时
- **文件**: `session_manager.py`

#### 2. MessageBatcher (消息批处理器)
- **功能**: 将短时间内的多条消息批量处理
- **窗口**: 300ms (可配置)
- **目的**: 减少AI调用次数，降低成本
- **文件**: `message_batcher.py`

#### 3. LacoAgent (核心Agent)
- **功能**: 对话协调、工具调用、回复生成
- **能力**:
  - 智能回复判断 (should_respond_to_messages)
  - 两段式回复 (快速响应 + 详细回答)
  - 工具调用和结果摘要
  - 对话结束检测
- **文件**: `agent.py`

#### 4. ConversationContext (对话上下文)
- **功能**: 管理对话历史和上下文
- **窗口**:
  - 对话历史: 最近8轮
  - 群聊上下文: 最近5条
  - 工具结果: 只保留当前摘要
- **控制**: 总上下文 < 3000 tokens
- **文件**: `conversation_context.py`

#### 5. NanoClient (Nano模型客户端)
- **功能**: 封装云雾AI nano模型调用
- **模型**: gpt-5-nano-2025-08-07
- **成本**: 每次 < 0.001元
- **速度**: < 1秒响应
- **文件**: `nano_client.py`

#### 6. ReadOnlyTools (只读工具)
- **功能**: 安全地查询投资系统状态
- **工具**:
  - PortfolioTool: 查询账户信息
  - MarketDataTool: 查询市场数据
- **限制**: 只读，无法执行交易
- **文件**: `readonly_tools.py`

## 🚀 快速开始

### 1. 初始化LacoAgent

```python
from lacopro.laco_chatbot.agent import LacoAgent
from lacopro.config.settings import get_settings
from lacopro.memory.store import Database

# 初始化数据库和配置
settings = get_settings()
database = Database(settings.database_url)

# 创建LacoAgent实例
laco_agent = LacoAgent(
    settings=settings,
    database=database,
    # nano_client 会自动创建
)
```

### 2. 集成到Telegram Bot

```python
from lacopro.notifications.telegram_commands import TelegramCommandHandler

# 创建TelegramCommandHandler，传入LacoAgent
handler = TelegramCommandHandler(
    token=settings.telegram_bot_token,
    chat_id=settings.telegram_chat_id,
    laco_agent=laco_agent,  # ← 传入LacoAgent实例
    bot_username="laco",    # ← Bot的用户名，用于检测@
    # ... 其他参数
)

# 启动Bot
await handler.start()
```

### 3. 使用场景示例

#### 场景1: 用户@Laco查询账户
```
用户: @laco 现在账户情况怎么样？
Laco: 等我查一下
Laco: 现在账户总权益是 $10,234.56 USDT，可用资金 $8,123.45，
      持仓2个：BTCUSDT 和 ETHUSDT。看起来还不错，有盈利。
```

**处理流程**:
1. @检测 → SessionManager.activate() (激活60秒倒计时)
2. 消息添加到MessageBatcher
3. 300ms后批量处理
4. LacoAgent检测到需要工具
5. 发送快速响应 ("等我查一下")
6. 异步调用PortfolioTool
7. 生成详细回复
8. 重置倒计时 (又60秒)

#### 场景2: 倒计时内继续对话
```
用户: BTC现在价格多少？
Laco: 稍等哈
Laco: BTC现在 $65,432.10，24h涨了 +2.34%。这波还行，
      反弹力度不错。
```

**处理流程**:
1. 会话仍在激活状态 (倒计时内)
2. 不需要@也会自动响应
3. 同样的两段式回复流程
4. 倒计时重置

#### 场景3: 简单对话（无需工具）
```
用户: @laco 你好
Laco: 嗨，有啥事？
```

**处理流程**:
1. @检测激活会话
2. 未检测到工具需求
3. 直接生成回复（不需要两段式）

#### 场景4: 对话结束
```
用户: 好的，谢谢
Laco: 不客气，有问题随时找我
```

**处理流程**:
1. ConversationEnder检测到结束语
2. 生成预设的告别回复
3. 会话继续保持激活（倒计时继续）
4. 60秒后自动deactivate

## ⚙️ 配置选项

### 环境变量配置

在`.env`文件中添加：

```bash
# 云雾AI Nano模型配置
YUNWU_NANO_API_KEY=your_api_key_here
YUNWU_API_BASE=https://api.yunwuai.com
YUNWU_NANO_DEFAULT_MODEL=gpt-5-nano-2025-08-07
```

### LacoAgent配置参数

```python
laco_agent = LacoAgent(
    settings=settings,          # Settings对象
    database=database,          # Database对象
    nano_client=None,          # 可选：自定义NanoClient
)
```

### SessionManager配置

```python
session_manager = SessionManager(
    countdown_duration=60  # 倒计时秒数，默认60秒
)
```

### MessageBatcher配置

```python
message_batcher = MessageBatcher(
    batch_delay=0.3,          # 批处理窗口（秒），默认300ms
    max_batch_size=10,        # 最大批处理消息数
    callback=handle_batch     # 批处理回调函数
)
```

### ConversationContext配置

```python
context = ConversationContext(
    chat_id=chat_id,
    max_conversation_turns=8,  # 对话历史最大轮数
    max_group_context=5,       # 群聊上下文最大条数
)
```

## 📝 API参考

### LacoAgent

#### `should_respond_to_messages(messages: List[Message]) -> bool`
判断是否应该回复这批消息。

**参数**:
- `messages`: 消息列表

**返回**: True表示应该回复

**示例**:
```python
messages = [Message(...), Message(...)]
should_respond = await laco_agent.should_respond_to_messages(messages)
```

#### `handle_messages(messages: List[Message], telegram_send_callback: Callable) -> List[str]`
处理一批消息，返回Laco的回复。

**参数**:
- `messages`: 消息列表
- `telegram_send_callback`: Telegram发送消息的回调函数

**返回**: Laco的回复列表

**示例**:
```python
responses = await laco_agent.handle_messages(
    messages=messages,
    telegram_send_callback=send_message,
)
```

### SessionManager

#### `activate(chat_id: int) -> None`
激活会话，启动60秒倒计时。

#### `reset_countdown(chat_id: int) -> None`
重置倒计时（Laco回复时调用）。

#### `deactivate(chat_id: int) -> None`
手动停用会话。

#### `get_session(chat_id: int) -> Session`
获取会话对象。

### MessageBatcher

#### `add_message(message: Message) -> None`
添加消息到批处理器。

#### `flush() -> None`
立即刷新批处理（手动触发）。

## 🧪 测试

### 单元测试示例

创建 `tests/laco_chatbot/test_agent.py`:

```python
import pytest
from lacopro.laco_chatbot.agent import LacoAgent
from lacopro.laco_chatbot.message_batcher import Message

@pytest.mark.asyncio
async def test_laco_handles_mention():
    """测试Laco处理@消息"""
    agent = LacoAgent(settings=test_settings, database=test_db)

    messages = [
        Message(
            message_id=1,
            chat_id=123,
            user_id=456,
            username="alice",
            text="@laco 你好",
            is_mention=True,
        )
    ]

    responses = await agent.handle_messages(messages)
    assert len(responses) > 0
    assert responses[0]  # 有回复内容
```

### 集成测试

```python
@pytest.mark.asyncio
async def test_full_conversation_flow():
    """测试完整对话流程"""
    # 1. 初始化
    agent = LacoAgent(...)
    session_manager = SessionManager()

    # 2. 激活会话
    await session_manager.activate(chat_id=123)

    # 3. 发送消息
    messages = [Message(...)]
    responses = await agent.handle_messages(messages)

    # 4. 验证
    assert session_manager.get_session(123).state == SessionState.ACTIVE
    assert len(responses) > 0
```

## 🔧 故障排查

### 问题1: Laco不响应消息

**可能原因**:
- LacoAgent未正确初始化
- Bot username配置错误
- @检测逻辑问题

**解决方案**:
```python
# 检查LacoAgent是否传入
assert handler.laco_agent is not None

# 检查bot_username
assert handler.bot_username == "laco"  # 或实际的bot用户名

# 检查日志
logger.info(f"Is mention: {handler._is_mention(message)}")
```

### 问题2: 会话倒计时不工作

**可能原因**:
- SessionManager未调用reset_countdown
- 倒计时任务被取消

**解决方案**:
```python
# 确保Laco回复后重置倒计时
if responses:
    await session_manager.reset_countdown(chat_id)

# 检查会话状态
session = session_manager.get_session(chat_id)
logger.info(f"Session state: {session.state}")
```

### 问题3: 上下文溢出

**可能原因**:
- 对话轮次过多
- 工具结果未清除

**解决方案**:
```python
# 检查上下文统计
stats = context.get_stats()
logger.info(f"Context stats: {stats}")

# 手动清除工具摘要
context.clear_tool_summary()

# 或完全清空上下文
context.clear()
```

### 问题4: nano模型调用失败

**可能原因**:
- API密钥错误
- 网络问题
- 模型服务不可用

**解决方案**:
```python
# 检查配置
assert settings.yunwu_nano_api_key
assert settings.yunwu_api_base

# 测试连接
try:
    response = await nano_client.quick_ask("测试", max_tokens=10)
    logger.info(f"Nano test response: {response}")
except Exception as e:
    logger.error(f"Nano client error: {e}")
```

## 📊 性能和成本

### 预期指标

- **响应延迟**:
  - 简单对话: < 1秒
  - 需要工具调用: < 3秒
- **成本**:
  - 每次对话: < 0.001元
  - 每天100次对话: < 0.1元
- **Token使用**:
  - 上下文: < 3000 tokens
  - 每次请求: < 500 tokens

### 优化建议

1. **批处理窗口**: 根据群活跃度调整 (300-500ms)
2. **上下文长度**: 根据对话复杂度调整 (6-10轮)
3. **倒计时时长**: 根据使用习惯调整 (30-120秒)

## 🔒 安全考虑

### 已实现的安全措施

1. **只读工具**: PortfolioTool和MarketDataTool只能查询，不能执行交易
2. **异常隔离**: Laco的异常不会影响投资系统
3. **API密钥保护**: 从环境变量读取，不写入代码
4. **日志脱敏**: 不记录敏感信息

### 建议的额外措施

1. **速率限制**: 限制每个用户的消息频率
2. **内容过滤**: 过滤敏感或恶意消息
3. **权限验证**: 只允许特定用户使用

## 📦 部署

### 生产环境集成

在主应用中初始化Laco:

```python
# main.py

from lacopro.laco_chatbot.agent import LacoAgent

async def main():
    # ... 其他初始化 ...

    # 初始化LacoAgent
    laco_agent = LacoAgent(
        settings=settings,
        database=database,
    )

    # 集成到TelegramCommandHandler
    telegram_handler = TelegramCommandHandler(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
        laco_agent=laco_agent,
        bot_username="laco",
        # ... 其他参数 ...
    )

    # 启动
    await telegram_handler.start()
```

### 监控和日志

关键日志事件:
- `laco_agent.initialized`: Agent初始化
- `laco_agent.messages_handled`: 消息处理完成
- `telegram_commands.session_activated`: 会话激活
- `telegram_commands.laco_responded`: Laco回复
- `conversation_context.prompt_built`: 上下文构建

## 🤝 贡献

如需扩展Laco功能:

1. 添加新工具: 在`readonly_tools.py`中创建新的只读工具类
2. 修改人设: 编辑`laco_personality.py`
3. 调整对话逻辑: 修改`agent.py`中的`handle_messages`方法
4. 优化上下文: 调整`conversation_context.py`中的窗口大小

## 📚 相关文档

- [投资系统文档](../../README.md)
- [Telegram Bot配置](../notifications/README.md)
- [AI模型服务](../../ai-model-service/README.md)

---

**版本**: v1.0.0
**最后更新**: 2025-01-27
**作者**: LacoPro AI Team
