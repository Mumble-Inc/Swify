"""Pydantic domain models for the build orchestrator."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"


FORBIDDEN_TASK_PHRASES = (
    "git init",
    "npm install",
    "npm start",
    "create a new repository",
    "new git repository",
    "npx create-",
)


class Task(BaseModel):
    id: str
    title: str
    description: str
    acceptance_criteria: str = ""
    related_paths: list[str] = Field(min_length=1)
    status: TaskStatus = TaskStatus.PENDING
    attempts: int = 0

    @field_validator("related_paths")
    @classmethod
    def validate_related_paths(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("related_paths must list at least one repository path")
        normalized: list[str] = []
        from tools.path_policy import assert_writable_related_path

        for path in value:
            try:
                normalized.append(assert_writable_related_path(path))
            except Exception as exc:
                raise ValueError(str(exc)) from exc
        return normalized

    @field_validator("title", "description", "acceptance_criteria")
    @classmethod
    def reject_greenfield_shell_instructions(cls, value: str) -> str:
        lowered = value.lower()
        for phrase in FORBIDDEN_TASK_PHRASES:
            if phrase in lowered:
                raise ValueError(
                    f"Task text must describe implementation work, not shell/setup commands ({phrase})"
                )
        return value


class FileEdit(BaseModel):
    path: str
    content: str

    @field_validator("path")
    @classmethod
    def path_must_be_file_not_directory(cls, value: str) -> str:
        from tools.path_policy import assert_writable_file_edit_path

        try:
            normalized = assert_writable_file_edit_path(value)
        except Exception as exc:
            raise ValueError(str(exc)) from exc
        filename = normalized.rsplit("/", 1)[-1]
        if "." not in filename:
            raise ValueError(
                f"path must include a filename with an extension, not a directory: {value}"
            )
        return normalized


class VerifyResult(BaseModel):
    command: str | None = None
    skipped: bool = False
    skip_reason: str | None = None
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""


class ReviewResult(BaseModel):
    approved: bool
    summary: str
    issues: list[str] = Field(default_factory=list)


class PreviewEditResult(BaseModel):
    path: str
    size_bytes: int
    valid: bool
    error: str | None = None


class RunSummary(BaseModel):
    goal: str
    tasks_completed: list[str] = Field(default_factory=list)
    tasks_failed: list[str] = Field(default_factory=list)
    files_changed: list[str] = Field(default_factory=list)
    verification_results: list[VerifyResult] = Field(default_factory=list)
    review_issues: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    suggested_manual_steps: list[str] = Field(default_factory=list)


class RunConfig(BaseModel):
    repo_root: Path
    max_attempts: int = 3
    verify_commands: list[str] = Field(default_factory=list)
    llm_provider_name: str = "stub"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    openrouter_api_key: str = ""
    openrouter_model: str = "nvidia/nemotron-3-ultra-550b-a55b:free"
    openrouter_fallback_models: list[str] = Field(default_factory=list)
    auto_fallback_enabled: bool = True
    preview: bool = False

    model_config = {"arbitrary_types_allowed": True}


class PlanOutput(BaseModel):
    tasks: list[Task]


class ImplementOutput(BaseModel):
    file_edits: list[FileEdit] = Field(default_factory=list)
    notes: str = ""


class ReviewOutput(BaseModel):
    approved: bool
    summary: str
    issues: list[str] = Field(default_factory=list)


def truncate_output(text: str, limit: int = 8000) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 20] + "\n... [truncated]"


def task_to_dict(task: Task) -> dict[str, Any]:
    return task.model_dump(mode="json")


def tasks_from_dicts(items: list[dict[str, Any]]) -> list[Task]:
    return [Task.model_validate(item) for item in items]
