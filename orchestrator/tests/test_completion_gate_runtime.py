from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from control.completion_gates import enforce_persisted_run_state
from control.models import (
    AgentRole,
    ControlRun,
    FinalReviewResult,
    IntegrationState,
    Mission,
    MissionStatus,
    RunStatus,
    TestResult,
)
from control.runtime_stubs import STUB_REVIEW_SUMMARY, agent_stubs_allowed, review_stub_enabled
from control.store import ControlStore
from control.pytest_outcome import effective_pytest_passed


def test_store_demotes_completed_mission_without_verification(tmp_path: Path):
    store = ControlStore(tmp_path / "runs.json")
    run = store.create_run("g", max_concurrent=1, model="auto", provider="cursor")
    mission = Mission(
        id="m1",
        title="T",
        description="d",
        role=AgentRole.BACKEND_ENGINEER,
        status=MissionStatus.COMPLETED,
        worktree_path=str(tmp_path),
        verification_command="cd backend && pytest -q",
        test_status=TestResult(
            command="pytest",
            exit_code=0,
            passed=True,
            tests_run=3,
            failures=0,
            duration_seconds=0.1,
            stdout="3 passed",
        ),
    )
    run.missions = [mission]
    store.update(run)
    assert mission.status == MissionStatus.FAILED
    assert "verification_result" in (mission.error or "")


def test_stub_review_rejected_for_real_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.delenv("SWIFY_ALLOW_AGENT_STUBS", raising=False)
    monkeypatch.setenv("SWIFY_REVIEW_STUB", "approved")
    assert agent_stubs_allowed() is False
    assert review_stub_enabled() is False

    run = ControlRun(
        run_id="run-x",
        goal="g",
        missions=[],
        integration=IntegrationState(branch="b", worktree_path=str(tmp_path), merged_missions=["m1"]),
        final_review=FinalReviewResult(status="approved", summary=STUB_REVIEW_SUMMARY),
        final_verification=TestResult(
            command="cd backend && pytest -q",
            exit_code=0,
            passed=True,
            tests_run=2,
            failures=0,
            duration_seconds=0.1,
            stdout="2 passed",
        ),
    )
    run.missions = [
        Mission(
            id="m1",
            title="t",
            description="d",
            role=AgentRole.BACKEND_ENGINEER,
            status=MissionStatus.COMPLETED,
            worktree_path=str(tmp_path),
            verification_command="pytest -q",
            test_status=TestResult(
                command="pytest",
                exit_code=0,
                passed=True,
                tests_run=1,
                failures=0,
                duration_seconds=0.1,
            ),
            verification_result=__import__(
                "control.models",
                fromlist=["MissionVerificationResult", "MissionVerificationVerdict"],
            ).MissionVerificationResult(
                requirements_satisfied=True,
                final_verdict=__import__(
                    "control.models", fromlist=["MissionVerificationVerdict"]
                ).MissionVerificationVerdict.PASS,
            ),
        )
    ]
    run.status = RunStatus.COMPLETED
    enforce_persisted_run_state(run)
    assert run.status == RunStatus.FAILED
    assert any("Stub review" in e for e in run.errors)


def test_pytest_without_counts_not_effective_pass():
    result = TestResult(
        command="cd backend && pytest -q",
        exit_code=0,
        passed=True,
        stdout="",
        stderr="",
        duration_seconds=0.1,
        tests_run=None,
    )
    assert effective_pytest_passed(result) is False


def test_store_demotes_run_completed_with_invalid_final_test(tmp_path: Path):
    from control.models import MissionVerificationResult, MissionVerificationVerdict

    run = ControlRun(
        run_id="run-x",
        goal="g",
        status=RunStatus.COMPLETED,
        missions=[
            Mission(
                id="m1",
                title="t",
                description="d",
                role=AgentRole.BACKEND_ENGINEER,
                status=MissionStatus.COMPLETED,
                worktree_path=str(tmp_path),
                verification_command="pytest -q",
                test_status=TestResult(
                    command="pytest",
                    exit_code=0,
                    passed=True,
                    tests_run=1,
                    failures=0,
                    duration_seconds=0.1,
                ),
                verification_result=MissionVerificationResult(
                    requirements_satisfied=True,
                    final_verdict=MissionVerificationVerdict.PASS,
                ),
            )
        ],
        integration=IntegrationState(
            branch="int",
            worktree_path=str(tmp_path),
            merged_missions=["m1"],
        ),
        final_review=FinalReviewResult(status="approved", summary="Real review ok"),
        final_verification=TestResult(
            command="cd backend && pytest -q",
            exit_code=0,
            passed=True,
            tests_run=None,
            failures=None,
            duration_seconds=0.6,
            stdout="",
        ),
    )
    enforce_persisted_run_state(run)
    assert run.status == RunStatus.FAILED
    assert any("pytest" in e.lower() or "final" in e.lower() for e in run.errors)


@patch("control.mission_verification.run_cursor_agent")
def test_real_verification_agent_persisted_before_complete(mock_agent, tmp_path: Path, monkeypatch):
    monkeypatch.delenv("SWIFY_ALLOW_AGENT_STUBS", raising=False)
    monkeypatch.delenv("SWIFY_MISSION_VERIFY_STUB", raising=False)
    import json

    from control.mission_runner import finalize_mission
    from control.models import MissionVerificationVerdict

    mock_agent.return_value = (
        0,
        json.dumps(
            {
                "requirements_checked": ["req"],
                "requirements_satisfied": True,
                "missing_requirements": [],
                "implementation_issues": [],
                "final_verdict": "PASS",
                "summary": "ok",
            }
        ),
    )
    worktree = tmp_path / "wt"
    worktree.mkdir()
    import subprocess

    subprocess.run(["git", "init"], cwd=worktree, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=worktree, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=worktree, check=True)
    (worktree / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=worktree, check=True)
    subprocess.run(["git", "commit", "-m", "i"], cwd=worktree, check=True)

    (worktree / "backend").mkdir()
    (worktree / "backend" / "app.py").write_text("x=1\n", encoding="utf-8")
    subprocess.run(["git", "add", "backend"], cwd=worktree, check=True)
    subprocess.run(["git", "commit", "-m", "backend"], cwd=worktree, check=True)

    mission = Mission(
        id="m1",
        title="T",
        description="obj",
        role=AgentRole.BACKEND_ENGINEER,
        verification_command="cd backend && pytest -q",
    )

    with patch("control.mission_runner.run_verification") as mock_verify:
        mock_verify.return_value = TestResult(
            command="cd backend && pytest -q",
            exit_code=0,
            passed=True,
            tests_run=3,
            failures=0,
            duration_seconds=0.01,
            stdout="3 passed in 0.01s",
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

    assert mock_agent.called
    assert mission.verification_result is not None
    assert mission.verification_result.final_verdict == MissionVerificationVerdict.PASS
    assert mission.status == MissionStatus.COMPLETED
