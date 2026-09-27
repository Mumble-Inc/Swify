"""LangGraph state schema and helpers."""

from __future__ import annotations

from typing import Any, TypedDict

from state.models import (
    PreviewEditResult,
    ReviewResult,
    RunConfig,
    RunSummary,
    Task,
    TaskStatus,
    VerifyResult,
    tasks_from_dicts,
    task_to_dict,
)


class OrchestratorGraphState(TypedDict, total=False):
    goal: str
    tasks: list[dict[str, Any]]
    current_task_id: str | None
    audit_log: list[str]
    verify_results: list[dict[str, Any]]
    last_review: dict[str, Any] | None
    run_config: dict[str, Any]
    error: str | None
    implement_error: str | None
    preview_edits: list[dict[str, Any]]
    bootstrap_required: bool
    planning_report: str | None
    scope_blocked: bool
    blocker_message: str | None
    suggested_manual_steps: list[str]
    fix_feedback: str | None
    files_changed: list[str]
    run_summary: dict[str, Any] | None


def initial_state(goal: str, run_config: RunConfig) -> OrchestratorGraphState:
    return {
        "goal": goal,
        "tasks": [],
        "current_task_id": None,
        "audit_log": [],
        "verify_results": [],
        "last_review": None,
        "run_config": run_config.model_dump(mode="json"),
        "error": None,
        "implement_error": None,
        "preview_edits": [],
        "bootstrap_required": False,
        "planning_report": None,
        "scope_blocked": False,
        "blocker_message": None,
        "suggested_manual_steps": [],
        "fix_feedback": None,
        "files_changed": [],
        "run_summary": None,
    }


def preview_edits_from_state(state: OrchestratorGraphState) -> list[PreviewEditResult]:
    raw = state.get("preview_edits") or []
    return [PreviewEditResult.model_validate(item) for item in raw]


def get_run_config(state: OrchestratorGraphState) -> RunConfig:
    return RunConfig.model_validate(state["run_config"])


def get_tasks(state: OrchestratorGraphState) -> list[Task]:
    return tasks_from_dicts(state.get("tasks") or [])


def set_tasks(tasks: list[Task]) -> list[dict[str, Any]]:
    return [task_to_dict(t) for t in tasks]


def get_current_task(state: OrchestratorGraphState) -> Task | None:
    task_id = state.get("current_task_id")
    if not task_id:
        return None
    for task in get_tasks(state):
        if task.id == task_id:
            return task
    return None


def find_next_pending(tasks: list[Task]) -> Task | None:
    for task in tasks:
        if task.status == TaskStatus.PENDING:
            return task
    return None


def update_task(tasks: list[Task], updated: Task) -> list[Task]:
    return [updated if t.id == updated.id else t for t in tasks]


def verify_results_from_state(state: OrchestratorGraphState) -> list[VerifyResult]:
    raw = state.get("verify_results") or []
    return [VerifyResult.model_validate(item) for item in raw]


def last_review_from_state(state: OrchestratorGraphState) -> ReviewResult | None:
    raw = state.get("last_review")
    if not raw:
        return None
    return ReviewResult.model_validate(raw)


def append_audit(state: OrchestratorGraphState, message: str) -> list[str]:
    log = list(state.get("audit_log") or [])
    log.append(message)
    return log


def run_summary_from_state(state: OrchestratorGraphState) -> RunSummary | None:
    raw = state.get("run_summary")
    if not raw:
        return None
    return RunSummary.model_validate(raw)


def merge_files_changed(state: OrchestratorGraphState, paths: list[str]) -> list[str]:
    existing = list(state.get("files_changed") or [])
    seen = set(existing)
    for path in paths:
        if path not in seen:
            existing.append(path)
            seen.add(path)
    return existing
