"""In-memory last guidance build diagnostics (development only)."""

from __future__ import annotations

from typing import Any

_store: dict[str, dict[str, Any]] = {}


def record_guidance_debug(task_id: str, payload: dict[str, Any]) -> None:
    _store[task_id] = payload


def get_guidance_debug(task_id: str) -> dict[str, Any] | None:
    return _store.get(task_id)


def clear_guidance_debug_for_tests() -> None:
    _store.clear()
