from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from control.deps import ready_missions
from control.integration import integrate_run
from control.models import (
    AgentRole,
    ControlRun,
    Mission,
    MissionPlan,
    MissionPlanItem,
    MissionStatus,
    RunStatus,
)
from control.overlap import enforce_concurrency_safety, mission_paths_overlap
from control.planner import decompose_goal
from control.controller import RunController
from control.store import ControlStore
from worktrees.manager import branch_name, create_worktree, ensure_committed, worktree_dir


def test_session_state_plan_no_parallel_tests_tree_overlap():
    repo = Path(__file__).resolve().parents[2]
    plan = decompose_goal(
        "Add a backend endpoint that returns the current Swify session state and add tests.",
        repo,
    )
    safe = enforce_concurrency_safety(plan)
    impl = next(m for m in safe.missions if m.id == "backend-impl")
    tests = next(m for m in safe.missions if m.id == "backend-tests")
    assert "backend/tests/" not in impl.allowed_paths
    assert "backend-impl" in tests.dependencies
    assert not mission_paths_overlap(impl, tests) or _pair_dep(impl, tests)


def _pair_dep(a: MissionPlanItem, b: MissionPlanItem) -> bool:
    return b.id in a.dependencies or a.id in b.dependencies


def test_two_missions_same_test_file_get_serialized():
    plan = MissionPlan(
        missions=[
            MissionPlanItem(
                id="backend-impl",
                title="Impl",
                objective="impl",
                role=AgentRole.BACKEND_ENGINEER,
                allowed_paths=["backend/tests/test_session_state.py"],
            ),
            MissionPlanItem(
                id="backend-tests",
                title="Tests",
                objective="tests",
                role=AgentRole.TEST_ENGINEER,
                allowed_paths=["backend/tests/test_session_state.py"],
            ),
        ]
    )
    safe = enforce_concurrency_safety(plan)
    tests = next(m for m in safe.missions if m.id == "backend-tests")
    assert "backend-impl" in tests.dependencies


def test_non_overlapping_missions_stay_parallel_ready():
    missions = [
        Mission(id="a", title="A", description="", role=AgentRole.BACKEND_ENGINEER, dependencies=[]),
        Mission(id="b", title="B", description="", role=AgentRole.AI_ENGINEER, dependencies=[]),
    ]
    ready = ready_missions(missions)
    assert {m.id for m in ready} == {"a", "b"}


def _init_repo(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "backend").mkdir(parents=True)
    (repo / "backend" / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True)


@patch("control.mission_runner.run_verification")
@patch("control.integration.run_cursor_agent")
@patch("worktrees.manager.add_worktree_existing_branch")
def test_merge_conflict_uses_existing_integration_worktree(
    mock_add_wt, mock_agent, mock_verify, tmp_path: Path
):
    mock_add_wt.side_effect = AssertionError("must not create duplicate integration worktree")

    def resolve_conflict(**kwargs):
        wt = Path(kwargs["worktree_path"])
        shared = wt / "backend" / "shared.txt"
        shared.write_text("resolved\n", encoding="utf-8")
        subprocess.run(["git", "add", "backend/shared.txt"], cwd=wt, check=True)
        return 0, "fixed"

    mock_agent.side_effect = resolve_conflict
    mock_verify.return_value = type(
        "T",
        (),
        {
            "passed": True,
            "exit_code": 0,
            "command": "pytest",
            "stdout": "",
            "stderr": "",
            "duration_seconds": 0.1,
            "tests_run": 1,
            "failures": 0,
            "env_mismatch": False,
        },
    )()

    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    run_id = "run-int"

    m1_wt = create_worktree(repo, run_id, "m1")
    f1 = m1_wt / "backend" / "shared.txt"
    f1.write_text("from m1\n", encoding="utf-8")
    ensure_committed(m1_wt, "m1")

    m2_wt = create_worktree(repo, run_id, "m2")
    f2 = m2_wt / "backend" / "shared.txt"
    f2.write_text("from m2\n", encoding="utf-8")
    ensure_committed(m2_wt, "m2")

    run = ControlRun(
        run_id=run_id,
        goal="integrate",
        status=RunStatus.RUNNING,
        missions=[
            Mission(
                id="m1",
                title="M1",
                description="",
                role=AgentRole.BACKEND_ENGINEER,
                status=MissionStatus.COMPLETED,
                branch=branch_name(run_id, "m1"),
                worktree_path=str(m1_wt),
            ),
            Mission(
                id="m2",
                title="M2",
                description="",
                role=AgentRole.BACKEND_ENGINEER,
                status=MissionStatus.COMPLETED,
                branch=branch_name(run_id, "m2"),
                worktree_path=str(m2_wt),
                dependencies=["m1"],
            ),
        ],
    )

    ok, msg = integrate_run(run, repo)
    assert ok, msg
    assert mock_agent.called
    assert mock_agent.call_args.kwargs["worktree_path"] == worktree_dir(repo, run_id, "integration")
    assert not worktree_dir(repo, run_id, "integration-fix").exists()


@patch("control.mission_runner.run_verification")
@patch("control.integration.run_cursor_agent")
def test_integration_fix_failure_marks_run_failed(mock_agent, mock_verify, tmp_path: Path):
    mock_agent.return_value = (1, "failed")
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    run_id = "run-fail"
    m1_wt = create_worktree(repo, run_id, "m1")
    f1 = m1_wt / "backend" / "shared.txt"
    f1.write_text("from m1\n", encoding="utf-8")
    ensure_committed(m1_wt, "m1")
    m2_wt = create_worktree(repo, run_id, "m2")
    f2 = m2_wt / "backend" / "shared.txt"
    f2.write_text("from m2\n", encoding="utf-8")
    ensure_committed(m2_wt, "m2")
    run = ControlRun(
        run_id=run_id,
        goal="g",
        missions=[
            Mission(
                id="m1",
                title="M1",
                description="",
                role=AgentRole.BACKEND_ENGINEER,
                status=MissionStatus.COMPLETED,
                branch=branch_name(run_id, "m1"),
                worktree_path=str(m1_wt),
            ),
            Mission(
                id="m2",
                title="M2",
                description="",
                role=AgentRole.BACKEND_ENGINEER,
                status=MissionStatus.COMPLETED,
                branch=branch_name(run_id, "m2"),
                worktree_path=str(m2_wt),
                dependencies=["m1"],
            ),
        ],
    )
    ok, err = integrate_run(run, repo)
    assert not ok
    assert run.status == RunStatus.FAILED
    assert "Integration fix agent failed" in (err or "")


def test_integration_exception_marks_run_failed(tmp_path: Path):
    from control.models import MissionVerificationResult, MissionVerificationVerdict, TestResult

    store = ControlStore(tmp_path / "runs.json")
    controller = RunController(store)
    run = store.create_run("goal", max_concurrent=1, model="auto", provider="cursor")
    run.missions = [
        Mission(
            id="m1",
            title="M1",
            description="",
            role=AgentRole.BACKEND_ENGINEER,
            status=MissionStatus.COMPLETED,
            worktree_path=str(tmp_path),
            verification_result=MissionVerificationResult(
                requirements_satisfied=True,
                final_verdict=MissionVerificationVerdict.PASS,
            ),
            test_status=TestResult(
                command="true",
                exit_code=0,
                passed=True,
                duration_seconds=0.01,
            ),
        )
    ]
    store.update(run)

    with patch("control.controller.integrate_run", side_effect=RuntimeError("boom")):
        controller._integrate(run.run_id, tmp_path)

    failed = store.get(run.run_id)
    assert failed is not None
    assert failed.status == RunStatus.FAILED
    assert any("boom" in e for e in failed.errors)
    assert failed.ended_at is not None
