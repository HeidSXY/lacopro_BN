# 基于 LacoPro 框架的中国 A 股智能分析执行方案（无真实交易版）

## 1. 项目目标与范围
- **目标**：在保留 LacoPro 事件驱动、LLM 推理与多渠道通知优势的前提下，构建一个面向中国 A 股市场的智能分析与决策指挥系统，核心产出为可执行的策略信号、盘中监控和智能洞察，而非真实下单。
- **范围**：
  - 接入既有的 **Tushare** 行情与基本面数据，以分钟/日级更新维护市场上下文。
  - 利用 LLM 驱动的决策链生成买入/卖出/观望信号、持仓复盘、行业轮动分析等研究输出。
  - 提供提醒与报告，通过 Telegram/企业协作工具通知策略结果、风险提示、行情速览。
- **显式排除**：
  - 不实现真实交易接口、资金账户管理、券商对接。
  - 不开展合规审批、实盘风控、真实资金风控流程。

## 2. LacoPro 现有能力回顾
- **事件调度**：`Orchestrator` 结合 `SchedulerService` 实现事件优先队列、定时触发、手工指令、自动信号闭环。
- **上下文构建**：`ContextBuilder` 聚合账户快照、行情数据、记忆系统，为 Reasoner 提供统一输入。
- **推理执行**：`EnhancedLLMReasoner` + Function Calling + 工具注册机制，实现多轮推理、链式工具调用与异常降级。
- **记忆体系**：`memory_system.TradingMemory` 提供短/中/长期三层记忆与摘要生成，支撑策略复盘。
- **通知交互**：Telegram 命令、FastAPI 接口、决策摘要推送、风险 Alert 通报。

这些模块为迁移到 A 股分析场景提供了成熟的框架基础。

## 3. A 股市场特性对分析流程的影响
| 维度 | 加密市场现状 | A 股分析需求 | 对策 |
| --- | --- | --- | --- |
| 交易时间 | 24/7 | 交易日内双时段，周末休市 | 调度需基于交易日历（Tushare `trade_cal`），午间暂停任务，盘前/盘后生成报告 |
| 交易制度 | T+0 | T+1、涨跌停限制 | 决策提示需标注 T+1 生效，提示涨跌停风险、停牌状态 |
| 数据粒度 | 以交易对为主 | 股票、指数、行业概念、资金流 | 扩展工具支持 `ts_code`、行业/概念、北向资金、龙虎榜 |
| 指标重点 | 波动、成交量 | 行业轮动、机构行为、北向流、涨跌停板 | Prompt 中强化策略维度，工具提供相关数据 |
| 执行环节 | 下单直接完成 | 仅生成建议与模拟结果 | 用信号存储/模拟仓位替代真实下单，通知中附执行建议即可 |

## 4. 模块重用与改造策略
| 模块 | 处理策略 | 调整重点 |
| --- | --- | --- |
| `agent/orchestrator.py` | **复用+增强** | 增加交易日历检查、盘前/盘中/盘后事件类型；在无实盘执行的情况下调用“模拟信号处理”模块 |
| `agent/context.py` | **改造** | 从 Tushare 抽取行情（分钟/日线）、行业资金、涨跌停数据；维护虚拟仓位/信号状态作为“账号上下文” |
| `agent/enhanced_llm_reasoner.py` & Function Calling | **复用** | 调整 Prompt 与工具列表至 A 股语境（中文、行业/概念、北向资金、公告事件），保留多轮推理能力 |
| `tools/market_data_tool.py` | **重写** | 专注 Tushare：封装分钟线、日线、北向资金、行业排行、停牌状态、涨跌停价；维持缓存/容错逻辑 |
| `tools/portfolio_tool.py` | **替换为模拟账户模块** | 维护“研究组合”或“信号持仓”数据库，记录策略建议、虚拟买卖、收益估算，支撑复盘 |
| `tools/trading_tool.py` | **替换为信号记账工具** | 将原下单流程改为写入“推荐动作”，跟踪信号执行状态（待执行/已执行/放弃），支持人工确认流程 |
| `risk/` | **转型为监控告警模块** | 扩展规则：涨跌停预警、信号拥挤度、行业集中度、违背纪律提醒；去除交易失败处理 |
| `memory_system` & `decision_summarizer` | **复用+微调** | 增加字段保存 A 股信号、行业观点、宏观事件摘要；保持摘要能力 |
| `notifications` | **复用+扩展** | 推送对象为信号结果/行业速览/盘后总结；可新增企业微信/钉钉通道 |

## 5. 数据层规划（已提供 Tushare）
- **Tushare 已就绪**：直接使用既有 Token、SDK 与本地缓存，无需再行选型。
- **封装建议**：
  1. `AshareMarketDataClient`：基于 `tushare.pro_api()`，提供统一方法：
     - `get_intraday(ts_code, freq)`、`get_daily(ts_code, start, end)`
     - `get_limit_price(ts_code, trade_date)`
     - `get_stock_basic(list_status)`、`get_suspended(ts_code, trade_date)`
     - `get_moneyflow(ts_code)`、`get_northbound(trade_date)`
  2. 缓存策略：对日线/基本面采用 sqlite/duckdb 缓存，分钟线保留内存 LRU。
  3. 交易日历：使用 `trade_cal` 维护 `is_open`、`pretrade_date`，`Scheduler` 调用时先判断是否交易日。
- **数据落地**：每日盘后刷新基础表，盘中按需增量更新，ContextBuilder 直接读取缓存。

## 6. 无交易信号执行管线
```
Tushare 数据刷新 → 事件队列 (盘前/盘中/盘后)
    → ContextBuilder（行情 + 记忆 + 模拟仓位）
        → EnhancedLLMReasoner（中文 Prompt + A 股工具）
            → 生成 TradingPlan（信号/权重/理由）
                → 信号记录器（替代 TradingTool）
                    → 写入模拟持仓 & 通知
    ↘ Risk/Monitor（涨跌停预警、信号冲突）
    ↘ Notifications（Telegram/企业微信推送、报告生成）
```
- **信号记录器** 负责：
  - 把 Reasoner 输出的操作（如 BUY 600519 目标持仓 5%）写入 SQLite/JSON。
  - 标记信号生效时间（T+1）、前置条件（未涨停、成交量过滤）。
  - 追踪反馈：人工确认或自动从行情验证是否达到目标价，更新成效。

## 7. 实施阶段与里程碑
| 阶段 | 预计工期 | 核心产出 |
| --- | --- | --- |
| Phase 0：需求细化 | 0.5 周 | 明确策略类型（行业轮动/趋势跟随/事件驱动）、通知渠道、报告模版 |
| Phase 1：数据层改造 | 1.5 - 2 周 | Tushare 客户端封装、交易日历服务、行情/资金/概念数据缓存、ContextBuilder 接口适配 |
| Phase 2：信号引擎 | 2 周 | 信号记录器、模拟持仓模块、记忆系统字段调整、AI Prompt 中文化、工具函数扩展 |
| Phase 3：监控与通知 | 1.5 周 | 风险/监控规则重写、通知模板升级、Telegram/企业微信命令更新 |
| Phase 4：联调 & 验证 | 2 周 | 真实交易日回放、策略仿真、信号跟踪报表、性能与稳定性验证 |
| Phase 5：试运行 | 2 周 | 小规模日内运行、收集反馈、微调 Prompt/工具/调度策略 |

## 8. 核心任务拆解
### 8.1 数据上下文
- `src/lacopro/tools/market_data_tool.py`
  - 替换为 `AshareMarketDataTool`，底层调用 Tushare。
  - 支持 `ts_code` → `symbol` 映射、停牌、涨跌停价、行业/概念等级数据。
- `src/lacopro/agent/context.py`
  - 引入“模拟组合”上下文（默认空仓）；
  - 根据事件（盘前/盘中/盘后）加载不同数据字段，如盘前加载宏观+行业，盘中重点监控价格与资金流。

### 8.2 信号记录与模拟仓位
- 新建 `src/lacopro/simulated_portfolio/`：
  - `signal_store.py`：存储信号、状态、执行反馈。
  - `virtual_portfolio.py`：根据信号推演仓位、收益（可选）。
- 更新 `agent/tools_registry.py`：
  - 替换与真实交易相关的工具为“信号写入/查询”。
  - 新增 `get_limit_price`、`get_industry_overview`、`get_northbound_flow` 等工具。

### 8.3 Prompt 与推理模板
- `prompt_templates.py`：
  - 引入中文 Prompt，包含交易日约束、行业轮动、北向资金、涨跌停、公告事件。
  - 输出结构：`action`（BUY/SELL/HOLD）、`ts_code`、`target_weight`、`entry_condition`、`holding_horizon`、`reasoning`。
- `decision_summarizer.py`：调整摘要格式，突出行业观点、信号执行条件、时间窗口。

### 8.4 监控与通知
- `risk/rules.py`：
  - `LimitUpDownMonitor`：监测信号股票是否涨停/跌停。
  - `SignalConflictRule`：不同模型对同一股票的互斥信号提醒。
  - `ExposureMonitor`：模拟组合单行业/单票权重过高预警。
- `notifications/telegram_commands.py`：
  - 新增 `/signal <code>` 查看最近信号；
  - 新增 `/calendar` 输出本周交易日程；
  - 优化 `/status` 展示模拟组合概况、今日信号、北向资金等。

### 8.5 测试与保障
- 单元测试：
  - `test_ashare_market_data_tool.py` 验证 Tushare 接口封装、缓存、限流。
  - `test_signal_store.py`、`test_virtual_portfolio.py` 验证信号记录与模拟收益逻辑。
  - `test_reasoner_prompt_output.py` 确认中文 Prompt 输出结构与关键字段。
- 集成测试：构建“交易日回放”脚本，模拟 1-2 周行情事件，验证信号生成、风险预警、通知流程。

## 9. 运行与运维要点
- **调度策略**：
  - 盘前（09:00）生成开盘计划；
  - 盘中（10:30、14:00）更新热点与信号；
  - 盘后（15:30）输出复盘与仓位总结；
  - 非交易日自动休眠，仅保留必要的资讯监控。
- **日志记录**：保留信号生成上下文、模型推理摘要、模拟仓位变动日志，便于复盘与性能评估。
- **性能与稳定性**：Tushare API 有调用频次限制，需集中缓存与批量请求；LLM 推理在信号峰值时可采用多模型策略/并行调用。

## 10. 交付物清单
- 代码：A 股行情工具、信号存储模块、Prompt 与工具更新、通知与监控改造、测试套件。
- 数据：交易日历、行业/概念映射、模拟组合数据库结构。
- 文档：
  - 《Tushare 接入与缓存策略说明》
  - 《A 股信号 Prompt 标准》
  - 《信号记录与复盘流程》
  - 《调度与通知策略》

## 11. 后续扩展方向
- 接入更多资讯（公告、财报、新闻情绪）增强信号质量。
- 引入多模型协同（技术面/资金面/基本面）并行推理，合成最终建议。
- 构建可视化看板，展示实时信号、模拟组合表现、行业热度。
- 结合量化回测框架对 LLM 信号进行历史表现验证。

---

该方案围绕“无真实交易、聚焦智能分析”的定位，对 LacoPro 框架进行最小侵入式迁移规划：在保留事件驱动 + LLM 推理优势的同时，引入 Tushare 驱动的数据体系、模拟仓位管理与信号通知，使团队能够快速落地面向中国 A 股的智能研究与执行指挥工具。
