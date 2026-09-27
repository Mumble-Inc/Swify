"""OpenRouter connectivity checks for the UI settings page."""

from __future__ import annotations

import time
from typing import Any

import httpx

from llm.resilient import classify_llm_error
from llm.factory import create_openrouter_provider_for_test
from llm.openrouter import DEFAULT_OPENROUTER_BASE_URL, format_openrouter_error_body
from llm.protocol import Message
from llm.timeouts import OPENROUTER_TIMEOUT
from ui.runtime_config import sanitize_external_message


def test_openrouter_connection(api_key: str, model: str) -> dict[str, str]:
    return _test_model(api_key, model)


def test_openrouter_model_chain(api_key: str, models: list[str]) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for model in models:
        if not model.strip():
            continue
        started = time.perf_counter()
        raw = _test_model(api_key, model.strip())
        latency = time.perf_counter() - started
        results.append(
            {
                "model": model.strip(),
                "ok": raw["ok"] == "true",
                "message": raw.get("message", ""),
                "latency_seconds": round(latency, 2),
            }
        )
    return {"results": results}


def _test_model(api_key: str, model: str) -> dict[str, str]:
    key = api_key.strip()
    model_name = model.strip()
    if not key:
        return {"ok": "false", "message": "OpenRouter API key is not configured."}
    if not model_name:
        return {"ok": "false", "message": "OpenRouter model is not configured."}

    provider = create_openrouter_provider_for_test(key, model_name)
    started = time.perf_counter()
    try:
        text = provider.complete_text([Message(role="user", content="Reply with exactly: ok")])
        latency = time.perf_counter() - started
        if not text.strip():
            return {
                "ok": "false",
                "message": f"Empty response ({latency:.1f}s).",
            }
        return {
            "ok": "true",
            "message": f"OK ({latency:.1f}s).",
        }
    except Exception as exc:  # noqa: BLE001
        latency = time.perf_counter() - started
        err = classify_llm_error(exc, model=model_name)
        return {
            "ok": "false",
            "message": f"{err.failure_type} ({latency:.1f}s): {err.sanitized_message()}",
        }


def test_openrouter_connection_legacy_http(api_key: str, model: str) -> dict[str, str]:
    """Legacy minimal POST used by older tests."""
    key = api_key.strip()
    model_name = model.strip()
    if not key:
        return {"ok": "false", "message": "OpenRouter API key is not configured."}
    if not model_name:
        return {"ok": "false", "message": "OpenRouter model is not configured."}

    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": "Reply with exactly: ok"}],
        "max_tokens": 8,
    }
    try:
        response = httpx.post(
            f"{DEFAULT_OPENROUTER_BASE_URL.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=OPENROUTER_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        return {
            "ok": "false",
            "message": sanitize_external_message(f"Network error: {exc}"),
        }

    if response.status_code == 200:
        return {"ok": "true", "message": "Connection successful."}

    detail = sanitize_external_message(format_openrouter_error_body(response))
    if response.status_code == 401:
        return {"ok": "false", "message": f"Invalid or missing API key (HTTP 401). {detail}"}
    if response.status_code == 400:
        return {"ok": "false", "message": f"Invalid model or request (HTTP 400). {detail}"}
    if response.status_code == 429:
        return {"ok": "false", "message": f"Rate limited (HTTP 429). {detail}"}
    return {
        "ok": "false",
        "message": f"OpenRouter HTTP {response.status_code}: {detail}",
    }
