"""Conditional routing helpers."""

from __future__ import annotations

from state.models import TaskStatus, VerifyResult
from state.schema import (
    OrchestratorGraphState,
    find_next_pending,
    get_current_task,
    get_run_config,
    get_tasks,
    last_review_from_state,
    verify_results_from_state,
)


def route_after_scope(state: OrchestratorGraphState) -> str:
    if state.get("scope_blocked"):
        return "summarize"
    return "plan"


def route_after_plan(state: OrchestratorGraphState) -> str:
    if state.get("error") and not get_tasks(state):
        return "summarize"
    if get_current_task(state):
        return "implement"
    if find_next_pending(get_tasks(state)):
        return "implement"
    return "summarize"


def route_after_implement(state: OrchestratorGraphState) -> str:
    if get_run_config(state).preview:
        return "summarize"
    if state.get("implement_error"):
        task = get_current_task(state)
        config = get_run_config(state)
        if task and task.attempts >= config.max_attempts:
            return "fail_task"
        return "retry"
    return "verify"


def route_after_verify(state: OrchestratorGraphState) -> str:
    results = verify_results_from_state(state)
    if verification_execution_failed(results):
        task = get_current_task(state)
        config = get_run_config(state)
        if task and task.attempts >= config.max_attempts:
            return "fail_task"
        return "retry"
    return "review"


def route_after_review(state: OrchestratorGraphState) -> str:
    review = last_review_from_state(state)
    if review and review.approved:
        return "complete_task"
    task = get_current_task(state)
    config = get_run_config(state)
    if task and task.attempts >= config.max_attempts:
        return "fail_task"
    return "retry"


def route_after_task_resolution(state: OrchestratorGraphState) -> str:
    if get_current_task(state):
        return "implement"
    if find_next_pending(get_tasks(state)):
        return "implement"
    return "summarize"


def verification_execution_failed(results: list[VerifyResult]) -> bool:
    """True when a real verify command failed. Skipped verification is not a failure."""
    for item in results:
        if item.skipped:
            continue
        if item.exit_code != 0:
            return True
    return False


def verification_was_skipped(results: list[VerifyResult]) -> bool:
    return bool(results) and all(item.skipped for item in results)


def has_incomplete_work(state: OrchestratorGraphState) -> bool:
    tasks = get_tasks(state)
    return any(t.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS) for t in tasks)
