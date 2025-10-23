# 架构记录

## 2025-10-15 — A股智能分析架构（无真实交易）
- 目标：保留事件驱动与 LLM 推理核心，输出基于 Tushare 数据的交易信号与研究洞察，不直接下单。
- 数据层：`AshareMarketDataTool` 通过 Tushare 获取分钟/日线、涨跌停价、停牌状态、行业/北向资金等指标，采用本地缓存与交易日历。
- 上下文：`ContextBuilder` 聚合行情、模拟组合、记忆系统，并区分盘前/盘中/盘后三大事件视图。
- 推理层：`EnhancedLLMReasoner` 使用中文 Prompt + Function Calling 工具（限价、行业轮动、北向资金等），生成 BUY/SELL/HOLD 信号与执行条件。
- 信号记录：`SignalRecorder` 替代真实 `TradingTool`，记录建议及生效条件，维护模拟组合，供复盘与通知。
- 监控通知：`RiskService` 转型为信号监控（涨跌停、信号冲突、行业集中度），通过 Telegram/企业协作工具推送提示。
- 调度：`SchedulerService` 按交易日历驱动盘前计划、盘中更新、盘后复盘，非交易日自动休眠。


## 2025-08-04 — 初始架构要点
- 单体 Python 项目，事件驱动 Orchestrator 负责统一调度。
- 工具层划分：MarketData、Research、Portfolio、Trading、Risk、Notifier、Storage。
- PortfolioTool 负责持仓/盈亏同步，并触发风险类自动事件。
- 事件来源三类：ManualCommand、ScheduledTick、AutoSignal（行情&风险监听器）。
- 采用 `asyncio` + `apscheduler` 管理调度，优先队列处理事件优先级。

### MarketDataTool / Portfolio 实盘接入规划
- **MarketDataTool**：
  - REST：优先使用币安 REST `/api/v3/klines`, `/api/v3/ticker/24hr`，通过 `httpx.AsyncClient` + `tenacity` 重试。
  - WebSocket：后续扩展至 `wss://stream.binance.com:9443/ws` 获取实时行情；初始阶段以 REST + 缓存实现。
  - 缓存策略：`duckdb` 或 `sqlite` 本地缓存最新 N 根 K 线，避免重复请求；通过 `apscheduler` 定时刷新批量数据。

- **PortfolioTool**：
  - REST：接入 `/api/v3/account`, `/fapi/v2/account`, `/fapi/v2/positionRisk`，合并现货/合约持仓。
  - WebSocket：注册 `userDataStream`，监听订单成交与账户余额变更，触发 AutoSignal。
  - 持久化：`memory/` 模块新增 `portfolio_snapshots`、`positions` 表，记录历史快照与盈亏。
  - 风险事件：根据快照在工具层触发，例如保证金比率 < 阈值、单仓浮亏超限。

> 所有后续架构调整需在此文件追加时间戳条目。

## 2025-08-05 — 风控骨架与持久化
- PortfolioTool 拆分现货/合约客户端，同步期货账户信息并输出 `margin_balance`、`total_equity`。
- TradingTool / PortfolioTool 支持将快照与交易流水写入 `memory.Database`，数据库提供统一接口。
- 新增 `risk/` 模块（RiskEngine + 风控规则 + 告警模型），支持将告警转换为 AutoSignal 事件。
- 定义通知协议 `notifications.base.Notifier`，为后续 Telegram / 邮件通道留出扩展点。
- 构建 `services.risk_service.RiskService`，在巡检时拉取持仓、执行 RiskEngine、推送 Telegram 告警并入队事件。
- Orchestrator 在 `ScheduledTick` 中调用 RiskService，退出时统一关闭 PortfolioTool 与通知客户端。
- RiskService 维护告警冷却窗口，使用 `rule_id+severity+message` 去重，降低高频重复提醒。
- PortfolioTool 通过 MarketDataTool 获取现货报价，计算 `spot_equity` 并纳入账户总权益。
- 持久化层新增 `risk_alerts` 表，`Database` 提供写入/查询接口，Orchestrator 支持 `alerts` 手动指令查看最近告警。
- FastAPI 层新增 `/api/alerts`，复用共享 `Database` 输出最新风险告警，支持未来前端/监控调用。
- MarketDataTool 内置短期缓存与批量 ticker 拉取逻辑，后续可挂接本地缓存或第三方行情源。

## 2025-09-22 — 决策链占位实现
- 新增 `ContextBuilder` 与简单规则 Reasoner，manual command 可触发 demo 交易计划。
- Orchestrator 在手动事件中执行上下文→Reasoner→TradingTool 管线，为后续策略集成打基础。
- 交易执行仍基于 dry-run，日志写入数据库，风险巡检维持原有逻辑。
- FastAPI 层开放手动命令入队接口，为外部系统触发事件提供统一入口。
- ContextBuilder 可挂载 MarketDataTool 聚合主账户资产行情，并输出 margin ratio 等派生指标。
- MarketDataTool 增加本地缓存与最小请求间隔，减轻批量行情调用压力。
- ReasonerResult 引入 `TradingPlan` 概念，鼓励后续策略输出结构化计划与元信息。
- TradingPlan 记录步骤与前置条件，Orchestrator 负责校验并回写步骤状态。

## 2025-10-04 — Enhanced LLM Agent 系统集成

### 核心架构升级
- **EnhancedLLMReasoner** 替换原有 LLMReasoner，提供更强大的AI决策能力
- 集成 **Function Calling** 框架，支持工具自动注册和智能调用
- 引入 **多轮推理机制**，支持复杂的分析和决策流程
- 新增 **ConversationManager**，管理推理对话状态和历史记录

### 工具生态系统
- **ToolExecutor**：统一工具执行引擎，支持权限管理和安全控制
- **SecurityGuard**：实时安全防护系统，监控和阻止高风险操作
- **全局工具注册表**：自动发现和注册投资分析工具
- **权限分级系统**：READ_ONLY、MARKET_DATA、PORTFOLIO、TRADING、RISK 五级权限

### 智能决策流程
```
事件触发 → 上下文构建 → Enhanced LLM 分析 → 工具调用链 → 安全检查 → 决策生成 → 执行监控
```

### 新增组件
- **投资分析工具集**：
  - `analyze_market_trends`：市场趋势分析
  - `analyze_portfolio_performance`：投资组合绩效分析
  - `calculate_position_size`：智能仓位计算
  - `generate_investment_recommendation`：投资建议生成

- **安全防护机制**：
  - 实时风险监控和违规检测
  - 权限验证和操作审计
  - 自动错误恢复和降级处理

### 集成验证
- 完成 Orchestrator 与 EnhancedLLMReasoner 的无缝集成
- 所有集成测试通过（4/4），系统稳定性验证完成
- 投资决策演示流程完整运行，AI工具链正常工作

### 技术特性
- **异步执行**：全面支持 asyncio，提升系统并发性能
- **错误恢复**：智能异常处理和降级机制
- **可扩展性**：模块化设计，易于添加新工具和策略
- **监控审计**：完整的操作日志和决策轨迹记录

## 2025-10-08 — Function Calling完善与通知系统增强

### Function Calling机制修复
- **消息格式修复**：修正LLM调用工具时的消息格式，支持`content: null`的assistant消息
- **工具ID保留**：保持LLM返回的原始`tool_call_id`，确保工具结果正确关联
- **第二轮调用优化**：工具执行后的LLM调用设置`tools=None`，避免重复工具定义

### 错误容错增强
- **字段安全访问**：LLMReasoner中所有decision字典访问改用`.get()`方法，避免KeyError
- **默认值策略**：为action, symbol, quantity, reason, risk_level, confidence提供安全默认值
- **降级决策优化**：LLM失败时自动生成安全的HOLD决策，确保系统稳定运行

### Telegram通知系统重构
- **7段式报告格式**：
  1. 🎯 决策结果（动作、币种、置信度、风险等级）
  2. 💭 决策理由（LLM详细推理）
  3. 📊 增强AI详情（推理轮次、工具调用次数）
  4. 💼 账户状态（权益、资金、持仓数量）
  5. 📈 市场快照（价格、涨跌幅，最多3个交易对）
  6. 📋 当前持仓（币种、数量、盈亏，最多3个）
  7. 🤖 系统信息（LLM模型、交易模式、时间戳）

- **通知优化**：
  - 使用emoji和分隔线提升可读性
  - 包含完整市场上下文和持仓P&L信息
  - 多轮推理和工具调用透明化
  - 自动适配实盘/模拟模式标识

### 基础工具注册
- 新增5个Function Calling工具：
  - `get_current_price`：获取市场价格
  - `get_portfolio_summary`：投资组合摘要
  - `calculate_technical_indicator`：技术指标计算
  - `evaluate_risk_level`：风险等级评估
  - `get_market_trend`：市场趋势分析
- 工具执行时间：平均3-5ms
- 工具分类支持：market_data, portfolio, technical_analysis
- 风险等级标注：low, medium, high

### 验证结果
- Function Calling成功调用9个工具（单次决策）
- 多轮推理正常运行（最多3轮）
- 错误容错机制验证通过
- Telegram通知格式完整展示所有决策要素

## 2025-10-11 — 三层记忆系统 + 智能摘要生成

### 核心架构升级：决策连续性与上下文感知

**问题背景**：
- AI决策完全"失忆"，不知道30分钟前的分析结论
- 决策缺乏历史连续性，每次触发都是独立分析
- Telegram摘要信息截断（100字符），完整决策逻辑丢失

### 三层记忆系统架构

**【短期记忆】工作记忆（Working Memory）**
- **容量**：最近5个决策周期（约150分钟）
- **存储**：内存deque + JSON持久化 (`~/.lacopro/memory/short_term.json`)
- **内容**：
  - 决策类型（BUY/SELL/HOLD）、标的、置信度、风险等级
  - 核心理由（200字符）、市场判断（100字符）
  - 机会币种、拒绝原因、工具调用记录
- **更新策略**：FIFO淘汰，每次决策后自动记录
- **用途**：提供AI最近决策上下文，避免重复分析

**【中期记忆】情节记忆（Episodic Memory）**
- **容量**：最近7天每日总结
- **存储**：JSON文件 (`~/.lacopro/memory/mid_term.json`)
- **内容**：
  - 市场趋势判断、关键事件列表
  - 交易统计（总数、BUY/SELL/HOLD分布、执行率）
  - 绩效指标（胜率、总盈亏、最佳/最差交易）
  - 经验教训和策略笔记
- **更新策略**：每日自动生成总结（未来可用LLM智能总结）
- **用途**：提供AI周级别的经验总结和市场认知

**【长期记忆】语义记忆（Semantic Memory）**
- **容量**：无限累积的统计数据
- **存储**：JSON文件 (`~/.lacopro/memory/long_term.json`)
- **内容**：
  - 按条件分类的胜率（BTC牛市/熊市、高/低波动）
  - 最佳/最差表现模式（经验提炼）
  - 工具使用效果统计、时段表现分析
  - 币种历史胜率排行
- **更新策略**：交易结果确认后增量更新统计
- **用途**：提供AI决策的历史经验和策略演化依据

### 记忆系统集成流程

```
┌─────────────────────────────────────────────────────────────┐
│                   决策生成阶段                                 │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  1. ContextBuilder.build()                                  │
│     ↓                                                        │
│  2. memory_system.get_full_context()                        │
│     → 短期记忆（最近5个决策）                                   │
│     → 中期记忆（7天总结）                                       │
│     → 长期统计（历史经验）                                       │
│     ↓                                                        │
│  3. 记忆上下文注入Observation.memory_context                  │
│     ↓                                                        │
│  4. EnhancedLLMReasoner._format_observation()               │
│     → 记忆上下文添加到prompt顶部                                │
│     → AI参考历史信息做决策                                       │
│                                                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                   决策记录阶段                                 │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  1. Orchestrator._record_decision_to_memory()               │
│     ↓                                                        │
│  2. 提取决策元数据：                                           │
│     - 决策类型、标的、置信度、风险等级                            │
│     - 推理理由、市场判断、机会币种                               │
│     - 工具调用记录、推理轮次                                     │
│     ↓                                                        │
│  3. 构建DecisionContext对象                                  │
│     ↓                                                        │
│  4. memory_system.add_decision()                            │
│     → 添加到短期记忆deque                                       │
│     → 持久化到JSON文件                                          │
│     → 更新统计数据（如有交易结果）                                │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 智能摘要生成系统

**技术方案**：
- **专用模型**：云雾AI nano模型 (`gpt-5-nano-2025-08-07`)
- **成本优化**：主决策用gpt-5-mini（智能推理），摘要用nano（文本处理）
- **单次成本**：<0.001元（相比主模型节省99%）

**工作流程**：
```
AI决策完成
  ↓
收集决策上下文：
  - 决策结果（action, symbol, confidence, risk）
  - 完整推理过程（reasoning）
  - 市场判断和机会分析
  - 工具调用记录和Function Calling状态
  ↓
调用nano模型生成摘要：
  - 输入：完整决策上下文
  - 要求：150-250字符，信息完整，可读性强
  - Prompt：专注"为什么做这个决策"
  ↓
输出智能摘要：
  - 替代原有100字符截断
  - 保留核心决策逻辑
  - 提升Telegram通知质量
  ↓
失败降级：
  - nano调用失败时使用简单截断
  - 不影响主决策流程
```

**Prompt设计**：
```
你是一个AI决策摘要助手，负责将详细的交易决策信息总结为简洁易读的摘要。

输入信息：
- 决策动作: {action}
- 标的币种: {symbol}
- 核心理由: {reasoning}
- 市场判断: {market_view}
- 工具调用: {tools_used}

摘要要求：
1. 长度：{max_length}字符以内
2. 包含：动作(BUY/SELL/HOLD)、标的、核心理由
3. 风格：简洁、专业、可读性强
4. 格式：一段话，不要分点列举
5. 重点：说明"为什么做这个决策"，而不是罗列参数

请生成摘要：
```

### 核心组件

**新增文件**：
- `src/lacopro/agent/memory_system.py` (379行)
  - `DecisionContext`：单次决策上下文数据类
  - `DailySummary`：每日总结数据类
  - `StrategyStatistics`：长期统计数据类
  - `TradingMemory`：三层记忆系统主类
  
- `src/lacopro/agent/decision_summarizer.py` (186行)
  - `DecisionSummarizer`：智能摘要生成器
  - nano模型调用和prompt管理
  - 异常处理和降级策略

**修改文件**：
- `src/lacopro/agent/context.py`
  - 添加`memory_context: str`字段到`Observation`
  - `ContextBuilder`集成`TradingMemory`
  - `build()`方法自动注入记忆上下文

- `src/lacopro/agent/orchestrator.py`
  - 集成`DecisionSummarizer`
  - 新增`_record_decision_to_memory()`方法
  - 修改通知方法使用智能摘要

- `src/lacopro/agent/enhanced_llm_reasoner.py`
  - `_format_observation()`在prompt顶部添加记忆上下文
  - 格式：【历史记忆与上下文】独立section

- `src/lacopro/config/settings.py`
  - 添加`yunwu_nano_api_key`配置
  - 添加`yunwu_nano_default_model`配置

### 系统优势

**决策连续性**：
- ✅ AI知道"30分钟前分析了什么"（短期记忆）
- ✅ AI知道"昨天为什么买入这个币"（中期记忆）
- ✅ AI知道"这个模式历史胜率如何"（长期统计）

**学习能力**：
- ✅ 从历史成功案例中提炼经验
- ✅ 识别并规避重复失败模式
- ✅ 策略随市场和数据持续演化

**成本控制**：
- ✅ nano模型处理摘要（<0.001元/次）
- ✅ 主模型专注复杂决策（保证质量）
- ✅ 记忆系统零额外LLM成本（JSON存储）

**用户体验**：
- ✅ Telegram摘要信息完整（150-250字符）
- ✅ 决策逻辑清晰易懂（AI生成的自然语言）
- ✅ 历史记忆可追溯（持久化存储）

### 未来演化方向

**短期（1-2周）**：
- 观察记忆系统对决策质量的影响
- 收集真实数据优化记忆提示格式
- 评估nano摘要质量和成本效益

**中期（1个月）**：
- 实现LLM自动生成每日总结（中期记忆）
- 优化长期统计算法（胜率计算、模式识别）
- 开发记忆检索接口（支持Telegram查询）

**长期（3个月）**：
- 实现记忆驱动的策略自适应（根据历史表现调整规则）
- 引入向量数据库支持语义记忆检索
- 开发决策复盘系统（对比历史相似场景）

## 2025-10-23 — 双语Telegram支持 + 多群组架构

### 核心升级：国际化与多群组管理

**问题背景**：
- 系统仅支持中文群组通知
- 英文群组接收中文内容，用户体验差
- Laco聊天机器人仅在中文群可用

### 双语通知系统

**【通知双语化】**
- **豆包Flash API修复**：
  - 修正API URL路径（移除重复的/v1）
  - Flash模型生成准确的双语摘要（中文+英文）
- **模板双语分离**：
  - 所有硬编码模板分离为 `*_zh` 和 `*_en` 版本
  - 增强AI推理详情、机会币种发现、智能仓位管理三大模块完全双语化
- **智能路由**：
  - 中文群组接收中文通知
  - 英文群组接收英文通知
  - 完全独立的消息渲染逻辑

**【受影响组件】**：
- `src/lacopro/agent/decision_summarizer.py`：Flash API URL修复
- `src/lacopro/agent/orchestrator.py`：模板变量双语化、消息路由

### 多群组架构

**【Telegram命令处理器升级】**
- **双群组支持**：
  - `TelegramCommandHandler` 新增 `en_chat_id` 参数
  - 语言检测方法 `_detect_language()` 基于 chat_id
  - 消息自动路由到正确群组
- **功能隔离**：
  - **中文群**：完整功能（命令 + Laco聊天 + 通知）
  - **英文群**：聊天功能 + 通知（命令被阻止）
- **组件修改**：
  - `src/lacopro/notifications/telegram_commands.py`：
    - 添加 `en_chat_id` 参数和语言检测
    - `send_message()` 支持 `chat_id` 参数覆盖
    - 消息处理逻辑区分中英文群组
    - 命令仅在中文群响应

### Laco聊天机器人多语言支持

**【Message数据结构升级】**
- `src/lacopro/laco_chatbot/message_batcher.py`：
  - `Message` dataclass 新增 `language: str = "zh"` 字段
  - 基于 chat_id 自动检测消息语言

**【AI Prompt多语言化】**
- `src/lacopro/laco_chatbot/agent.py`：
  - 提取消息语言信息 `message_language = user_message.language`
  - 双语AI提示词：
    - **英文群**：添加语言指令 "You are chatting with an English-speaking user. Respond in English."
    - **中文群**：保持原有中文提示词
  - 快速回复双语化：
    - 英文："Let me check..."
    - 中文："等我查一下..."
  - 错误消息双语化：
    - 英文："Sorry, something went wrong on my end. Please try again later."
    - 中文："抱歉，我这边出了点问题，稍后再试吧"
  - typing状态、最终回复均使用正确的 `target_chat_id`

**【配置集成】**
- `live_trading_config.py`：
  - `TelegramCommandHandler` 初始化传递 `en_chat_id`
  - 支持中英双群组同时运行

### 技术实现细节

**【语言检测机制】**
```python
def _detect_language(self, chat_id: str) -> str:
    """根据chat_id检测语言"""
    if chat_id == self.en_chat_id:
        return "en"
    return "zh"
```

**【AI Prompt双语示例】**
```python
# 英文群
language_instruction = "\n\n【IMPORTANT】You are chatting with an English-speaking user. Respond in English. Keep your crypto OG personality but use English language."
full_prompt = f"{personality}{language_instruction}\n\n{context_prompt}\n\nUser just said: {user_message.text}\n\nHow would you respond?"

# 中文群
full_prompt = f"{personality}\n\n{context_prompt}\n\n用户刚才说: {user_message.text}\n\n你会怎么回复？"
```

**【消息路由示例】**
```python
# telegram_commands.py
is_zh_group = (chat_id == self.chat_id)
is_en_group = (self.en_chat_id and chat_id == self.en_chat_id)

if text.startswith("/"):
    if is_zh_group:
        # 中文群：支持所有命令
        reply = await self.process_command(text)
    else:
        # 英文群：命令被阻止
        logger.debug("command_blocked_in_en_group")
```

### 部署验证

**【生产环境状态】**
- ✅ 服务运行：`lacopro-trading.service` active (running)
- ✅ 中文群组：`-4830588952` (主群组，全功能)
- ✅ 英文群组：`-1003128926182` (Laco.ai，聊天+通知)
- ✅ 通知双语化：完全独立的中英文消息渲染
- ✅ Laco聊天：支持英文群自动语言切换

**【测试要点】**
- 双语AI摘要生成正常（Flash模型）
- 硬编码模板完全双语分离
- 英文群Laco聊天使用英文回复
- 英文群命令被正确阻止
- 中文群功能不受影响

### 系统优势

**国际化能力**：
- ✅ 支持多语言群组同时运行
- ✅ 语言自动检测和切换
- ✅ 一致的用户体验（中英文）

**架构可扩展性**：
- ✅ 易于添加更多语言（只需增加chat_id映射）
- ✅ 易于添加更多群组（重复模式）
- ✅ 语言逻辑集中管理（便于维护）

**用户体验提升**：
- ✅ 英文用户获得完整的英文体验
- ✅ Laco人格保持一致（只改变语言）
- ✅ 通知信息完整且易读
