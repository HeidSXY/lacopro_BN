"""文本翻译服务，使用豆包 Flash 模型进行通用翻译。"""

from __future__ import annotations

import hashlib
from typing import Literal, Optional

import httpx

from lacopro.config.settings import get_settings
from lacopro.memory.store import Database


class TranslationError(RuntimeError):
    """翻译调用异常。"""


async def translate_text(
    text: str,
    target_lang: Literal["en", "zh"] = "en",
    *,
    timeout: float = 15.0,
    database: Optional[Database] = None,
) -> str:
    """调用豆包 Flash 模型，将文本翻译为目标语言。"""

    if not text:
        return ""

    text_hash = hashlib.sha256(f"{target_lang}::{text}".encode("utf-8")).hexdigest()

    if database is not None:
        record = await database.get_translation(text_hash)
        if record:
            return record.translated_text

    settings = get_settings()
    url = f"{settings.doubao_api_base}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.doubao_api_key}",
        "Content-Type": "application/json",
    }

    system_prompt = (
        "You are a professional translator. "
        "Translate any user text into the target language exactly. "
        "Preserve meaning, numbers and crypto terminology. "
        "Respond with the translation only."
    )
    payload = {
        "model": "doubao-seed-1-6-flash-250715",
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Target language: {target_lang}. Text: {text}",
            },
        ],
        "temperature": 0.2,
        "max_tokens": 512,
    }

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
            if response.status_code >= 400:
                raise TranslationError(
                    f"translation failed ({response.status_code}): {response.text}"
                )
            data = response.json()
    except httpx.HTTPError as exc:  # 网络或连接错误
        raise TranslationError(f"translation http error: {exc}") from exc
    except Exception as exc:  # 其他异常统一转为 TranslationError，避免向外抛裸异常
        raise TranslationError(f"translation unexpected error: {exc}") from exc

    try:
        message = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError) as exc:  # noqa: PERF203
        raise TranslationError("invalid response payload") from exc

    if database is not None:
        await database.upsert_translation(
            text_hash=text_hash,
            source_text=text,
            target_lang=target_lang,
            translated_text=message,
        )

    return message


__all__ = ["translate_text", "TranslationError"]
