# LacoPro 智能加密交易代理项目方案

## 1. 项目愿景

构建一个“自主 + 可控 + 易迭代”的加密货币投资 Agent：
- 24/7 无人值守运行，能够**实时感知市场与持仓风险**。
- 支持**人工干预、策略热切换、历史复盘**。
- 保持单体工程与模块化工具层，确保**部署简单、扩展轻量**。

## 2. 总体架构

### 2.1 架构概览

```
┌────────────────────┐
│   Orchestrator     │  ⟵ 事件调度 / 决策状态机
├────────────────────┤
│ Reasoner (LLM链)   │  ⟵ 拆分：分析 / 计划 / 校验
├────────────────────┤
│ Action Executor    │  ⟵ 调用工具、风险校验
└────────────────────┘
        │
        ▼
┌─────────────────────────────────────────┐
│               Tools 层                  │
│ MarketData │ Research │ Portfolio │ Trading │ Risk │ Notifier │ Storage │
└─────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────┐
│            Memory & Persistence         │
│  交易日志 / 决策记录 / 绩效统计 / 配置快照 │
└─────────────────────────────────────────┘
```

### 2.2 模块职责

| 模块 | 说明 | 技术要点 |
|------|------|----------|
| **Orchestrator** | 管理事件队列、调度 Reasoner、驱动执行与复盘 | `asyncio` + `PriorityQueue` + `apscheduler` |
| **Reasoner** | LLM 推理链：分析、策略生成、执行计划编排 | `langchain-core` 或自定义 Chain；可选 OpenAI / 本地模型 |
| **Action Executor** | 调用工具，执行真实交易、写日志、推送通知 | 异步函数 + 标准接口协议 |
| **MarketData Tool** | K 线、ticker、指标、缓存 | 币安 REST/WebSocket；`sqlite`/`duckdb` 缓存 |
| **Research Tool** | 新闻、社交数据、链上数据摘要 | 聚合 RSS / API + LLM 摘要 |
| **Portfolio Tool** | 实时持仓、成本、盈亏、保证金、订单历史 | 币安账户接口 + 本地 `PortfolioStore` |
| **Trading Tool** | 下单/撤单/批量管理，dry-run 模式 | API 封装 + 签名；支持风控参数 |
| **Risk Tool** | 仓位风险、回撤、杠杆、盈亏阈值校验 | 配置化规则 + 模拟验证 |
| **Notifier** | 推送关键事件、风险告警 | Slack/Telegram/Email Webhook |
| **Memory & Storage** | 决策记录、绩效、策略版本、配置快照 | `sqlite` + `sqlmodel`；必要时 `chroma` 向量存储 |

## 3. 触发机制设计

### 3.1 事件模型

```python
@dataclass(order=True)
class AgentEvent:
    priority: int
    event_type: EventType
    source: str
    payload: dict
    created_at: datetime
```

- **ManualCommand**：人工指令（REST/CLI/Telegram Bot）。
- **ScheduledTick**：定时任务（1m/5m/1h等）。
- **AutoSignal**：自动触发（价格突破、浮亏警报、保证金不足、订单状态变化）。

### 3.2 事件流转

1. `EventProducer` 产生事件（手动接口、调度器、监听器）。
2. `EventDispatcher` 从优先队列取事件。
3. `ContextBuilder` 拼装最小观测集：行情快照、研究摘要、持仓、风险指标。
4. `Reasoner` 生成决策 → `RiskTool` 校验 → `TradingTool` 执行。
5. 执行结果写入 `Memory`，触发 `Review` 生成下一事件或通知。

## 4. 核心业务流程

### 4.1 主循环

```
while True:
    event = event_queue.get()
    observation = context_builder.collect(event)
    agenda = reasoner.plan(observation)
    validated_plan = risk_tool.validate(agenda, portfolio)
    execution_result = executor.run(validated_plan)
    memory.log(event, agenda, execution_result)
    notifier.push_if_needed(execution_result)
```

### 4.2 决策链示例

1. **分析链**：汇总市场趋势、情绪、持仓健康度 → 形成洞见。
2. **计划链**：将洞见转化执行步骤（如调仓、设置订单、修改止损）。
3. **校验链**：模拟执行 → 调用 `RiskTool`（仓位、杠杆、汇总风险）。
4. **执行链**：TradingTool 实际下单 + Portfolio 同步 + 写日志。
5. **复盘链**：总结本次操作，对绩效指标做记录，必要时生成学习笔记。

## 5. 技术栈选型

| 层级 | 技术 | 理由 |
|------|------|------|
| 语言 | Python 3.11+ | 异步能力好，LLM/量化生态丰富 |
| Web/API | FastAPI + Uvicorn | 轻量 REST + Webhook，Doc 友好 |
| 调度 | APScheduler + asyncio | 定时 + 协程兼容 |
| Agent/LLM | LangChain Core / 自定义 Chain | 易组合，便于控制调用链 |
| LLM 模型 | OpenAI GPT-4o / 豆包1.6 | 视成本与延迟选择，可配置多提供方 |
| 数据库 | SQLite + SQLModel | 单文件部署简单，支持 ORM |
| 日志 | structlog + loguru | 结构化日志 + 彩色控制台 |
| 指标 | Prometheus + Grafana（可选） | 后期监控扩展 |
| 部署 | Docker / docker-compose | 一键部署，方便托管 |

## 6. 模块详细规划

### 6.1 工具层接口规范

- 所有工具实现统一的 `BaseTool` 协议 (`async def run(request) -> Response`)。
- 失败需返回结构化错误，便于 Reasoner 再思考或告警。
- 具备 dry-run/real-run 模式切换。

### 6.2 Portfolio 管理

- `PortfolioStore`：`positions` / `orders` / `executions` 三张表，带时间戳与策略标签。
- `sync_service`：
  - 定时拉取账户信息。
  - 监听币安 `userData` WebSocket，实时更新。
  - 触发自动风险事件（浮亏超过阈值、保证金不足等）。

### 6.3 风控规则（初始）

| 规则 | 默认值 | 说明 |
|------|--------|------|
| 单仓最大亏损 | 5% | 超过则触发强制止损事件 |
| 账户最大回撤 | 10% | 达到后暂停新仓并通知 |
| 杠杆上限 | 3x | 超过则拒绝执行计划 |
| 多空对冲比 | >= 0.5 | 防止单侧暴露过大 |
| 日内交易次数 | 20 | 超限触发人工确认 |

### 6.4 数据缓存与回溯

- `MarketData Cache`：使用 SQLite/duckdb 缓存 K 线、指标，避免重复请求。
- `Research Log`：保存 LLM 生成的新闻摘要，便于复盘。
- `Decision Memory`：记录原始 prompt、思考轨迹、最终行动与结果，支持调试与责任追踪。

### 6.5 通知策略

- 严重事件：风控触发、订单失败、系统异常 → Telegram/Email。
- 常规汇报：每日/每周绩效摘要 → Email 或 Slack。
- 命令反馈：人工触发的操作 → 实时回复。

## 7. 开发迭代计划

| 迭代 | 目标 | 关键交付 |
|------|------|----------|
| **Milestone 0** | 基础骨架搭建 | 项目脚手架、配置管理、Orchestrator 雏形、事件队列 |
| **Milestone 1** | MVP – 模拟交易 | MarketData + Portfolio + Trading(dry-run) + Risk 校验；定时事件 + 人工命令；决策日志 |
| **Milestone 2** | 实盘准备 | 接入真实交易 API、Portfolio 同步、AutoSignal（价格/风险）；通知通道；策略热切换 |
| **Milestone 3** | 研究与复盘 | Research Tool、性能报表、策略效果评估、复盘看板 |
| **Milestone 4** | 多策略与优化 | 多模型投票、动态仓位、策略模板市场、自动回测入口 |

## 8. 项目结构建议

```
lacopro/
├── agent/
│   ├── orchestrator.py
│   ├── reasoner.py
│   ├── executor.py
│   └── events.py
├── tools/
│   ├── market_data_tool.py
│   ├── research_tool.py
│   ├── portfolio_tool.py
│   ├── trading_tool.py
│   ├── risk_tool.py
│   └── notifier.py
├── services/
│   ├── scheduler.py
│   ├── listeners/
│   │   ├── price_watcher.py
│   │   └── portfolio_watcher.py
│   └── review.py
├── memory/
│   ├── models.py
│   ├── store.py
│   └── migrations/
├── api/
│   ├── main.py (FastAPI)
│   ├── routers/
│   └── schemas/
├── config/
│   ├── settings.py
│   └── __init__.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── scripts/
│   ├── bootstrap.py
│   └── run_scheduler.py
├── docs/
│   ├── architecture.md
│   └── api.md
├── pyproject.toml
├── README.md
└── .env.example
```

## 9. 风险与缓解

| 风险 | 影响 | 对策 |
|------|------|------|
| 交易所 API 变更/限流 | 交易失败或延迟 | 抽象工具层、加缓存、实现退避重试、准备备用交易所接口 |
| LLM 调用失败或成本过高 | 决策链中断、费用激增 | 支持多模型切换、本地模型兜底、缓存常见查询结果 |
| 网络/服务中断 | 代理停止响应 | 健康检查 + 重启脚本 + 关键事件通知 |
| 风控参数配置不当 | 超额风险、空仓 | 默认保守策略 + 定期复盘 + 人工确认机制 |
| 日志与数据安全 | 敏感信息泄露 | 加密存储、访问控制、脱敏日志 |

## 10. 后续扩展方向

- 策略模板市场：可加载不同策略 prompt/参数，快速切换。
- 多代理协作：研究、执行、风控独立代理，提升鲁棒性。
- 回测与模拟：接入历史数据回放，引入强化学习或策略优化。
- 资金管理：多币种资产调度、现货+合约混合策略。
- 合规与审计：自动生成合规报告，满足审计需求。

---

> **结论**：LacoPro 以单体 Python 架构 + 统一事件调度为核心，结合工具层模块化设计，实现“持续运行、风险感知、实时交易”的智能代理；在保证简洁可控的前提下，为后续多策略、深度复盘与生态扩展提供充足空间。
