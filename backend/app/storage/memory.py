"""In-memory stores for MVP (tests use this; production path uses SQLite)."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas.common import Session, Task, TaskState, UserActionEvent


@dataclass
class InMemoryStore:
    sessions: dict[str, Session] = field(default_factory=dict)
    tasks: dict[str, Task] = field(default_factory=dict)
    task_states: dict[str, TaskState] = field(default_factory=dict)
    events: dict[str, list[UserActionEvent]] = field(default_factory=dict)
