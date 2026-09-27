"""Classify and serialize orchestrator run failures for UI/CLI."""

from __future__ import annotations

from typing import Any

from events import EventSink, publish_event
from graph.routing import verification_execution_failed
from state.models import TaskStatus
from state.schema import OrchestratorGraphState, get_tasks, last_review_from_state, verify_results_from_state


def failure_payload(
    *,
    phase: str,
    error_type: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "phase": phase,
        "error_type": error_type,
        "error": message,
        "details": details or {},
    }


def publish_run_failed(
    sink: EventSink | None,
    message: str,
    *,
    run_id: str | None,
    phase: str,
    error_type: str,
    details: dict[str, Any] | None = None,
) -> None:
    publish_event(
        sink,
        "run_failed",
        message,
        run_id=run_id,
        data=failure_payload(
            phase=phase,
            error_type=error_type,
            message=message,
            details=details,
        ),
    )


def publish_phase_failed(
    sink: EventSink | None,
    phase: str,
    message: str,
    *,
    run_id: str | None,
    error_type: str,
    details: dict[str, Any] | None = None,
) -> None:
    event_type = f"{phase}_failed"
    publish_event(
        sink,
        event_type,
        message,
        run_id=run_id,
        data=failure_payload(
            phase=phase,
            error_type=error_type,
            message=message,
            details=details,
        ),
    )


def failure_from_exception(exc: BaseException, *, phase: str = "startup") -> dict[str, Any]:
    return failure_payload(
        phase=phase,
        error_type=type(exc).__name__,
        message=str(exc),
    )


def infer_failure_phase(state: OrchestratorGraphState | dict[str, Any]) -> str:
    if state.get("scope_blocked"):
        return "scope"
    if state.get("error") and not get_tasks(state):
        return "plan"
    err = str(state.get("error") or "").lower()
    if state.get("error"):
        if "review" in err:
            return "review"
        if "implement" in err or "task to implement" in err:
            return "implement"
        return "plan"
    if state.get("implement_error"):
        return "implement"
    verify_results = verify_results_from_state(state)
    if verify_results and verification_execution_failed(verify_results):
        return "verify"
    review = last_review_from_state(state)
    if review and not review.approved:
        return "review"
    tasks = get_tasks(state)
    if any(t.status == TaskStatus.FAILED for t in tasks):
        return "implement"
    return "complete"


def terminal_failure_from_state(state: OrchestratorGraphState | dict[str, Any]) -> dict[str, Any] | None:
    if state.get("scope_blocked"):
        message = str(state.get("blocker_message") or "Run blocked by scope gate.")
        return failure_payload(
            phase="scope",
            error_type="scope_blocked",
            message=message,
            details={"suggested_manual_steps": state.get("suggested_manual_steps") or []},
        )
    if state.get("error"):
        message = str(state["error"])
        return failure_payload(
            phase=infer_failure_phase(state),
            error_type="orchestrator_error",
            message=message,
        )
    if state.get("bootstrap_required"):
        message = str(state.get("planning_report") or "Bootstrap required.")
        return failure_payload(phase="plan", error_type="bootstrap_required", message=message)

    tasks = get_tasks(state)
    failed_tasks = [t.id for t in tasks if t.status == TaskStatus.FAILED]
    if failed_tasks:
        return failure_payload(
            phase="implement",
            error_type="task_failed",
            message=f"Task(s) failed after max attempts: {', '.join(failed_tasks)}",
            details={"task_ids": failed_tasks},
        )

    verify_results = verify_results_from_state(state)
    if verify_results and verification_execution_failed(verify_results):
        return failure_payload(
            phase="verify",
            error_type="verification_failed",
            message="Verification failed",
            details={"verify_results": [r.model_dump(mode="json") for r in verify_results]},
        )

    review = last_review_from_state(state)
    if review and not review.approved and not get_tasks(state):
        return failure_payload(
            phase="review",
            error_type="review_rejected",
            message=review.summary,
            details={"issues": review.issues},
        )

    return None


def is_terminal_failure_state(state: OrchestratorGraphState | dict[str, Any]) -> bool:
    return terminal_failure_from_state(state) is not None


def extract_run_failure(
    state: dict[str, Any],
    events: list[Any],
) -> dict[str, Any] | None:
    for event in reversed(events):
        if getattr(event, "type", None) == "run_failed":
            data = getattr(event, "data", None) or {}
            message = getattr(event, "message", "") or data.get("error") or ""
            return failure_payload(
                phase=str(data.get("phase") or "unknown"),
                error_type=str(data.get("error_type") or "error"),
                message=str(message),
                details=dict(data.get("details") or {}),
            )
    failure = terminal_failure_from_state(state)
    if failure:
        return failure
    if state.get("error"):
        return failure_payload(
            phase=str(state.get("failure_phase") or infer_failure_phase(state)),
            error_type=str(state.get("failure_error_type") or "error"),
            message=str(state["error"]),
            details=dict(state.get("failure_details") or {}),
        )
    return None


def enrich_state_with_failure(state: dict[str, Any]) -> dict[str, Any]:
    """Attach failure_* keys for API consumers without changing graph behavior."""
    failure = terminal_failure_from_state(state)
    if not failure:
        return state
    enriched = dict(state)
    enriched["failure_phase"] = failure["phase"]
    enriched["failure_error_type"] = failure["error_type"]
    enriched["failure_details"] = failure.get("details") or {}
    if not enriched.get("error") and failure.get("error"):
        enriched["error"] = failure["error"]
    return enriched
