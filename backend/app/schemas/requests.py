"""Request bodies. Every field the client can send is validated here."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.domain.observation import AxFocus, AxSnapshot, CapturedFrame, DisplayInfo

#: A goal longer than this is not a task description. Bounds both the model prompt and
#: the memory a single request can consume.
MAX_GOAL_CHARS = 400


class ObservationPayload(BaseModel):
    """What the client saw. `ax` or `focus` must be present."""

    observation_id: str = Field(min_length=1, max_length=64)
    #: The step the client was displaying when it took this reading.
    for_step_id: str | None = Field(default=None, max_length=64)
    ax: AxSnapshot | None = None
    focus: AxFocus | None = None
    frame: CapturedFrame | None = None
    display: DisplayInfo = Field(default_factory=DisplayInfo)


class StartLessonRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    goal: str = Field(min_length=1, max_length=MAX_GOAL_CHARS)
    observation: ObservationPayload

    @field_validator("goal")
    @classmethod
    def strip_goal(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("goal must not be blank")
        return cleaned


class SessionResponse(BaseModel):
    id: str
