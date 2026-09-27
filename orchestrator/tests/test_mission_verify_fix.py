from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from control.deps import ready_missions
from control.models import AgentRole, Mission, MissionStatus
from control.models import TestResult as VerifyResult
from control.mission_runner import MAX_MISSION_VERIFY_FIX_ATTEMPTS, finalize_mission


def _passing_result(command: str = "true") -> VerifyResult:
    return VerifyResult(
        command=command,
        exit_code=0,
        stdout="1 passed",
        stderr="",
        duration_seconds=0.01,
        passed=True,
        tests_run=1,
        failures=0,
    )


def _failing_result(command: str = "pytest") -> VerifyResult:
    return VerifyResult(
        command=command,
        exit_code=1,
        stdout="FAILED test_x",
        stderr="",
        duration_seconds=0.01,
        passed=False,
        failures=1,
    )


def _init_git(path: Path) -> None:
    import subprocess

    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True)
    (path / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True)


@patch("control.mission_runner.run_cursor_agent")
@patch("control.mission_runner.run_verification")
def test_verification_failure_dispatches_fix_agent(mock_verify, mock_fix_agent, tmp_path: Path):
    worktree = tmp_path / "wt"
    worktree.mkdir()
    _init_git(worktree)
    mock_verify.side_effect = [_failing_result(), _passing_result()]
    mock_fix_agent.return_value = (0, "fixed")

    mission = Mission(
        id="m1",
        title="T",
        description="obj",
        role=AgentRole.BACKEND_ENGINEER,
        verification_command="cd backend && pytest -q",
    )
    finalize_mission(
        mission,
        worktree,
        repo_root=tmp_path,
        goal="goal",
        model="auto",
        provider="cursor",
        cursor_api_key=None,
        log_dir=tmp_path / "logs",
        on_event=lambda *a, **k: None,
    )
    assert mock_fix_agent.call_count == 1
    prompt = mock_fix_agent.call_args.kwargs["prompt"]
    assert "FAILED test_x" in prompt
    assert mission.status == MissionStatus.COMPLETED
    assert mission.verify_fix_attempts == 1


@patch("control.mission_runner.run_cursor_agent")
@patch("control.mission_runner.run_verification")
def test_fix_succeeds_mission_completed(mock_verify, mock_fix_agent, tmp_path: Path):
    worktree = tmp_path / "wt"
    worktree.mkdir()
    _init_git(worktree)
    mock_verify.side_effect = [_failing_result(), _passing_result()]
    mock_fix_agent.return_value = (0, "")

    mission = Mission(
        id="m1",
        title="T",
        description="obj",
        role=AgentRole.BACKEND_ENGINEER,
        verification_command="pytest -q",
    )
    finalize_mission(
        mission,
        worktree,
        repo_root=tmp_path,
        goal="goal",
        model="auto",
        provider="cursor",
        cursor_api_key=None,
        log_dir=tmp_path / "logs",
        on_event=lambda *a, **k: None,
    )
    assert mission.status == MissionStatus.COMPLETED
    assert mock_verify.call_count == 2


@patch("control.mission_runner.run_cursor_agent")
@patch("control.mission_runner.run_verification")
def test_repeated_failure_marks_failed_after_budget(mock_verify, mock_fix_agent, tmp_path: Path):
    worktree = tmp_path / "wt"
    worktree.mkdir()
    _init_git(worktree)
    mock_verify.side_effect = [_failing_result()] * (MAX_MISSION_VERIFY_FIX_ATTEMPTS + 1)
    mock_fix_agent.return_value = (0, "")

    mission = Mission(
        id="m1",
        title="T",
        description="obj",
        role=AgentRole.BACKEND_ENGINEER,
        verification_command="pytest -q",
    )
    finalize_mission(
        mission,
        worktree,
        repo_root=tmp_path,
        goal="goal",
        model="auto",
        provider="cursor",
        cursor_api_key=None,
        log_dir=tmp_path / "logs",
        on_event=lambda *a, **k: None,
    )
    assert mock_fix_agent.call_count == MAX_MISSION_VERIFY_FIX_ATTEMPTS
    assert mission.status == MissionStatus.FAILED
    assert "Mission verification failed after" in (mission.error or "")
    assert mission.test_status is not None
    assert mission.test_status.exit_code == 1


@patch("control.mission_runner.run_cursor_agent")
@patch("control.mission_runner.run_verification")
@patch("control.mission_runner.run_mission_requirements_verification")
def test_requirements_verification_fail_triggers_fix(
    mock_req_verify, mock_verify, mock_fix_agent, tmp_path: Path
):
    from control.models import MissionVerificationResult, MissionVerificationVerdict

    worktree = tmp_path / "wt"
    worktree.mkdir()
    _init_git(worktree)
    mock_verify.return_value = _passing_result()
    fail = MissionVerificationResult(
        requirements_satisfied=False,
        missing_requirements=["no endpoint"],
        final_verdict=MissionVerificationVerdict.FAIL,
    )
    ok = MissionVerificationResult(
        requirements_satisfied=True,
        final_verdict=MissionVerificationVerdict.PASS,
    )
    mock_req_verify.side_effect = [fail, ok]
    mock_fix_agent.return_value = (0, "fixed")

    mission = Mission(
        id="m1",
        title="T",
        description="obj",
        role=AgentRole.BACKEND_ENGINEER,
        verification_command="pytest -q",
    )
    finalize_mission(
        mission,
        worktree,
        repo_root=tmp_path,
        goal="goal",
        model="auto",
        provider="cursor",
        cursor_api_key=None,
        log_dir=tmp_path / "logs",
        on_event=lambda *a, **k: None,
    )
    assert mock_fix_agent.call_count == 1
    assert "no endpoint" in mock_fix_agent.call_args.kwargs["prompt"]
    assert mission.status == MissionStatus.COMPLETED
    assert mission.verification_result is not None
    assert mission.verification_result.final_verdict == MissionVerificationVerdict.PASS


def test_dependent_mission_blocked_until_parent_completed():
    missions = [
        Mission(
            id="parent",
            title="P",
            description="",
            role=AgentRole.BACKEND_ENGINEER,
            status=MissionStatus.FIXING,
        ),
        Mission(
            id="child",
            title="C",
            description="",
            role=AgentRole.TEST_ENGINEER,
            status=MissionStatus.QUEUED,
            dependencies=["parent"],
        ),
    ]
    ready = ready_missions(missions)
    assert ready == []
    assert missions[1].status == MissionStatus.BLOCKED

    missions[0].status = MissionStatus.COMPLETED
    ready = ready_missions(missions)
    assert any(m.id == "child" for m in ready)
