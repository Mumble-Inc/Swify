"""Shared API schema types."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TargetBounds(BaseModel):
    """Rectangle in OS virtual-screen space (see docs/COORDINATES.md)."""

    x: int
    y: int
    width: int
    height: int


class ScreenCaptureMeta(BaseModel):
    """Latest screen observation supplied by the desktop client."""

    frame_ref: str = ""
    display_width: int | None = None
    display_height: int | None = None
    scale_factor: float = 1.0
    coordinate_space: str = "virtual_screen_primary"
    capture_origin_x: int | None = None
    capture_origin_y: int | None = None


class GuidanceAction(StrEnum):
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    HOVER = "hover"
    FOCUS = "focus"
    WAIT = "wait"


class GroundedTarget(BaseModel):
    step_id: str
    description: str
    action: GuidanceAction = GuidanceAction.CLICK
    bounds: TargetBounds | None = None
    confidence: float = 0.0
    element_role: str = ""


class GuidanceInstruction(BaseModel):
    type: str = "guide"
    step_id: str
    instruction: str
    target: TargetBounds | None = None
    target_description: str | None = None
    action: GuidanceAction = GuidanceAction.CLICK
    wait_for: str = "user_action"
    coordinate_space: str = "virtual_screen_primary"


class UserActionType(StrEnum):
    CLICK = "click"
    TYPE = "type"
    KEY = "key"
    SCROLL = "scroll"
    CUSTOM = "custom"


class UserActionEvent(BaseModel):
    type: UserActionType = UserActionType.CLICK
    step_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime = Field(default_factory=utc_now)


class VerificationRequest(BaseModel):
    step_id: str
    context: dict[str, Any] = Field(default_factory=dict)


class VerificationStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class VerificationResult(BaseModel):
    step_id: str
    status: VerificationStatus
    message: str
    expected_action: str | None = None
    observed_action: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class TaskStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_FOR_USER = "waiting_for_user"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    WAITING_FOR_USER = "waiting_for_user"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class TaskStep(BaseModel):
    id: str
    index: int
    title: str
    description: str
    status: StepStatus = StepStatus.PENDING
    guidance: GuidanceInstruction | None = None


class TaskState(BaseModel):
    task_id: str
    session_id: str
    goal: str
    status: TaskStatus
    scenario_id: str | None = None
    current_step_id: str | None = None
    steps: list[TaskStep] = Field(default_factory=list)
    screen: ScreenCaptureMeta | None = None
    tutor_response: str | None = None
    updated_at: datetime = Field(default_factory=utc_now)


class Session(BaseModel):
    id: str
    created_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Task(BaseModel):
    id: str
    session_id: str
    goal: str
    status: TaskStatus = TaskStatus.CREATED
    created_at: datetime = Field(default_factory=utc_now)


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "swify-backend"
    version: str = "0.1.0"
