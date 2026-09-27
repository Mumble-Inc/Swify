"""Text-only OpenRouter chat completions (shared by tutor and other text AI)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


async def openrouter_chat_completion(
    *,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    timeout_seconds: float = 45.0,
    http_referer: str = "https://swify.local",
    app_title: str = "Swify Backend",
    temperature: float = 0.2,
    client: httpx.AsyncClient | None = None,
) -> str | None:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": http_referer,
        "X-Title": app_title,
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=timeout_seconds)

    try:
        response = await client.post(OPENROUTER_CHAT_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.warning("OpenRouter text completion failed: %s", exc)
        return None
    finally:
        if owns_client:
            await client.aclose()

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None

    if isinstance(content, list):
        text_parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        content = "\n".join(text_parts)
    return str(content).strip() or None
