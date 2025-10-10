# LacoPro 项目结构说明

## 📁 项目根目录结构

```
lacopro/
├── README.md                      # 项目主文档
├── pyproject.toml                 # Python项目配置
├── live_trading_config.py         # 🚀 生产环境配置（主入口）
├── deploy_complete_features.sh    # ✅ 当前部署脚本
├── lacopro.db                     # SQLite数据库
│
├── src/lacopro/                   # 核心代码
│   ├── agent/                     # AI Agent核心
│   ├── tools/                     # 交易工具
│   ├── services/                  # 服务层
│   ├── notifications/             # 通知系统
│   └── memory/                    # 数据存储
│
├── docs/                          # 📚 文档目录
│   ├── TELEGRAM_SETUP.md          # Telegram配置指南
│   ├── MODEL_SWITCHING_SUMMARY.md # 模型切换功能说明
│   ├── architecture.md            # 系统架构文档
│   ├── progress-log.md            # 开发进度日志
│   ├── todo.md                    # 待办事项
│   ├── initial-proposal.md        # 初始项目方案
│   └── archive/                   # 归档文件
│       ├── agent_optimization.tar.gz
│       └── telegram_notification_update.tar.gz
│
├── scripts/                       # 🔧 脚本目录
│   ├── deprecated/                # 已废弃脚本
│   │   ├── deploy_model_switching.sh      # (已废弃) 模型切换部署
│   │   ├── deploy_telegram_service.sh     # (已废弃) Telegram服务部署
│   │   ├── deploy_new_commands.sh         # (已废弃) 新命令部署
│   │   ├── deploy_batch2_commands.sh      # (已废弃) 批次2命令部署
│   │   └── start_telegram_commands.py     # (已废弃) Telegram命令启动
│   └── test_llm_apis.py           # LLM API测试脚本
│
├── examples/                      # 💡 示例代码
│   ├── monitoring/                # 监控工具
│   │   ├── live_monitor.py        # 实时监控
│   │   ├── monitor_dashboard.py   # 监控面板
│   │   └── quick_status.py        # 快速状态查看
│   ├── enhanced_agent_demo.py     # 增强Agent示例
│   ├── investment_decision_demo.py # 投资决策示例
│   ├── test_agent_optimization.py # Agent优化测试
│   └── ...其他示例
│
└── tests/                         # 🧪 测试代码
    └── ...测试文件
```

## 🚀 核心文件说明

### 生产环境
- **`live_trading_config.py`**: 生产环境主配置文件，系统启动入口
- **`deploy_complete_features.sh`**: 当前使用的完整部署脚本

### 源代码目录 (`src/lacopro/`)
```
src/lacopro/
├── agent/
│   ├── orchestrator.py              # 核心编排器
│   ├── enhanced_llm_reasoner.py     # 增强LLM推理器
│   ├── trading_state.py             # ✨ 全局交易状态管理
│   ├── conversation_manager.py      # 对话管理
│   ├── prompt_templates.py          # 提示词模板
│   ├── safety_guards.py             # 安全防护
│   ├── function_calling.py          # 函数调用
│   └── tool_executor.py             # 工具执行器
│
├── tools/
│   ├── trading_tool.py              # 交易执行工具
│   ├── market_data_tool.py          # 市场数据工具
│   └── base.py                      # 工具基类
│
├── services/
│   ├── scheduler.py                 # ✨ 调度服务（集成暂停功能）
│   ├── event_queue.py               # 事件队列
│   └── model_manager.py             # 模型管理器
│
├── notifications/
│   └── telegram_commands.py         # ✨ Telegram命令处理（完整10个命令）
│
└── memory/
    └── store.py                     # 数据存储
```

## 📚 文档说明

### 核心文档
- **`TELEGRAM_SETUP.md`**: Telegram Bot完整配置指南
- **`MODEL_SWITCHING_SUMMARY.md`**: LLM模型切换功能说明
- **`architecture.md`**: 系统架构设计文档
- **`progress-log.md`**: 开发进度追踪

### 参考文档
- **`initial-proposal.md`**: 项目初始方案
- **`todo.md`**: 待办事项列表

## 🔧 脚本说明

### 当前使用
- **`deploy_complete_features.sh`**: 部署完整功能（pause/resume + 所有Telegram命令）

### 已废弃脚本
以下脚本已移至 `scripts/deprecated/`，仅供参考：
- `deploy_model_switching.sh`: 早期模型切换部署
- `deploy_telegram_service.sh`: 早期Telegram服务部署
- `deploy_new_commands.sh`: 早期命令部署
- `deploy_batch2_commands.sh`: 批次2命令部署
- `start_telegram_commands.py`: 独立Telegram命令启动

## 💡 示例代码

### 监控工具 (`examples/monitoring/`)
- **`live_monitor.py`**: 实时系统监控
- **`monitor_dashboard.py`**: 监控仪表板
- **`quick_status.py`**: 快速状态查看

### 演示代码
- **`enhanced_agent_demo.py`**: 增强Agent功能演示
- **`investment_decision_demo.py`**: 投资决策流程演示
- **`test_agent_optimization.py`**: Agent优化测试

## 🎯 Telegram命令功能

系统支持以下10个完整Telegram命令：

### 📊 查看状态
- `/status` - 系统状态总览
- `/portfolio` - 账户详情和持仓
- `/positions` - 持仓详细信息
- `/opportunities` - 当前机会币种
- `/history [条数]` - 交易历史记录

### 🚀 执行操作
- `/trigger` - 手动触发交易流程
- `/pause` - **完全暂停系统** (不触发、不推理、不交易)
- `/resume` - 恢复正常交易

### 🤖 模型管理
- `/switch_model` - 查看和切换LLM模型
- `/model_status` - 查看当前模型状态

### 💡 帮助
- `/help` - 查看完整命令列表

## ✨ 最新功能

### Phase 3: Pause/Resume功能
- **全局状态管理**: `trading_state.py` 单例模式管理系统状态
- **调度器集成**: `scheduler.py` 检查状态，暂停时不发送tick事件
- **完整暂停模式**: ACTIVE (正常交易) / PAUSED (完全暂停)
- **Telegram控制**: `/pause` 和 `/resume` 命令完整实现

## 🔄 部署流程

当前部署使用 `deploy_complete_features.sh`：

```bash
# 部署所有功能
./deploy_complete_features.sh

# 上传文件:
# - trading_state.py (新增)
# - scheduler.py (pause集成)
# - telegram_commands.py (完整命令)
# - live_trading_config.py (配置)

# 自动执行:
# 1. 文件上传
# 2. Python语法检查
# 3. 重启lacopro-trading服务
# 4. 显示服务状态和日志
```

## 📝 更新日志

### 2025-10-10
- ✅ 完成Pause/Resume功能实现
- ✅ 所有10个Telegram命令部署完成
- ✅ 项目结构整理和文档归档
- ✅ 创建PROJECT_STRUCTURE.md说明文档
- ✅ 生产环境部署成功

---

更多详细信息请参考各子目录中的具体文档。
