from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from control.mission_verification import (
    merge_test_results,
    parse_verification_json,
    run_mission_requirements_verification,
    verification_passed,
)
from control.models import (
    AgentRole,
    Mission,
    MissionVerificationVerdict,
    TestResult,
)


def test_parse_verification_json_pass():
    payload = {
        "requirements_checked": ["endpoint exists"],
        "requirements_satisfied": True,
        "missing_requirements": [],
        "implementation_issues": [],
        "tests_run": 5,
        "tests_passed": True,
        "tests_failed": 0,
        "regression_findings": [],
        "final_verdict": "PASS",
        "summary": "ok",
    }
    result = parse_verification_json(json.dumps(payload))
    assert result.final_verdict == MissionVerificationVerdict.PASS
    assert verification_passed(result)


def test_merge_test_results_fails_when_pytest_fails():
    verification = parse_verification_json(
        json.dumps(
            {
                "requirements_satisfied": True,
                "final_verdict": "PASS",
                "missing_requirements": [],
                "implementation_issues": [],
            }
        )
    )
    tests = TestResult(
        command="pytest",
        exit_code=1,
        passed=False,
        failures=2,
        tests_run=10,
        duration_seconds=1.0,
    )
    merged = merge_test_results(verification, tests)
    assert merged.final_verdict == MissionVerificationVerdict.FAIL
    assert merged.tests_passed is False


@patch("control.mission_verification.run_cursor_agent")
def test_verifier_agent_output_parsed(mock_agent, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SWIFY_MISSION_VERIFY_STUB", raising=False)
    mock_agent.return_value = (
        0,
        json.dumps(
            {
                "requirements_checked": ["a"],
                "requirements_satisfied": False,
                "missing_requirements": ["missing handler"],
                "implementation_issues": [],
                "final_verdict": "FAIL",
                "summary": "incomplete",
            }
        ),
    )
    mission = Mission(
        id="m1",
        title="T",
        description="Build endpoint",
        role=AgentRole.BACKEND_ENGINEER,
        acceptance_criteria="Returns session state",
    )
    result = run_mission_requirements_verification(
        mission,
        tmp_path,
        goal="goal",
        repo_root=tmp_path,
        model="auto",
        log_path=tmp_path / "v.log",
        cursor_api_key=None,
        attempt=1,
    )
    assert result.final_verdict == MissionVerificationVerdict.FAIL
    assert "missing handler" in result.missing_requirements[0]


def test_stub_pass_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("SWIFY_MISSION_VERIFY_STUB", "pass")
    mission = Mission(id="m", title="t", description="d", role=AgentRole.BACKEND_ENGINEER)
    result = run_mission_requirements_verification(
        mission,
        tmp_path,
        goal="g",
        repo_root=tmp_path,
        model="auto",
        log_path=tmp_path / "v.log",
        cursor_api_key=None,
        attempt=1,
    )
    assert verification_passed(result)
