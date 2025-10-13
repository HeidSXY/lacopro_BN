# LacoPro - AI驱动的加密货币智能交易系统

LacoPro 是一个持续运行的加密货币智能交易 Agent，通过事件驱动架构联动AI推理、市场分析与交易执行，实现 24/7 自动化交易决策，并提供完整的远程控制和审计能力。

## 🎯 核心特性

### AI决策引擎
- **增强LLM推理**：支持Function Calling、多轮推理（最多10轮）、工具链式调用
- **多模型支持**：云雾AI (GPT-5) + 豆包AI + DeepSeek-V3，支持运行时动态切换
- **智能重试机制**：交易失败时自动反馈错误给AI，调整决策后重试（最多3次）
- **智能工具调用**：5个专业工具（市场数据、技术指标、投资组合、风险评估、趋势分析）
- **三层记忆系统**：短期记忆（最近5个决策）、中期记忆（7天总结）、长期统计（历史经验）
- **智能摘要生成**：使用nano模型生成简洁易读的决策摘要（<0.001元/次）
- **容错机制**：LLM异常时自动降级，交易失败时智能重试

### 系统架构
- **事件驱动**：事件队列 → 上下文观测 → AI决策 → 交易执行 → 风险监控
- **三层缓存**：Observation/MarketContext/Ticker性能优化
- **安全防护**：实时风险监控、权限管理、违规检测、完整审计
- **状态管理**：全局状态控制（ACTIVE/PAUSED模式）

### 远程控制（10个Telegram命令）

#### 📊 查询命令
- `/status` - 系统状态总览
- `/portfolio` - 账户详情和持仓
- `/positions` - 持仓详细信息
- `/opportunities` - 当前机会币种
- `/history [条数]` - 交易历史记录

#### 🚀 操作命令
- `/trigger` - 手动触发交易流程
- `/pause` - **完全暂停系统**（停止定时触发、AI推理、自动交易）
- `/resume` - 恢复正常交易

#### 🤖 模型管理
- `/switch_model` - 查看和切换LLM模型
- `/model_status` - 查看当前模型状态

### 通知系统
**智能决策报告**：
- 🎯 **决策结果**：动作、币种、置信度、风险等级
- 💭 **AI智能摘要**：nano模型生成的简洁摘要（150-250字符），包含完整决策逻辑
- 📚 **历史记忆**：短期记忆（最近5个决策）、中期总结（7天经验）、长期统计
- 📊 **AI详情**：推理轮次、工具调用、Function Calling状态
- 💼 **账户状态**：总权益、可用资金、持仓数量
- 📈 **市场快照**：价格、涨跌幅
- 📋 **当前持仓**：币种、数量、盈亏
- 🤖 **系统信息**：模型、交易模式、时间

## 🚀 生产环境

**当前状态**: 🟢 运行中

| 项目 | 信息 |
|------|------|
| 服务器 | 8.222.49.26 |
| 服务名 | lacopro-trading.service |
| 交易模式 | 实盘交易 |
| 定时任务 | 30分钟自动触发 |
| 币安API | ✅ 已连接 |
| Telegram | ✅ 已启用 |

**服务管理**：
```bash
# 查看服务状态
sudo systemctl status lacopro-trading

# 查看实时日志
sudo journalctl -u lacopro-trading -f

# 查看Telegram命令日志
sudo journalctl -u lacopro-trading -f | grep 'telegram_commands'

# 查看暂停/恢复日志
sudo journalctl -u lacopro-trading -f | grep -E 'trading_state|paused|resumed'
```

## 📁 项目结构

```
lacopro/
├── README.md                          # 项目文档
├── live_trading_config.py             # 生产环境配置（主入口）
├── deploy_complete_features.sh        # 部署脚本
├── pyproject.toml                     # Python项目配置
│
├── src/lacopro/                       # 核心代码
│   ├── agent/                         # AI Agent核心
│   │   ├── orchestrator.py            # 编排器
│   │   ├── enhanced_llm_reasoner.py   # LLM推理器
│   │   ├── memory_system.py           # 三层记忆系统
│   │   ├── decision_summarizer.py     # 智能摘要生成
│   │   ├── context.py                 # 上下文构建
│   │   ├── trading_state.py           # 全局状态管理
│   │   └── tools_registry.py          # 工具注册表
│   │
│   ├── tools/                         # 交易工具
│   │   ├── market_data_tool.py        # 市场数据
│   │   ├── portfolio_tool.py          # 投资组合
│   │   └── trading_tool.py            # 交易执行
│   │
│   ├── services/                      # 服务层
│   │   └── scheduler.py               # 调度服务
│   │
│   ├── notifications/                 # 通知系统
│   │   └── telegram_commands.py       # Telegram命令
│   │
│   └── memory/                        # 数据存储
│       └── store.py                   # 内存存储
│
├── docs/                              # 文档目录
│   ├── TELEGRAM_SETUP.md              # Telegram配置指南
│   ├── architecture.md                # 系统架构
│   ├── progress-log.md                # 开发进度
│   ├── todo.md                        # 待办事项
│   └── archive/                       # 归档文件
│       ├── implementation-reports/    # 实现报告
│       └── guides/                    # 指南文档
│
├── examples/                          # 示例代码
│   ├── monitoring/                    # 监控工具
│   └── *_demo.py                      # 各类演示
│
├── scripts/                           # 脚本工具
│   └── deprecated/                    # 已废弃脚本
│
└── tests/                             # 测试代码
    ├── unit/                          # 单元测试
    └── integration/                   # 集成测试
```

## 🔧 快速开始

### 本地开发

```bash
# 1. 安装依赖
pip install -e .

# 2. 运行测试
pytest tests/unit -v

# 3. 启动系统（需配置.env）
python live_trading_config.py
```

### 生产部署

```bash
# 连接服务器
ssh -i /path/to/key.pem ecs-user@8.222.49.26

# 部署更新
cd ~/lacopro
./deploy_complete_features.sh

# 检查服务
sudo systemctl status lacopro-trading
```

### 环境要求
- Python 3.11+
- 币安API密钥（需IP白名单）
- LLM API密钥（云雾AI 或 豆包AI）
- Telegram Bot Token

## 📚 文档

- **[Telegram配置](docs/TELEGRAM_SETUP.md)** - Telegram Bot完整配置指南
- **[系统架构](docs/architecture.md)** - 系统架构设计文档
- **[开发进度](docs/progress-log.md)** - 开发进度追踪
- **[待办事项](docs/todo.md)** - 任务列表

## 🔐 安全说明

- **API密钥管理**：所有密钥存储在 `config/.env`，禁止提交到Git
- **风险控制**：实时风险监控和限额管理
- **权限管理**：分级权限控制，高风险操作需审批
- **审计日志**：完整记录所有操作和决策过程
- **暂停机制**：支持完全暂停系统，紧急情况可立即停止

## 📝 开发规范

- 敏感配置使用环境变量，通过 `pydantic-settings` 管理
- 功能开发前在 `docs/todo.md` 登记任务
- 完成后更新 `docs/progress-log.md`
- 重大设计变更更新 `docs/architecture.md`
- 默认实现 dry-run 模式，真实交易需显式开启

## 🎯 路线图

- ✅ **Phase 1**: 核心架构和事件驱动系统
- ✅ **Phase 2**: Enhanced LLM Agent和Function Calling
- ✅ **Phase 3**: Telegram远程控制和通知系统
- ✅ **Phase 4**: 模型切换和暂停/恢复功能
- ✅ **Phase 5**: 三层记忆系统 + 智能摘要生成
- ✅ **Phase 6**: 智能重试机制 + 动态模型切换
- 🔜 **Phase 7**: 策略规则优化和动态风险管理
- 🔜 **Phase 8**: 多币种支持和风险分散

## 📊 测试覆盖

- ✅ 45个单元测试全部通过
- ✅ Enhanced LLM Agent集成测试 4/4
- ✅ 币安API连接验证通过
- ✅ Telegram命令功能验证通过
- ✅ 暂停/恢复机制验证通过

## 🆘 故障排查

### 服务无响应
```bash
sudo systemctl restart lacopro-trading
sudo journalctl -u lacopro-trading -n 100
```

### Telegram命令无响应
检查环境变量和网络连接：
```bash
echo $TELEGRAM_BOT_TOKEN
echo $TELEGRAM_CHAT_ID
curl -s https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getMe
```

### LLM API错误
查看详细日志：
```bash
sudo journalctl -u lacopro-trading -f | grep -E 'llm|error|exception'
```

---

**版本**: v1.6
**最后更新**: 2025-10-13
**维护团队**: LacoPro Development Team

## 📝 更新日志

### v1.6 (2025-10-13)
- ✨ **智能重试机制**：交易失败时自动反馈错误给AI，支持最多3次智能重试
- ✨ **动态模型切换**：修复模型切换功能，支持运行时无缝切换LLM模型（DeepSeek-V3、GPT-5、豆包）
- 🐛 **修复交易精度问题**：修复科学计数法导致的quantity格式化错误
- 🐛 **修复Laco聊天机器人初始化**：修复LacoAgent未正确初始化问题

### v1.5 (2025-10-11)
- ✨ 三层记忆系统 + 智能摘要生成
- ✨ 模型切换和暂停/恢复功能
