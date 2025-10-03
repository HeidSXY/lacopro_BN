"""LLMReasoner 单元测试。"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from lacopro.agent.context import MarketContext, Observation
from lacopro.agent.events import AgentEvent, EventType
from lacopro.agent.llm_reasoner import LLMError, LLMReasoner
from lacopro.tools.market_data_tool import Ticker
from lacopro.tools.portfolio_tool import Balance, Position, PortfolioSnapshot


class MockResponse:
    """模拟HTTP响应。"""

    def __init__(self, response_content: str, status_code: int, model: str) -> None:
        self.status_code = status_code
        self.text = "API Error" if status_code != 200 else ""
        self._response_content = response_content
        self._model = model

    def json(self):
        """返回JSON数据（同步方法）。"""
        if self.status_code != 200:
            return {}
        return {
            "id": "chatcmpl-test123",
            "model": self._model,
            "choices": [{"message": {"content": self._response_content}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }


class MockLLMClient:
    """模拟LLM HTTP客户端。"""

    def __init__(self, response_content: str, status_code: int = 200) -> None:
        self.response_content = response_content
        self.status_code = status_code
        self.post_called = False
        self.last_payload = None

    async def post(self, url: str, headers: dict, json: dict):
        """模拟POST请求。"""
        self.post_called = True
        self.last_payload = json

        # 创建模拟响应
        return MockResponse(
            response_content=self.response_content,
            status_code=self.status_code,
            model=json["model"],
        )

    async def aclose(self):
        """模拟关闭。"""
        pass


@pytest.mark.asyncio
async def test_llm_reasoner_buy_decision() -> None:
    """测试LLM建议买入的场景。"""

    # 模拟LLM返回买入决策
    llm_response = """
{
  "action": "BUY",
  "symbol": "BTCUSDT",
  "quantity": 0.001,
  "reason": "市场呈现上涨趋势，建议适度建仓",
  "risk_level": "MEDIUM",
  "confidence": 0.75,
  "stop_loss": 48000.0,
  "take_profit": 52000.0
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    # 构造观测数据
    observation = create_test_observation()

    # 执行决策
    result = await reasoner.plan(observation)

    # 验证
    assert mock_client.post_called
    assert result.plan is not None
    assert result.plan.summary.startswith("[LLM决策] BUY BTCUSDT")
    assert len(result.plan.trades) == 1
    assert result.plan.trades[0].symbol == "BTCUSDT"
    assert result.plan.trades[0].quantity == 0.001
    assert result.plan.trades[0].side.value == "BUY"
    assert result.plan.metadata["confidence"] == 0.75
    assert result.plan.metadata["risk_level"] == "MEDIUM"
    assert result.plan.metadata["llm_model"] == "gpt-5-2025-08-07"


@pytest.mark.asyncio
async def test_llm_reasoner_sell_decision() -> None:
    """测试LLM建议卖出的场景。"""

    llm_response = """
{
  "action": "SELL",
  "symbol": "BTCUSDT",
  "quantity": 0.001,
  "reason": "止盈离场，锁定利润",
  "risk_level": "LOW",
  "confidence": 0.85,
  "stop_loss": null,
  "take_profit": null
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation(with_position=True)
    result = await reasoner.plan(observation)

    assert result.plan is not None
    assert result.plan.summary.startswith("[LLM决策] SELL BTCUSDT")
    assert len(result.plan.trades) == 1
    assert result.plan.trades[0].side.value == "SELL"
    assert result.plan.metadata["confidence"] == 0.85


@pytest.mark.asyncio
async def test_llm_reasoner_hold_decision() -> None:
    """测试LLM建议观望的场景。"""

    llm_response = """
{
  "action": "HOLD",
  "symbol": "BTCUSDT",
  "quantity": 0,
  "reason": "市场不明朗，建议观望",
  "risk_level": "LOW",
  "confidence": 0.6,
  "stop_loss": null,
  "take_profit": null
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    assert result.plan is not None
    assert result.plan.summary.startswith("[LLM决策] HOLD BTCUSDT")
    assert len(result.plan.trades) == 0  # HOLD不产生交易
    assert result.plan.metadata["risk_level"] == "LOW"


@pytest.mark.asyncio
async def test_llm_reasoner_with_markdown_json() -> None:
    """测试LLM返回带markdown代码块的JSON。"""

    llm_response = """
这是我的分析结果：

```json
{
  "action": "HOLD",
  "symbol": "BTCUSDT",
  "quantity": 0,
  "reason": "当前市场震荡，建议观望",
  "risk_level": "MEDIUM",
  "confidence": 0.7,
  "stop_loss": null,
  "take_profit": null
}
```

以上是我的建议。
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    # 应该能够正确解析JSON
    assert result.plan is not None
    assert len(result.plan.trades) == 0
    assert result.plan.metadata["confidence"] == 0.7


@pytest.mark.asyncio
async def test_llm_reasoner_api_error() -> None:
    """测试LLM API错误时的降级处理。"""

    mock_client = MockLLMClient("error", status_code=500)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    # 应该返回降级决策（HOLD）
    assert result.plan is not None
    assert "[降级决策] HOLD" in result.plan.summary
    assert len(result.plan.trades) == 0
    assert result.plan.metadata["fallback"] is True
    assert "error" in result.plan.metadata


@pytest.mark.asyncio
async def test_llm_reasoner_invalid_json() -> None:
    """测试LLM返回无效JSON时的降级处理。"""

    llm_response = "这不是一个有效的JSON"

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    # 应该返回降级决策
    assert result.plan is not None
    assert "[降级决策] HOLD" in result.plan.summary
    assert result.plan.metadata["fallback"] is True


@pytest.mark.asyncio
async def test_llm_reasoner_missing_fields() -> None:
    """测试LLM返回缺少必需字段的JSON。"""

    llm_response = """
{
  "action": "BUY",
  "symbol": "BTCUSDT"
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    # 应该返回降级决策
    assert result.plan is not None
    assert "[降级决策] HOLD" in result.plan.summary
    assert result.plan.metadata["fallback"] is True


@pytest.mark.asyncio
async def test_llm_reasoner_high_risk_warning() -> None:
    """测试高风险决策的前置条件。"""

    llm_response = """
{
  "action": "BUY",
  "symbol": "BTCUSDT",
  "quantity": 0.1,
  "reason": "激进操作，高风险高收益",
  "risk_level": "HIGH",
  "confidence": 0.5,
  "stop_loss": 45000.0,
  "take_profit": 55000.0
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    # 应该包含高风险警告
    assert result.plan is not None
    assert any("HIGH_RISK" in str(step.preconditions) for step in result.plan.steps)
    assert result.plan.metadata["risk_level"] == "HIGH"


@pytest.mark.asyncio
async def test_llm_reasoner_insufficient_balance() -> None:
    """测试资金不足时的前置条件。"""

    llm_response = """
{
  "action": "BUY",
  "symbol": "BTCUSDT",
  "quantity": 100.0,
  "reason": "大量买入",
  "risk_level": "HIGH",
  "confidence": 0.8,
  "stop_loss": null,
  "take_profit": null
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="yunwu")

    observation = create_test_observation()  # 默认800 USDT余额
    result = await reasoner.plan(observation)

    # 应该包含资金检查前置条件
    assert result.plan is not None
    assert "cash_balance" in result.plan.preconditions


@pytest.mark.asyncio
async def test_llm_reasoner_doubao_provider() -> None:
    """测试豆包AI提供商。"""

    llm_response = """
{
  "action": "HOLD",
  "symbol": "BTCUSDT",
  "quantity": 0,
  "reason": "豆包AI建议观望",
  "risk_level": "LOW",
  "confidence": 0.65,
  "stop_loss": null,
  "take_profit": null
}
"""

    mock_client = MockLLMClient(llm_response)
    reasoner = LLMReasoner(client=mock_client, provider="doubao")

    observation = create_test_observation()
    result = await reasoner.plan(observation)

    assert result.plan is not None
    assert result.plan.metadata["llm_provider"] == "doubao"
    assert result.plan.metadata["llm_model"] == "doubao-seed-1-6-250615"


# ========== 辅助函数 ==========


def create_test_observation(with_position: bool = False) -> Observation:
    """创建测试用的观测数据。"""

    balances = [
        Balance(asset="USDT", free=800.0, locked=0.0),
        Balance(asset="BTC", free=0.01, locked=0.0),
    ]

    positions = []
    if with_position:
        positions.append(
            Position(
                symbol="BTCUSDT",
                quantity=0.01,
                entry_price=50000.0,
                mark_price=51000.0,
                unrealized_pnl=10.0,
                leverage=1.0,
            )
        )

    snapshot = PortfolioSnapshot(
        balances=balances,
        positions=positions,
        total_equity=1500.0,
        cash_balance=800.0,
        margin_balance=200.0,
        unrealized_pnl=-10.0 if not with_position else 10.0,
        spot_equity=1300.0,
    )

    btc_ticker = Ticker(
        symbol="BTCUSDT",
        price_change_percent=-2.5,
        last_price=50000.0,
        high_price=52000.0,
        low_price=49000.0,
        volume=12500.0,
        close_time=datetime.now(timezone.utc),
        raw={},
    )

    market = MarketContext(tickers={"BTCUSDT": btc_ticker})

    event = AgentEvent.create(EventType.SCHEDULED_TICK, source="test", payload={})

    return Observation(
        event=event,
        snapshot=snapshot,
        market=market,
        metrics={
            "total_equity": 1500.0,
            "cash_balance": 800.0,
            "margin_ratio": 0.133,
            "positions_count": len(positions),
        },
    )
