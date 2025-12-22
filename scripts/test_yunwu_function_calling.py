#!/usr/bin/env python3
"""测试云雾AI模型的Function Calling支持"""

import asyncio
import httpx
import json
import os
from pathlib import Path

# 加载.env配置
env_file = Path(__file__).parent / "src/lacopro/config/.env"
env_vars = {}
with open(env_file) as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            env_vars[key] = value

API_BASE = env_vars.get("YUNWU_API_BASE")
API_KEY = env_vars.get("YUNWU_API_KEY")

# 测试模型列表
MODELS_TO_TEST = [
    "gpt-5-mini-2025-08-07",
    "grok-4-fast",
]

# 简单的测试工具定义
TEST_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "获取指定城市的天气信息",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "城市名称，如：北京、上海"
                    }
                },
                "required": ["city"]
            }
        }
    }
]

async def test_function_calling(model: str) -> dict:
    """测试指定模型的Function Calling支持"""

    print(f"\n{'='*60}")
    print(f"测试模型: {model}")
    print(f"{'='*60}")

    url = f"{API_BASE}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": "北京今天天气怎么样？"
            }
        ],
        "tools": TEST_TOOLS,
        "tool_choice": "auto"
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            print(f"📤 发送请求到: {url}")
            response = await client.post(url, headers=headers, json=payload)

            print(f"📥 响应状态: {response.status_code}")

            if response.status_code == 200:
                result = response.json()

                # 检查是否有tool_calls
                message = result.get("choices", [{}])[0].get("message", {})
                tool_calls = message.get("tool_calls")

                if tool_calls:
                    print(f"✅ Function Calling 支持: 是")
                    print(f"📞 工具调用数量: {len(tool_calls)}")
                    for i, call in enumerate(tool_calls, 1):
                        print(f"   工具{i}: {call.get('function', {}).get('name')}")
                        print(f"   参数: {call.get('function', {}).get('arguments')}")
                    return {
                        "model": model,
                        "supported": True,
                        "tool_calls": len(tool_calls)
                    }
                else:
                    print(f"❌ Function Calling 支持: 否")
                    print(f"💬 普通回复: {message.get('content', '')[:100]}...")
                    return {
                        "model": model,
                        "supported": False,
                        "reason": "No tool_calls in response"
                    }
            else:
                print(f"❌ 请求失败: {response.status_code}")
                print(f"错误信息: {response.text}")
                return {
                    "model": model,
                    "supported": False,
                    "error": response.text
                }

    except Exception as e:
        print(f"❌ 异常错误: {str(e)}")
        return {
            "model": model,
            "supported": False,
            "error": str(e)
        }

async def main():
    """运行所有测试"""

    print("\n" + "="*60)
    print("云雾AI Function Calling 支持测试")
    print("="*60)
    print(f"API Base: {API_BASE}")
    print(f"API Key: {API_KEY[:20]}...")
    print(f"测试模型数量: {len(MODELS_TO_TEST)}")

    results = []
    for model in MODELS_TO_TEST:
        result = await test_function_calling(model)
        results.append(result)
        await asyncio.sleep(1)  # 避免请求过快

    # 汇总结果
    print("\n" + "="*60)
    print("测试结果汇总")
    print("="*60)

    for result in results:
        model = result["model"]
        supported = result["supported"]
        status = "✅ 支持" if supported else "❌ 不支持"
        print(f"{model}: {status}")
        if not supported and "error" in result:
            print(f"  原因: {result.get('reason', result.get('error', 'Unknown'))}")

    # 推荐配置
    supported_models = [r["model"] for r in results if r["supported"]]

    print("\n" + "="*60)
    print("推荐配置")
    print("="*60)

    if supported_models:
        print("✅ 支持Function Calling的模型:")
        for model in supported_models:
            print(f"  - {model}")
        print(f"\n建议在model_manager.py中添加这些模型")
    else:
        print("❌ 没有模型支持Function Calling")
        print("建议继续使用豆包模型")

if __name__ == "__main__":
    asyncio.run(main())
