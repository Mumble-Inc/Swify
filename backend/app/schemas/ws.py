"""WebSocket message envelopes."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import GuidanceInstruction, TaskState, VerificationResult


class WsClientMessageType(StrEnum):
    USER_ACTION = "user_action"
    ACTION_COMPLETED = "action_completed"
    SCREEN_READY = "screen_ready"
    OVERLAY_READY = "overlay_ready"
    VERIFICATION_REQUEST = "verification_request"
    VOICE_RECORDING_STARTED = "voice_recording_started"
    VOICE_RECORDING_STOPPED = "voice_recording_stopped"
    VOICE_TRANSCRIPT = "voice_transcript"


class WsServerMessageType(StrEnum):
    SESSION_STARTED = "session_started"
    TASK_STARTED = "task_started"
    GUIDE = "guide"
    WAITING_FOR_USER = "waiting_for_user"
    VERIFICATION_STARTED = "verification_started"
    VERIFICATION_RESULT = "verification_result"
    STEP_COMPLETED = "step_completed"
    NEXT_STEP = "next_step"
    TASK_COMPLETED = "task_completed"
    SCREEN_READY = "screen_ready"
    OVERLAY_READY = "overlay_ready"
    ERROR = "error"
    VOICE_RECORDING_STARTED = "voice_recording_started"
    VOICE_RECORDING_STOPPED = "voice_recording_stopped"
    VOICE_TRANSCRIPT_RECEIVED = "voice_transcript_received"
    VOICE_TASK_CREATED = "voice_task_created"


class WsEnvelope(BaseModel):
    type: str
    session_id: str | None = None
    task_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def server_message(
    msg_type: WsServerMessageType,
    *,
    session_id: str | None = None,
    task_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> WsEnvelope:
    return WsEnvelope(
        type=msg_type.value,
        session_id=session_id,
        task_id=task_id,
        payload=payload or {},
    )


def guide_payload(instruction: GuidanceInstruction) -> dict[str, Any]:
    return instruction.model_dump(mode="json")


def task_state_payload(state: TaskState) -> dict[str, Any]:
    return state.model_dump(mode="json")


def verification_payload(result: VerificationResult) -> dict[str, Any]:
    return result.model_dump(mode="json")
