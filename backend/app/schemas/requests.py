"""HTTP request bodies."""

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import UserActionEvent, VerificationRequest


class CreateSessionRequest(BaseModel):
    metadata: dict[str, Any] = Field(default_factory=dict)


class CreateTaskRequest(BaseModel):
    session_id: str
    goal: str = Field(min_length=1, max_length=2000)


class IngestEventRequest(BaseModel):
    event: UserActionEvent


class VerifyTaskRequest(BaseModel):
    verification: VerificationRequest
