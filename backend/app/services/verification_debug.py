"""In-memory verification cycle diagnostics (development / debug)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


_store: dict[str, list[dict[str, Any]]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_verification_attempt(task_id: str, payload: dict[str, Any]) -> None:
    entry = {**payload, "recorded_at": _now_iso()}
    _store.setdefault(task_id, []).append(entry)


def latest_verification(task_id: str) -> dict[str, Any] | None:
    attempts = _store.get(task_id) or []
    return attempts[-1] if attempts else None


def verification_event_log(task_id: str) -> list[str]:
    attempts = _store.get(task_id) or []
    events: list[str] = []
    for row in attempts:
        events.extend(row.get("events") or [])
    return events


def clear_verification_debug_for_tests() -> None:
    _store.clear()
