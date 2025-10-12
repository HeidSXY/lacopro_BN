"""Laco Agent - 聊天机器人的核心Agent。

完全独立于投资系统，提供人格化的对话界面。
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

import structlog

from lacopro.config.settings import Settings, get_settings
from lacopro.laco_chatbot.conversation_context import ConversationContext
from lacopro.laco_chatbot.conversation_ender import ConversationEnder
from lacopro.laco_chatbot.laco_personality import get_command_hint, get_quick_response
from lacopro.laco_chatbot.message_batcher import Message
from lacopro.laco_chatbot.nano_client import NanoClient
from lacopro.laco_chatbot.readonly_tools import ReadOnlyToolsFactory
from lacopro.laco_chatbot.response_decider import ResponseDecider
from lacopro.memory.store import Database

logger = structlog.get_logger("laco_agent")


class LacoAgent:
    """Laco聊天Agent - 30岁币圈OG的人格化交互。

    核心能力：
    1. 自然对话：口语化、接地气
    2. 工具调用：只读查询投资系统状态
    3. 两段式回复：先快速响应，再详细回答
    4. 智能判断：决定是否回复群内消息
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        database: Optional[Database] = None,
        nano_client: Optional[NanoClient] = None,
    ):
        """初始化Laco Agent。

        Args:
            settings: 配置对象
            database: 数据库连接
            nano_client: Nano模型客户端（可选）
        """
        self.settings = settings or get_settings()
        self.database = database

        # Nano客户端
        self.nano_client = nano_client or NanoClient(settings=self.settings)

        # 只读工具工厂
        self.tools_factory = ReadOnlyToolsFactory(
            settings=self.settings,
            database=self.database,
        )
        self.tools = self.tools_factory.create_all()

        # 回复判断器
        self.response_decider = ResponseDecider(nano_client=self.nano_client)

        # 对话结束判断器
        self.conversation_ender = ConversationEnder(nano_client=self.nano_client)

        # 对话上下文管理（每个chat_id一个）
        self.contexts: Dict[int, ConversationContext] = {}

        logger.info("laco_agent.initialized")

    async def close(self) -> None:
        """关闭Agent和相关资源。"""
        await self.nano_client.close()
        logger.info("laco_agent.closed")

    def get_context(self, chat_id: int) -> ConversationContext:
        """获取或创建对话上下文。

        Args:
            chat_id: 聊天ID

        Returns:
            对话上下文
        """
        if chat_id not in self.contexts:
            self.contexts[chat_id] = ConversationContext(chat_id=chat_id)
            logger.info("laco_agent.context_created", chat_id=chat_id)
        return self.contexts[chat_id]

    async def should_respond_to_messages(
        self,
        messages: List[Message],
    ) -> bool:
        """判断是否应该回复这批消息。

        Args:
            messages: 消息列表

        Returns:
            True表示应该回复
        """
        if not messages:
            logger.debug("laco_agent.should_respond", result=False, reason="no_messages")
            return False

        # Debug: 记录消息详情
        mentions = [msg.is_mention for msg in messages]
        logger.info(
            "laco_agent.should_respond_check",
            message_count=len(messages),
            mentions=mentions,
            first_message=messages[0].text[:50] if messages else "",
        )

        # 如果有消息@了Laco，一定回复
        for msg in messages:
            if msg.is_mention:
                logger.info("laco_agent.should_respond", result=True, reason="has_mention")
                return True

        # 临时方案：激活状态下所有消息都回复（避免AI判断导致的死锁）
        logger.info("laco_agent.should_respond", result=True, reason="session_active_always_respond")
        return True

        # # 原来的AI判断逻辑（暂时禁用，因为会导致asyncio死锁）
        # chat_id = messages[0].chat_id
        # context = self.get_context(chat_id)
        # group_context = [turn.message for turn in context.group_context]
        # result = await self.response_decider.should_respond(messages, group_context)
        # logger.info("laco_agent.should_respond", result=result, reason="decider_judgment")
        # return result

    async def handle_messages(
        self,
        messages: List[Message],
        telegram_send_callback: Any = None,
    ) -> List[str]:
        """处理一批消息，返回Laco的回复。

        Args:
            messages: 消息列表
            telegram_send_callback: Telegram发送消息的回调函数

        Returns:
            Laco的回复列表（可能多条）
        """
        logger.info(
            "laco_agent.handle_messages_called",
            message_count=len(messages),
            has_callback=telegram_send_callback is not None,
        )

        if not messages:
            return []

        chat_id = messages[0].chat_id
        context = self.get_context(chat_id)
        responses = []

        try:
            logger.info("laco_agent.handle_step", step="1_update_context")
            # 1. 更新群聊上下文（其他人的消息）
            for msg in messages:
                if not msg.is_mention:  # 群友的消息
                    context.add_group_message(msg.text, msg.username)

            logger.info("laco_agent.handle_step", step="2_extract_user_message")
            # 2. 提取用户消息（@Laco的消息）
            user_messages = [msg for msg in messages if msg.is_mention]
            if not user_messages:
                # 如果没有@消息，使用最后一条作为用户消息
                user_messages = [messages[-1]]

            user_message = user_messages[-1]  # 使用最后一条

            # 添加到对话历史
            context.add_user_message(user_message.text, user_message.username)

            # 3. 跳过对话结束检测（避免asyncio死锁）
            logger.info("laco_agent.handle_step", step="3_skip_conversation_end_check")

            # 4. 检测是否需要查询工具（AI智能判断）
            logger.info("laco_agent.handle_step", step="4_detect_tool_need_ai")
            needs_tools = self._detect_tool_need_sync(user_message.text, context=context)
            logger.info("laco_agent.handle_step", step="4_tool_need_result", needs_tools=needs_tools)

            # 5. 统一用daemon线程处理所有情况（避免asyncio死锁）
            logger.info("laco_agent.handle_step", step="5_unified_thread_processing", needs_tools=needs_tools)

            import threading
            import requests

            def process_and_send():
                import sys
                import datetime
                # 直接写入独立的debug文件，不依赖stderr重定向
                debug_log = open("/tmp/laco_thread_debug.log", "a")
                try:
                    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    debug_log.write(f"[{timestamp}] [THREAD] START: {user_message.text[:50]}, needs_tools={needs_tools}\n")
                    debug_log.flush()
                    logger.info("thread.start", user_message=user_message.text[:50], needs_tools=needs_tools)

                    # 0. 立即发送typing状态（简单方案）
                    try:
                        typing_url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendChatAction"
                        typing_payload = {
                            "chat_id": self.settings.telegram_chat_id,
                            "action": "typing"
                        }
                        requests.post(typing_url, json=typing_payload, timeout=3)
                        debug_log.write(f"[{timestamp}] [THREAD] ⌨️ Typing status sent\n")
                        debug_log.flush()
                        logger.info("thread.typing_sent")
                    except Exception as typing_exc:
                        debug_log.write(f"[{timestamp}] [THREAD] Typing status error: {typing_exc}\n")
                        debug_log.flush()
                        logger.warning("thread.typing_error", error=str(typing_exc))

                    # 1. 如果需要工具，先发送快速响应
                    if needs_tools:
                        try:
                            debug_log.write(f"[{timestamp}] [THREAD] Sending quick reply...\n")
                            debug_log.flush()
                            quick_reply = "等我查一下..."
                            send_url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"
                            send_payload = {
                                "chat_id": self.settings.telegram_chat_id,
                                "text": quick_reply,
                            }
                            logger.info("thread.sending_quick_reply")
                            requests.post(send_url, json=send_payload, timeout=5)
                            debug_log.write(f"[{timestamp}] [THREAD] Quick reply sent\n")
                            debug_log.flush()
                            logger.info("thread.quick_reply_sent")
                        except Exception as exc:
                            debug_log.write(f"[{timestamp}] [THREAD] Quick reply error: {exc}\n")
                            debug_log.flush()
                            logger.error("thread.quick_reply_error", error=str(exc))

                    # 2. 调用nano AI生成回复
                    debug_log.write(f"[{timestamp}] [THREAD] Getting personality and context\n")
                    debug_log.flush()
                    personality = self.nano_client.personality
                    context_prompt = context.build_prompt()

                    # 如果需要工具，添加工具摘要到prompt
                    if needs_tools:
                        debug_log.write(f"[{timestamp}] [THREAD] Getting tool summary...\n")
                        debug_log.flush()
                        tool_summary = self._get_tool_summary_sync(user_message.text)
                        debug_log.write(f"[{timestamp}] [THREAD] Tool summary: {tool_summary[:100] if tool_summary else 'None'}\n")
                        debug_log.flush()
                        if tool_summary:
                            context_prompt = f"{context_prompt}\n\n【实时数据】\n{tool_summary}"

                    full_prompt = f"{personality}\n\n{context_prompt}\n\n用户刚才说: {user_message.text}\n\n你会怎么回复？"

                    url = f"{self.settings.yunwu_api_base}/v1/chat/completions"
                    headers = {
                        "Authorization": f"Bearer {self.settings.yunwu_nano_api_key}",
                        "Content-Type": "application/json",
                    }
                    payload = {
                        "model": self.settings.yunwu_nano_default_model,
                        "messages": [{"role": "user", "content": full_prompt}],
                        "temperature": 0.7,
                    }

                    debug_log.write(f"[{timestamp}] [THREAD] Calling nano AI...\n")
                    debug_log.flush()
                    logger.info("thread.calling_nano")
                    response = requests.post(url, headers=headers, json=payload, timeout=30)
                    debug_log.write(f"[{timestamp}] [THREAD] Nano response: {response.status_code}\n")
                    debug_log.flush()
                    logger.info("thread.nano_response", status=response.status_code)
                    response.raise_for_status()

                    data = response.json()
                    first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
                    reply = first_choice.get("message", {}).get("content", "").strip()

                    if not reply:
                        reply = "额...我好像卡住了，再说一次？"

                    debug_log.write(f"[{timestamp}] [THREAD] Reply generated: {len(reply)} chars\n")
                    debug_log.flush()
                    logger.info("thread.reply_generated", reply_length=len(reply))

                    # 3. 发送最终回复到Telegram
                    send_url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"
                    send_payload = {
                        "chat_id": self.settings.telegram_chat_id,
                        "text": reply,
                        "parse_mode": "Markdown"
                    }

                    debug_log.write(f"[{timestamp}] [THREAD] Sending final reply to Telegram...\n")
                    debug_log.flush()
                    logger.info("thread.sending_telegram")
                    send_response = requests.post(send_url, json=send_payload, timeout=10)
                    debug_log.write(f"[{timestamp}] [THREAD] Telegram response: {send_response.status_code}\n")
                    debug_log.flush()
                    logger.info("thread.telegram_sent", status=send_response.status_code)
                    send_response.raise_for_status()

                    # 4. 添加到对话历史
                    context.add_laco_message(reply)
                    responses.append(reply)

                    debug_log.write(f"[{timestamp}] [THREAD] COMPLETED SUCCESSFULLY\n")
                    debug_log.flush()
                    logger.info("thread.completed_successfully")

                except Exception as exc:
                    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    debug_log.write(f"[{timestamp}] [THREAD] ERROR: {exc}\n")
                    import traceback
                    traceback.print_exc(file=debug_log)
                    debug_log.flush()
                    logger.exception("thread.error", error=str(exc))
                finally:
                    debug_log.close()

            # 启动子线程（fire and forget）
            thread = threading.Thread(target=process_and_send)
            thread.daemon = True
            thread.start()
            logger.info("laco_agent.handle_step", step="5_thread_started")

            # 5. 添加Laco的回复到对话历史
            for resp in responses:
                context.add_laco_message(resp)

            # 6. 清除工具摘要（避免累积）
            context.clear_tool_summary()

            logger.info(
                "laco_agent.messages_handled",
                chat_id=chat_id,
                message_count=len(messages),
                response_count=len(responses),
                used_tools=needs_tools,
            )

            return responses

        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "laco_agent.handle_messages_failed",
                chat_id=chat_id,
                error=str(exc),
            )
            error_reply = "抱歉，我这边出了点问题，稍后再试吧"
            if telegram_send_callback:
                await telegram_send_callback(error_reply)
            return [error_reply]

    def _detect_tool_need_sync(self, user_message: str, context: Optional[ConversationContext] = None) -> bool:
        """AI驱动的工具需求检测（智能判断是否需要实时数据）。

        Args:
            user_message: 用户消息
            context: 对话上下文（可选）

        Returns:
            True表示需要调用工具
        """
        import requests

        try:
            # 构建判断prompt（包含对话上下文）
            context_summary = ""
            if context:
                recent_turns = context.get_recent_conversation(turns=3)
                if recent_turns:
                    context_summary = "\n最近对话：\n" + "\n".join([
                        f"{'用户' if turn.role == 'user' else 'Laco'}: {turn.message[:50]}"
                        for turn in recent_turns
                    ])

            prompt = f"""判断用户是否需要实时数据。只回答"需要"或"不需要"，不要解释。

对话上下文：{context_summary}

用户消息：{user_message}

判断规则：
需要实时数据的情况：
- 问某个币种的价格、行情、涨跌（如"BTC多少"、"SOL怎么样"、"ETH咋看"）
- 问持仓、账户、余额、盈亏
- 问技术指标、走势、趋势（如"分析一下"、"技术面"、"指标如何"）
- 问市场机会、涨跌榜、排行
- 只要提到具体币种名称（BTC/ETH/SOL/DOGE等），通常需要数据

不需要实时数据的情况：
- 纯聊天、打招呼、道谢
- 问概念、原理、建议（不涉及具体币种数字）
- 情绪表达、抱怨

现在判断："""

            # 调用nano AI快速判断（5秒超时）
            response = requests.post(
                f"{self.settings.yunwu_api_base}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.settings.yunwu_nano_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.settings.yunwu_nano_default_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3,
                    "max_tokens": 10,
                },
                timeout=5
            )

            if response.status_code == 200:
                data = response.json()
                ai_response = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()

                # 检查AI回复是否有效
                if not ai_response or ("需要" not in ai_response and "不需要" not in ai_response):
                    logger.warning(
                        "laco_agent.ai_detection_invalid_response",
                        user_message=user_message[:50],
                        ai_response=ai_response,
                        fallback="keyword_detection"
                    )
                    # AI回复无效，降级到关键词检测
                else:
                    needs_tools = "需要" in ai_response

                    logger.info(
                        "laco_agent.ai_tool_detection",
                        user_message=user_message[:50],
                        ai_response=ai_response,
                        needs_tools=needs_tools
                    )

                    return needs_tools

        except Exception as exc:
            # AI判断失败，降级到关键词检测
            logger.warning("laco_agent.ai_detection_failed", error=str(exc), fallback="keyword_detection")

        # 降级：简单关键词检测（作为备份）
        simple_keywords = [
            # 市场数据
            "价格", "行情", "涨", "跌", "机会", "榜",
            # 账户相关
            "持仓", "账户", "余额", "盈亏",
            # 技术分析
            "指标", "技术", "MA", "RSI", "分析", "走势", "趋势",
            # 口语化表达
            "怎么样", "咋样", "如何", "咋看", "怎么看", "看法",
        ]

        # 币种名称（提到币种名称通常需要数据）
        coin_names = [
            "BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX",
            "DOT", "MATIC", "SHIB", "UNI", "LINK", "ATOM", "bitcoin", "ethereum"
        ]

        message_upper = user_message.upper()

        # 检查关键词
        for keyword in simple_keywords:
            if keyword in user_message:
                logger.debug("laco_agent.tool_needed_keyword_fallback", keyword=keyword)
                return True

        # 检查币种名称
        for coin in coin_names:
            if coin in message_upper:
                logger.debug("laco_agent.tool_needed_coin_fallback", coin=coin)
                return True

        return False

    def _get_tool_summary_sync(self, user_message: str) -> str:
        """同步获取工具摘要（真实数据，避免asyncio死锁）。

        Args:
            user_message: 用户消息

        Returns:
            工具摘要文本
        """
        try:
            import requests
            import time
            import hmac
            import hashlib
            from urllib.parse import urlencode

            # 判断需要哪些数据
            needs_price = any(kw in user_message for kw in ["价格", "行情", "多少", "币"])
            needs_portfolio = any(kw in user_message for kw in ["持仓", "仓位", "账户", "余额", "盈亏"])
            needs_opportunities = any(kw in user_message for kw in ["涨", "跌", "机会", "最", "排行", "榜", "凶"])
            needs_indicators = any(kw in user_message for kw in ["指标", "MA", "RSI", "MACD", "技术", "分析"])

            # 检查是否提到了币种（如果提到币种，通常需要价格+指标）
            message_upper = user_message.upper()
            coin_mentioned = any(coin in message_upper for coin in [
                "BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX",
                "DOT", "MATIC", "SHIB", "UNI", "LINK", "ATOM", "LTC", "ETC"
            ])

            # 如果提到币种但没有明确指定类别，默认提供价格+技术指标
            if coin_mentioned and not any([needs_price, needs_portfolio, needs_opportunities, needs_indicators]):
                needs_price = True
                needs_indicators = True
                logger.info("_get_tool_summary_sync.auto_enable",
                           coin_mentioned=True,
                           enabled="price+indicators")

            summary_parts = []

            # 1. 持仓查询
            if needs_portfolio:
                try:
                    timestamp = int(time.time() * 1000)
                    params = {
                        "timestamp": timestamp,
                    }
                    query_string = urlencode(params)
                    signature = hmac.new(
                        self.settings.binance_secret_key.encode('utf-8'),
                        query_string.encode('utf-8'),
                        hashlib.sha256
                    ).hexdigest()
                    params["signature"] = signature

                    headers = {
                        "X-MBX-APIKEY": self.settings.binance_api_key
                    }

                    # 查询账户信息
                    account_response = requests.get(
                        "https://api.binance.com/api/v3/account",
                        params=params,
                        headers=headers,
                        timeout=5
                    )

                    if account_response.status_code == 200:
                        account_data = account_response.json()
                        balances = [
                            b for b in account_data.get("balances", [])
                            if float(b["free"]) + float(b["locked"]) > 0
                        ]

                        if balances:
                            summary_parts.append("【当前持仓】")
                            for bal in balances[:5]:  # 只显示前5个
                                total = float(bal["free"]) + float(bal["locked"])
                                summary_parts.append(f"  {bal['asset']}: {total:.8f}")
                        else:
                            summary_parts.append("【当前持仓】无持仓")
                    else:
                        summary_parts.append(f"⚠️ 获取持仓失败: {account_response.status_code}")

                except Exception as portfolio_exc:
                    logger.error("_get_tool_summary_sync.portfolio_error", error=str(portfolio_exc))
                    summary_parts.append("⚠️ 获取持仓失败，请检查API配置")

            # 2. 价格查询
            if needs_price:
                try:
                    # BTC价格
                    btc_response = requests.get(
                        "https://api.binance.com/api/v3/ticker/24hr",
                        params={"symbol": "BTCUSDT"},
                        timeout=3
                    )
                    if btc_response.status_code == 200:
                        btc_data = btc_response.json()
                        btc_price = float(btc_data["lastPrice"])
                        btc_change = float(btc_data["priceChangePercent"])
                        summary_parts.append(
                            f"BTC: ${btc_price:,.2f} (24h{btc_change:+.2f}%)"
                        )

                    # ETH价格
                    eth_response = requests.get(
                        "https://api.binance.com/api/v3/ticker/24hr",
                        params={"symbol": "ETHUSDT"},
                        timeout=3
                    )
                    if eth_response.status_code == 200:
                        eth_data = eth_response.json()
                        eth_price = float(eth_data["lastPrice"])
                        eth_change = float(eth_data["priceChangePercent"])
                        summary_parts.append(
                            f"ETH: ${eth_price:,.2f} (24h{eth_change:+.2f}%)"
                        )

                except Exception as price_exc:
                    logger.error("_get_tool_summary_sync.price_error", error=str(price_exc))
                    summary_parts.append("⚠️ 获取价格失败")

            # 3. 机会发现（涨跌幅榜）
            if needs_opportunities:
                try:
                    # 获取所有交易对24小时数据
                    tickers_response = requests.get(
                        "https://api.binance.com/api/v3/ticker/24hr",
                        timeout=5
                    )

                    if tickers_response.status_code == 200:
                        all_tickers = tickers_response.json()

                        # 筛选USDT交易对
                        usdt_pairs = [
                            t for t in all_tickers
                            if t["symbol"].endswith("USDT")
                            and float(t.get("quoteVolume", 0)) > 1000000  # 交易量>100万USDT
                        ]

                        # 按涨跌幅排序
                        sorted_pairs = sorted(
                            usdt_pairs,
                            key=lambda x: float(x["priceChangePercent"]),
                            reverse=True
                        )

                        # 涨幅榜前3
                        summary_parts.append("【涨幅榜TOP3】")
                        for ticker in sorted_pairs[:3]:
                            symbol = ticker["symbol"].replace("USDT", "")
                            change = float(ticker["priceChangePercent"])
                            price = float(ticker["lastPrice"])
                            summary_parts.append(f"  {symbol}: ${price:.4f} (+{change:.2f}%)")

                        # 跌幅榜前3
                        summary_parts.append("【跌幅榜TOP3】")
                        for ticker in sorted_pairs[-3:]:
                            symbol = ticker["symbol"].replace("USDT", "")
                            change = float(ticker["priceChangePercent"])
                            price = float(ticker["lastPrice"])
                            summary_parts.append(f"  {symbol}: ${price:.4f} ({change:.2f}%)")

                except Exception as opp_exc:
                    logger.error("_get_tool_summary_sync.opportunities_error", error=str(opp_exc))
                    summary_parts.append("⚠️ 获取涨跌幅榜失败")

            # 4. 技术指标分析（本地计算，支持任意币种）
            if needs_indicators:
                try:
                    # 智能识别币种
                    symbol = self._extract_symbol_from_message(user_message)

                    # 获取K线数据（最近100根1小时K线）
                    klines_response = requests.get(
                        "https://api.binance.com/api/v3/klines",
                        params={
                            "symbol": symbol,
                            "interval": "1h",
                            "limit": 100
                        },
                        timeout=5
                    )

                    if klines_response.status_code == 200:
                        klines = klines_response.json()
                        closes = [float(k[4]) for k in klines]  # 收盘价

                        # 计算MA20和MA50
                        if len(closes) >= 50:
                            ma20 = sum(closes[-20:]) / 20
                            ma50 = sum(closes[-50:]) / 50
                            current_price = closes[-1]

                            # 计算RSI14
                            rsi = self._calculate_rsi(closes, period=14)

                            # 判断趋势
                            trend = "上升趋势" if ma20 > ma50 else "下降趋势"
                            ma_signal = "金叉" if ma20 > ma50 and closes[-2] <= ma50 else "死叉" if ma20 < ma50 and closes[-2] >= ma50 else "保持"

                            summary_parts.append(f"【{symbol}技术指标】")
                            summary_parts.append(f"  当前价格: ${current_price:.4f}")
                            summary_parts.append(f"  MA20: ${ma20:.4f}")
                            summary_parts.append(f"  MA50: ${ma50:.4f}")
                            summary_parts.append(f"  趋势: {trend} ({ma_signal})")

                            if rsi is not None:
                                rsi_status = "超买" if rsi > 70 else "超卖" if rsi < 30 else "中性"
                                summary_parts.append(f"  RSI14: {rsi:.2f} ({rsi_status})")
                        else:
                            summary_parts.append(f"⚠️ {symbol}数据不足，无法计算指标")
                    else:
                        summary_parts.append(f"⚠️ 无法获取{symbol}的K线数据")

                except Exception as ind_exc:
                    logger.error("_get_tool_summary_sync.indicators_error", error=str(ind_exc))
                    summary_parts.append("⚠️ 获取技术指标失败")

            return "\n".join(summary_parts) if summary_parts else ""

        except Exception as exc:
            logger.error("_get_tool_summary_sync.error", error=str(exc))
            return ""

    def _extract_symbol_from_message(self, message: str) -> str:
        """从用户消息中智能提取币种符号。

        Args:
            message: 用户消息

        Returns:
            币种交易对，如 "SOLUSDT", "BTCUSDT"
        """
        # 常见币种列表
        common_symbols = [
            "BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX",
            "DOT", "MATIC", "SHIB", "UNI", "LINK", "ATOM", "LTC", "ETC",
            "APT", "ARB", "OP", "SUI", "SEI", "TIA", "PEPE", "WLD"
        ]

        message_upper = message.upper()

        # 查找消息中的币种
        for symbol in common_symbols:
            if symbol in message_upper:
                return f"{symbol}USDT"

        # 默认返回BTC
        return "BTCUSDT"

    def _calculate_rsi(self, prices: list, period: int = 14) -> float | None:
        """计算RSI指标（相对强弱指标）。

        Args:
            prices: 价格列表
            period: RSI周期，默认14

        Returns:
            RSI值（0-100），如果数据不足返回None
        """
        if len(prices) < period + 1:
            return None

        # 计算价格变化
        deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]

        # 分离涨跌
        gains = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]

        # 计算平均涨幅和跌幅
        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period

        if avg_loss == 0:
            return 100.0

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

        return rsi

    async def _call_tools(
        self,
        user_message: str,
        context: ConversationContext,
    ) -> Dict[str, Any]:
        """调用工具获取数据。

        Args:
            user_message: 用户消息
            context: 对话上下文

        Returns:
            工具调用结果
        """
        results = {}

        try:
            # 判断需要哪些工具
            needs_portfolio = any(
                kw in user_message
                for kw in ["账户", "持仓", "赚", "亏", "盈", "余额"]
            )
            needs_price = any(
                kw in user_message
                for kw in ["价格", "行情", "涨", "跌", "BTC", "ETH"]
            )

            # 调用工具
            if needs_portfolio:
                portfolio_result = await self.tools["portfolio"].get_summary()
                results["portfolio"] = portfolio_result
                logger.debug("laco_agent.tool_called", tool="portfolio")

            if needs_price:
                # 提取币种（简单方式）
                symbols = ["BTCUSDT", "ETHUSDT"]
                price_result = await self.tools["market"].get_multiple_prices(symbols)
                results["price"] = price_result
                logger.debug("laco_agent.tool_called", tool="price")

        except Exception as exc:  # noqa: BLE001
            logger.error("laco_agent.tool_call_failed", error=str(exc))
            results["error"] = str(exc)

        return results

    def _summarize_tool_results(self, results: Dict[str, Any]) -> str:
        """将工具结果总结为简短摘要。

        Args:
            results: 工具结果

        Returns:
            摘要文本
        """
        if not results:
            return ""

        lines = []

        # 账户信息
        if "portfolio" in results:
            portfolio = results["portfolio"]
            if portfolio.get("success"):
                data = portfolio["data"]
                lines.append(
                    f"账户总权益: ${data['total_equity']:,.2f} USDT, "
                    f"可用: ${data['available_cash']:,.2f}, "
                    f"持仓: {data['positions_count']}个"
                )
            else:
                lines.append(f"账户查询失败: {portfolio.get('error')}")

        # 价格信息
        if "price" in results:
            price = results["price"]
            if price.get("success"):
                data = price["data"]
                for symbol, info in data.items():
                    lines.append(
                        f"{symbol}: ${info['last_price']:,.2f} "
                        f"({info['price_change_percent_24h']:+.2f}%)"
                    )
            else:
                lines.append(f"价格查询失败: {price.get('error')}")

        # 错误信息
        if "error" in results:
            lines.append(f"查询出错: {results['error']}")

        return "\n".join(lines)

    async def _generate_response(
        self,
        user_message: str,
        context: ConversationContext,
    ) -> str:
        """生成Laco的回复。

        Args:
            user_message: 用户消息
            context: 对话上下文

        Returns:
            Laco的回复
        """
        logger.info("_generate_response.start", user_message_preview=user_message[:50])

        # 构建上下文prompt
        logger.info("_generate_response.building_prompt")
        context_prompt = context.build_prompt()
        logger.info("_generate_response.prompt_built", prompt_length=len(context_prompt))

        # 使用同步请求调用nano API（绕过asyncio死锁）
        logger.info("_generate_response.calling_nano_via_sync")
        try:
            import requests
            from concurrent.futures import ThreadPoolExecutor

            def call_nano_sync():
                # 构建完整prompt
                personality = self.nano_client.personality
                full_prompt = f"{personality}\n\n{context_prompt}\n\n用户刚才说: {user_message}\n\n你会怎么回复？"

                url = f"{self.settings.yunwu_api_base}/v1/chat/completions"
                headers = {
                    "Authorization": f"Bearer {self.settings.yunwu_nano_api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": self.settings.yunwu_nano_default_model,
                    "messages": [{"role": "user", "content": full_prompt}],
                    "temperature": 0.7,
                }

                logger.info("_generate_response.nano_sync_request")
                response = requests.post(url, headers=headers, json=payload, timeout=10)
                logger.info("_generate_response.nano_sync_response", status=response.status_code)
                response.raise_for_status()

                logger.info("_generate_response.parsing_json")
                data = response.json()
                logger.info("_generate_response.json_parsed", has_choices=bool(data.get("choices")))

                first_choice = data.get("choices", [{}])[0] if data.get("choices") else {}
                logger.info("_generate_response.extracting_content")
                content = first_choice.get("message", {}).get("content", "").strip()
                logger.info("_generate_response.content_extracted", content_length=len(content))

                if not content:
                    logger.warning("_generate_response.empty_content")
                    return "额...我好像卡住了，再说一次？"

                logger.info("_generate_response.returning_content")
                return content

            # 在线程池中执行
            loop = asyncio.get_event_loop()
            with ThreadPoolExecutor() as executor:
                reply = await loop.run_in_executor(executor, call_nano_sync)
                logger.info("_generate_response.nano_reply_received", reply_length=len(reply))

        except Exception as exc:
            logger.exception("_generate_response.nano_error", error=str(exc))
            reply = "抱歉，我这边出了点问题，稍后再试吧"

        # 如果需要，添加命令提示
        if "手动" in user_message or "触发" in user_message:
            hint = get_command_hint("trigger")
            if hint:
                reply += f"\n\n💡 {hint}"

        return reply


__all__ = ["LacoAgent"]
