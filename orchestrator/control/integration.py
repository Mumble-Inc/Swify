"""Merge completed mission branches into an integration worktree."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from control.models import ControlRun, IntegrationState, Mission, MissionStatus, RunPhase, RunStatus
from control.policy import paths_from_diff, paths_from_status_lists, validate_mission_paths
from harness.cursor_agent import run_cursor_agent
from harness.ecc_prompt import build_integration_fix_prompt
from worktrees.manager import (
    branch_name,
    create_worktree,
    diff_against_base,
    ensure_committed,
    git_status,
    list_changed_files,
    list_conflict_files,
    merge_branch_into_worktree,
    worktree_dir,
)

INTEGRATION_FIX_AGENT_TIMEOUT_SEC = int(os.environ.get("SWIFY_INTEGRATION_FIX_TIMEOUT_SEC", "3600"))


def integrate_run(
    run: ControlRun,
    repo_root: Path,
    *,
    on_progress: Callable[[ControlRun], None] | None = None,
) -> tuple[bool, str]:
    def tick() -> None:
        if on_progress:
            on_progress(run)

    completed = [m for m in run.missions if m.status == MissionStatus.COMPLETED]
    if not completed:
        return False, "No completed missions to integrate"

    integration_id = "integration"
    branch = branch_name(run.run_id, integration_id)
    wt_path = worktree_dir(repo_root, run.run_id, integration_id)
    if not wt_path.exists():
        wt_path = create_worktree(repo_root, run.run_id, integration_id)

    state = IntegrationState(branch=branch, worktree_path=str(wt_path))
    run.integration_branch = branch
    run.integration_worktree = str(wt_path)
    run.integration = state
    run.run_phase = RunPhase.INTEGRATION
    run.status = RunStatus.INTEGRATING
    tick()

    ordered = _topological_missions(completed)

    for mission in ordered:
        err = _validate_mission_for_merge(mission, Path(mission.worktree_path))
        if err:
            run.status = RunStatus.FAILED
            return False, err

        mission_wt = Path(mission.worktree_path)
        ensure_committed(mission_wt, f"swify mission {mission.id}")

        source = mission.branch
        ok, merge_out = merge_branch_into_worktree(wt_path, source, leave_conflicts=False)
        if ok:
            state.merged_missions.append(mission.id)
            tick()
            continue

        ok_conflict, conflict_out = merge_branch_into_worktree(
            wt_path, source, leave_conflicts=True
        )
        if ok_conflict:
            state.merged_missions.append(mission.id)
            tick()
            continue

        merge_text = merge_out + "\n" + conflict_out
        ok_fix, fix_err = _resolve_merge_conflict(
            run,
            repo_root,
            integration_wt=wt_path,
            mission=mission,
            merge_output=merge_text,
            state=state,
            model=run.model,
            on_progress=on_progress,
        )
        if not ok_fix:
            run.status = RunStatus.FAILED
            return False, fix_err or "Integration conflict unresolved"
        state.merged_missions.append(mission.id)
        state.conflict = False
        state.conflicting_files = []
        state.conflicting_missions = []
        state.merge_output = ""
        tick()

    run.status = RunStatus.FINAL_REVIEW
    run.run_phase = RunPhase.REVIEW
    return True, f"Integrated {len(state.merged_missions)} mission branch(es)"


def _validate_mission_for_merge(mission: Mission, worktree_path: Path) -> str | None:
    if mission.status != MissionStatus.COMPLETED:
        return f"Mission {mission.id} is not completed"
    if mission.test_status is not None and not mission.test_status.passed:
        return f"Mission {mission.id} verification did not pass"
    changed = list_changed_files(worktree_path)
    diff = diff_against_base(worktree_path)
    paths = paths_from_status_lists(changed) | paths_from_diff(diff)
    violations = validate_mission_paths(paths)
    if violations:
        return f"Mission {mission.id} path policy violation: {'; '.join(violations)}"
    return None


def _topological_missions(missions: list[Mission]) -> list[Mission]:
    by_id = {m.id: m for m in missions}
    ordered: list[Mission] = []
    seen: set[str] = set()

    def visit(mid: str) -> None:
        if mid in seen:
            return
        mission = by_id.get(mid)
        if not mission:
            return
        for dep in mission.dependencies:
            if dep in by_id:
                visit(dep)
        seen.add(mid)
        ordered.append(mission)

    for mission in missions:
        visit(mission.id)
    return ordered


def _resolve_merge_conflict(
    run: ControlRun,
    repo_root: Path,
    *,
    integration_wt: Path,
    mission: Mission,
    merge_output: str,
    state: IntegrationState,
    model: str,
    on_progress: Callable[[ControlRun], None] | None = None,
) -> tuple[bool, str | None]:
    state.conflict = True
    state.conflicting_missions = [mission.id]
    state.merge_output = merge_output[-12000:]
    state.conflicting_files = _conflict_files_from_output(merge_output, integration_wt)

    run.status = RunStatus.FIXING
    run.run_phase = RunPhase.INTEGRATION
    if on_progress:
        on_progress(run)

    log_dir = repo_root / ".worktrees" / run.run_id / "_logs"
    log_path = log_dir / "integration-fix.log"
    merge_status = git_status(integration_wt)
    prompt = build_integration_fix_prompt(
        goal=run.goal,
        merge_output=state.merge_output,
        conflicting_files=state.conflicting_files,
        merge_status=merge_status,
        missions=run.missions,
    )
    code, _output = run_cursor_agent(
        worktree_path=integration_wt,
        prompt=prompt,
        model=model,
        log_path=log_path,
        mode="agent",
        timeout_sec=INTEGRATION_FIX_AGENT_TIMEOUT_SEC,
    )
    if code != 0:
        return False, f"Integration fix agent failed (exit {code})"

    unmerged = list_conflict_files(integration_wt)
    if unmerged:
        return False, f"Unmerged paths remain after integration fix: {', '.join(unmerged)}"

    ensure_committed(integration_wt, f"swify integration merge resolved ({mission.id})")

    unmerged_after = list_conflict_files(integration_wt)
    if unmerged_after:
        return False, f"Unmerged paths remain after commit: {', '.join(unmerged_after)}"

    changed = list_changed_files(integration_wt)
    diff = diff_against_base(integration_wt)
    paths = paths_from_status_lists(changed) | paths_from_diff(diff)
    violations = validate_mission_paths(paths)
    if violations:
        return False, "Integration fix violated path policy: " + "; ".join(violations)

    from control.mission_runner import run_verification

    verify = run_verification(
        integration_wt,
        "cd backend && .venv/bin/pytest -q",
        repo_root=repo_root,
    )
    if not verify.passed:
        return False, f"Integration fix tests failed (exit {verify.exit_code})"
    return True, None


def _conflict_files_from_output(text: str, worktree_path: Path) -> list[str]:
    files: list[str] = []
    for line in text.splitlines():
        if " merge conflict in " in line.lower():
            part = line.split(" merge conflict in ", 1)[-1].strip()
            if part:
                files.append(part)
        elif line.startswith("CONFLICT") and ":" in line:
            tail = line.split(":", 1)[-1].strip()
            if tail.startswith("Merge conflict in "):
                files.append(tail.replace("Merge conflict in ", "", 1).strip())
    files.extend(list_conflict_files(worktree_path))
    return sorted(set(files))
