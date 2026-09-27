"""Session CRUD."""

from __future__ import annotations

from app.ai.stubs import new_id
from app.core.errors import not_found
from app.schemas.common import Session
from app.storage.sqlite import SqliteStore


class SessionService:
    def __init__(self, store: SqliteStore) -> None:
        self._store = store

    def create(self, metadata: dict) -> Session:
        session = Session(id=new_id("session"), metadata=metadata)
        self._store.save_session(session)
        return session

    def get(self, session_id: str) -> Session:
        session = self._store.get_session(session_id)
        if not session:
            raise not_found("Session", session_id)
        return session

    def delete(self, session_id: str) -> None:
        if not self._store.delete_session(session_id):
            raise not_found("Session", session_id)
