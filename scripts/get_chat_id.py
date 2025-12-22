#!/usr/bin/env python3
"""
临时脚本：获取所有群组的chat_id

使用方法:
1. 设置环境变量: export TELEGRAM_BOT_TOKEN="your_token_here"
2. 运行脚本: python scripts/get_chat_id.py
"""

import os
import sys
import requests

def get_bot_token():
    """从环境变量获取Bot Token"""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("❌ 错误: 未设置 TELEGRAM_BOT_TOKEN 环境变量")
        print("\n使用方法:")
        print("  export TELEGRAM_BOT_TOKEN='your_token_here'")
        print("  python scripts/get_chat_id.py")
        sys.exit(1)
    return token

def get_updates():
    """获取所有updates"""
    bot_token = get_bot_token()
    url = f"https://api.telegram.org/bot{bot_token}/getUpdates"
    response = requests.get(url, params={"timeout": 1})
    data = response.json()

    if not data.get("ok"):
        print(f"❌ Error: {data}")
        return

    results = data.get("result", [])
    print(f"📊 Found {len(results)} updates\n")

    # 提取所有唯一的群组
    groups = {}
    for update in results:
        if "message" in update:
            msg = update["message"]
            chat = msg.get("chat", {})
            chat_id = chat.get("id")
            chat_title = chat.get("title", "N/A")
            chat_type = chat.get("type", "N/A")

            if chat_id and chat_id not in groups:
                groups[chat_id] = {
                    "title": chat_title,
                    "type": chat_type,
                    "first_message": msg.get("text", "")[:50]
                }

    # 打印所有群组
    print("=" * 60)
    print("📱 All Groups/Chats:")
    print("=" * 60)
    for chat_id, info in groups.items():
        print(f"\n🔹 Chat ID: {chat_id}")
        print(f"   Title: {info['title']}")
        print(f"   Type: {info['type']}")
        print(f"   First Message: {info['first_message']}")

    print("\n" + "=" * 60)

    # 查找"Laco.ai"群组
    laco_group = None
    for chat_id, info in groups.items():
        if "Laco.ai" in info['title'] or "laco.ai" in info['title'].lower():
            laco_group = (chat_id, info)
            break

    if laco_group:
        chat_id, info = laco_group
        print(f"\n✅ Found 'Laco.ai' group!")
        print(f"   Chat ID: {chat_id}")
        print(f"   Title: {info['title']}")
        print(f"\n📝 Add this to your .env file:")
        print(f"   TELEGRAM_EN_CHAT_ID={chat_id}")
    else:
        print("\n⚠️  'Laco.ai' group not found in recent updates")
        print("   Please send a message in the new group and run this script again")

if __name__ == "__main__":
    get_updates()
