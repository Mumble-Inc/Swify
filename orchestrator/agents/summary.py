"""Build structured run summaries."""

from __future__ import annotations

from state.models import RunSummary, Task, TaskStatus, VerifyResult
from state.schema import OrchestratorGraphState, get_tasks, last_review_from_state, verify_results_from_state


def build_run_summary(state: OrchestratorGraphState) -> RunSummary:
    goal = state.get("goal") or ""
    tasks = get_tasks(state)
    completed = [t.id for t in tasks if t.status == TaskStatus.DONE]
    failed = [t.id for t in tasks if t.status == TaskStatus.FAILED]
    verify_results = verify_results_from_state(state)
    review = last_review_from_state(state)

    review_issues: list[str] = []
    if review and not review.approved:
        review_issues = list(review.issues)

    blockers: list[str] = []
    if state.get("scope_blocked"):
        message = state.get("blocker_message") or "Run blocked by scope gate."
        blockers.append(message)
    if state.get("error"):
        blockers.append(str(state["error"]))
    if state.get("bootstrap_required"):
        blockers.append(state.get("planning_report") or "Bootstrap required.")

    suggested = list(state.get("suggested_manual_steps") or [])
    if not suggested and blockers:
        suggested.append("Resolve blockers and re-run with a backend/AI-scoped goal.")

    return RunSummary(
        goal=goal,
        tasks_completed=completed,
        tasks_failed=failed,
        files_changed=list(state.get("files_changed") or []),
        verification_results=verify_results,
        review_issues=review_issues,
        blockers=blockers,
        suggested_manual_steps=suggested,
    )
