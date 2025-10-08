# 架构记录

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
