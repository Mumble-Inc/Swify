"""OpenRouter model discovery for Settings UI."""

from __future__ import annotations

from typing import Any

import httpx

from llm.openrouter import DEFAULT_OPENROUTER_BASE_URL, format_openrouter_error_body
from llm.timeouts import OPENROUTER_TIMEOUT
from ui.runtime_config import sanitize_external_message


def fetch_openrouter_models(api_key: str) -> dict[str, Any]:
    key = api_key.strip()
    if not key:
        return {"ok": False, "error": "OpenRouter API key is not configured.", "models": []}
    try:
        response = httpx.get(
            f"{DEFAULT_OPENROUTER_BASE_URL.rstrip('/')}/models",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            timeout=OPENROUTER_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        return {
            "ok": False,
            "error": sanitize_external_message(f"Network error: {exc}"),
            "models": [],
        }
    if response.status_code != 200:
        detail = sanitize_external_message(format_openrouter_error_body(response))
        return {
            "ok": False,
            "error": f"OpenRouter HTTP {response.status_code}: {detail}",
            "models": [],
        }
    payload = response.json()
    raw_models = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(raw_models, list):
        return {"ok": False, "error": "Unexpected models response shape.", "models": []}

    models: list[dict[str, Any]] = []
    for item in raw_models:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id:
            continue
        pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
        prompt_price = pricing.get("prompt") if pricing else None
        is_free = prompt_price in (0, "0", "0.0", None) and model_id.endswith(":free")
        models.append(
            {
                "id": model_id,
                "name": item.get("name") or model_id,
                "context_length": item.get("context_length"),
                "pricing_tier": "free" if is_free or model_id.endswith(":free") else "paid",
                "available": True,
            }
        )
    models.sort(key=lambda m: m["id"])
    return {"ok": True, "models": models, "error": None}
