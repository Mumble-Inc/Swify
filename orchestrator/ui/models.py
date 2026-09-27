"""API models for the orchestrator UI."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from events import RunEvent


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class PhaseStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class UILLMSettingsPublic(BaseModel):
    llm_provider_name: str
    openrouter_model: str
    openrouter_fallback_models: list[str] = Field(default_factory=list)
    auto_fallback_enabled: bool = True
    openrouter_api_key_configured: bool
    runtime_key_in_memory: bool = False


class UILLMSettingsUpdate(BaseModel):
    llm_provider_name: str | None = None
    openrouter_model: str | None = None
    openrouter_fallback_models: list[str] | None = None
    auto_fallback_enabled: bool | None = None
    openrouter_api_key: str | None = None
    clear_api_key: bool = False


class ModelTestResult(BaseModel):
    model: str
    ok: bool
    message: str = ""
    latency_seconds: float | None = None


class ConnectionTestResult(BaseModel):
    ok: bool
    provider: str | None = None
    model: str | None = None
    error: str | None = None


class CreateRunRequest(BaseModel):
    goal: str = Field(min_length=1, max_length=8000)
    provider: str | None = None
    model: str | None = None
    preview: bool = False
    dry_run: bool = False


class RunListItem(BaseModel):
    run_id: str
    goal: str
    status: RunStatus
    started_at: datetime
    ended_at: datetime | None = None
    duration_seconds: float | None = None
    provider: str
    model: str
    task_count: int = 0
    retries: int = 0
    verification_passed: bool | None = None
    parent_run_id: str | None = None
    preview: bool = False


class PhaseState(BaseModel):
    id: str
    label: str
    status: PhaseStatus


class RunFailureInfo(BaseModel):
    phase: str
    error_type: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class RunDetail(BaseModel):
    run_id: str
    goal: str
    status: RunStatus
    started_at: datetime
    ended_at: datetime | None = None
    duration_seconds: float | None = None
    provider: str
    model: str
    phases: list[PhaseState]
    graph_state: dict[str, Any] = Field(default_factory=dict)
    events: list[RunEvent] = Field(default_factory=list)
    retry_count: int = 0
    failure: RunFailureInfo | None = None
    parent_run_id: str | None = None


class RunEventDTO(BaseModel):
    """JSON-serializable event for API/SSE."""

    type: str
    timestamp: datetime
    run_id: str | None = None
    task_id: str | None = None
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_run_event(cls, event: RunEvent) -> RunEventDTO:
        return cls.model_validate(event.model_dump(mode="json"))
