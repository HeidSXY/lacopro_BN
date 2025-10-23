# 待办事项

面向“无真实交易、A 股智能分析”版本的 Laca，以下清单覆盖从现阶段到交付上线的全部工作。已完成条目会标注 ✅，待执行任务采用 ☐。

## 阶段 0 · 项目定位与规划（已完成）
- [x] 明确“仅输出信号、不对接真实交易”的产品范围。
- [x] 基于现有代码与文档完成 A 股迁移执行方案（`china-a-share-migration-plan.md`）。
- [x] 整理文档结构与进度日志，建立新项目的核心文档体系。

## 阶段 1 · 数据与基础服务
- [ ] 封装 `AshareMarketDataClient`（Tushare Token、限流、重试、缓存）。
- [ ] 实现 `AshareMarketDataTool`：
  - [ ] 支持分钟线、日线、指数数据、行业/概念映射。
  - [ ] 提供涨跌停价、停牌状态、北向资金、龙虎榜/资金流接口。
  - [ ] 设计本地缓存策略（sqlite/duckdb + 内存 LRU）。
- [ ] 构建交易日历服务：
  - [ ] 同步 Tushare `trade_cal` 并缓存本地。
  - [ ] 提供 `is_trading_day`、`current_session`、`next_trading_day` API。
- [ ] 建立基础数据刷新脚本（盘前/盘后批量更新）。

## 阶段 2 · 上下文与模拟账户
- [ ] 改造 `ContextBuilder`：
  - [ ] 引入盘前/盘中/盘后视图选择逻辑。
  - [ ] 注入交易日历、停牌信息、行业标签、北向资金等指标。
  - [ ] 支持 Tushare `ts_code` 与内部 symbol 的映射。
- [ ] 新建 `simulated_portfolio` 模块：
  - [ ] `signal_store.py` 记录 AI 输出信号、执行条件、状态。
  - [ ] `virtual_portfolio.py` 维护模拟仓位、收益、风控指标。
  - [ ] 提供查询接口给 Function Calling 与通知系统。
- [ ] 替换 `TradingTool` 调用路径为“信号记录器”写入。

## 阶段 3 · LLM 推理与 Prompt
- [ ] 更新 Prompt / 模板（盘前计划、盘中监控、盘后复盘三种场景）。
- [ ] 扩展 Function Calling 工具：
  - [ ] `get_limit_price(ts_code)`、`get_intraday_stats(ts_code, freq)`。
  - [ ] `get_industry_overview(industry_code)`、`get_northbound_flow()`。
  - [ ] `record_signal(action, ts_code, target_weight, note)`。
- [ ] 调整 `EnhancedLLMReasoner` 输出结构，新增持仓周期、T+1 说明、执行条件。
- [ ] 更新 `decision_summarizer` 生成中文摘要，强调行业观点与信号条件。

## 阶段 4 · 监控与通知
- [ ] 改造 `RiskService` 为信号监控：
  - [ ] `LimitUpDownMonitor`：信号标的触及涨跌停预警。
  - [ ] `SignalConflictRule`：同一标的冲突信号提示。
  - [ ] `ExposureMonitor`：模拟组合单票/单行业过高预警。
- [ ] 升级通知渠道：
  - [ ] Telegram 模板适配中文信号报告、盘后总结。
  - [ ] 视需要新增企业微信/钉钉机器人适配器。
- [ ] 丰富远程命令：`/signal <code>`、`/calendar`、`/northbound` 等。

## 阶段 5 · 联调与验证
- [ ] 构建历史交易日回放脚本，验证数据刷新、信号生成、通知链路。
- [ ] 编写单元测试：
  - [ ] `test_ashare_market_data_tool.py`
  - [ ] `test_signal_store.py` / `test_virtual_portfolio.py`
  - [ ] `test_reasoner_prompt_output.py`
- [ ] 进行一周仿真运行，收集信号表现与系统稳定性反馈。
- [ ] 根据反馈迭代 Prompt、监控阈值、调度频率。

## 阶段 6 · 文档与交付
- [ ] 撰写/更新：
  - [ ] 《Tushare 接入与缓存策略说明》
  - [ ] 《A 股信号 Prompt 标准》
  - [ ] 《信号记录与复盘流程》
  - [ ] 《调度与通知策略》
- [ ] 整理最终运维/部署指引（分析型部署）。
- [ ] 输出里程碑复盘，更新 `progress-log.md`。

## 长期规划候选（完成核心功能后评估）
- [ ] 引入公告/新闻情绪数据源，丰富信号维度。
- [ ] 多模型协同与信号加权策略。
- [ ] Web/BI 看板展示实时信号与模拟组合表现。
- [ ] 结合回测框架评估 LLM 信号历史收益。

## 已完成的基础设施改进（2025-10-23）

### ✅ 双语Telegram支持 + 多群组架构
- [x] **双语通知系统**：
  - [x] 修复豆包Flash API URL（移除重复/v1路径）
  - [x] AI摘要双语化（中文+英文，Flash模型生成）
  - [x] 硬编码模板完全双语分离（`*_zh` 和 `*_en`）
  - [x] 增强AI推理详情、机会币种发现、智能仓位管理三大模块双语化
- [x] **多群组架构**：
  - [x] `TelegramCommandHandler` 支持双群组（`en_chat_id` 参数）
  - [x] 语言检测机制（基于 chat_id）
  - [x] 消息自动路由（中文群/英文群）
  - [x] 功能隔离（中文群全功能，英文群仅聊天+通知）
- [x] **Laco聊天机器人多语言**：
  - [x] `Message` dataclass 添加 `language` 字段
  - [x] AI Prompt 双语化（英文群用英文prompt）
  - [x] 快速回复、错误消息双语化
  - [x] 自动语言检测和切换
- [x] **生产部署**：
  - [x] 服务运行正常（中文群 + 英文群）
  - [x] 通知双语化验证通过
  - [x] Laco聊天英文群测试就绪

**受影响文件**：
- `src/lacopro/agent/decision_summarizer.py`
- `src/lacopro/agent/orchestrator.py`
- `src/lacopro/notifications/telegram_commands.py`
- `src/lacopro/laco_chatbot/message_batcher.py`
- `src/lacopro/laco_chatbot/agent.py`
- `live_trading_config.py`

> 说明：历史 Binance 版本的任务列表已归档在 `docs/archive/todo-legacy.md`。本清单会随里程碑推进持续更新。
