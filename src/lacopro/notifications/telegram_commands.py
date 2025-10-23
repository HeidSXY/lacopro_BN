"""Telegram Bot命令处理器 - 支持模型切换等交互命令"""

from __future__ import annotations

import asyncio
from typing import Optional, Callable, Awaitable, Any
from datetime import datetime
import structlog

import httpx

from lacopro.config.model_manager import get_model_manager, SUPPORTED_MODELS
from lacopro.agent.events import AgentEvent, EventType, EventPriority
from lacopro.agent.trading_state import get_trading_state
from lacopro.laco_chatbot.agent import LacoAgent
from lacopro.laco_chatbot.session_manager import SessionManager
from lacopro.laco_chatbot.message_batcher import MessageBatcher, Message

logger = structlog.get_logger("telegram_commands")


class TelegramCommandHandler:
    """Telegram Bot命令处理器"""

    def __init__(
        self,
        token: str,
        chat_id: str,
        base_url: str = "https://api.telegram.org",
        client: Optional[httpx.AsyncClient] = None,
        event_queue: Optional[Any] = None,
        portfolio_tool: Optional[Any] = None,
        scheduler_service: Optional[Any] = None,
        market_data_tool: Optional[Any] = None,
        database: Optional[Any] = None,
        laco_agent: Optional[LacoAgent] = None,
        bot_username: Optional[str] = None,
        en_chat_id: Optional[str] = None,  # 英文群组ID（可选）
    ):
        self.token = token
        self.chat_id = chat_id  # 中文群组（主群组）
        self.en_chat_id = en_chat_id  # 英文群组（可选）
        self.base_url = base_url
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(base_url=base_url, timeout=10.0)
        self.model_manager = get_model_manager()

        # 新增依赖
        self.event_queue = event_queue
        self.portfolio_tool = portfolio_tool
        self.scheduler_service = scheduler_service
        self.market_data_tool = market_data_tool
        self.database = database

        # Laco聊天机器人集成
        self.laco_agent = laco_agent
        self.bot_username = bot_username or "laco"  # Bot的用户名，用于检测@
        self.session_manager = SessionManager(countdown_duration=200)  # 200秒激活超时
        self.message_batcher = MessageBatcher(
            batch_delay=0.3,
            callback=self._handle_message_batch
        )

        # 最后处理的update_id，避免重复处理
        self.last_update_id = 0

        # 运行状态
        self.running = False
        self.trading_state = get_trading_state()  # 全局交易状态管理器

        logger.info(
            "telegram_commands.initialized",
            zh_group=self.chat_id,
            en_group=self.en_chat_id or "disabled",
            laco_enabled=laco_agent is not None
        )

    def _detect_language(self, chat_id: str) -> str:
        """根据chat_id检测语言。

        Args:
            chat_id: 群组ID

        Returns:
            "zh" 或 "en"
        """
        # 简单策略：根据群组ID判断语言
        if chat_id == self.en_chat_id:
            return "en"
        return "zh"

    async def send_message(self, text: str, parse_mode: str = "Markdown", chat_id: Optional[str] = None):
        """发送Telegram消息

        Args:
            text: 消息文本
            parse_mode: 解析模式
            chat_id: 目标群组ID（默认为中文群）
        """
        target_chat_id = chat_id or self.chat_id
        payload = {
            "chat_id": target_chat_id,
            "text": text,
            "parse_mode": parse_mode
        }

        url = f"/bot{self.token}/sendMessage"
        try:
            response = await self._client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

            if not data.get("ok"):
                logger.error("telegram_commands.send_failed", response=data)
                return False

            logger.info("telegram_commands.message_sent", text_preview=text[:50])
            return True

        except Exception as e:
            logger.exception("telegram_commands.send_error", error=str(e))
            return False

    async def get_updates(self, offset: int = 0, timeout: int = 30) -> list:
        """获取Telegram更新（长轮询）"""
        url = f"/bot{self.token}/getUpdates"
        params = {
            "offset": offset,
            "timeout": timeout,
            "allowed_updates": ["message"]
        }

        try:
            response = await self._client.get(url, params=params, timeout=timeout + 5)

            # 特殊处理409 Conflict（表示有其他getUpdates在进行中）
            if response.status_code == 409:
                logger.debug("telegram_commands.get_updates_conflict",
                            message="另一个getUpdates正在进行，等待30秒")
                await asyncio.sleep(30)  # 等待对方的长轮询超时
                return []

            response.raise_for_status()
            data = response.json()

            if data.get("ok"):
                return data.get("result", [])
            else:
                logger.error("telegram_commands.get_updates_failed", response=data)
                return []

        except httpx.TimeoutException:
            # 长轮询超时是正常的
            return []
        except Exception as e:
            logger.exception("telegram_commands.get_updates_error", error=str(e))
            return []

    async def handle_switch_model_command(self, args: list) -> str:
        """
        处理 /switch_model 命令

        Args:
            args: 命令参数 (model_key)

        Returns:
            回复消息
        """
        if not args:
            # 显示当前模型和可用模型列表
            current = self.model_manager.get_current_model()
            models_list = self.model_manager.list_models()

            message = f"""🤖 **当前LLM模型**

✅ **当前使用**: `{current['key']}`
📝 模型名称: {current['name']}
📋 描述: {current['description']}

━━━━━━━━━━━━━━━━━━━━
📚 **可用模型列表**

"""
            for model in models_list:
                status = "✅ 当前" if model['current'] else "⚪"
                message += f"{status} `{model['key']}`\n"
                message += f"   • {model['description']}\n"
                message += f"   • 模型: {model['name']}\n\n"

            message += """━━━━━━━━━━━━━━━━━━━━
💡 **切换模型**
使用命令: `/switch_model <model_key>`

示例:
• `/switch_model doubao-flash` - 切换到Flash快速模型
• `/switch_model deepseek-v3` - 切换到DeepSeek V3
• `/switch_model doubao-1.6` - 切换回主力模型
"""
            return message

        # 执行切换
        model_key = args[0].strip()

        try:
            new_model = self.model_manager.switch_model(model_key)

            message = f"""✅ **模型切换成功！**

🔄 **新模型**: `{new_model['key']}`
📝 模型名称: {new_model['name']}
📋 描述: {new_model['description']}

⚠️ **注意**: 模型切换会在下次AI决策时生效（约30分钟间隔）
"""
            logger.info(
                "telegram_commands.model_switched",
                model_key=model_key,
                model_name=new_model['name']
            )
            return message

        except ValueError as e:
            return f"""❌ **切换失败**

错误: {str(e)}

💡 使用 `/switch_model` 查看可用模型列表
"""

    async def handle_model_status_command(self) -> str:
        """处理 /model_status 命令"""
        current = self.model_manager.get_current_model()

        message = f"""📊 **LLM模型状态**

✅ **当前模型**: `{current['key']}`
📝 模型名称: {current['name']}
🏷️ 提供商: {current['provider']}
📋 描述: {current['description']}
🔧 最大Token: {current['max_tokens']}
🌡️ Temperature: {current['temperature']}
"""
        return message

    async def handle_trigger_command(self) -> str:
        """处理 /trigger 命令 - 手动触发交易流程"""
        if not self.event_queue:
            return "❌ **触发失败**\n\n错误: EventQueue未初始化，无法触发交易"

        # 检查交易状态（手动触发总是允许）
        state_note = ""
        if self.trading_state.is_paused:
            state_note = "\n⚠️ **系统暂停中**: 但手动触发仍可用"

        try:
            # 创建高优先级手动命令事件
            event = AgentEvent.create(
                event_type=EventType.MANUAL_COMMAND,
                source="telegram_bot",
                payload={"note": "manual trigger from telegram", "triggered_by": "user"},
                priority=EventPriority.HIGH
            )

            # 将事件放入队列
            await self.event_queue.put(event)

            logger.info(
                "telegram_commands.trigger_sent",
                event_id=event.event_id,
                event_type=event.event_type.value
            )

            return f"""🚀 **交易流程已触发！**

⏰ **触发时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
🎯 **事件ID**: `{event.event_id[:8]}`
📊 **优先级**: HIGH

✅ AI分析和决策流程已启动
💡 请等待1-2分钟后查看结果{state_note}

━━━━━━━━━━━━━━━━━━━━
💬 **提示**:
• 使用 `/portfolio` 查看账户变化
• 使用 `/status` 查看系统状态
"""
        except Exception as e:
            logger.exception("telegram_commands.trigger_error", error=str(e))
            return f"❌ **触发失败**\n\n错误: {str(e)}"

    async def handle_portfolio_command(self) -> str:
        """处理 /portfolio 命令 - 查看账户详情"""
        if not self.portfolio_tool:
            return "❌ **查询失败**\n\n错误: PortfolioTool未初始化"

        try:
            # 获取账户快照
            snapshot = await self.portfolio_tool.fetch_snapshot()

            # 分类持仓：现货 vs 合约
            spot_positions = []
            futures_positions = []
            spot_value = 0.0

            for pos in snapshot.positions:
                if pos.raw and pos.raw.get("type") == "spot":
                    spot_positions.append(pos)
                    spot_value += pos.mark_price * pos.quantity
                else:
                    futures_positions.append(pos)

            # 格式化现货持仓
            spot_info = ""
            if spot_positions:
                for pos in spot_positions:
                    pnl_emoji = "📈" if pos.unrealized_pnl >= 0 else "📉"
                    pnl_percent = (pos.unrealized_pnl / (pos.entry_price * abs(pos.quantity))) * 100 if pos.quantity != 0 else 0
                    position_value = pos.mark_price * pos.quantity
                    spot_info += f"\n{pnl_emoji} **{pos.symbol.replace('USDT', '')}**\n"
                    spot_info += f"  • 数量: {pos.quantity:.6f}\n"
                    spot_info += f"  • 持仓价值: ${position_value:.2f}\n"
                    spot_info += f"  • 成本: ${pos.entry_price:.4f}\n"
                    spot_info += f"  • 现价: ${pos.mark_price:.4f}\n"
                    spot_info += f"  • 盈亏: ${pos.unrealized_pnl:.2f} ({pnl_percent:+.2f}%)\n"
            else:
                spot_info = "\n⚪ 无持仓"

            # 格式化合约持仓
            futures_info = ""
            if futures_positions:
                for pos in futures_positions:
                    pnl_emoji = "📈" if pos.unrealized_pnl >= 0 else "📉"
                    pnl_percent = (pos.unrealized_pnl / (pos.entry_price * abs(pos.quantity))) * 100 if pos.quantity != 0 else 0
                    position_value = pos.mark_price * abs(pos.quantity)
                    futures_info += f"\n{pnl_emoji} **{pos.symbol}**\n"
                    futures_info += f"  • 数量: {pos.quantity:.6f}\n"
                    futures_info += f"  • 持仓价值: ${position_value:.2f}\n"
                    futures_info += f"  • 成本: ${pos.entry_price:.4f}\n"
                    futures_info += f"  • 现价: ${pos.mark_price:.4f}\n"
                    futures_info += f"  • 盈亏: ${pos.unrealized_pnl:.2f} ({pnl_percent:+.2f}%)\n"
                    if pos.leverage:
                        futures_info += f"  • 杠杆: {pos.leverage}x\n"
            else:
                futures_info = "\n⚪ 无持仓"

            message = f"""💰 **账户详情**

━━━━━━━━━━━━━━━━━━━━
📊 **总资产概览**
• 总权益: ${snapshot.total_equity:.2f}
• 未实现盈亏: ${snapshot.unrealized_pnl:.2f}

━━━━━━━━━━━━━━━━━━━━
💵 **现货账户**
• USDT余额: ${snapshot.cash_balance:.2f}
• 持仓市值: ${spot_value:.2f}
• 持仓数量: {len(spot_positions)}个

━━━━━━━━━━━━━━━━━━━━
🔮 **合约账户**
• 钱包余额: ${snapshot.margin_balance:.2f}
• 持仓数量: {len(futures_positions)}个

━━━━━━━━━━━━━━━━━━━━
📈 **现货持仓** ({len(spot_positions)}个){spot_info}

━━━━━━━━━━━━━━━━━━━━
📌 **合约持仓** ({len(futures_positions)}个){futures_info}

━━━━━━━━━━━━━━━━━━━━
⏰ {snapshot.last_updated.strftime('%Y-%m-%d %H:%M:%S')}
"""
            return message

        except Exception as e:
            logger.exception("telegram_commands.portfolio_error", error=str(e))
            return f"❌ **查询失败**\n\n错误: {str(e)}"

    async def handle_status_command(self) -> str:
        """处理 /status 命令 - 系统状态总览"""
        try:
            # 获取当前模型
            current_model = self.model_manager.get_current_model()

            # 获取调度器信息（如果有）
            scheduler_info = ""
            if self.scheduler_service:
                # 尝试获取下次触发时间
                try:
                    next_run = self.scheduler_service.scheduler.get_jobs()[0].next_run_time if self.scheduler_service.scheduler.get_jobs() else None
                    if next_run:
                        scheduler_info = f"\n⏰ **下次自动交易**: {next_run.strftime('%Y-%m-%d %H:%M:%S')}"
                    else:
                        scheduler_info = "\n⏰ **下次自动交易**: 未安排"
                except:
                    scheduler_info = "\n⏰ **下次自动交易**: 获取失败"

            # 获取账户摘要（如果有）
            account_summary = ""
            if self.portfolio_tool:
                try:
                    snapshot = await self.portfolio_tool.fetch_snapshot()
                    account_summary = f"""
━━━━━━━━━━━━━━━━━━━━
💰 **账户摘要**
💵 总权益: ${snapshot.total_equity:.2f} USDT
📊 持仓数量: {len(snapshot.positions)}个
📈 未实现盈亏: ${snapshot.unrealized_pnl:.2f} USDT"""
                except:
                    account_summary = "\n💰 **账户摘要**: 获取失败"

            message = f"""⚙️ **系统状态总览**

━━━━━━━━━━━━━━━━━━━━
🤖 **LLM模型**
✅ 当前模型: `{current_model['key']}`
📝 模型名称: {current_model['name']}
🏷️ 提供商: {current_model['provider']}{scheduler_info}{account_summary}

━━━━━━━━━━━━━━━━━━━━
📋 **快捷命令**
• `/trigger` - 手动触发交易
• `/portfolio` - 查看账户详情
• `/switch_model` - 切换模型

━━━━━━━━━━━━━━━━━━━━
⏰ 当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
            return message

        except Exception as e:
            logger.exception("telegram_commands.status_error", error=str(e))
            return f"❌ **获取状态失败**\n\n错误: {str(e)}"

    async def handle_opportunities_command(self) -> str:
        """处理 /opportunities 命令 - 查看当前机会币种"""
        if not self.market_data_tool:
            return "❌ **查询失败**\n\n错误: MarketDataTool未初始化"

        try:
            # 发现机会币种（同步方法，不需要await）
            opportunities = self.market_data_tool.discover_opportunity_coins(
                min_volatility_percent=5.0,
                min_volume_usdt=5_000_000.0,
                top_n=10
            )

            if not opportunities:
                return """📊 **机会币种**

⚪ 当前没有符合条件的机会币种

━━━━━━━━━━━━━━━━━━━━
💡 **筛选条件**:
• 24h波动率 ≥ 5%
• 24h成交量 ≥ 500万USDT
"""

            # 格式化列表
            coins_info = ""
            for i, ticker in enumerate(opportunities, 1):
                emoji = "📈" if ticker.price_change_percent > 0 else "📉"
                coins_info += f"\n{i}. {emoji} **{ticker.symbol}**\n"
                coins_info += f"   • 24h涨跌: {ticker.price_change_percent:+.2f}%\n"
                coins_info += f"   • 当前价格: ${ticker.last_price:.6f}\n"
                coins_info += f"   • 成交量: ${ticker.volume/1e6:.1f}M\n"

            # 统计信息
            avg_volatility = sum(abs(t.price_change_percent) for t in opportunities) / len(opportunities)
            total_volume = sum(t.volume for t in opportunities)

            message = f"""📊 **机会币种发现**

发现 {len(opportunities)} 个高波动机会币种:
{coins_info}

━━━━━━━━━━━━━━━━━━━━
📈 **统计数据**
• 平均波动率: {avg_volatility:.2f}%
• 总成交量: ${total_volume/1e6:.1f}M
• 最高波动: {opportunities[0].symbol} ({opportunities[0].price_change_percent:+.2f}%)

━━━━━━━━━━━━━━━━━━━━
💡 **筛选条件**
• 24h波动率 ≥ 5%
• 24h成交量 ≥ 500万USDT

⏰ 更新时间: {datetime.now().strftime('%H:%M:%S')}
"""
            return message

        except Exception as e:
            logger.exception("telegram_commands.opportunities_error", error=str(e))
            return f"❌ **查询失败**\n\n错误: {str(e)}"

    async def handle_positions_command(self) -> str:
        """处理 /positions 命令 - 持仓详情"""
        if not self.portfolio_tool:
            return "❌ **查询失败**\n\n错误: PortfolioTool未初始化"

        try:
            snapshot = await self.portfolio_tool.fetch_snapshot()

            if not snapshot.positions:
                return """📌 **持仓详情**

⚪ 当前无持仓

💡 使用 `/trigger` 手动触发交易
💡 使用 `/opportunities` 查看机会币种
"""

            positions_info = ""
            total_pnl = 0.0

            for pos in snapshot.positions:
                pnl_emoji = "📈" if pos.unrealized_pnl >= 0 else "📉"
                pnl_percent = (pos.unrealized_pnl / (pos.entry_price * abs(pos.quantity))) * 100 if pos.quantity != 0 else 0
                total_pnl += pos.unrealized_pnl

                positions_info += f"\n{pnl_emoji} **{pos.symbol}**\n"
                positions_info += f"━━━━━━━━━━━━━━━━━━━━\n"
                positions_info += f"• 持仓数量: {pos.quantity:.6f}\n"
                positions_info += f"• 入场价格: ${pos.entry_price:.4f}\n"
                positions_info += f"• 当前价格: ${pos.mark_price:.4f}\n"
                positions_info += f"• 未实现盈亏: ${pos.unrealized_pnl:.2f} ({pnl_percent:+.2f}%)\n"
                if pos.leverage:
                    positions_info += f"• 杠杆倍数: {pos.leverage}x\n"

            pnl_emoji = "✅" if total_pnl >= 0 else "⚠️"

            message = f"""📌 **持仓详情**

{pnl_emoji} **总盈亏**: ${total_pnl:.2f} USDT
📊 **持仓数量**: {len(snapshot.positions)}个
💵 **账户权益**: ${snapshot.total_equity:.2f} USDT

━━━━━━━━━━━━━━━━━━━━
**持仓明细**:{positions_info}

━━━━━━━━━━━━━━━━━━━━
⏰ 更新时间: {snapshot.last_updated.strftime('%Y-%m-%d %H:%M:%S')}
"""
            return message

        except Exception as e:
            logger.exception("telegram_commands.positions_error", error=str(e))
            return f"❌ **查询失败**\n\n错误: {str(e)}"

    async def handle_pause_command(self) -> str:
        """处理 /pause 命令 - 完全暂停系统"""
        if self.trading_state.is_paused:
            return """⚠️ **系统已处于暂停状态**

🔴 **当前模式**: PAUSED (完全暂停)

使用 `/resume` 恢复正常交易"""

        self.trading_state.set_paused()
        logger.info("telegram_commands.system_paused", mode="paused")

        return """⏸️ **系统已完全暂停！**

🔴 **当前模式**: PAUSED (完全暂停)

━━━━━━━━━━━━━━━━━━━━
**暂停说明**:
❌ 定时触发已停止
❌ AI推理已停止
❌ 自动交易已停止
✅ `/trigger` 手动触发仍可用

━━━━━━━━━━━━━━━━━━━━
💡 使用 `/resume` 恢复正常交易
"""

    async def handle_resume_command(self) -> str:
        """处理 /resume 命令 - 恢复正常交易"""
        if self.trading_state.is_active:
            return "✅ **系统正常运行中**\n\n无需恢复，系统工作正常"

        self.trading_state.set_active()
        logger.info("telegram_commands.system_resumed", mode="active")

        return """▶️ **系统已恢复正常！**

🟢 **当前模式**: ACTIVE (正常交易)

━━━━━━━━━━━━━━━━━━━━
**正常模式**:
✅ 定时触发已启用 (30分钟)
✅ AI推理已启用
✅ 自动交易已启用

━━━━━━━━━━━━━━━━━━━━
💡 可随时使用 `/pause` 暂停系统
"""

    async def handle_history_command(self, args: list) -> str:
        """处理 /history 命令 - 交易历史记录"""
        if not self.database:
            return "❌ **查询失败**\n\n错误: Database未初始化"

        # 解析参数（限制条数）
        limit = 10
        if args:
            try:
                limit = min(int(args[0]), 50)  # 最多50条
            except ValueError:
                limit = 10

        try:
            # 查询最近交易记录
            async with self.database.session() as session:
                from sqlmodel import select
                from lacopro.memory.models import TradeLog

                result = await session.exec(
                    select(TradeLog)
                    .order_by(TradeLog.executed_at.desc())
                    .limit(limit)
                )
                trades = list(result.all())

            if not trades:
                return """📋 **交易历史**

⚪ 暂无交易记录

💡 使用 `/trigger` 手动触发交易
"""

            # 格式化交易记录
            trades_info = ""
            total_volume = 0.0

            for i, trade in enumerate(trades, 1):
                side_emoji = "🟢" if trade.side.upper() == "BUY" else "🔴"
                mode_tag = "📝" if trade.mode == "DRY_RUN" else "💰"

                trades_info += f"\n{i}. {side_emoji} **{trade.symbol}** {mode_tag}\n"
                trades_info += f"   • 方向: {trade.side.upper()}\n"
                trades_info += f"   • 数量: {trade.quantity:.6f}\n"
                trades_info += f"   • 价格: ${trade.price:.4f}\n"
                trades_info += f"   • 金额: ${trade.quantity * trade.price:.2f}\n"
                trades_info += f"   • 时间: {trade.executed_at.strftime('%m-%d %H:%M')}\n"

                total_volume += trade.quantity * trade.price

            # 统计信息
            buy_count = sum(1 for t in trades if t.side.upper() == "BUY")
            sell_count = sum(1 for t in trades if t.side.upper() == "SELL")

            message = f"""📋 **交易历史** (最近{len(trades)}笔)

━━━━━━━━━━━━━━━━━━━━
📊 **统计数据**
• 买入: {buy_count}笔 | 卖出: {sell_count}笔
• 总交易量: ${total_volume:.2f} USDT

━━━━━━━━━━━━━━━━━━━━
**交易明细**:{trades_info}

━━━━━━━━━━━━━━━━━━━━
💡 使用 `/history <数量>` 查看更多
📝 模拟交易 | 💰 实盘交易
"""
            return message

        except Exception as e:
            logger.exception("telegram_commands.history_error", error=str(e))
            return f"❌ **查询失败**\n\n错误: {str(e)}"

    async def process_command(self, message_text: str) -> Optional[str]:
        """
        处理命令消息

        Args:
            message_text: 消息文本

        Returns:
            回复消息，如果不是命令则返回None
        """
        if not message_text.startswith("/"):
            return None

        parts = message_text.split()
        command = parts[0].lower()

        # 去掉群组命令中的@botname后缀 (例如 /status@laco_aibot -> /status)
        if "@" in command:
            command = command.split("@")[0]

        args = parts[1:] if len(parts) > 1 else []

        if command == "/switch_model":
            return await self.handle_switch_model_command(args)

        elif command == "/model_status" or command == "/ms":
            return await self.handle_model_status_command()

        elif command == "/trigger":
            return await self.handle_trigger_command()

        elif command == "/portfolio" or command == "/账户":
            return await self.handle_portfolio_command()

        elif command == "/status":
            return await self.handle_status_command()

        elif command == "/opportunities" or command == "/机会":
            return await self.handle_opportunities_command()

        elif command == "/positions" or command == "/持仓":
            return await self.handle_positions_command()

        elif command == "/pause" or command == "/暂停":
            return await self.handle_pause_command()

        elif command == "/resume" or command == "/恢复":
            return await self.handle_resume_command()

        elif command == "/history" or command == "/历史":
            return await self.handle_history_command(args)

        elif command == "/help":
            return """🤖 **LacoPro AI交易系统命令**

━━━━━━━━━━━━━━━━━━━━
📊 **查看状态命令**

• `/status` - 系统状态总览
• `/portfolio` (或 `/账户`) - 账户详情和持仓
• `/positions` (或 `/持仓`) - 持仓详细信息
• `/opportunities` (或 `/机会`) - 当前机会币种
• `/history [条数]` (或 `/历史`) - 交易历史记录

━━━━━━━━━━━━━━━━━━━━
🚀 **执行操作命令**

• `/trigger` - 手动触发一次完整交易流程
• `/pause` (或 `/暂停`) - 暂停自动交易
• `/resume` (或 `/恢复`) - 恢复自动交易

━━━━━━━━━━━━━━━━━━━━
🤖 **模型管理命令**

• `/switch_model` - 查看和切换LLM模型
• `/switch_model <key>` - 切换到指定模型
• `/model_status` (或 `/ms`) - 查看当前模型状态

━━━━━━━━━━━━━━━━━━━━
💡 **使用示例**

📊 **查看信息**:
   `/status` - 查看系统概况
   `/portfolio` - 查看账户详情
   `/opportunities` - 查看当前机会
   `/positions` - 查看持仓详情
   `/history 20` - 查看最近20条交易

🚀 **执行操作**:
   `/trigger` - 立即执行一次AI交易
   `/pause` - 暂停自动交易
   `/resume` - 恢复自动交易
   `/switch_model doubao-flash` - 切换到Flash模型

━━━━━━━━━━━━━━━━━━━━
⚙️ **系统配置**
🔄 自动交易周期: 30分钟
🤖 LLM提供商: 火山引擎
💰 交易模式: 实盘交易
"""

        return None

    def _is_mention(self, message: dict) -> bool:
        """检测消息是否@了Laco。

        Args:
            message: Telegram消息对象

        Returns:
            True表示消息@了Laco
        """
        text = message.get("text", "")

        # 检测@提及
        entities = message.get("entities", [])
        for entity in entities:
            if entity.get("type") == "mention":
                # 提取@的文本
                offset = entity.get("offset", 0)
                length = entity.get("length", 0)
                mention_text = text[offset:offset + length]

                # 检查是否@了Laco
                if self.bot_username.lower() in mention_text.lower():
                    return True

        # 也支持文本包含"@laco"的情况
        if f"@{self.bot_username.lower()}" in text.lower():
            return True

        return False

    async def _handle_message_batch(self, messages: list[Message]) -> None:
        """处理批量消息的回调函数。

        Args:
            messages: 批量消息列表
        """
        if not self.laco_agent:
            logger.warning("telegram_commands.no_laco_agent")
            return

        if not messages:
            return

        chat_id = messages[0].chat_id
        chat_id_str = str(chat_id)
        language = messages[0].language

        try:
            # 创建一个wrapper函数，自动传递chat_id
            async def send_to_group(text: str, parse_mode: str = "Markdown") -> bool:
                """发送消息到正确的群组"""
                return await self.send_message(text, parse_mode=parse_mode, chat_id=chat_id_str)

            # 检查是否应该回复
            should_respond = await self.laco_agent.should_respond_to_messages(messages)

            if should_respond:
                # 处理消息并获取回复（传递语言信息）
                responses = await self.laco_agent.handle_messages(
                    messages=messages,
                    telegram_send_callback=send_to_group,  # 使用wrapper函数
                )

                # Laco决定回复（无论daemon线程是否完成），就重置倒计时
                # 修复：原来检查responses是否为空，但daemon线程异步执行，responses永远为空
                await self.session_manager.reset_countdown(chat_id)

                logger.info(
                    "telegram_commands.laco_responded",
                    chat_id=chat_id,
                    language=language,
                    message_count=len(messages),
                    response_count=len(responses),
                )

        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "telegram_commands.handle_batch_error",
                chat_id=chat_id,
                language=language,
                error=str(exc),
            )

    async def poll_updates(self):
        """轮询Telegram更新并处理命令和聊天消息"""
        logger.info("telegram_commands.polling_started")

        while self.running:
            try:
                updates = await self.get_updates(offset=self.last_update_id + 1)

                for update in updates:
                    self.last_update_id = update["update_id"]

                    # 只处理消息
                    if "message" not in update:
                        continue

                    message = update["message"]

                    # 获取chat_id并检查是否为允许的群组
                    chat_id = str(message["chat"]["id"])
                    is_zh_group = (chat_id == self.chat_id)
                    is_en_group = (self.en_chat_id and chat_id == self.en_chat_id)

                    # 只处理中文群或英文群的消息
                    if not (is_zh_group or is_en_group):
                        continue

                    text = message.get("text", "")

                    # 1. 处理命令（只允许中文群使用命令）
                    if text.startswith("/"):
                        if is_zh_group:
                            # 中文群：支持所有命令
                            reply = await self.process_command(text)
                            if reply:
                                await self.send_message(reply, chat_id=chat_id)
                        else:
                            # 英文群：不支持命令，忽略
                            logger.debug(
                                "telegram_commands.command_blocked_in_en_group",
                                chat_id=chat_id,
                                command=text.split()[0] if text else ""
                            )
                        continue

                    # 2. 处理Laco聊天消息（如果集成了LacoAgent）
                    if self.laco_agent:
                        chat_id_int = int(chat_id)
                        is_mention = self._is_mention(message)

                        # 如果@了Laco，激活会话
                        if is_mention:
                            await self.session_manager.activate(chat_id_int)
                            logger.info(
                                "telegram_commands.session_activated",
                                chat_id=chat_id_int,
                                message_preview=text[:50],
                            )

                        # 获取会话状态
                        session = self.session_manager.get_session(chat_id_int)

                        # 在激活状态下，所有消息都加入批处理
                        if session.state.value != "idle":
                            # 检测语言
                            language = self._detect_language(chat_id)

                            # 创建Message对象
                            user = message.get("from", {})
                            laco_message = Message(
                                message_id=message["message_id"],
                                chat_id=chat_id_int,
                                user_id=user.get("id", 0),
                                username=user.get("username") or user.get("first_name", "User"),
                                text=text,
                                is_mention=is_mention,
                                language=language,  # 添加语言信息
                            )

                            # 添加到批处理器
                            await self.message_batcher.add_message(laco_message)

                            logger.debug(
                                "telegram_commands.laco_message_added",
                                chat_id=chat_id,
                                language=language,
                                is_mention=is_mention
                            )

            except Exception as e:
                logger.exception("telegram_commands.poll_error", error=str(e))
                await asyncio.sleep(5)  # 错误后等待5秒再重试

    async def start(self):
        """启动命令处理器"""
        if self.running:
            logger.warning("telegram_commands.already_running")
            return

        self.running = True
        logger.info("telegram_commands.started")

        # 发送启动消息
        await self.send_message(
            "🤖 **LacoPro AI交易系统**\n\n"
            "✅ Telegram命令交互已启动\n"
            "💡 发送 `/help` 查看可用命令"
        )

        # 开始轮询
        await self.poll_updates()

    async def stop(self):
        """停止命令处理器"""
        if not self.running:
            return

        self.running = False
        logger.info("telegram_commands.stopped")

    async def close(self):
        """关闭资源"""
        await self.stop()
        if not self._client_provided:
            await self._client.aclose()


__all__ = ["TelegramCommandHandler"]
