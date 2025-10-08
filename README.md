# LacoPro

LacoPro 是一个持续运行的加密货币智能交易 Agent。目标是在单一 Python 工程中，通过事件驱动的编排器联动行情、研究、风控与交易工具，实现 24/7 自动决策与执行，同时保留人工干预与完整的审计轨迹。

## 当前状态
- ✅ 项目方案 (`docs/../项目方案.md`) 已制定。
- ✅ 生产环境配置文件已迁移至 `config/.env`（敏感信息，禁止外泄）。
- ✅ 项目基础结构与依赖初始化完成（23个依赖包）。
- ✅ FastAPI 手动命令接口可触发 demo 交易事件。
- ✅ **Enhanced LLM Agent 系统集成完成**：支持 Function Calling（9个工具）、多轮推理（最多3轮）、工具链式调用。
- ✅ **Function Calling全面运行**：LLM可自动调用市场数据、技术指标、风险评估等9个专业工具，单次决策可调用多个工具。
- ✅ 智能决策引擎升级：EnhancedLLMReasoner 替换原有推理器，支持云雾AI + 豆包AI双提供商。
- ✅ **增强Telegram通知系统**：7段式详细决策报告，包含完整市场上下文、持仓P&L、AI推理详情。
- ✅ 完整的事件驱动架构：事件队列 → 上下文观测 → 增强LLM决策 → 交易执行 → 风险监控。
- ✅ 上下文行情聚合与 TradingPlan 结构完成，支持三层缓存优化（Observation/MarketContext/Ticker）。
- ✅ **错误容错增强**：LLM响应不完整时自动使用安全默认值，确保系统稳定运行。
- ✅ 安全防护系统：实时风险监控、权限管理、违规检测与自动防护。
- ✅ 工具生态系统：5个基础工具已注册（市场数据、技术指标、投资组合、风险评估、趋势分析）。
- ✅ 全部 45 个单元测试通过，Enhanced LLM Agent 集成测试 4/4 通过。
- ✅ **生产环境部署完成**：已部署到币安白名单服务器（8.222.49.26），币安API连接验证通过。
- 🚀 系统已具备高级AI驱动的实盘交易能力，准备进行智能化交易测试。
- 🔜 引入更多交易策略与信号源，持续优化AI决策质量。

## Enhanced LLM Agent 核心特性

### 🧠 智能推理引擎
- **多轮对话推理**：支持最多3轮复杂决策推理，每轮可调用多个工具
- **Function Calling**：自动调用9个专业工具（市场数据、技术指标、风险评估等）
- **工具执行速度**：平均3-5ms单工具执行时间，支持并发调用
- **上下文感知**：基于实时市场数据和投资组合状态进行决策
- **错误恢复**：智能容错机制，LLM响应不完整时自动使用默认值

### 🛡️ 安全防护系统
- **实时风险监控**：持续监控交易风险和市场异常
- **权限管理**：分级权限控制，确保操作安全
- **违规检测**：自动识别和阻止高风险操作
- **审计轨迹**：完整记录所有决策和操作过程

### 🔧 工具生态系统

**已注册的Function Calling工具**（自动供LLM调用）：

1. **get_current_price**(symbol) - 获取指定交易对的当前市场价格
2. **get_portfolio_summary**() - 获取当前投资组合摘要信息
3. **calculate_technical_indicator**(symbol, indicator, period) - 计算技术指标（MA, RSI, MACD等）
4. **evaluate_risk_level**(position_size) - 评估指定仓位规模的风险等级
5. **get_market_trend**(symbol, timeframe) - 分析市场趋势（4h, 1d等时间框架）

**工具注册机制**：
- 使用 `@auto_register_tool` 装饰器自动注册到全局工具注册表
- 支持工具分类（market_data, portfolio, technical_analysis等）
- 支持风险等级标注（low, medium, high）
- LLM可根据需求自动选择和调用工具

### 📊 决策流程
1. **数据收集**：实时获取市场数据和投资组合状态
2. **智能分析**：使用AI工具进行多维度分析（支持多轮推理）
3. **风险评估**：评估潜在风险和收益
4. **决策生成**：基于分析结果生成交易建议
5. **安全检查**：验证决策合规性和安全性
6. **执行监控**：跟踪执行结果和风险变化
7. **实时通知**：Telegram推送详细决策报告

### 📱 增强Telegram通知系统

**7段式详细决策报告**：
- **🎯 决策结果**：动作类型、目标币种、置信度、风险等级
- **💭 决策理由**：LLM给出的详细决策推理过程
- **📊 增强AI详情**：推理轮次、工具调用次数、Function Calling状态
- **💼 账户状态**：总权益、可用资金、持仓数量
- **📈 市场快照**：当前价格、24h涨跌幅（最多显示3个交易对）
- **📋 当前持仓**：持仓币种、数量、入场价、盈亏比例（最多显示3个）
- **🤖 系统信息**：LLM提供商/模型、交易模式（实盘/模拟）、时间戳

**通知特点**：
- 使用emoji和分隔线提升可读性
- 包含完整市场上下文和决策依据
- 支持多轮推理和工具调用透明化
- 自动适配实盘/模拟模式显示

## 目录结构（持续完善）
```
lacopro/
├── README.md
├── 项目方案.md
├── config/
│   └── .env          # 生产/测试密钥（敏感）
├── docs/
│   ├── architecture.md
│   ├── progress-log.md
│   └── todo.md
├── agent/
├── tools/
├── services/
│   └── listeners/
├── memory/
├── api/
│   ├── routers/
│   └── schemas/
├── scripts/
└── tests/
    ├── unit/
    └── integration/
```

## 开发约定
- 所有敏感配置统一读取 `config/.env`，并通过 `pydantic-settings` 管理。
- 功能开发前需在 `docs/todo.md` 中登记任务，完成后更新 `docs/progress-log.md`。
- 重大设计调整或决策变更需在 `docs/architecture.md` 更新记录。
- 默认先实现 dry-run 逻辑，真实交易需显式开启。

## 快速开始

### 本地开发环境
```bash
# 安装依赖
pip install -e .

# 运行测试
pytest tests/unit -v

# 运行 Enhanced LLM Agent 演示
python examples/investment_decision_demo.py

# 测试系统集成
python examples/simple_orchestrator_test.py

# 启动系统（需配置 .env）
python -m lacopro.agent.orchestrator
```

### 生产环境部署
系统已部署在币安白名单服务器：
- **服务器**: 8.222.49.26
- **用户**: ecs-user
- **项目路径**: ~/lacopro/
- **SSH连接**: `ssh -i /path/to/cooooin.pem ecs-user@8.222.49.26`

生产环境操作：
```bash
# 连接服务器
ssh -i /path/to/cooooin.pem ecs-user@8.222.49.26

# 进入项目目录
cd ~/lacopro

# 运行单元测试
python3 -m pytest tests/unit -v

# 测试币安API连接（只读操作）
python3 test_binance_api.py

# 启动交易代理
python3 -m lacopro.agent.orchestrator
```

### 环境要求
- Python 3.11+
- 币安API密钥（需IP白名单）
- LLM API密钥（云雾AI 或 豆包AI）
- Telegram Bot Token（可选，用于通知）

## 下一步
1. ✅ ~~初始化 Python 项目 (`pyproject.toml` + 基础依赖安装方案)~~
2. ✅ ~~编写配置加载与日志模块基础代码~~
3. ✅ ~~实现事件队列与调度骨架，提供最小可运行主循环~~
4. 🚀 进行小规模实盘测试，验证交易策略有效性
5. 📊 收集交易数据，分析决策质量，持续优化策略
6. 🔧 引入更多信号源和策略组合，提升系统鲁棒性
