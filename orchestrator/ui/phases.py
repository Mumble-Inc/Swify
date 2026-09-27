"""Map graph state to UI phase statuses."""

from __future__ import annotations

from ui.models import PhaseState, PhaseStatus, RunStatus


def derive_run_status(state: dict, running: bool) -> RunStatus:
    if running:
        return RunStatus.RUNNING
    if state.get("scope_blocked"):
        return RunStatus.BLOCKED
    if state.get("error"):
        return RunStatus.FAILED
    summary = state.get("run_summary") or {}
    if summary.get("blockers"):
        if state.get("scope_blocked"):
            return RunStatus.BLOCKED
        return RunStatus.FAILED
    if state.get("run_summary"):
        failed = summary.get("tasks_failed") or []
        if failed:
            return RunStatus.FAILED
        return RunStatus.COMPLETED
    return RunStatus.FAILED if state.get("error") else RunStatus.COMPLETED


def derive_phases(state: dict, running: bool) -> list[PhaseState]:
    scope_blocked = bool(state.get("scope_blocked"))
    has_plan = bool(state.get("tasks"))
    has_error = bool(state.get("error"))
    implement_error = bool(state.get("implement_error"))
    verify_results = state.get("verify_results") or []
    last_review = state.get("last_review")
    summary = state.get("run_summary")

    def phase(id_: str, label: str, status: PhaseStatus) -> PhaseState:
        return PhaseState(id=id_, label=label, status=status)

    if running and not state:
        return [
            phase("scope", "Scope", PhaseStatus.RUNNING),
            phase("plan", "Plan", PhaseStatus.PENDING),
            phase("implement", "Implement", PhaseStatus.PENDING),
            phase("verify", "Verify", PhaseStatus.PENDING),
            phase("review", "Review", PhaseStatus.PENDING),
            phase("complete", "Complete", PhaseStatus.PENDING),
        ]

    scope_status = PhaseStatus.BLOCKED if scope_blocked else PhaseStatus.COMPLETED
    if running and not has_plan and not scope_blocked and not has_error:
        scope_status = PhaseStatus.RUNNING

    if scope_blocked:
        return [
            phase("scope", "Scope", PhaseStatus.BLOCKED),
            phase("plan", "Plan", PhaseStatus.PENDING),
            phase("implement", "Implement", PhaseStatus.PENDING),
            phase("verify", "Verify", PhaseStatus.PENDING),
            phase("review", "Review", PhaseStatus.PENDING),
            phase("complete", "Complete", PhaseStatus.PENDING),
        ]

    plan_status = PhaseStatus.COMPLETED if has_plan else PhaseStatus.FAILED if has_error else PhaseStatus.PENDING
    if running and has_plan and not state.get("files_changed") and not implement_error:
        if not verify_results and not last_review:
            plan_status = PhaseStatus.COMPLETED

    implement_status = PhaseStatus.PENDING
    if implement_error:
        implement_status = PhaseStatus.FAILED
    elif state.get("files_changed") or state.get("preview_edits"):
        implement_status = PhaseStatus.COMPLETED
    elif running and has_plan:
        implement_status = PhaseStatus.RUNNING

    verify_status = PhaseStatus.PENDING
    if verify_results:
        failed = any(
            not r.get("skipped") and r.get("exit_code") not in (0, None) for r in verify_results
        )
        verify_status = PhaseStatus.FAILED if failed else PhaseStatus.COMPLETED
    elif running and implement_status == PhaseStatus.COMPLETED:
        verify_status = PhaseStatus.RUNNING

    review_status = PhaseStatus.PENDING
    if last_review:
        review_status = (
            PhaseStatus.COMPLETED if last_review.get("approved") else PhaseStatus.FAILED
        )
    elif running and verify_status == PhaseStatus.COMPLETED:
        review_status = PhaseStatus.RUNNING

    complete_status = PhaseStatus.PENDING
    if summary:
        complete_status = PhaseStatus.COMPLETED
    elif running and review_status == PhaseStatus.COMPLETED:
        complete_status = PhaseStatus.RUNNING

    return [
        phase("scope", "Scope", scope_status),
        phase("plan", "Plan", plan_status),
        phase("implement", "Implement", implement_status),
        phase("verify", "Verify", verify_status),
        phase("review", "Review", review_status),
        phase("complete", "Complete", complete_status),
    ]
