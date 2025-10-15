"""只读工具工厂 - 创建只读版本的投资系统工具。

安全保证：
1. 所有工具只能查询，不能执行交易
2. 即使Laco出现bug，也不会影响投资系统
3. 工具调用失败不会抛出异常，而是返回错误信息
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import structlog

from lacopro.config.settings import Settings, get_settings
from lacopro.memory.store import Database
from lacopro.tools.market_data_tool import MarketDataTool
from lacopro.tools.portfolio_tool import PortfolioTool

logger = structlog.get_logger("readonly_tools")


class ReadOnlyPortfolioTool:
    """只读的账户查询工具 - 封装PortfolioTool。

    安全特性：
    - 只暴露查询方法，不暴露交易方法
    - 异常捕获和友好错误信息
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        database: Optional[Database] = None,
    ):
        self.settings = settings or get_settings()
        self.database = database
        self._tool = PortfolioTool(
            settings=self.settings,
            database=self.database,
        )
        logger.info("readonly_portfolio_tool.initialized")

    async def get_summary(self) -> Dict[str, Any]:
        """获取账户摘要（安全包装）。

        Returns:
            账户摘要数据，如果失败返回错误信息
        """
        try:
            snapshot = await self._tool.fetch_snapshot()
            return {
                "success": True,
                "data": {
                    "total_equity": snapshot.total_equity,
                    "available_cash": snapshot.available_cash,
                    "positions_count": len(snapshot.positions),
                    "positions": [
                        {
                            "symbol": p.symbol,
                            "quantity": p.quantity,
                            "entry_price": p.entry_price,
                            "current_price": p.current_price,
                            "unrealized_pnl": p.unrealized_pnl,
                            "unrealized_pnl_percent": p.unrealized_pnl_percent,
                        }
                        for p in snapshot.positions
                    ],
                },
            }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_portfolio.get_summary_failed", error=str(exc))
            return {
                "success": False,
                "error": f"获取账户信息失败: {str(exc)}",
            }

    async def get_positions(self) -> Dict[str, Any]:
        """获取当前持仓（安全包装）。"""
        try:
            snapshot = await self._tool.fetch_snapshot()
            return {
                "success": True,
                "data": {
                    "positions": [
                        {
                            "symbol": p.symbol,
                            "quantity": p.quantity,
                            "entry_price": p.entry_price,
                            "current_price": p.current_price,
                            "unrealized_pnl": p.unrealized_pnl,
                            "pnl_percent": p.unrealized_pnl_percent,
                        }
                        for p in snapshot.positions
                    ],
                },
            }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_portfolio.get_positions_failed", error=str(exc))
            return {
                "success": False,
                "error": f"获取持仓失败: {str(exc)}",
            }


class ReadOnlyMarketDataTool:
    """只读的市场数据工具 - 封装MarketDataTool。

    天然只读：MarketDataTool本身就只有查询功能。
    """

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._tool = MarketDataTool(settings=self.settings)
        logger.info("readonly_market_data_tool.initialized")

    async def get_price(self, symbol: str) -> Dict[str, Any]:
        """获取当前价格（安全包装）。

        Args:
            symbol: 交易对符号，如 "BTCUSDT"

        Returns:
            价格数据，如果失败返回错误信息
        """
        try:
            ticker = await self._tool.fetch_ticker(symbol)
            return {
                "success": True,
                "data": {
                    "symbol": symbol,
                    "last_price": ticker.last_price,
                    "price_change_24h": ticker.price_change,
                    "price_change_percent_24h": ticker.price_change_percent,
                    "volume_24h": ticker.volume,
                    "high_24h": ticker.high_price,
                    "low_24h": ticker.low_price,
                },
            }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_market.get_price_failed", symbol=symbol, error=str(exc))
            return {
                "success": False,
                "error": f"获取{symbol}价格失败: {str(exc)}",
            }

    async def get_multiple_prices(self, symbols: list[str]) -> Dict[str, Any]:
        """批量获取价格（安全包装）。

        Args:
            symbols: 交易对列表

        Returns:
            多个交易对的价格数据
        """
        try:
            tickers = await self._tool.fetch_tickers(symbols)
            return {
                "success": True,
                "data": {
                    symbol: {
                        "last_price": ticker.last_price,
                        "price_change_percent_24h": ticker.price_change_percent,
                        "volume_24h": ticker.volume,
                    }
                    for symbol, ticker in tickers.items()
                },
            }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_market.get_multiple_prices_failed", error=str(exc))
            return {
                "success": False,
                "error": f"批量获取价格失败: {str(exc)}",
            }


class ReadOnlyHistoryTool:
    """只读的历史查询工具 - 查询交易历史和AI决策记录。

    安全特性：
    - 只查询历史数据，不能修改
    - 异常捕获和友好错误信息
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        database: Optional[Database] = None,
    ):
        self.settings = settings or get_settings()
        self.database = database
        logger.info("readonly_history_tool.initialized")

    async def get_recent_trades(
        self,
        limit: int = 10,
        symbol: Optional[str] = None,
    ) -> Dict[str, Any]:
        """获取最近的交易记录。

        Args:
            limit: 返回数量
            symbol: 可选，筛选特定币种

        Returns:
            交易记录列表
        """
        try:
            if not self.database:
                return {
                    "success": False,
                    "error": "数据库未初始化",
                }

            from sqlmodel import select
            from lacopro.memory.models import TradeLog

            async with self.database.session() as session:
                query = select(TradeLog).order_by(TradeLog.executed_at.desc())
                if symbol:
                    query = query.where(TradeLog.symbol == symbol)
                query = query.limit(limit)

                result = await session.exec(query)
                trades = result.all()

                return {
                    "success": True,
                    "data": {
                        "trades": [
                            {
                                "symbol": t.symbol,
                                "side": t.side,
                                "quantity": t.quantity,
                                "price": t.price,
                                "time": t.executed_at.strftime("%Y-%m-%d %H:%M"),
                                "order_id": t.order_id,
                            }
                            for t in trades
                        ],
                    },
                }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_history.get_recent_trades_failed", error=str(exc))
            return {
                "success": False,
                "error": f"获取交易历史失败: {str(exc)}",
            }

    async def get_trade_summary(
        self,
        days: int = 7,
    ) -> Dict[str, Any]:
        """获取交易汇总统计。

        Args:
            days: 统计天数

        Returns:
            交易统计数据
        """
        try:
            if not self.database:
                return {
                    "success": False,
                    "error": "数据库未初始化",
                }

            from datetime import datetime, timedelta
            from sqlmodel import select, func
            from lacopro.memory.models import TradeLog

            since = datetime.utcnow() - timedelta(days=days)

            async with self.database.session() as session:
                # 统计交易次数
                count_query = select(func.count(TradeLog.id)).where(
                    TradeLog.executed_at >= since
                )
                count_result = await session.exec(count_query)
                total_trades = count_result.one()

                # 统计买入/卖出次数
                buy_query = select(func.count(TradeLog.id)).where(
                    TradeLog.executed_at >= since,
                    TradeLog.side == "BUY",
                )
                buy_result = await session.exec(buy_query)
                buy_count = buy_result.one()

                sell_query = select(func.count(TradeLog.id)).where(
                    TradeLog.executed_at >= since,
                    TradeLog.side == "SELL",
                )
                sell_result = await session.exec(sell_query)
                sell_count = sell_result.one()

                return {
                    "success": True,
                    "data": {
                        "period_days": days,
                        "total_trades": total_trades,
                        "buy_count": buy_count,
                        "sell_count": sell_count,
                    },
                }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_history.get_trade_summary_failed", error=str(exc))
            return {
                "success": False,
                "error": f"获取交易统计失败: {str(exc)}",
            }


class ReadOnlySystemStatusTool:
    """只读的系统状态工具 - 查询系统运行情况。

    安全特性：
    - 只查询状态数据，不能修改系统
    - 异常捕获和友好错误信息
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        database: Optional[Database] = None,
    ):
        self.settings = settings or get_settings()
        self.database = database
        logger.info("readonly_system_status_tool.initialized")

    async def get_system_activity(self) -> Dict[str, Any]:
        """获取系统最近活动状态。

        Returns:
            系统活动摘要
        """
        try:
            if not self.database:
                return {
                    "success": False,
                    "error": "数据库未初始化",
                }

            from sqlmodel import select
            from lacopro.memory.models import TradeLog, TradingPlanRecord

            async with self.database.session() as session:
                # 最近一笔交易
                last_trade_query = (
                    select(TradeLog).order_by(TradeLog.executed_at.desc()).limit(1)
                )
                last_trade_result = await session.exec(last_trade_query)
                last_trade = last_trade_result.first()

                # 最近一次决策
                last_plan_query = (
                    select(TradingPlanRecord)
                    .order_by(TradingPlanRecord.created_at.desc())
                    .limit(1)
                )
                last_plan_result = await session.exec(last_plan_query)
                last_plan = last_plan_result.first()

                return {
                    "success": True,
                    "data": {
                        "last_trade": (
                            {
                                "time": last_trade.executed_at.strftime(
                                    "%Y-%m-%d %H:%M"
                                ),
                                "action": f"{last_trade.side} {last_trade.symbol}",
                                "detail": f"{last_trade.quantity}@{last_trade.price}",
                            }
                            if last_trade
                            else None
                        ),
                        "last_decision": (
                            {
                                "time": last_plan.created_at.strftime("%Y-%m-%d %H:%M"),
                                "summary": last_plan.summary[:100],
                            }
                            if last_plan
                            else None
                        ),
                    },
                }
        except Exception as exc:  # noqa: BLE001
            logger.error("readonly_system.get_system_activity_failed", error=str(exc))
            return {
                "success": False,
                "error": f"获取系统活动失败: {str(exc)}",
            }


class ReadOnlyToolsFactory:
    """只读工具工厂 - 创建所有只读工具实例。

    使用方式：
        factory = ReadOnlyToolsFactory()
        tools = factory.create_all()

        # 安全调用
        portfolio_summary = await tools["portfolio"].get_summary()
        btc_price = await tools["market"].get_price("BTCUSDT")
        trade_history = await tools["history"].get_recent_trades()
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        database: Optional[Database] = None,
    ):
        self.settings = settings or get_settings()
        self.database = database
        logger.info("readonly_tools_factory.initialized")

    def create_portfolio_tool(self) -> ReadOnlyPortfolioTool:
        """创建只读账户工具。"""
        return ReadOnlyPortfolioTool(
            settings=self.settings,
            database=self.database,
        )

    def create_market_data_tool(self) -> ReadOnlyMarketDataTool:
        """创建只读市场数据工具。"""
        return ReadOnlyMarketDataTool(settings=self.settings)

    def create_history_tool(self) -> ReadOnlyHistoryTool:
        """创建只读历史查询工具。"""
        return ReadOnlyHistoryTool(
            settings=self.settings,
            database=self.database,
        )

    def create_system_status_tool(self) -> ReadOnlySystemStatusTool:
        """创建只读系统状态工具。"""
        return ReadOnlySystemStatusTool(
            settings=self.settings,
            database=self.database,
        )

    def create_all(self) -> Dict[str, Any]:
        """创建所有只读工具。

        Returns:
            工具字典: {"portfolio": ..., "market": ..., "history": ..., "system": ...}
        """
        tools = {
            "portfolio": self.create_portfolio_tool(),
            "market": self.create_market_data_tool(),
            "history": self.create_history_tool(),
            "system": self.create_system_status_tool(),
        }
        logger.info("readonly_tools_factory.all_tools_created", tools=list(tools.keys()))
        return tools


__all__ = [
    "ReadOnlyPortfolioTool",
    "ReadOnlyMarketDataTool",
    "ReadOnlyHistoryTool",
    "ReadOnlySystemStatusTool",
    "ReadOnlyToolsFactory",
]
