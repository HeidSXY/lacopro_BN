# LacoPro: 事件驱动的自主交易 Agent 系统

> Language: [English](README.md) | [中文](README_CN.md)

**LacoPro** 是一个生产级的多 Agent 协同系统，专为加密货币市场的自主交易和分析而设计。系统构建于健壮的 **事件驱动架构 (Event-Driven Architecture)** 之上，通过编排 LLM（大型语言模型）的多轮推理循环与实时市场数据，实现 7x24 小时的复杂交易策略执行。

> **注意**: 本仓库展示了系统的核心架构组件与工程设计模式。部分敏感算法与专有策略模块已做脱敏处理，以供开源研究与技术交流。

## 🏗 系统架构

LacoPro 超越了简单的线性脚本或问答机器人，它实现了一个完整的认知闭环：**观察 (Observe) → 推理 (Reason) → 行动 (Act) → 反思 (Reflect)**。

```mermaid
graph TD
    subgraph Core System (核心系统)
        EQ[Event Queue / 事件队列] --> ORCH[Orchestrator / 编排器]
        ORCH --> CTX[Context Builder / 上下文构建]
        CTX --> LLM[Enhanced LLM Reasoner / 增强推理引擎]
        
        LLM -- "Reasoning & Plan / 推理规划" --> DEC[Decision Engine / 决策引擎]
        DEC -- "Tool Calls / 工具调用" --> TE[Tool Executor / 工具执行]
        
        TE --> MKT[Market Data Tool / 市场数据]
        TE --> PF[Portfolio Tool / 投资组合]
        TE --> TRD[Trading Tool / 交易执行]
        
        TE -- "Execution Result / 执行结果" --> EQ
    end

    subgraph Memory Systems (记忆系统)
        MEM[3-Layer Memory / 三层记忆]
        LLM <--> MEM
    end

    subgraph Safety Layer (安全层)
        RISK[Risk Engine / 风控引擎]
        ORCH --> RISK
        TE --> RISK
    end
```

## 🚀 核心特性

### 1. 健壮的事件驱动编排
不同于传统的轮询脚本，LacoPro 采用异步 `Orchestrator` 来消费多种类型的事件（市场 Tick、Telegram 指令、风控警报）。即使在进行繁重的推理任务时，系统依然能保持对外界的高响应度。

*   **核心代码**: `src/lacopro/agent/orchestrator.py`

### 2. 增强型 LLM 推理循环
`EnhancedLLMReasoner` 实现了 **多轮认知过程 (Multi-turn Cognitive Process)**。它不会简单地猜测结果，而是迭代式地进行：
1.  分析当前上下文。
2.  提出假设。
3.  调用工具验证数据（例如：“检查当前成交量”）。
4.  根据工具返回优化计划。
5.  执行最终决策。

*   **能力**: 支持单次决策最多 10 轮推理。
*   **韧性**: 如推理出现异常，自动降级到保守的安全动作。

### 3. 三层记忆系统
为了解决 LLM 机器人常见的“健忘”问题，LacoPro 维护了三级记忆：
-   **短期记忆**: 最近 5 次的决策日志。
-   **中期记忆**: 7 天内的性能总结与关键事件。
-   **长期记忆**: 历史策略偏好与长期统计数据。

### 4. 企业级工程实践
-   **安全优先**: `RiskEngine` 在每一笔订单执行前，都会校验保证金限制与仓位管理规则。
-   **可观测性**: 基于 `structlog` 的结构化日志，以及实时的 Telegram 通知系统。
-   **可靠性**: 所有网络交互均集成了 `Tenacity` 重试机制。

## 📂 项目结构

```bash
lacopro/
├── src/lacopro/
│   ├── agent/           # 核心多 Agent 逻辑 (Orchestrator, Reasoner)
│   ├── config/          # 基于 Pydantic 的配置管理
│   ├── tools/           # 模块化工具定义 (Market, Portfolio)
│   ├── services/        # 后台服务 (Scheduler, Risk)
│   ├── memory/          # 基于 SQLite 的记忆存储
│   └── notifications/   # 多渠道通知系统
├── tests/               # 单元测试与集成测试
├── main.py              # 程序入口
└── pyproject.toml       # 依赖管理
```

## 🛠 快速开始

本开源版本默认配置为 **模拟模式 (Simulation Mode)** 运行。

### 前置要求
- Python 3.9+
- 一个 LLM API Key (兼容 OpenAI 格式，如 DeepSeek, GPT-4)

### 安装与运行

1.  **克隆仓库**:
    ```bash
    git clone https://github.com/yourusername/lacopro.git
    cd lacopro
    ```

2.  **安装依赖**:
    ```bash
    pip install -e .
    ```

3.  **配置环境**:
    ```bash
    cp src/lacopro/config/.env.example src/lacopro/config/.env
    # 编辑 .env 文件填入您的 API Key
    ```

4.  **启动 Agent**:
    ```bash
    python main.py
    ```

## ⚠️ 免责声明

本软件仅供 **教育用途与技术展示 (Portfolio Demonstration)**。且不构成任何金融建议。作者不对使用本软件产生的任何资金损失负责。

## 📄 许可证

MIT License
