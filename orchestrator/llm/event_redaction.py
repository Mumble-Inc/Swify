"""Redact secrets from run event payloads."""

from __future__ import annotations

from typing import Any

from ui.runtime_config import sanitize_external_message

_FORBIDDEN_KEYS = frozenset(
    {
        "authorization",
        "api_key",
        "openrouter_api_key",
        "headers",
        "request_headers",
    }
)


def redact_event_data(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in _FORBIDDEN_KEYS:
            continue
        if isinstance(value, str):
            cleaned[key] = sanitize_external_message(value)
        elif isinstance(value, dict):
            cleaned[key] = redact_event_data(value)
        else:
            cleaned[key] = value
    return cleaned
