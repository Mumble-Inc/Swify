from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from control.completion_gates import assert_mission_completable, assert_run_completable
from control.models import (
    AgentRole,
    ControlRun,
    FinalReviewResult,
    IntegrationState,
    Mission,
    MissionStatus,
    MissionVerificationResult,
    MissionVerificationVerdict,
    RunStatus,
    TestResult,
)
from control.pytest_outcome import parse_pytest_summary, validate_pytest_result
from control.runtime_stubs import agent_stubs_allowed, review_stub_enabled
from control.planner import decompose_goal


def test_parse_pytest_summary_counts():
    stdout = "======================== 12 passed in 0.42s ========================"
    total, failures = parse_pytest_summary(stdout, "")
    assert total == 12
    assert failures == 0


def test_validate_pytest_rejects_pass_without_counts():
    result = TestResult(
        command="cd backend && pytest -q",
        exit_code=0,
        passed=True,
        stdout="ok",
        stderr="",
        duration_seconds=0.1,
        tests_run=None,
    )
    checked = validate_pytest_result(result, require_counts=True)
    assert checked.passed is False
    assert "SWIFY_VERIFY" in checked.stderr


def test_review_stub_requires_allow_flag(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("control.runtime_stubs.agent_stubs_allowed", lambda: False)
    monkeypatch.setenv("SWIFY_REVIEW_STUB", "approved")
    assert review_stub_enabled() is False


def test_planner_splits_impl_and_tests_for_backend_goal(tmp_path: Path):
    goal = (
        "Add a backend endpoint that returns the current Swify session state and add tests."
    )
    plan = decompose_goal(goal, tmp_path)
    assert len(plan.missions) == 2
    assert plan.missions[1].dependencies == ["backend-impl"]


def test_mission_complete_requires_verification_result(tmp_path: Path):
    mission = Mission(
        id="m",
        title="t",
        description="d",
        role=AgentRole.BACKEND_ENGINEER,
        status=MissionStatus.COMPLETED,
        verification_command="cd backend && pytest -q",
        test_status=TestResult(
            command="pytest",
            exit_code=0,
            passed=True,
            tests_run=3,
            failures=0,
            duration_seconds=0.1,
        ),
    )
    wt = tmp_path / "wt"
    wt.mkdir()
    with pytest.raises(ValueError, match="verification_result"):
        assert_mission_completable(mission, wt)


def test_run_complete_requires_mission_verification():
    run = ControlRun(
        run_id="run-x",
        goal="g",
        status=RunStatus.FINAL_TEST,
        missions=[
            Mission(
                id="m1",
                title="t",
                description="d",
                role=AgentRole.BACKEND_ENGINEER,
                status=MissionStatus.COMPLETED,
            )
        ],
        integration=IntegrationState(branch="b", worktree_path="/tmp", merged_missions=["m1"]),
        final_review=FinalReviewResult(status="approved", summary="ok"),
    )
    final = TestResult(
        command="pytest",
        exit_code=0,
        passed=True,
        tests_run=5,
        failures=0,
        duration_seconds=1.0,
    )
    with pytest.raises(ValueError, match="verification_result"):
        assert_run_completable(run, final)
