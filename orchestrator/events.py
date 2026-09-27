"""Structured run events for CLI/UI observability."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RunEvent(BaseModel):
    type: str
    timestamp: datetime = Field(default_factory=utc_now)
    run_id: str | None = None
    task_id: str | None = None
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class EventSink(Protocol):
    def publish(self, event: RunEvent) -> None: ...


def publish_event(
    sink: EventSink | None,
    event_type: str,
    message: str,
    *,
    run_id: str | None = None,
    task_id: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    if sink is None:
        return
    from llm.event_redaction import redact_event_data

    sink.publish(
        RunEvent(
            type=event_type,
            run_id=run_id,
            task_id=task_id,
            message=sanitize_event_message(message),
            data=redact_event_data(data),
        )
    )


def sanitize_event_message(message: str) -> str:
    from ui.runtime_config import sanitize_external_message

    return sanitize_external_message(message)
