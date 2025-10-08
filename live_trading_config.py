#!/usr/bin/env python3
"""实盘交易启动配置"""

import asyncio
from lacopro.agent.orchestrator import Orchestrator
from lacopro.agent.context import ContextBuilder
from lacopro.agent.llm_reasoner import LLMReasoner
from lacopro.agent.enhanced_llm_reasoner import EnhancedLLMReasoner
from lacopro.agent.events import EventQueue
# 导入工具注册（会自动注册所有工具）
import lacopro.agent.tools_registry
from lacopro.config.logging import configure_logging
from lacopro.config.settings import get_settings
from lacopro.memory.store import Database
from lacopro.notifications import TelegramNotifier
from lacopro.risk import MarginSafetyRule, PositionLossRule, RiskEngine
from lacopro.services.risk_service import RiskService
from lacopro.services.scheduler import SchedulerService
from lacopro.tools.portfolio_tool import PortfolioTool
from lacopro.tools.trading_tool import TradingTool, TradingMode
import structlog

logger = structlog.get_logger("live_trading")

async def start_live_trading():
    """启动实盘交易系统"""
    
    configure_logging("INFO")
    logger.info("live_trading.start", mode="REAL")
    
    settings = get_settings()
    database = Database()
    await database.init_db()

    # 初始化工具 - 设置为实盘交易模式
    portfolio_tool = PortfolioTool(
        settings=settings,
        database=database,
    )
    
    # 关键：设置为REAL交易模式
    trading_tool = TradingTool(
        settings=settings,
        database=database,
        mode=TradingMode.REAL,  # 启用实盘交易
    )
    
    logger.info("trading_tool.mode", mode=trading_tool.mode.value)
    
    notifier = TelegramNotifier(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
    )
    
    risk_engine = RiskEngine(
        [
            PositionLossRule(),
            MarginSafetyRule(),
        ],
        notifier=notifier,
    )

    queue = EventQueue()
    risk_service = RiskService(
        portfolio_tool=portfolio_tool,
        risk_engine=risk_engine,
        queue=queue,
        database=database,
    )

    context_builder = ContextBuilder(portfolio_tool)
    # 使用增强版LLM推理器（支持Function Calling和多轮推理）
    reasoner = EnhancedLLMReasoner(
        settings=settings,
        provider="yunwu",
        max_reasoning_rounds=3,  # 最多3轮推理（节约token）
        enable_function_calling=True
    )

    orchestrator = Orchestrator(
        queue=queue,
        risk_service=risk_service,
        database=database,
        context_builder=context_builder,
        reasoner=reasoner,
        trading_tool=trading_tool,
        notifier=notifier,
    )
    
    scheduler = SchedulerService(orchestrator.queue)
    # 每30分钟执行一次tick检查
    scheduler.schedule_tick(1800, payload={"note": "live trading tick every 30min"})
    scheduler.start()

    logger.info("live_trading.system_ready",
               trading_mode=trading_tool.mode.value,
               tick_interval="30min")
    
    try:
        await orchestrator.start()
    except KeyboardInterrupt:
        logger.info("live_trading.shutdown_requested")
    finally:
        await scheduler.shutdown()
        logger.info("live_trading.stopped")

if __name__ == "__main__":
    asyncio.run(start_live_trading())
