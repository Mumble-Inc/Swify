"""SQLite persistence for sessions and tasks."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from app.schemas.common import (
    Session,
    Task,
    TaskState,
    TaskStatus,
    UserActionEvent,
)


class SqliteStore:
    def __init__(self, database_url: str) -> None:
        self._path = self._resolve_path(database_url)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @staticmethod
    def _resolve_path(database_url: str) -> Path:
        if database_url.startswith("sqlite:///"):
            raw = database_url.removeprefix("sqlite:///")
            return Path(raw).resolve()
        raise ValueError("Only sqlite:/// URLs are supported in MVP")

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id)
                );
                CREATE TABLE IF NOT EXISTS task_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (task_id) REFERENCES tasks(id)
                );
                """
            )

    def save_session(self, session: Session) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sessions (id, created_at, metadata_json) VALUES (?, ?, ?)",
                (
                    session.id,
                    session.created_at.isoformat(),
                    json.dumps(session.metadata),
                ),
            )

    def get_session(self, session_id: str) -> Session | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        return Session(
            id=row["id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            metadata=json.loads(row["metadata_json"]),
        )

    def delete_session(self, session_id: str) -> bool:
        with self._conn() as conn:
            task_rows = conn.execute(
                "SELECT id FROM tasks WHERE session_id = ?",
                (session_id,),
            ).fetchall()
            for row in task_rows:
                conn.execute("DELETE FROM task_events WHERE task_id = ?", (row["id"],))
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.execute("DELETE FROM tasks WHERE session_id = ?", (session_id,))
            return cur.rowcount > 0

    def save_task(self, task: Task, state: TaskState) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tasks
                (id, session_id, goal, status, created_at, state_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    task.id,
                    task.session_id,
                    task.goal,
                    task.status.value,
                    task.created_at.isoformat(),
                    state.model_dump_json(),
                ),
            )

    def get_task(self, task_id: str) -> tuple[Task, TaskState] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        state = TaskState.model_validate_json(row["state_json"])
        task = Task(
            id=row["id"],
            session_id=row["session_id"],
            goal=row["goal"],
            status=TaskStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )
        return task, state

    def append_event(self, task_id: str, event: UserActionEvent) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO task_events (task_id, event_json, created_at) VALUES (?, ?, ?)",
                (task_id, event.model_dump_json(), event.occurred_at.isoformat()),
            )

    def list_events(self, task_id: str) -> list[UserActionEvent]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT event_json FROM task_events WHERE task_id = ? ORDER BY id",
                (task_id,),
            ).fetchall()
        return [UserActionEvent.model_validate_json(r["event_json"]) for r in rows]
