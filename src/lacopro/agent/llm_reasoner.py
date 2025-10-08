"""基于 LLM 的智能交易决策引擎。

使用云雾AI (gpt-5/o3) 或豆包AI作为决策大脑，分析市场情况并生成交易计划。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx
import structlog

from lacopro.agent.context import Observation
from lacopro.agent.events import EventType
from lacopro.agent.reasoner import PlanStep, Reasoner, ReasonerResult, TradingPlan
from lacopro.config.settings import Settings, get_settings
from lacopro.tools.portfolio_tool import Position
from lacopro.tools.trading_tool import OrderSide, OrderType, TradingRequest

logger = structlog.get_logger("llm_reasoner")


class LLMError(Exception):
    """LLM 调用异常。"""


class LLMReasoner(Reasoner):
    """基于 LLM 的智能决策引擎。

    支持云雾AI（主要）和豆包AI（备选）两个提供商。
    """

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
        provider: str = "yunwu",
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        timeout: float = 30.0,
    ) -> None:
        self.settings = settings or get_settings()
        self._client_provided = client is not None
        self._client = client or httpx.AsyncClient(timeout=timeout)
        self.provider = provider.lower()
        self.temperature = temperature
        self.max_tokens = max_tokens

        # 配置LLM提供商
        if self.provider == "yunwu":
            self.api_base = self.settings.yunwu_api_base
            self.api_key = self.settings.yunwu_api_key
            self.model = model or self.settings.yunwu_primary_model
            self.endpoint = f"{self.api_base}/v1/chat/completions"
        elif self.provider == "doubao":
            self.api_base = self.settings.doubao_api_base
            self.api_key = self.settings.doubao_api_key
            self.model = model or self.settings.doubao_default_model
            self.endpoint = f"{self.api_base}/chat/completions"
        else:
            raise ValueError(f"不支持的LLM提供商: {provider}")

        logger.info(
            "llm_reasoner.initialized",
            provider=self.provider,
            model=self.model,
            temperature=self.temperature,
        )

    async def plan(self, observation: Observation) -> ReasonerResult:
        """基于观测数据，使用LLM生成交易决策。"""

        logger.info(
            "llm_reasoner.reasoning",
            event_type=observation.event.event_type.value,
            total_equity=observation.snapshot.total_equity,
            positions_count=len(observation.snapshot.positions),
        )

        # 1. 构造 Prompt
        prompt = self._build_prompt(observation)

        # 2. 调用 LLM
        try:
            response = await self._call_llm(prompt)
        except Exception as exc:
            logger.error("llm_reasoner.call_failed", error=str(exc))
            # 返回保守的 HOLD 决策
            fallback_plan = self._create_fallback_plan(observation, f"LLM调用失败: {str(exc)}")
            return ReasonerResult(plan=fallback_plan, notes=[f"LLM调用失败，使用降级决策: {str(exc)}"])

        # 3. 解析 LLM 输出
        try:
            decision = self._parse_llm_response(response)
        except Exception as exc:
            logger.error("llm_reasoner.parse_failed", error=str(exc), response=response)
            fallback_plan = self._create_fallback_plan(observation, f"LLM输出解析失败: {str(exc)}")
            return ReasonerResult(plan=fallback_plan, notes=[f"LLM输出解析失败，使用降级决策: {str(exc)}"])

        # 4. 转换为 TradingPlan
        trading_plan = self._create_plan_from_decision(observation, decision)

        logger.info(
            "llm_reasoner.plan_created",
            action=decision.get("action"),
            symbol=decision.get("symbol"),
            confidence=decision.get("confidence"),
            risk_level=decision.get("risk_level"),
        )

        # 5. 返回 ReasonerResult
        notes = [
            f"LLM决策: {decision.get('action')} {decision.get('symbol')}",
            f"置信度: {decision.get('confidence'):.2%}, 风险等级: {decision.get('risk_level')}",
            f"理由: {decision.get('reason')}",
        ]
        return ReasonerResult(plan=trading_plan, notes=notes)

    def _build_prompt(self, observation: Observation) -> str:
        """构造给 LLM 的决策 Prompt。"""

        # 格式化账户状态
        snapshot = observation.snapshot
        metrics = observation.metrics

        account_info = f"""
**当前账户状态**：
- 总权益：{snapshot.total_equity:.2f} USDT
- 现金余额：{snapshot.cash_balance:.2f} USDT
- 现货估值：{snapshot.spot_equity:.2f} USDT
- 合约保证金：{snapshot.margin_balance:.2f} USDT
- 未实现盈亏：{snapshot.unrealized_pnl:.2f} USDT
- 保证金率：{metrics.get('margin_ratio', 0.0):.2%}
"""

        # 格式化持仓
        positions_info = self._format_positions(snapshot.positions)

        # 格式化行情
        market_info = self._format_market(observation.market)

        # 格式化事件上下文
        event_context = self._format_event_context(observation.event)

        # 完整的决策Prompt
        prompt = f"""
你是一个专业的加密货币交易顾问，需要基于当前市场情况给出交易建议。

{event_context}

{account_info}

{positions_info}

{market_info}

**决策要求**：
1. 综合考虑账户风险、市场趋势、持仓情况
2. 确保资金安全，避免过度风险暴露
3. 给出明确的操作建议和理由
4. 评估决策的风险等级和置信度

请以JSON格式输出你的决策（只返回JSON，不要其他文字）：

{{
  "action": "BUY|SELL|HOLD",
  "symbol": "BTCUSDT",
  "quantity": 0.001,
  "reason": "详细的决策理由（中文，100字以内）",
  "risk_level": "LOW|MEDIUM|HIGH",
  "confidence": 0.75,
  "stop_loss": 48000.0,
  "take_profit": 52000.0
}}

注意：
- action: 必须是 BUY（买入）、SELL（卖出）、HOLD（观望）之一
- quantity: 如果是HOLD，数量为0；如果是交易，必须是合理的数量
- risk_level: 评估该决策的风险等级
- confidence: 0.0-1.0之间，表示决策的置信度
- stop_loss/take_profit: 止损和止盈价格（可选，HOLD时可为null）
"""

        return prompt

    def _format_positions(self, positions: List[Position]) -> str:
        """格式化持仓信息。"""

        if not positions:
            return "**当前持仓**：无持仓"

        lines = ["**当前持仓**："]
        for pos in positions:
            pnl_pct = (
                (pos.mark_price - pos.entry_price) / pos.entry_price * 100
                if pos.entry_price > 0
                else 0.0
            )
            lines.append(
                f"- {pos.symbol}: 数量 {pos.quantity:.4f}, "
                f"入场价 {pos.entry_price:.2f}, 当前价 {pos.mark_price:.2f}, "
                f"盈亏 {pos.unrealized_pnl:.2f} USDT ({pnl_pct:+.2f}%)"
            )
        return "\n".join(lines)

    def _format_market(self, market) -> str:
        """格式化市场行情。"""

        if not market.tickers:
            return "**市场行情**：暂无行情数据"

        lines = ["**市场行情**："]
        for symbol, ticker in market.tickers.items():
            lines.append(
                f"- {symbol}: 最新价 {ticker.last_price:.2f}, "
                f"24h涨跌 {ticker.price_change_percent:+.2f}%, "
                f"24h最高 {ticker.high_price:.2f}, 最低 {ticker.low_price:.2f}, "
                f"成交量 {ticker.volume:.2f}"
            )

        if market.errors:
            lines.append(f"\n⚠️ 行情获取错误: {market.errors}")

        return "\n".join(lines)

    def _format_event_context(self, event) -> str:
        """格式化事件上下文。"""

        if event.event_type == EventType.MANUAL_COMMAND:
            return "**触发原因**：手动命令触发"
        elif event.event_type == EventType.SCHEDULED_TICK:
            return "**触发原因**：定时巡检"
        elif event.event_type == EventType.AUTO_SIGNAL:
            payload = event.payload or {}
            return f"**触发原因**：自动信号触发 - {payload.get('reason', '未知')}"
        else:
            return f"**触发原因**：{event.event_type.value}"

    async def _call_llm(self, prompt: str) -> str:
        """调用 LLM API。"""

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        logger.debug(
            "llm_reasoner.calling_llm",
            provider=self.provider,
            model=self.model,
            prompt_length=len(prompt),
        )

        response = await self._client.post(self.endpoint, headers=headers, json=payload)

        if response.status_code != 200:
            error_text = response.text
            logger.error(
                "llm_reasoner.api_error",
                status_code=response.status_code,
                error=error_text,
            )
            raise LLMError(f"LLM API返回错误: {response.status_code} - {error_text}")

        data = response.json()

        if not data.get("choices"):
            raise LLMError("LLM返回的响应中没有choices字段")

        content = data["choices"][0]["message"]["content"]

        # 记录token使用情况
        usage = data.get("usage", {})
        logger.info(
            "llm_reasoner.api_success",
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
        )

        return content

    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """解析 LLM 返回的 JSON 决策。"""

        # 提取JSON（可能包含markdown代码块）
        json_str = response.strip()

        if "```json" in json_str:
            json_str = json_str.split("```json")[1].split("```")[0].strip()
        elif "```" in json_str:
            json_str = json_str.split("```")[1].split("```")[0].strip()

        try:
            decision = json.loads(json_str)
        except json.JSONDecodeError as exc:
            logger.error("llm_reasoner.json_decode_error", response=json_str, error=str(exc))
            raise LLMError(f"无法解析LLM返回的JSON: {exc}") from exc

        # 验证必需字段
        required_fields = ["action", "symbol", "quantity", "reason", "risk_level", "confidence"]
        missing = [f for f in required_fields if f not in decision]
        if missing:
            raise LLMError(f"LLM返回的JSON缺少必需字段: {missing}")

        # 验证action合法性
        if decision["action"] not in ["BUY", "SELL", "HOLD"]:
            raise LLMError(f"无效的action值: {decision['action']}")

        # 验证risk_level合法性
        if decision["risk_level"] not in ["LOW", "MEDIUM", "HIGH"]:
            raise LLMError(f"无效的risk_level值: {decision['risk_level']}")

        # 验证confidence范围
        confidence = float(decision["confidence"])
        if not 0.0 <= confidence <= 1.0:
            raise LLMError(f"confidence必须在0.0-1.0之间: {confidence}")

        return decision

    def _create_plan_from_decision(
        self, observation: Observation, decision: Dict[str, Any]
    ) -> TradingPlan:
        """将 LLM 决策转换为 TradingPlan。"""

        action = decision.get("action", "HOLD")
        symbol = decision.get("symbol", "BTCUSDT")
        quantity = float(decision.get("quantity", 0.0))
        reason = decision.get("reason", "无详细理由")
        risk_level = decision.get("risk_level", "UNKNOWN")

        # 构造计划摘要
        summary = f"[LLM决策] {action} {symbol}"
        if quantity > 0:
            summary += f" 数量: {quantity}"
        summary += f" | 理由: {reason}"

        # 构造交易请求和步骤
        trades: List[TradingRequest] = []
        steps: List[PlanStep] = []
        preconditions: Dict[str, str] = {}

        if action in ["BUY", "SELL"]:
            # 创建交易请求
            side = OrderSide.BUY if action == "BUY" else OrderSide.SELL
            trading_request = TradingRequest(
                symbol=symbol,
                side=side,
                order_type=OrderType.MARKET,
                quantity=quantity,
                price=None,
                extra={
                    "source": "llm_decision",
                    "confidence": decision.get("confidence", 0.0),
                    "risk_level": risk_level,
                },
            )
            trades.append(trading_request)

            # 创建执行步骤
            steps.append(
                PlanStep(
                    name="validate_preconditions",
                    action="check account metrics and risk",
                )
            )
            steps.append(
                PlanStep(
                    name="submit_order",
                    action=f"{action} {quantity} {symbol}",
                )
            )

            # 资金检查（如果是买入）
            if action == "BUY":
                ticker = observation.market.tickers.get(symbol) if observation.market else None
                if ticker:
                    estimated_cost = quantity * ticker.last_price
                    preconditions["cash_balance"] = f">= {estimated_cost:.2f}"
                    if estimated_cost > observation.snapshot.cash_balance:
                        steps[0].preconditions["cash_balance"] = f">= {estimated_cost:.2f}"

            # 风险检查
            if risk_level == "HIGH":
                steps[0].preconditions["risk_confirmation"] = "HIGH_RISK_ACCEPTED"

        else:
            # HOLD 决策
            steps.append(
                PlanStep(
                    name="hold",
                    action=f"观望 {symbol}",
                )
            )

        return TradingPlan(
            summary=summary,
            trades=trades,
            steps=steps,
            preconditions=preconditions,
            metadata={
                "llm_provider": self.provider,
                "llm_model": self.model,
                "decision": decision,
                "confidence": decision.get("confidence", 0.0),
                "risk_level": risk_level,
                "stop_loss": decision.get("stop_loss"),
                "take_profit": decision.get("take_profit"),
            },
        )

    def _create_fallback_plan(self, observation: Observation, error_msg: str) -> TradingPlan:
        """创建保守的降级决策（LLM失败时）。"""

        logger.warning("llm_reasoner.fallback", error=error_msg)

        return TradingPlan(
            summary=f"[降级决策] HOLD - {error_msg}",
            trades=[],  # 不执行任何交易
            steps=[
                PlanStep(
                    name="hold",
                    action="LLM决策失败，保持观望",
                )
            ],
            preconditions={},
            metadata={
                "llm_provider": self.provider,
                "llm_model": self.model,
                "fallback": True,
                "error": error_msg,
            },
        )

    async def close(self) -> None:
        """关闭客户端。"""

        if not self._client_provided:
            await self._client.aclose()


__all__ = ["LLMReasoner", "LLMError"]
