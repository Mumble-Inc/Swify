"""Execute a single mission in its worktree."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from control.completion_gates import assert_mission_completable, mission_requires_pytest_counts
from control.mission_verification import (
    format_verification_feedback,
    merge_test_results,
    run_mission_requirements_verification,
    verification_passed,
)
from control.models import Mission, MissionPhase, MissionStatus, TestResult, utc_now
from control.pytest_outcome import command_expects_pytest, parse_pytest_summary, validate_pytest_result
from control.verify_env import VerificationEnvironmentError, prepare_verification_run
from control.policy import paths_from_diff, paths_from_status_lists, validate_mission_paths
from harness.cursor_agent import run_cursor_agent, run_cursor_agent_async
from harness.ecc_prompt import build_mission_prompt, build_mission_verify_fix_prompt
from worktrees.manager import diff_against_base, list_changed_files

MAX_MISSION_VERIFY_FIX_ATTEMPTS = 3


def run_verification(
    worktree_path: Path,
    command: str,
    *,
    repo_root: Path | None = None,
) -> TestResult:
    env: dict[str, str] | None = None
    if repo_root is not None:
        try:
            prepared = prepare_verification_run(worktree_path, repo_root, command)
            command = prepared.command
            env = prepared.env
        except VerificationEnvironmentError as exc:
            return TestResult(
                command=command,
                exit_code=2,
                stdout="",
                stderr=str(exc),
                duration_seconds=0.0,
                passed=False,
                env_mismatch=True,
            )
    started = time.perf_counter()
    completed = subprocess.run(
        command,
        cwd=worktree_path,
        shell=True,
        capture_output=True,
        text=True,
        env=env,
    )
    duration = time.perf_counter() - started
    tests_run, failures = parse_pytest_summary(completed.stdout, completed.stderr)
    result = TestResult(
        command=command,
        exit_code=completed.returncode,
        stdout=completed.stdout[-8000:],
        stderr=completed.stderr[-8000:],
        duration_seconds=duration,
        passed=completed.returncode == 0,
        tests_run=tests_run,
        failures=failures,
    )
    return validate_pytest_result(result, require_counts=command_expects_pytest(command))


def _check_path_policy(mission: Mission, worktree_path: Path, on_event) -> bool:
    changed = list_changed_files(worktree_path)
    mission.changed_files = changed
    diff = diff_against_base(worktree_path)
    paths = paths_from_status_lists(changed) | paths_from_diff(diff)
    violations = validate_mission_paths(paths)
    if violations:
        mission.status = MissionStatus.FAILED
        mission.current_phase = MissionPhase.FAILED
        mission.error = "Path policy violation: " + "; ".join(violations)
        on_event(mission, mission.error, kind="error", data={"violations": violations})
        mission.end_time = utc_now()
        return False
    return True


def _run_automated_tests(
    mission: Mission,
    worktree_path: Path,
    *,
    repo_root: Path,
    on_event,
) -> TestResult | None:
    if not mission.verification_command:
        return None
    mission.current_phase = MissionPhase.TESTING
    mission.status = MissionStatus.TESTING
    on_event(mission, f"Running {mission.verification_command}", kind="test")
    result = run_verification(
        worktree_path,
        mission.verification_command,
        repo_root=repo_root,
    )
    require_counts = mission_requires_pytest_counts(mission, worktree_path)
    result = validate_pytest_result(result, require_counts=require_counts)
    mission.test_status = result
    return result


def _run_independent_verification_cycle(
    mission: Mission,
    worktree_path: Path,
    *,
    repo_root: Path,
    goal: str,
    model: str,
    log_dir: Path,
    cursor_api_key: str | None,
    on_event,
    attempt: int,
    previous_feedback: str,
) -> bool:
    """Requirements verification + automated tests. Returns True if both pass."""
    mission.changed_files = list_changed_files(worktree_path)

    test_result = _run_automated_tests(
        mission, worktree_path, repo_root=repo_root, on_event=on_event
    )
    if test_result and test_result.env_mismatch:
        mission.status = MissionStatus.FAILED
        mission.current_phase = MissionPhase.FAILED
        mission.error = (
            "Verification environment mismatch (imports not from mission worktree). "
            "Fix the worktree venv or PYTHONPATH; do not patch app code for this."
        )
        on_event(mission, mission.error, kind="error", data={"stderr": test_result.stderr})
        mission.end_time = utc_now()
        return False

    mission.current_phase = MissionPhase.VERIFYING
    mission.status = MissionStatus.VERIFYING
    on_event(mission, "Independent mission verification started", kind="verify")
    verify_log = log_dir / f"{mission.id}-verification-{attempt}.log"
    req_result = run_mission_requirements_verification(
        mission,
        worktree_path,
        goal=goal,
        repo_root=repo_root,
        model=model,
        log_path=verify_log,
        cursor_api_key=cursor_api_key,
        attempt=attempt,
        test_result=test_result,
        previous_feedback=previous_feedback,
    )
    combined = merge_test_results(req_result, test_result)
    mission.verification_result = combined
    mission.verification_history.append(combined)
    on_event(
        mission,
        f"Verification verdict: {combined.final_verdict.value}",
        kind="verify",
        data=combined.model_dump(mode="json"),
    )

    if mission.verification_command and test_result is None:
        return False
    if test_result is not None and not test_result.passed:
        return False

    if verification_passed(combined):
        if test_result is not None:
            on_event(
                mission,
                f"Tests passed in {test_result.duration_seconds:.1f}s",
                kind="test",
            )
        return True
    return False


def _run_verify_with_fix_loop(
    mission: Mission,
    worktree_path: Path,
    *,
    repo_root: Path,
    goal: str,
    model: str,
    log_dir: Path,
    cursor_api_key: str | None,
    on_event,
) -> bool:
    if not mission.verification_command:
        mission.current_phase = MissionPhase.VERIFYING
        mission.status = MissionStatus.VERIFYING
        return _run_independent_verification_cycle(
            mission,
            worktree_path,
            repo_root=repo_root,
            goal=goal,
            model=model,
            log_dir=log_dir,
            cursor_api_key=cursor_api_key,
            on_event=on_event,
            attempt=1,
            previous_feedback="",
        )

    attempt = 0
    previous_feedback = ""
    while True:
        attempt += 1
        if _run_independent_verification_cycle(
            mission,
            worktree_path,
            repo_root=repo_root,
            goal=goal,
            model=model,
            log_dir=log_dir,
            cursor_api_key=cursor_api_key,
            on_event=on_event,
            attempt=attempt,
            previous_feedback=previous_feedback,
        ):
            return True

        verification = mission.verification_result
        test_result = mission.test_status
        if attempt > MAX_MISSION_VERIFY_FIX_ATTEMPTS:
            break

        mission.verify_fix_attempts = attempt
        mission.status = MissionStatus.FIXING
        mission.current_phase = MissionPhase.FIXING
        exit_code = test_result.exit_code if test_result else "n/a"
        on_event(
            mission,
            f"Verification FAIL; fix attempt {attempt}/{MAX_MISSION_VERIFY_FIX_ATTEMPTS} "
            f"(tests exit {exit_code})",
            kind="test",
        )
        fix_log = log_dir / f"{mission.id}-verify-fix-{attempt}.log"
        feedback = format_verification_feedback(verification) if verification else ""
        prompt = build_mission_verify_fix_prompt(
            mission,
            goal,
            test_result,
            verification_feedback=feedback,
        )
        code, _output = run_cursor_agent(
            worktree_path=worktree_path,
            prompt=prompt,
            model=model,
            log_path=fix_log,
            api_key=cursor_api_key,
        )
        if code != 0:
            mission.status = MissionStatus.FAILED
            mission.current_phase = MissionPhase.FAILED
            mission.error = f"Verify-fix agent exited with code {code}"
            on_event(mission, mission.error, kind="error", data={"exit_code": code})
            mission.end_time = utc_now()
            return False
        if not _check_path_policy(mission, worktree_path, on_event):
            return False
        previous_feedback = feedback

    mission.status = MissionStatus.FAILED
    mission.current_phase = MissionPhase.FAILED
    verification = mission.verification_result
    test_result = mission.test_status
    mission.error = (
        f"Mission verification failed after {mission.verify_fix_attempts} fix attempt(s). "
        f"Verdict={verification.final_verdict.value if verification else 'FAIL'}; "
        f"tests exit {test_result.exit_code if test_result else 'n/a'}"
    )
    on_event(
        mission,
        mission.error,
        kind="error",
        data={
            "verification": verification.model_dump(mode="json") if verification else None,
            "stdout": (test_result.stdout[-4000:] if test_result else ""),
            "stderr": (test_result.stderr[-4000:] if test_result else ""),
        },
    )
    mission.end_time = utc_now()
    return False


def finalize_mission(
    mission: Mission,
    worktree_path: Path,
    *,
    repo_root: Path,
    goal: str,
    model: str,
    provider: str,
    cursor_api_key: str | None,
    log_dir: Path,
    on_event,
) -> None:
    if not _check_path_policy(mission, worktree_path, on_event):
        return

    if not _run_verify_with_fix_loop(
        mission,
        worktree_path,
        repo_root=repo_root,
        goal=goal,
        model=model,
        log_dir=log_dir,
        cursor_api_key=cursor_api_key,
        on_event=on_event,
    ):
        return

    try:
        assert_mission_completable(mission, worktree_path)
    except ValueError as exc:
        mission.status = MissionStatus.FAILED
        mission.current_phase = MissionPhase.FAILED
        mission.error = str(exc)
        mission.end_time = utc_now()
        on_event(mission, mission.error, kind="error")
        return

    mission.status = MissionStatus.COMPLETED
    mission.current_phase = MissionPhase.COMPLETED
    verdict = mission.verification_result.final_verdict.value
    tests = mission.test_status
    test_line = ""
    if tests:
        test_line = f", {tests.tests_run} tests passed" if tests.tests_run is not None else ""
    mission.final_summary = (
        f"Mission {mission.id} completed on branch {mission.branch} "
        f"(verification {verdict}{test_line})"
    )
    mission.end_time = utc_now()
    on_event(mission, "Completed", kind="complete")


def start_mission_agent(
    mission: Mission,
    *,
    goal: str,
    repo_root: Path,
    model: str,
    cursor_api_key: str | None,
    log_dir: Path,
    on_event,
    on_complete,
) -> None:
    worktree = Path(mission.worktree_path)
    prompt = build_mission_prompt(mission, goal, repo_root)
    log_path = log_dir / f"{mission.id}.log"
    mission.log_path = str(log_path)
    mission.status = MissionStatus.RUNNING
    mission.current_phase = MissionPhase.IMPLEMENTING
    mission.start_time = utc_now()
    on_event(mission, "Agent started", kind="start")

    def handle_line(line: str, payload: dict | None) -> None:
        mission.progress = line[:500]
        if payload:
            msg = payload.get("text") or payload.get("message") or payload.get("type")
            if isinstance(msg, str) and msg.strip():
                on_event(mission, msg.strip()[:300], kind="activity", data={"raw_type": payload.get("type")})
        elif line.strip():
            on_event(mission, line.strip()[:300], kind="activity")

    def handle_exit(code: int) -> None:
        mission.process_id = None
        if code != 0:
            mission.status = MissionStatus.FAILED
            mission.current_phase = MissionPhase.FAILED
            mission.error = f"Agent exited with code {code}"
            mission.end_time = utc_now()
            on_event(mission, mission.error, kind="error", data={"exit_code": code})
            on_complete(mission)
            return
        try:
            finalize_mission(
                mission,
                worktree,
                repo_root=repo_root,
                goal=goal,
                model=model,
                provider="cursor",
                cursor_api_key=cursor_api_key,
                log_dir=log_dir,
                on_event=on_event,
            )
        except Exception as exc:  # noqa: BLE001
            mission.status = MissionStatus.FAILED
            mission.error = str(exc)
            mission.end_time = utc_now()
            on_event(mission, mission.error, kind="error")
        on_complete(mission)

    proc = run_cursor_agent_async(
        worktree_path=worktree,
        prompt=prompt,
        model=model,
        log_path=log_path,
        on_line=handle_line,
        on_exit=handle_exit,
        api_key=cursor_api_key,
    )
    mission.process_id = proc.process.pid
