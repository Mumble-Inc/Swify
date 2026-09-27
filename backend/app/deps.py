"""FastAPI dependencies."""

from functools import lru_cache

from app.config import get_settings
from app.services.session_service import SessionService
from app.services.task_service import TaskService
from app.services.voice_service import VoiceService
from app.storage.sqlite import SqliteStore
from app.ws.manager import ConnectionManager

_store: SqliteStore | None = None
_ws = ConnectionManager()


@lru_cache
def get_store() -> SqliteStore:
    global _store
    if _store is None:
        _store = SqliteStore(get_settings().database_url)
    return _store


def get_ws_manager() -> ConnectionManager:
    return _ws


def get_session_service() -> SessionService:
    return SessionService(get_store())


def get_task_service() -> TaskService:
    return TaskService(get_store(), _ws)


def get_voice_service() -> VoiceService:
    return VoiceService(get_store(), get_task_service(), _ws)


def reset_store_for_tests(database_url: str) -> SqliteStore:
    global _store
    _store = SqliteStore(database_url)
    get_store.cache_clear()
    return _store
