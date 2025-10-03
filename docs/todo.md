# 待办事项

## Ready
- [x] 初始化 Python 项目：`pyproject.toml`、依赖列表、基础目录引用。
- [x] 编写配置加载模块（`config/settings.py`），支持多环境。
- [x] 设计事件模型与优先队列接口。
- [x] 搭建 Orchestrator 最小可运行主循环（含日志输出）。

## Backlog
- [ ] MarketDataTool：行情查询、缓存策略。
- [x] PortfolioTool：持仓同步、盈亏计算（骨架已建立，待接入实盘数据）。
- [x] TradingTool：下单封装 + dry-run（骨架已建立，待接入实盘交易）。
- [x] RiskTool：基础风控规则实现（已交付 RiskEngine 骨架，待串接主循环）。
- [x] Notifier：Telegram/邮件推送接口（以 TelegramNotifier 落地，其他通道待扩展）。
- [ ] Reasoner：扩展策略插件/LLM 推理链，替换 demo 占位逻辑。
- [ ] ResearchTool：新闻聚合 + LLM 摘要。
- [ ] Review 服务：决策复盘与绩效统计。
- [ ] 部署脚本与监控方案。

## Next
- [x] 将 RiskEngine 嵌入 Orchestrator 主循环，联动 AutoSignal。
- [x] 实现至少一个通知通道（如 Telegram Bot），并与风险告警打通。
- [x] Portfolio 快照估值引入现货价格，完善账户总权益口径。
- [x] 在 RiskService 中引入风险事件去重/节流，避免重复告警。
- [x] 提供命令接口查看最近风险告警与推送状态。

- [ ] 为风险告警提供 API/前端回放接口。
- [x] 扩展 MarketDataTool 缓存策略，减少重复请求并提升容错。
- [x] 打通 `manual_command` 的外部入口（CLI/FastAPI），方便触发 demo 流程。
- [x] 丰富 ContextBuilder（行情聚合、风险指标缓存），减少重复拉取。
- [x] 设计 Reasoner 输出与 TradingPlan 的数据结构，为后续策略迭代做准备。
- [x] 扩展 TradingPlan 元数据（多步骤执行、风控前置条件）。
- [x] 提炼 Observation/MarketContext 缓存策略，避免高频重复拉取。

> 更新规则：完成任务后移至进度记录，并在此勾选删除。
