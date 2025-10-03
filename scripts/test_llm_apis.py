"""测试 LLM API 连接性和响应格式。"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from lacopro.config.settings import get_settings


async def test_yunwu_api() -> None:
    """测试云雾AI (OpenAI兼容接口)"""
    print("\n" + "=" * 60)
    print("🧪 测试云雾AI (Yunwu AI)")
    print("=" * 60)

    settings = get_settings()

    # 云雾AI使用OpenAI兼容接口
    headers = {
        "Authorization": f"Bearer {settings.yunwu_api_key}",
        "Content-Type": "application/json",
    }

    # 测试简单的对话请求
    payload = {
        "model": "gpt-4o",  # 使用GPT-4o模型
        "messages": [
            {"role": "system", "content": "你是一个加密货币交易专家。"},
            {"role": "user", "content": "请用一句话说明比特币价格上涨的主要原因。"},
        ],
        "temperature": 0.7,
        "max_tokens": 200,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            url = f"{settings.yunwu_api_base}/v1/chat/completions"
            print(f"📡 请求URL: {url}")
            print(f"🔑 API Key前缀: {settings.yunwu_api_key[:20]}...")
            print(f"🤖 模型: {payload['model']}")
            print(f"💬 测试问题: {payload['messages'][1]['content']}")
            print("\n⏳ 发送请求中...")

            response = await client.post(url, headers=headers, json=payload)

            print(f"📊 状态码: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print("✅ 云雾AI 连接成功！")
                print(f"\n📝 响应内容:")
                print(f"  - ID: {data.get('id', 'N/A')}")
                print(f"  - Model: {data.get('model', 'N/A')}")
                print(f"  - Choices数量: {len(data.get('choices', []))}")

                if data.get("choices"):
                    message = data["choices"][0]["message"]
                    content = message.get("content", "")
                    print(f"\n💡 AI回答:\n{content}")
                    print(f"\n📊 Token使用:")
                    usage = data.get("usage", {})
                    print(f"  - Prompt tokens: {usage.get('prompt_tokens', 0)}")
                    print(f"  - Completion tokens: {usage.get('completion_tokens', 0)}")
                    print(f"  - Total tokens: {usage.get('total_tokens', 0)}")
                else:
                    print("⚠️ 没有返回choices")
            else:
                print(f"❌ 云雾AI 请求失败")
                print(f"错误响应: {response.text}")

        except httpx.HTTPError as exc:
            print(f"❌ HTTP错误: {exc}")
        except Exception as exc:
            print(f"❌ 未知错误: {exc}")


async def test_doubao_api() -> None:
    """测试豆包AI (火山引擎)"""
    print("\n" + "=" * 60)
    print("🧪 测试豆包AI (Doubao AI)")
    print("=" * 60)

    settings = get_settings()

    headers = {
        "Authorization": f"Bearer {settings.doubao_api_key}",
        "Content-Type": "application/json",
    }

    # 豆包使用类似OpenAI的接口
    payload = {
        "model": settings.doubao_default_model,
        "messages": [
            {"role": "system", "content": "你是一个加密货币交易专家。"},
            {"role": "user", "content": "请用一句话说明以太坊的主要用途。"},
        ],
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            url = f"{settings.doubao_api_base}/chat/completions"
            print(f"📡 请求URL: {url}")
            print(f"🔑 API Key: {settings.doubao_api_key[:20]}...")
            print(f"🤖 模型: {payload['model']}")
            print(f"💬 测试问题: {payload['messages'][1]['content']}")
            print("\n⏳ 发送请求中...")

            response = await client.post(url, headers=headers, json=payload)

            print(f"📊 状态码: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print("✅ 豆包AI 连接成功！")
                print(f"\n📝 响应内容:")
                print(f"  - ID: {data.get('id', 'N/A')}")
                print(f"  - Model: {data.get('model', 'N/A')}")
                print(f"  - Choices数量: {len(data.get('choices', []))}")

                if data.get("choices"):
                    message = data["choices"][0]["message"]
                    content = message.get("content", "")
                    print(f"\n💡 AI回答:\n{content}")
                    print(f"\n📊 Token使用:")
                    usage = data.get("usage", {})
                    print(f"  - Prompt tokens: {usage.get('prompt_tokens', 0)}")
                    print(f"  - Completion tokens: {usage.get('completion_tokens', 0)}")
                    print(f"  - Total tokens: {usage.get('total_tokens', 0)}")
                else:
                    print("⚠️ 没有返回choices")
            else:
                print(f"❌ 豆包AI 请求失败")
                print(f"错误响应: {response.text}")

        except httpx.HTTPError as exc:
            print(f"❌ HTTP错误: {exc}")
        except Exception as exc:
            print(f"❌ 未知错误: {exc}")


async def test_trading_decision_prompt() -> None:
    """测试交易决策Prompt"""
    print("\n" + "=" * 60)
    print("🧪 测试交易决策Prompt (云雾AI)")
    print("=" * 60)

    settings = get_settings()

    # 构造一个真实的交易决策场景
    trading_prompt = """
你是一个加密货币交易专家。请分析当前市场情况并给出交易建议。

**当前账户状态**：
- 总权益：1500.50 USDT
- 现金余额：800.00 USDT
- 保证金占用：200.00 USDT
- 未实现盈亏：-50.25 USDT

**当前持仓**：
- BTCUSDT: 0.01 BTC (入场价: 50000, 当前价: 48500, 盈亏: -15 USDT)

**市场行情**：
- BTCUSDT: 最新价 48500, 24h涨跌 -3.2%, 成交量 12500 BTC
- ETHUSDT: 最新价 2800, 24h涨跌 -2.8%, 成交量 85000 ETH

**风险指标**：
- 保证金率：13.3%

请基于以上信息，给出交易决策。请以JSON格式输出：
{
  "action": "BUY|SELL|HOLD",
  "symbol": "BTCUSDT",
  "quantity": 0.001,
  "reason": "详细的决策理由",
  "risk_level": "LOW|MEDIUM|HIGH",
  "confidence": 0.75
}

只返回JSON，不要其他文字。
"""

    headers = {
        "Authorization": f"Bearer {settings.yunwu_api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": "gpt-4o",
        "messages": [
            {"role": "user", "content": trading_prompt},
        ],
        "temperature": 0.3,  # 降低温度以获得更稳定的输出
        "max_tokens": 500,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            url = f"{settings.yunwu_api_base}/v1/chat/completions"
            print("⏳ 发送交易决策请求中...")

            response = await client.post(url, headers=headers, json=payload)

            if response.status_code == 200:
                data = response.json()
                print("✅ 请求成功！")

                if data.get("choices"):
                    content = data["choices"][0]["message"]["content"]
                    print(f"\n💡 AI决策输出:\n{content}")

                    # 尝试解析JSON
                    try:
                        # 提取JSON部分（可能包含markdown代码块）
                        if "```json" in content:
                            json_str = content.split("```json")[1].split("```")[0].strip()
                        elif "```" in content:
                            json_str = content.split("```")[1].split("```")[0].strip()
                        else:
                            json_str = content.strip()

                        decision = json.loads(json_str)
                        print("\n✅ JSON解析成功:")
                        print(f"  - 操作: {decision.get('action')}")
                        print(f"  - 标的: {decision.get('symbol')}")
                        print(f"  - 数量: {decision.get('quantity')}")
                        print(f"  - 理由: {decision.get('reason')}")
                        print(f"  - 风险: {decision.get('risk_level')}")
                        print(f"  - 置信度: {decision.get('confidence')}")

                    except json.JSONDecodeError as exc:
                        print(f"⚠️ JSON解析失败: {exc}")
                        print("需要优化Prompt以确保返回纯JSON")

            else:
                print(f"❌ 请求失败: {response.status_code}")
                print(response.text)

        except Exception as exc:
            print(f"❌ 错误: {exc}")


async def main() -> None:
    print("\n" + "🚀" * 30)
    print("LLM API 连接测试")
    print("🚀" * 30)

    try:
        # 测试云雾AI
        await test_yunwu_api()

        # 测试豆包AI
        await test_doubao_api()

        # 测试交易决策Prompt
        await test_trading_decision_prompt()

        print("\n" + "=" * 60)
        print("✅ 测试完成")
        print("=" * 60)

    except Exception as exc:
        print(f"\n❌ 测试失败: {exc}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
