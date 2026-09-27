from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from control.integration import integrate_run
from control.llm_planner import plan_missions
from control.models import (
    AgentRole,
    ControlRun,
    Mission,
    MissionStatus,
    RunStatus,
)
from control.overlap import enforce_concurrency_safety
from control.planner import decompose_goal
from control.review_pipeline import _parse_review_json, review_and_fix_loop, run_final_verification


def test_plan_missions_heuristic(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SWIFY_MISSION_PLANNER", "heuristic")
    repo = Path(__file__).resolve().parents[2]
    plan = plan_missions(
        "Add a backend endpoint that returns the current Swify session state and add tests.",
        repo,
    )
    assert len(plan.missions) == 2
    assert plan.missions[1].dependencies == ["backend-impl"]


def test_overlap_adds_test_dependency():
    plan = decompose_goal("x session state endpoint y", Path("."))
    safe = enforce_concurrency_safety(plan)
    tests = next(m for m in safe.missions if m.id == "backend-tests")
    assert "backend-impl" in tests.dependencies


def test_parse_review_json():
    text = 'noise\n{"status": "approved", "issues": [], "summary": "ok"}\n'
    review = _parse_review_json(text)
    assert review.status == "approved"
    assert review.summary == "ok"


def _init_repo(repo: Path) -> None:
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "backend").mkdir(parents=True)
    (repo / "backend" / "README.md").write_text("backend\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True)


def test_integrate_two_missions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo)
    run_id = "run-merge"
    from worktrees.manager import branch_name, create_worktree, ensure_committed

    m1_wt = create_worktree(repo, run_id, "m1")
    (m1_wt / "backend" / "a.txt").write_text("a\n", encoding="utf-8")
    ensure_committed(m1_wt, "m1")

    m2_wt = create_worktree(repo, run_id, "m2")
    (m2_wt / "backend" / "b.txt").write_text("b\n", encoding="utf-8")
    ensure_committed(m2_wt, "m2")

    run = ControlRun(
        run_id=run_id,
        goal="test",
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
    monkeypatch.setenv("SWIFY_REVIEW_STUB", "approved")
    ok, msg = integrate_run(run, repo)
    assert ok, msg
    assert run.integration
    assert set(run.integration.merged_missions) == {"m1", "m2"}
    integration_wt = Path(run.integration_worktree)
    assert (integration_wt / "backend" / "a.txt").exists()
    assert (integration_wt / "backend" / "b.txt").exists()

    ok_review, _ = review_and_fix_loop(run, repo)
    assert ok_review
    from control.models import TestResult

    monkeypatch.setattr(
        "control.mission_runner.run_verification",
        lambda _wt, _cmd, **_: TestResult(
            command=_cmd,
            exit_code=0,
            passed=True,
            duration_seconds=0.1,
            tests_run=1,
            failures=0,
            stdout="1 passed",
        ),
    )
    verify = run_final_verification(run, integration_wt, repo)
    assert verify.passed
