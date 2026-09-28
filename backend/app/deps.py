"""FastAPI dependencies.

Task state lives in memory. A lesson is bound to live screen state, so surviving a
backend restart would be meaningless — which is why the previous SQLite store and its
`swify.db` file are gone.
"""

from __future__ import annotations

from app.services.lifecycle import LifecycleService
from app.ws.manager import ConnectionManager

_ws = ConnectionManager()
_lifecycle = LifecycleService(_ws)


def get_ws_manager() -> ConnectionManager:
    return _ws


def get_lifecycle() -> LifecycleService:
    return _lifecycle


def reset_for_tests() -> LifecycleService:
    """Fresh state between tests."""
    global _lifecycle
    _lifecycle = LifecycleService(_ws)
    return _lifecycle
