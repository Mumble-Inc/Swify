"""Shared API types."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from pydantic import BaseModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TargetBounds(BaseModel):
    """A rectangle in LOGICAL GLOBAL coordinates. See `app/domain/coordinates.py`."""

    x: int
    y: int
    width: int
    height: int


class GuidanceAction(StrEnum):
    """What the *user* is being asked to do. Swify never performs these."""

    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    OBSERVE = "observe"


class TaskPhase(StrEnum):
    CREATED = "created"
    CAPTURING = "capturing"
    ANALYZING = "analyzing"
    GUIDING = "guiding"
    WAITING_FOR_USER = "waiting_for_user"
    VERIFYING = "verifying"
    ADVANCING = "advancing"
    COMPLETED = "completed"
    FAILED = "failed"


class StepStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    WAITING_FOR_USER = "waiting_for_user"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "swify-backend"
    version: str = "0.2.0"
    #: Bundled backend identity; mismatches mean a stale dev server on the tutoring port.
    build_id: str = ""
    #: True when a model provider is configured. The client shows reduced capability
    #: rather than failing when this is False.
    model_provider: bool = False
