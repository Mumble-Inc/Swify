"""Control-plane domain models for multi-agent runs."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MissionVerificationVerdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"


class MissionVerificationResult(BaseModel):
    """Structured outcome of independent mission verification (requirements + tests)."""

    requirements_checked: list[str] = Field(default_factory=list)
    requirements_satisfied: bool = False
    missing_requirements: list[str] = Field(default_factory=list)
    implementation_issues: list[str] = Field(default_factory=list)
    tests_run: int | None = None
    tests_passed: bool = False
    tests_failed: int | None = None
    regression_findings: list[str] = Field(default_factory=list)
    final_verdict: MissionVerificationVerdict = MissionVerificationVerdict.FAIL
    summary: str = ""
    raw_log_path: str | None = None
    attempt: int = 1


class MissionStatus(StrEnum):
    QUEUED = "QUEUED"
    BLOCKED = "BLOCKED"
    READY = "READY"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    TESTING = "TESTING"
    FIXING = "FIXING"
    REVIEWING = "REVIEWING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class RunStatus(StrEnum):
    PENDING = "PENDING"
    PLANNING = "PLANNING"
    RUNNING = "RUNNING"
    INTEGRATING = "INTEGRATING"
    INTEGRATION_CONFLICT = "INTEGRATION_CONFLICT"
    FIXING = "FIXING"
    FINAL_REVIEW = "FINAL_REVIEW"
    CHANGES_REQUIRED = "CHANGES_REQUIRED"
    FINAL_TEST = "FINAL_TEST"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class RunPhase(StrEnum):
    MISSIONS = "MISSIONS"
    INTEGRATION = "INTEGRATION"
    REVIEW = "REVIEW"
    FINAL_VERIFICATION = "FINAL_VERIFICATION"
    COMPLETE = "COMPLETE"


class ReviewSeverity(StrEnum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"


class ReviewIssue(BaseModel):
    severity: ReviewSeverity
    file: str = ""
    description: str


class FinalReviewResult(BaseModel):
    status: str  # approved | changes_required
    issues: list[ReviewIssue] = Field(default_factory=list)
    summary: str = ""
    raw_log_path: str | None = None


class IntegrationState(BaseModel):
    branch: str
    worktree_path: str
    merged_missions: list[str] = Field(default_factory=list)
    conflict: bool = False
    conflicting_missions: list[str] = Field(default_factory=list)
    conflicting_files: list[str] = Field(default_factory=list)
    merge_output: str = ""


class AgentRole(StrEnum):
    BACKEND_ENGINEER = "Backend Engineer"
    AI_ENGINEER = "AI Engineer"
    TEST_ENGINEER = "Test Engineer"
    REVIEWER = "Reviewer"
    INTEGRATION_ENGINEER = "Integration/Fix Engineer"


class MissionPhase(StrEnum):
    QUEUED = "QUEUED"
    STARTING = "STARTING"
    IMPLEMENTING = "IMPLEMENTING"
    VERIFYING = "VERIFYING"
    TESTING = "TESTING"
    FIXING = "FIXING"
    REVIEWING = "REVIEWING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class MissionEvent(BaseModel):
    timestamp: datetime = Field(default_factory=utc_now)
    message: str
    kind: str = "info"
    data: dict[str, Any] = Field(default_factory=dict)


class TestResult(BaseModel):
    command: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    passed: bool = False
    tests_run: int | None = None
    failures: int | None = None
    env_mismatch: bool = False


class MissionPlanItem(BaseModel):
    id: str
    title: str
    objective: str
    role: AgentRole
    allowed_paths: list[str] = Field(min_length=1)
    dependencies: list[str] = Field(default_factory=list)
    acceptance_criteria: str = ""
    verification_command: str | None = None

    @field_validator("acceptance_criteria", mode="before")
    @classmethod
    def _coerce_acceptance_criteria(cls, value: object) -> str:
        if isinstance(value, list):
            return "\n".join(str(item) for item in value)
        if value is None:
            return ""
        return str(value)


class MissionPlan(BaseModel):
    missions: list[MissionPlanItem]


class Mission(BaseModel):
    id: str
    title: str
    description: str
    role: AgentRole
    status: MissionStatus = MissionStatus.QUEUED
    branch: str = ""
    worktree_path: str = ""
    dependencies: list[str] = Field(default_factory=list)
    allowed_paths: list[str] = Field(default_factory=list)
    acceptance_criteria: str = ""
    verification_command: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    process_id: int | None = None
    session_id: str | None = None
    current_phase: MissionPhase = MissionPhase.QUEUED
    progress: str = ""
    changed_files: dict[str, list[str]] = Field(
        default_factory=lambda: {"added": [], "modified": [], "deleted": []}
    )
    test_status: TestResult | None = None
    verification_result: MissionVerificationResult | None = None
    verification_history: list[MissionVerificationResult] = Field(default_factory=list)
    verify_fix_attempts: int = 0
    error: str | None = None
    final_summary: str | None = None
    events: list[MissionEvent] = Field(default_factory=list)
    log_path: str | None = None


class ControlRun(BaseModel):
    run_id: str
    goal: str
    status: RunStatus = RunStatus.PENDING
    created_at: datetime = Field(default_factory=utc_now)
    ended_at: datetime | None = None
    missions: list[Mission] = Field(default_factory=list)
    max_concurrent_agents: int = 3
    provider: str = "cursor"
    model: str = ""
    integration_branch: str | None = None
    integration_worktree: str | None = None
    integration: IntegrationState | None = None
    run_phase: RunPhase = RunPhase.MISSIONS
    final_review: FinalReviewResult | None = None
    final_verification: TestResult | None = None
    review_fix_cycles: int = 0
    final_summary: str | None = None
    errors: list[str] = Field(default_factory=list)


class RunSummaryPublic(BaseModel):
    run_id: str
    goal: str
    status: RunStatus
    created_at: datetime
    ended_at: datetime | None = None
    mission_count: int = 0
    running: int = 0
    completed: int = 0
    failed: int = 0
