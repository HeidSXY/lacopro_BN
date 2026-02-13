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
from lacopro.notifications.telegram_commands import TelegramCommandHandler
from lacopro.laco_chatbot.agent import LacoAgent
from lacopro.risk import MarginSafetyRule, PositionLossRule, RiskEngine
from lacopro.services.risk_service import RiskService
from lacopro.services.scheduler import SchedulerService
from lacopro.tools.portfolio_tool import PortfolioTool
from lacopro.tools.market_data_tool import MarketDataTool
from lacopro.tools.trading_tool import TradingTool, TradingMode
import structlog

logger = structlog.get_logger("live_trading")

async def start_live_trading():
    """启动实盘交易系统"""
    
    configure_logging("INFO")
    logger.info("system.start", version="2.0.0-portfolio", mode="EVENT_DRIVEN")
    
    settings = get_settings()
    database = Database()
    await database.init_db()

    # 初始化工具 - 设置为实盘交易模式
    portfolio_tool = PortfolioTool(
        settings=settings,
        database=database,
    )

    market_data_tool = MarketDataTool(
        settings=settings,
    )

    # ⚠️ 关键：将工具实例注册到tools_registry，供LLM Function Calling使用
    from lacopro.agent.tools_registry import set_tool_instances
    # 获取当前event loop，供tools_registry在线程池中使用
    event_loop = asyncio.get_running_loop()
    set_tool_instances(
        portfolio_tool=portfolio_tool,
        market_data_tool=market_data_tool,
        event_loop=event_loop  # 传递event loop引用，避免跨loop调用问题
    )
    logger.info("tools_registry.instances_set",
                has_portfolio=True,
                has_market_data=True,
                has_event_loop=True)

    # 关键：设置为REAL交易模式
    trading_tool = TradingTool(
        settings=settings,
        database=database,
        mode=TradingMode.REAL,  # 启用实盘交易
    )
    
    logger.info("trading_tool.mode", mode=trading_tool.mode.value)
    
    # 中文群组通知器（主群组）
    notifier = TelegramNotifier(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
    )

    # 英文群组通知器（可选）
    en_notifier = None
    if settings.telegram_en_chat_id:
        en_notifier = TelegramNotifier(
            token=settings.telegram_bot_token,
            chat_id=settings.telegram_en_chat_id,
        )
        logger.info("telegram_notifier.en_group_enabled", chat_id=settings.telegram_en_chat_id)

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

    context_builder = ContextBuilder(
        portfolio_tool,
        market_data_tool=market_data_tool  # 添加市场数据工具，用于获取市场快照
    )
    # 使用增强版LLM推理器（支持Function Calling和多轮推理）
    reasoner = EnhancedLLMReasoner(
        settings=settings,
        database=database,  # 传入database用于决策增强（诊断+方案生成）
        provider="yunwu",
        max_reasoning_rounds=10,  # 最多10轮推理（给AI最大的自主决策空间）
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
        en_notifier=en_notifier,  # 英文群组（可选）
    )
    
    scheduler = SchedulerService(orchestrator.queue)
    # 每6小时执行一次tick检查
    scheduler.schedule_tick(21600, payload={"note": "live trading tick every 6hours"})
    scheduler.start()

    # 初始化Laco聊天机器人
    laco_agent = LacoAgent(
        settings=settings,
        database=database
    )

    # 启动Telegram命令处理器（与主服务共享EventQueue）
    telegram_handler = TelegramCommandHandler(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
        en_chat_id=settings.telegram_en_chat_id,  # 英文群组ID
        event_queue=queue,  # 共享EventQueue，这样/trigger可以触发交易
        portfolio_tool=portfolio_tool,
        scheduler_service=scheduler,
        market_data_tool=market_data_tool,  # 用于/opportunities命令
        database=database,  # 用于/history命令
        laco_agent=laco_agent  # Laco聊天机器人
    )

    # 在后台启动Telegram命令处理器
    telegram_task = asyncio.create_task(telegram_handler.start())

    logger.info("live_trading.system_ready",
               trading_mode=trading_tool.mode.value,
               tick_interval="6hours",
               telegram_commands_enabled=True)

    try:
        await orchestrator.start()
    except KeyboardInterrupt:
        logger.info("live_trading.shutdown_requested")
    finally:
        # 停止Telegram命令处理器
        await telegram_handler.stop()
        telegram_task.cancel()
        try:
            await telegram_task
        except asyncio.CancelledError:
            pass

        await scheduler.shutdown()
        logger.info("live_trading.stopped")

if __name__ == "__main__":
    asyncio.run(main())
