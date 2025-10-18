"""工具注册中心 - 注册可供LLM调用的工具函数。

这个模块提供LLM可用的工具函数：
1. 市场数据查询工具
2. 投资组合查询工具
3. 技术指标计算工具
4. 风险评估工具
"""

from typing import Dict, Any, List, Optional
import asyncio
import structlog

from .function_calling import auto_register_tool, global_registry

logger = structlog.get_logger("tools_registry")

# 全局工具实例（由Orchestrator在初始化时设置）
_portfolio_tool = None
_market_data_tool = None
_main_event_loop = None


def set_tool_instances(portfolio_tool=None, market_data_tool=None, event_loop=None):
    """设置工具实例（由Orchestrator调用）。"""
    global _portfolio_tool, _market_data_tool, _main_event_loop
    _portfolio_tool = portfolio_tool
    _market_data_tool = market_data_tool
    if event_loop is not None:
        _main_event_loop = event_loop
    logger.info("tools_instances.set",
                has_portfolio=portfolio_tool is not None,
                has_market_data=market_data_tool is not None,
                has_event_loop=_main_event_loop is not None)


def _run_async(coro):
    """在同步上下文中运行异步代码。

    注意：这个函数会在同步工具中被调用，工具运行在线程池中。
    我们需要在主事件循环中运行协程，避免event loop绑定问题。
    """
    import concurrent.futures

    # 优先使用全局event loop（由Orchestrator设置）
    if _main_event_loop is not None and not _main_event_loop.is_closed():
        try:
            future = asyncio.run_coroutine_threadsafe(coro, _main_event_loop)
            # 等待结果（设置超时避免死锁）
            return future.result(timeout=30)  # 30秒超时
        except concurrent.futures.TimeoutError:
            logger.error("async_operation_timeout", timeout=30)
            raise RuntimeError("异步操作超时（30秒）")
        except Exception as e:
            logger.error("async_operation_failed", error=str(e))
            raise RuntimeError(f"异步操作失败: {str(e)}") from e

    # 备用方案：尝试获取当前运行的loop
    try:
        loop = asyncio.get_running_loop()
        # 当前已在异步上下文中，直接返回协程（让调用者await）
        # 但这种情况下不应该调用_run_async
        logger.warning("_run_async_called_in_async_context")
        # 尝试使用nest_asyncio（但可能有问题）
        import nest_asyncio
        nest_asyncio.apply()
        return loop.run_until_complete(coro)
    except RuntimeError:
        pass

    # 最后的备选方案：创建新的event loop
    # 警告：这可能导致httpx客户端event loop不匹配
    logger.warning("creating_new_event_loop_for_async_operation")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        # 清理但不关闭，避免影响其他操作
        asyncio.set_event_loop(None)


@auto_register_tool(
    name="get_current_price",
    description="获取指定交易对的当前市场价格",
    category="market_data",
    risk_level="low"
)
def get_current_price(symbol: str) -> Dict[str, Any]:
    """获取指定交易对的当前市场价格。

    Args:
        symbol: 交易对符号，如BTCUSDT

    Returns:
        包含价格信息的字典
    """
    logger.info("tool.get_current_price", symbol=symbol)

    # 如果market_data_tool未设置，抛出异常
    if not _market_data_tool:
        raise RuntimeError("MarketDataTool未初始化，无法获取实时价格数据")

    try:
        ticker = _run_async(_market_data_tool.fetch_ticker(symbol))
        return {
            "symbol": symbol,
            "price": float(ticker.last_price),
            "price_change_percent": float(ticker.price_change_percent),
            "high_price": float(ticker.high_price),
            "low_price": float(ticker.low_price),
            "volume": float(ticker.volume)
        }
    except Exception as e:
        logger.error("tool.get_current_price.error", symbol=symbol, error=str(e))
        raise RuntimeError(f"获取{symbol}价格失败: {str(e)}") from e


@auto_register_tool(
    name="get_portfolio_summary",
    description="获取当前投资组合摘要，包括总资产、现金余额和持仓信息",
    category="portfolio",
    risk_level="low"
)
def get_portfolio_summary() -> Dict[str, Any]:
    """获取当前投资组合摘要。

    Returns:
        包含投资组合信息的字典
    """
    logger.info("tool.get_portfolio_summary")

    # 如果portfolio_tool未设置，抛出异常
    if not _portfolio_tool:
        raise RuntimeError("PortfolioTool未初始化，无法获取投资组合数据")

    try:
        snapshot = _run_async(_portfolio_tool.fetch_snapshot())

        # 提取余额信息
        balances_dict = {}
        for balance in snapshot.balances:
            if balance.free > 0 or balance.locked > 0:
                balances_dict[balance.asset] = {
                    "free": balance.free,
                    "locked": balance.locked,
                    "total": balance.total
                }

        # 提取持仓信息
        positions_list = []
        for position in snapshot.positions:
            positions_list.append({
                "symbol": position.symbol,
                "quantity": position.quantity,
                "entry_price": position.entry_price,
                "mark_price": position.mark_price,
                "unrealized_pnl": position.unrealized_pnl
            })

        return {
            "total_equity": snapshot.total_equity,
            "cash_balance": snapshot.cash_balance,
            "margin_balance": snapshot.margin_balance,
            "unrealized_pnl": snapshot.unrealized_pnl,
            "spot_equity": snapshot.spot_equity,
            "balances": balances_dict,
            "positions": positions_list,
            "positions_count": len(positions_list)
        }
    except Exception as e:
        logger.error("tool.get_portfolio_summary.error", error=str(e))
        raise RuntimeError(f"获取投资组合数据失败: {str(e)}") from e


@auto_register_tool(
    name="calculate_technical_indicator",
    description="计算指定交易对的技术指标（如MA、RSI、MACD等）",
    category="market_data",
    risk_level="low"
)
def calculate_technical_indicator(
    symbol: str,
    indicator: str,
    period: int = 14
) -> Dict[str, Any]:
    """计算技术指标。

    Args:
        symbol: 交易对符号
        indicator: 指标类型（ma/rsi/macd）
        period: 计算周期

    Returns:
        包含指标值的字典
    """
    logger.info(
        "tool.calculate_technical_indicator",
        symbol=symbol,
        indicator=indicator,
        period=period
    )

    # 如果market_data_tool未设置，抛出异常
    if not _market_data_tool:
        raise RuntimeError("MarketDataTool未初始化，无法计算技术指标")

    try:
        # 根据不同指标调用不同方法
        indicator_lower = indicator.lower()

        if indicator_lower == "ma":
            result = _run_async(_market_data_tool.get_ma(symbol, period))
            return {
                "symbol": symbol,
                "indicator": "MA",
                "period": period,
                "value": result,
                "interpretation": "移动平均线，用于判断趋势方向"
            }
        elif indicator_lower == "rsi":
            result = _run_async(_market_data_tool.get_rsi(symbol, period))
            interpretation = "超买" if result > 70 else "超卖" if result < 30 else "中性"
            return {
                "symbol": symbol,
                "indicator": "RSI",
                "period": period,
                "value": result,
                "interpretation": interpretation,
                "signal": "SELL" if result > 70 else "BUY" if result < 30 else "HOLD"
            }
        elif indicator_lower == "macd":
            raise NotImplementedError("MACD指标尚未实现，需要Market Data Service支持")
        else:
            raise ValueError(f"不支持的指标类型: {indicator}，支持的指标: ma, rsi")

    except Exception as e:
        logger.error("tool.calculate_technical_indicator.error",
                    symbol=symbol, indicator=indicator, error=str(e))
        raise RuntimeError(f"计算{indicator}指标失败: {str(e)}") from e


@auto_register_tool(
    name="evaluate_risk_level",
    description="评估当前市场和投资组合的风险级别",
    category="risk",
    risk_level="low"
)
def evaluate_risk_level(position_size: Optional[float] = None) -> Dict[str, Any]:
    """评估风险级别。

    Args:
        position_size: 可选的仓位大小

    Returns:
        包含风险评估的字典
    """
    logger.info("tool.evaluate_risk_level", position_size=position_size)

    # 如果portfolio_tool未设置，抛出异常
    if not _portfolio_tool:
        raise RuntimeError("PortfolioTool未初始化，无法评估风险级别")

    try:
        snapshot = _run_async(_portfolio_tool.fetch_snapshot())

        # 计算风险因子
        leverage_risk = "LOW"
        position_risk = "LOW"
        cash_ratio = snapshot.cash_balance / snapshot.total_equity if snapshot.total_equity > 0 else 1.0

        # 如果有持仓，评估仓位风险
        if snapshot.positions:
            total_position_value = sum(abs(p.quantity * p.mark_price) for p in snapshot.positions)
            position_ratio = total_position_value / snapshot.total_equity if snapshot.total_equity > 0 else 0

            if position_ratio > 0.8:
                position_risk = "HIGH"
            elif position_ratio > 0.5:
                position_risk = "MEDIUM"

        # 如果指定了position_size，评估新仓位风险
        if position_size and snapshot.total_equity > 0:
            new_position_ratio = position_size / snapshot.total_equity
            if new_position_ratio > 0.3:
                leverage_risk = "HIGH"
            elif new_position_ratio > 0.1:
                leverage_risk = "MEDIUM"

        # 综合风险评估
        risk_factors = []
        if position_risk != "LOW":
            risk_factors.append(f"现有仓位风险: {position_risk}")
        if leverage_risk != "LOW":
            risk_factors.append(f"新仓位风险: {leverage_risk}")
        if cash_ratio < 0.1:
            risk_factors.append("现金余额不足")

        overall_risk = "HIGH" if "HIGH" in [position_risk, leverage_risk] else \
                      "MEDIUM" if "MEDIUM" in [position_risk, leverage_risk] else "LOW"

        return {
            "risk_level": overall_risk,
            "position_risk": position_risk,
            "leverage_risk": leverage_risk,
            "cash_ratio": round(cash_ratio, 3),
            "factors": risk_factors if risk_factors else ["无明显风险"],
            "recommendation": "建议降低仓位" if overall_risk == "HIGH" else "可适度建仓" if overall_risk == "LOW" else "谨慎操作"
        }
    except Exception as e:
        logger.error("tool.evaluate_risk_level.error", position_size=position_size, error=str(e))
        raise RuntimeError(f"风险评估失败: {str(e)}") from e


@auto_register_tool(
    name="get_market_trend",
    description="分析市场趋势，返回当前趋势方向和强度",
    category="market_data",
    risk_level="low"
)
def get_market_trend(symbol: str, timeframe: str = "1h") -> Dict[str, Any]:
    """获取市场趋势分析。

    Args:
        symbol: 交易对符号
        timeframe: 时间周期（1m/5m/15m/1h/4h/1d）

    Returns:
        包含趋势分析的字典
    """
    logger.info("tool.get_market_trend", symbol=symbol, timeframe=timeframe)

    # 如果market_data_tool未设置，抛出异常
    if not _market_data_tool:
        raise RuntimeError("MarketDataTool未初始化，无法分析市场趋势")

    try:
        # 使用MA20和MA50判断趋势
        ma20 = _run_async(_market_data_tool.get_ma(symbol, 20))
        ma50 = _run_async(_market_data_tool.get_ma(symbol, 50))
        ticker = _run_async(_market_data_tool.fetch_ticker(symbol))

        price = float(ticker.last_price)

        # 趋势判断
        if ma20 > ma50:
            if price > ma20:
                trend = "STRONG_UPTREND"
                strength = 0.8
                interpretation = "强上升趋势，价格位于MA20上方"
            else:
                trend = "UPTREND"
                strength = 0.6
                interpretation = "上升趋势，价格回调至MA20下方"
        elif ma20 < ma50:
            if price < ma20:
                trend = "STRONG_DOWNTREND"
                strength = 0.8
                interpretation = "强下跌趋势，价格位于MA20下方"
            else:
                trend = "DOWNTREND"
                strength = 0.6
                interpretation = "下跌趋势，价格反弹至MA20上方"
        else:
            trend = "NEUTRAL"
            strength = 0.5
            interpretation = "震荡趋势，MA20与MA50接近"

        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "trend": trend,
            "strength": strength,
            "interpretation": interpretation,
            "ma20": ma20,
            "ma50": ma50,
            "current_price": price
        }
    except Exception as e:
        logger.error("tool.get_market_trend.error", symbol=symbol, timeframe=timeframe, error=str(e))
        raise RuntimeError(f"市场趋势分析失败: {str(e)}") from e


@auto_register_tool(
    name="calculate_position_size",
    description="智能计算建议仓位大小，基于风险等级、置信度和当前持仓数量",
    category="portfolio",
    risk_level="low"
)
def calculate_position_size(
    symbol: str,
    total_equity: float,
    current_price: float,
    risk_level: str,
    confidence: float,
    current_positions_count: int = 0
) -> Dict[str, Any]:
    """智能计算建议仓位大小。

    Args:
        symbol: 交易对符号
        total_equity: 总权益（USDT）
        current_price: 当前价格
        risk_level: 风险等级 (HIGH/MEDIUM/LOW)
        confidence: 置信度 (0-1)
        current_positions_count: 当前持仓数量

    Returns:
        包含仓位建议的字典
    """
    logger.info("tool.calculate_position_size",
                symbol=symbol,
                total_equity=total_equity,
                risk_level=risk_level,
                confidence=confidence)

    if not _portfolio_tool:
        raise RuntimeError("PortfolioTool未初始化，无法计算仓位大小")

    try:
        result = _portfolio_tool.calculate_position_size(
            symbol=symbol,
            total_equity=total_equity,
            current_price=current_price,
            risk_level=risk_level,
            confidence=confidence,
            current_positions_count=current_positions_count
        )
        return result
    except Exception as e:
        logger.error("tool.calculate_position_size.error", symbol=symbol, error=str(e))
        raise RuntimeError(f"计算仓位大小失败: {str(e)}") from e


@auto_register_tool(
    name="discover_opportunity_coins",
    description="发现高波动率、高成交量的机会币种，排除BTC/ETH（除非波动>3%）",
    category="market_data",
    risk_level="low"
)
def discover_opportunity_coins(
    min_volatility_percent: float = 5.0,
    min_volume_usdt: float = 5_000_000.0,
    top_n: int = 10
) -> Dict[str, Any]:
    """发现机会币种。

    Args:
        min_volatility_percent: 最小波动率百分比（默认5%）
        min_volume_usdt: 最小成交量USDT（默认500万）
        top_n: 返回前N个币种（默认10）

    Returns:
        包含机会币种列表的字典
    """
    logger.info("tool.discover_opportunity_coins",
                min_volatility=min_volatility_percent,
                min_volume=min_volume_usdt,
                top_n=top_n)

    if not _market_data_tool:
        raise RuntimeError("MarketDataTool未初始化，无法发现机会币种")

    try:
        # 修复：discover_opportunity_coins现在是同步方法，直接调用
        # 原因：已从async改为sync以避免event loop冲突，不再需要_run_async包装
        opportunities = _market_data_tool.discover_opportunity_coins(
            min_volatility_percent=min_volatility_percent,
            min_volume_usdt=min_volume_usdt,
            top_n=top_n
        )

        coins = []
        for ticker in opportunities:
            coins.append({
                "symbol": ticker.symbol,
                "price": float(ticker.last_price),
                "price_change_percent": float(ticker.price_change_percent),
                "volume_usdt": float(ticker.volume),
                "high_price": float(ticker.high_price),
                "low_price": float(ticker.low_price)
            })

        return {
            "opportunities": coins,
            "count": len(coins),
            "criteria": {
                "min_volatility_percent": min_volatility_percent,
                "min_volume_usdt": min_volume_usdt
            }
        }
    except Exception as e:
        logger.error("tool.discover_opportunity_coins.error", error=str(e))
        raise RuntimeError(f"发现机会币种失败: {str(e)}") from e


@auto_register_tool(
    name="analyze_position_status",
    description="获取指定持仓的详细状态信息（盈亏、趋势、技术指标等），不提供买卖建议，仅供AI分析参考",
    category="portfolio",
    risk_level="low"
)
def analyze_position_status(symbol: str) -> Dict[str, Any]:
    """分析持仓状态（纯信息，无建议）。

    Args:
        symbol: 交易对符号，如BTCUSDT

    Returns:
        包含持仓详细状态的字典（纯信息，不含建议）
    """
    logger.info("tool.analyze_position_status", symbol=symbol)

    if not _portfolio_tool:
        raise RuntimeError("PortfolioTool未初始化，无法分析持仓状态")

    if not _market_data_tool:
        raise RuntimeError("MarketDataTool未初始化，无法获取市场数据")

    try:
        # 1. 获取持仓快照
        snapshot = _run_async(_portfolio_tool.fetch_snapshot())

        # 2. 查找目标持仓
        target_position = None
        for position in snapshot.positions:
            if position.symbol == symbol:
                target_position = position
                break

        if not target_position:
            return {
                "error": f"未找到{symbol}的持仓",
                "available_positions": [p.symbol for p in snapshot.positions]
            }

        # 3. 获取当前市场数据
        ticker = _run_async(_market_data_tool.fetch_ticker(symbol))
        current_price = float(ticker.last_price)

        # 4. 计算盈亏
        entry_price = target_position.entry_price
        quantity = target_position.quantity
        profit_loss_usdt = target_position.unrealized_pnl
        profit_loss_percent = ((current_price - entry_price) / entry_price * 100) if entry_price > 0 else 0.0

        # 5. 获取技术指标（中性数据）
        try:
            ma20 = _run_async(_market_data_tool.get_ma(symbol, 20))
            ma50 = _run_async(_market_data_tool.get_ma(symbol, 50))
            rsi = _run_async(_market_data_tool.get_rsi(symbol, 14))
        except Exception as e:
            logger.warning("tool.analyze_position_status.indicator_error",
                          symbol=symbol, error=str(e))
            ma20 = None
            ma50 = None
            rsi = None

        # 6. 趋势判断（中性描述）
        trend = "UNKNOWN"
        if ma20 and ma50:
            if ma20 > ma50:
                if current_price > ma20:
                    trend = "STRONG_UPTREND"
                else:
                    trend = "UPTREND"
            elif ma20 < ma50:
                if current_price < ma20:
                    trend = "STRONG_DOWNTREND"
                else:
                    trend = "DOWNTREND"
            else:
                trend = "NEUTRAL"

        # 7. 计算持有时间（从数据库查询最早买入时间）
        holding_hours = None
        try:
            if _portfolio_tool._database:
                # 查询该币种的最早买入时间
                db = _portfolio_tool._database
                result = _run_async(db.execute_query(
                    "SELECT MIN(created_at) as first_buy FROM trade_logs WHERE symbol = ? AND side = 'BUY' AND price > 0",
                    (symbol,)
                ))
                if result and result[0]['first_buy']:
                    from datetime import datetime, timezone
                    first_buy_str = result[0]['first_buy']
                    first_buy_time = datetime.fromisoformat(first_buy_str.replace('Z', '+00:00'))
                    holding_hours = (datetime.now(timezone.utc) - first_buy_time).total_seconds() / 3600
        except Exception as e:
            logger.warning("tool.analyze_position_status.holding_time_error",
                          symbol=symbol, error=str(e))

        # 8. 计算支撑阻力位（简单算法：24h高低价）
        support_level = float(ticker.low_price)
        resistance_level = float(ticker.high_price)

        # 9. 返回纯信息（无任何"建议"字段）
        return {
            "symbol": symbol,
            "quantity": quantity,

            # 价格信息
            "entry_price": entry_price,
            "current_price": current_price,
            "mark_price": target_position.mark_price,

            # 盈亏信息
            "profit_loss_usdt": round(profit_loss_usdt, 2),
            "profit_loss_percent": round(profit_loss_percent, 2),

            # 时间信息
            "holding_hours": round(holding_hours, 1) if holding_hours else None,

            # 市场环境（中性描述）
            "market_trend": trend,
            "price_change_24h_percent": float(ticker.price_change_percent),
            "volume_24h": float(ticker.volume),
            "high_24h": float(ticker.high_price),
            "low_24h": float(ticker.low_price),

            # 技术指标（中性数据）
            "ma20": round(ma20, 2) if ma20 else None,
            "ma50": round(ma50, 2) if ma50 else None,
            "rsi": round(rsi, 2) if rsi else None,

            # 技术位（中性数据）
            "support_level": support_level,
            "resistance_level": resistance_level,

            # 说明
            "note": "以上为持仓状态数据，不包含买卖建议，请根据这些信息自行分析决策"
        }

    except Exception as e:
        logger.error("tool.analyze_position_status.error", symbol=symbol, error=str(e))
        raise RuntimeError(f"分析持仓状态失败: {str(e)}") from e


@auto_register_tool(
    name="analyze_trading_performance",
    description="分析最近的交易表现，包括交易统计、币种分布、策略问题诊断、与BTC持有策略的对比。让AI自己反思策略质量。",
    category="analysis",
    risk_level="low"
)
def analyze_trading_performance(days: int = 7) -> Dict[str, Any]:
    """分析最近的交易表现，让AI自己反思策略质量。

    Args:
        days: 分析最近多少天的交易（默认7天）

    Returns:
        {
            "分析周期": "最近7天",
            "交易统计": {
                "总交易次数": 412,
                "总手续费消耗": "18.5 USDT",
                "扣除手续费后净盈亏": "+2.3 USDT",
                "净收益率": "+0.5%"
            },
            "币种分布TOP5": {...},
            "策略问题诊断": [
                "⚠️ ZKCUSDT过度交易：7天内交易115次，平均32分钟一次",
                "⚠️ 主流币交易严重不足：1.0%占比"
            ],
            "基准对比": {
                "BTC持有策略": "+12.3%",
                "当前策略": "+0.5%"
            },
            "AI反思建议": [...]
        }
    """
    logger.info("tool.analyze_trading_performance", days=days)

    if _portfolio_tool is None:
        raise RuntimeError("Portfolio tool未初始化")

    try:
        # 调用portfolio_tool的分析方法
        result = _run_async(_portfolio_tool.analyze_trading_performance(days))
        logger.info("tool.analyze_trading_performance.success", days=days)
        return result

    except Exception as e:
        logger.error("tool.analyze_trading_performance.error", days=days, error=str(e))
        raise RuntimeError(f"交易表现分析失败: {str(e)}") from e


@auto_register_tool(
    name="reflect_on_recent_decisions",
    description="回顾最近的决策，分析成功和失败的案例，识别决策模式，帮助AI自我反思和改进。",
    category="analysis",
    risk_level="low"
)
def reflect_on_recent_decisions(count: int = 10) -> Dict[str, Any]:
    """回顾最近的决策，分析成功和失败的模式。

    Args:
        count: 回顾最近多少个决策（默认10个）

    Returns:
        {
            "反思周期": "最近10个决策",
            "决策分布": {
                "成功案例": 3,
                "失败案例": 2,
                "持仓决策": 5,
                "胜率": "60.0%"
            },
            "成功案例TOP3": [
                {
                    "决策": "BUY BTCUSDT",
                    "买入价": "$65000",
                    "卖出价": "$68000",
                    "盈亏": "+4.6%",
                    "持仓时长": "8.0小时",
                    "关键因素": "长线持有，主流币"
                }
            ],
            "失败案例TOP3": [...],
            "模式识别": {
                "高胜率持仓时长": "平均6.5小时",
                "低胜率持仓时长": "平均0.8小时"
            },
            "改进建议": [...]
        }
    """
    logger.info("tool.reflect_on_recent_decisions", count=count)

    if _portfolio_tool is None:
        raise RuntimeError("Portfolio tool未初始化")

    try:
        # 调用portfolio_tool的反思方法
        result = _run_async(_portfolio_tool.reflect_on_recent_decisions(count))
        logger.info("tool.reflect_on_recent_decisions.success", count=count)
        return result

    except Exception as e:
        logger.error("tool.reflect_on_recent_decisions.error", count=count, error=str(e))
        raise RuntimeError(f"决策反思失败: {str(e)}") from e


def register_all_tools():
    """注册所有工具到全局注册中心。"""
    # 工具已通过装饰器自动注册
    tools_count = len(global_registry.list_tools())
    logger.info("tools_registry.initialized", tools_count=tools_count)

    # 打印已注册的工具
    for tool in global_registry.list_tools():
        logger.debug(
            "tool.registered",
            name=tool.name,
            category=tool.category,
            risk_level=tool.risk_level
        )


# 模块导入时自动注册
register_all_tools()


__all__ = [
    "register_all_tools",
    "set_tool_instances",
    "get_current_price",
    "get_portfolio_summary",
    "calculate_technical_indicator",
    "evaluate_risk_level",
    "get_market_trend",
    "calculate_position_size",
    "discover_opportunity_coins",
    "analyze_trading_performance",
    "reflect_on_recent_decisions"
]
