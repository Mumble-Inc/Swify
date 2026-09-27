"""Completion gates for missions and runs."""

from __future__ import annotations

from pathlib import Path

from control.models import (
    ControlRun,
    Mission,
    MissionStatus,
    MissionVerificationVerdict,
    RunStatus,
    TestResult,
    utc_now,
)
from control.pytest_outcome import command_expects_pytest, effective_pytest_passed, validate_pytest_result
from control.runtime_stubs import STUB_REVIEW_SUMMARY, agent_stubs_allowed
from control.policy import paths_from_diff, paths_from_status_lists, validate_mission_paths
from worktrees.manager import diff_against_base, list_changed_files


def mission_requires_pytest_counts(mission: Mission, worktree_path: Path) -> bool:
    if not mission.verification_command or not command_expects_pytest(mission.verification_command):
        return False
    changed = mission.changed_files or list_changed_files(worktree_path)
    paths = paths_from_status_lists(changed)
    diff = diff_against_base(worktree_path)
    paths |= paths_from_diff(diff)
    return any(p.startswith("backend/") for p in paths)


def assert_mission_completable(mission: Mission, worktree_path: Path) -> None:
    if mission.verification_result is None:
        raise ValueError("Mission cannot complete without verification_result")
    if mission.verification_result.final_verdict != MissionVerificationVerdict.PASS:
        raise ValueError(
            f"Mission verification verdict is {mission.verification_result.final_verdict.value}, not PASS"
        )
    if mission.verification_command:
        if mission.test_status is None:
            raise ValueError("Mission cannot complete without test_status when verification_command is set")
        require_counts = mission_requires_pytest_counts(mission, worktree_path)
        checked = validate_pytest_result(mission.test_status, require_counts=require_counts)
        if checked is not mission.test_status:
            mission.test_status = checked
        if not mission.test_status.passed:
            raise ValueError("Mission automated tests did not pass")


def assert_run_completable(run: ControlRun, final_verify: TestResult) -> None:
    for mission in run.missions:
        if mission.status.value != "COMPLETED":
            raise ValueError(f"Mission {mission.id} is not COMPLETED")
        if mission.verification_result is None:
            raise ValueError(f"Mission {mission.id} missing verification_result")
        if mission.verification_result.final_verdict != MissionVerificationVerdict.PASS:
            raise ValueError(f"Mission {mission.id} verification not PASS")

    if run.final_review is None or run.final_review.status != "approved":
        raise ValueError("Run cannot complete without approved review")
    if (
        run.final_review.summary == STUB_REVIEW_SUMMARY
        and not agent_stubs_allowed()
    ):
        raise ValueError("Stub review is not allowed for real control-plane runs")

    if run.integration is None or not run.integration.merged_missions:
        raise ValueError("Run cannot complete without successful integration")

    final_checked = validate_pytest_result(final_verify, require_counts=True)
    if not effective_pytest_passed(final_checked):
        raise ValueError("Final pytest verification did not pass or lacks test counts")


def enforce_persisted_run_state(run: ControlRun) -> None:
    """Hard gate on every persist — cannot store invalid COMPLETED missions/runs."""
    for mission in run.missions:
        if mission.status != MissionStatus.COMPLETED:
            continue
        worktree = Path(mission.worktree_path) if mission.worktree_path else Path(".")
        try:
            assert_mission_completable(mission, worktree)
        except ValueError as exc:
            mission.status = MissionStatus.FAILED
            mission.error = f"Completion gate: {exc}"
            mission.end_time = mission.end_time or utc_now()

    if run.status != RunStatus.COMPLETED:
        return

    final = run.final_verification
    if final is None:
        run.status = RunStatus.FAILED
        run.errors.append("Completion gate: missing final_verification")
        run.ended_at = run.ended_at or utc_now()
        return

    try:
        assert_run_completable(run, final)
    except ValueError as exc:
        run.status = RunStatus.FAILED
        run.errors.append(f"Completion gate: {exc}")
        run.ended_at = run.ended_at or utc_now()

