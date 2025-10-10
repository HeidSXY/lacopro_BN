#!/usr/bin/env python3
"""Telegram命令处理器独立启动脚本"""

import asyncio
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from lacopro.config.settings import get_settings
from lacopro.config.logging import configure_logging
from lacopro.notifications.telegram_commands import TelegramCommandHandler
from lacopro.agent.events import EventQueue
from lacopro.tools.portfolio_tool import PortfolioTool
from lacopro.services.scheduler import SchedulerService
from lacopro.memory.store import Database
import structlog

logger = structlog.get_logger("telegram_commands_main")


async def main():
    """主函数"""
    configure_logging("INFO")

    # 从settings获取配置
    settings = get_settings()

    logger.info(
        "telegram_commands.starting",
        bot_token_exists=bool(settings.telegram_bot_token),
        chat_id=settings.telegram_chat_id
    )

    # 初始化依赖（这些会被命令使用）
    database = Database()
    await database.init_db()

    # 创建EventQueue（用于/trigger命令）
    event_queue = EventQueue()

    # 创建PortfolioTool（用于/portfolio命令）
    portfolio_tool = PortfolioTool(
        settings=settings,
        database=database,
    )

    # 创建SchedulerService（用于/status命令获取下次触发时间）
    # 注意：这里创建的scheduler不会实际运行，只是为了让命令能查询状态
    scheduler_service = SchedulerService(event_queue)

    # 创建并启动命令处理器
    handler = TelegramCommandHandler(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
        event_queue=event_queue,
        portfolio_tool=portfolio_tool,
        scheduler_service=scheduler_service
    )

    try:
        await handler.start()
    except KeyboardInterrupt:
        logger.info("telegram_commands.interrupt_received")
    except Exception as e:
        logger.exception("telegram_commands.error", error=str(e))
    finally:
        await handler.close()
        await portfolio_tool.close()
        logger.info("telegram_commands.stopped")


if __name__ == "__main__":
    asyncio.run(main())
