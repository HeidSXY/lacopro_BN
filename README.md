# LacoPro: Event-Driven Autonomous Trading Agent

**LacoPro** is a production-grade, multi-agent system designed for autonomous cryptocurrency trading and analysis. Built on a robust **Event-Driven Architecture**, it orchestrates LLM-based reasoning loops with real-time market data to execute complex trading strategies 24/7.

> **Note**: This repository contains the core architectural components of the system. Sensitive algorithms and proprietary strategy modules have been omitted for open-source viewing.

## 🏗 System Architecture

LacoPro moves beyond simple "chatbot" interactions by implementing a cyclical cognitive loop: **Observe → Reason → Act → Reflect**.

```mermaid
graph TD
    subgraph Core System
        EQ[Event Queue] --> ORCH[Orchestrator]
        ORCH --> CTX[Context Builder]
        CTX --> LLM[Enhanced LLM Reasoner]
        
        LLM -- "Reasoning & Plan" --> DEC[Decision Engine]
        DEC -- "Tool Calls" --> TE[Tool Executor]
        
        TE --> MKT[Market Data Tool]
        TE --> PF[Portfolio Tool]
        TE --> TRD[Trading Tool]
        
        TE -- "Execution Result" --> EQ
    end

    subgraph Memory Systems
        MEM[3-Layer Memory]
        LLM <--> MEM
    end

    subgraph Safety Layer
        RISK[Risk Engine]
        ORCH --> RISK
        TE --> RISK
    end
```

## 🚀 Key Features

### 1. Robust Event-Driven Orchestration
Unlike linear scripts, LacoPro uses an asynchronous `Orchestrator` that consumes varied events (Market Ticks, Telegram Commands, Risk Alerts). This ensures the system remains responsive even during heavy reasoning tasks.

*   **Code Spotlight**: `src/lacopro/agent/orchestrator.py`

### 2. Enhanced LLM Reasoning Loop
The `EnhancedLLMReasoner` implements a **multi-turn cognitive process**. It doesn't just "guess"; it iteratively:
1.  Analyzes the context.
2.  Proposes a hypothesis.
3.  Calls tools to verify data (e.g., "Check current volume").
4.  Refines the plan based on tool outputs.
5.  Executes the final decision.

*   **Capacity**: Supports up to 10 rounds of reasoning per decision.
*   **Resilience**: Auto-downgrades to safer actions if reasoning acts irregularly.

### 3. Three-Layer Memory System
To prevent "amnesia" common in LLM bots, LacoPro maintains:
-   **Short-term**: Recent decision logs (last 5 actions).
-   **Mid-term**: 7-day performance summaries.
-   **Long-term**: Historical strategic bias and performance stats.

### 4. Enterprise-Grade Engineering
-   **Safety First**: `RiskEngine` pre-validates every order against margin limits and position sizing rules.
-   **Observability**: Structured logging via `structlog` and real-time Telegram notifications.
-   **Reliability**: `Tenacity` based retries for all network interactions.

## 📂 Project Structure

```bash
lacopro/
├── src/lacopro/
│   ├── agent/           # Core Multi-Agent Logic (Orchestrator, Reasoner)
│   ├── config/          # Pydantic-based Settings Management
│   ├── tools/           # Modular Tool Definitions (Market, Portfolio)
│   ├── services/        # Background Services (Scheduler, Risk)
│   ├── memory/          # SQLite-backed Memory Stores
│   └── notifications/   # Multi-channel Notification System
├── tests/               # Unit and Integration Tests
├── main.py              # Application Entrypoint
└── pyproject.toml       # Dependency Management
```

## 🛠 Getting Started

This open-source version is configured to run in **Simulation Mode** by default.

### Prerequisites
- Python 3.9+
- An LLM API Key (OpenAI compatible, e.g., DeepSeek, GPT-4)

### Setup

1.  **Clone the repository**:
    ```bash
    git clone https://github.com/yourusername/lacopro.git
    cd lacopro
    ```

2.  **Install dependencies**:
    ```bash
    pip install -e .
    ```

3.  **Configure Environment**:
    ```bash
    cp src/lacopro/config/.env.example src/lacopro/config/.env
    # Edit .env with your API keys
    ```

4.  **Run the Agent**:
    ```bash
    python main.py
    ```

## ⚠️ Disclaimer

This software is for **educational and portfolio demonstration purposes only**. It is not financial advice. The authors are not responsible for any financial losses incurred through the use of this software.

## 📄 License

MIT License
