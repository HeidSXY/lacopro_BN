#!/usr/bin/env python3
"""LacoPro启动脚本 - 集成Laco聊天机器人。

完整启动投资Agent + Telegram Bot + Laco聊天机器人。
"""

from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path

import structlog

# 添加src到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from lacopro.config.settings import get_settings
from lacopro.memory.store import Database
from lacopro.agent.orchestrator import Orchestrator
from lacopro.agent.events import EventQueue
from lacopro.tools.portfolio_tool import PortfolioTool
from lacopro.tools.market_data_tool import MarketDataTool
from lacopro.notifications.telegram_commands import TelegramCommandHandler
from lacopro.laco_chatbot.agent import LacoAgent

logger = structlog.get_logger("startup")


class LacoProSystem:
    """LacoPro系统 - 完整集成。"""

    def __init__(self):
        """初始化系统。"""
        self.settings = get_settings()
        self.running = False

        # 核心组件
        self.database: Database | None = None
        self.event_queue: EventQueue | None = None
        self.orchestrator: Orchestrator | None = None
        self.telegram_handler: TelegramCommandHandler | None = None
        self.laco_agent: LacoAgent | None = None

        # 工具
        self.portfolio_tool: PortfolioTool | None = None
        self.market_data_tool: MarketDataTool | None = None

    async def initialize(self):
        """初始化所有组件。"""
        logger.info("system.initializing")

        try:
            # 1. 初始化数据库
            logger.info("initializing.database")
            self.database = Database()
            await self.database.init_db()

            # 2. 初始化EventQueue
            logger.info("initializing.event_queue")
            self.event_queue = EventQueue()

            # 3. 初始化工具
            logger.info("initializing.tools")
            self.portfolio_tool = PortfolioTool(
                settings=self.settings,
                database=self.database,
            )
            self.market_data_tool = MarketDataTool(settings=self.settings)

            # 4. 初始化Laco聊天机器人 ✨
            logger.info("initializing.laco_agent")
            self.laco_agent = LacoAgent(
                settings=self.settings,
                database=self.database,
            )
            logger.info("laco_agent.initialized", status="ready")

            # 5. 初始化Orchestrator
            logger.info("initializing.orchestrator")
            self.orchestrator = Orchestrator(
                settings=self.settings,
                database=self.database,
                event_queue=self.event_queue,
                portfolio_tool=self.portfolio_tool,
                market_data_tool=self.market_data_tool,
            )

            # 6. 初始化Telegram Bot (集成Laco)
            logger.info("initializing.telegram_bot")
            self.telegram_handler = TelegramCommandHandler(
                token=self.settings.telegram_bot_token,
                chat_id=self.settings.telegram_chat_id,
                event_queue=self.event_queue,
                portfolio_tool=self.portfolio_tool,
                market_data_tool=self.market_data_tool,
                database=self.database,
                laco_agent=self.laco_agent,  # ← 集成Laco
                bot_username="laco",  # ← Bot用户名
            )

            logger.info(
                "system.initialized",
                components=[
                    "database",
                    "event_queue",
                    "portfolio_tool",
                    "market_data_tool",
                    "laco_agent ✨",
                    "orchestrator",
                    "telegram_bot",
                ],
            )

        except Exception as exc:
            logger.exception("system.initialization_failed", error=str(exc))
            raise

    async def start(self):
        """启动系统。"""
        logger.info("system.starting")
        self.running = True

        try:
            # 启动Telegram Bot
            logger.info("starting.telegram_bot")
            await self.telegram_handler.start()

            logger.info(
                "system.started",
                status="running",
                features=["投资Agent", "Telegram命令", "Laco聊天机器人 ✨"],
            )

        except Exception as exc:
            logger.exception("system.start_failed", error=str(exc))
            raise

    async def stop(self):
        """停止系统。"""
        logger.info("system.stopping")
        self.running = False

        try:
            # 停止Telegram Bot
            if self.telegram_handler:
                await self.telegram_handler.stop()
                logger.info("telegram_bot.stopped")

            # 关闭Laco Agent
            if self.laco_agent:
                await self.laco_agent.close()
                logger.info("laco_agent.closed")

            # 关闭数据库
            if self.database:
                await self.database.close()
                logger.info("database.closed")

            logger.info("system.stopped")

        except Exception as exc:
            logger.exception("system.stop_error", error=str(exc))

    async def run(self):
        """运行系统主循环。"""
        await self.initialize()
        await self.start()

        # 保持运行
        try:
            while self.running:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            logger.info("system.keyboard_interrupt")
        finally:
            await self.stop()


async def main():
    """主函数。"""
    logger.info("=" * 60)
    logger.info("🚀 LacoPro AI投资系统启动")
    logger.info("✨ 集成Laco聊天机器人")
    logger.info("=" * 60)

    system = LacoProSystem()

    # 设置信号处理
    def signal_handler(sig, frame):
        logger.info("signal.received", signal=sig)
        system.running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        await system.run()
    except Exception as exc:
        logger.exception("main.error", error=str(exc))
        sys.exit(1)

    logger.info("main.exit")


if __name__ == "__main__":
    asyncio.run(main())
