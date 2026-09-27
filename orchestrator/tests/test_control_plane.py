from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from control.deps import ready_missions, validate_dependency_graph
from control.models import AgentRole, Mission, MissionStatus
from control.planner import decompose_goal, validate_plan
from control.policy import validate_mission_paths
from control.store import ControlStore
from ui.server import app
from worktrees.manager import branch_name, create_worktree, list_changed_files, remove_worktree


def test_decompose_session_state_goal():
    plan = decompose_goal(
        "Add a backend endpoint that returns the current Swify session state and add tests.",
        Path("."),
    )
    assert len(plan.missions) == 2
    assert plan.missions[0].id == "backend-impl"
    assert plan.missions[1].id == "backend-tests"


def test_dependency_ready_and_blocked():
    missions = [
        Mission(id="a", title="A", description="", role=AgentRole.BACKEND_ENGINEER, dependencies=[]),
        Mission(id="b", title="B", description="", role=AgentRole.BACKEND_ENGINEER, dependencies=["a"]),
    ]
    missions[1].status = MissionStatus.QUEUED
    ready = ready_missions(missions)
    assert len(ready) == 1 and ready[0].id == "a"
    missions[0].status = MissionStatus.COMPLETED
    ready = ready_missions(missions)
    assert any(m.id == "b" for m in ready)


def test_protected_path_violation():
    violations = validate_mission_paths({"orchestrator/cli.py"})
    assert violations


def test_worktree_create_and_remove(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess_init_git(repo)
    wt = create_worktree(repo, "run-test", "m1")
    assert wt.exists()
    assert branch_name("run-test", "m1") == "swify/run-test/m1"
    remove_worktree(repo, wt, force=True)


def subprocess_init_git(repo: Path) -> None:
    import subprocess

    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    (repo / "README.md").write_text("x\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True)


def test_api_create_run_mocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    store = ControlStore(tmp_path / "runs.json")

    def fake_start(goal, **kwargs):
        run = store.create_run(goal, max_concurrent=2, model="test-model", provider="cursor")
        run.status = __import__("control.models", fromlist=["RunStatus"]).RunStatus.COMPLETED
        store.update(run)
        return run

    monkeypatch.setattr("ui.server.CONTROLLER.start_run", fake_start)
    client = TestClient(app)
    res = client.post("/api/runs", json={"goal": "test goal", "max_concurrent_agents": 2})
    assert res.status_code == 200
    assert res.json()["run_id"].startswith("run-")


@patch("harness.cursor_agent.run_cursor_agent_async")
def test_mission_runner_mock_harness(mock_async, tmp_path: Path):
    from control.mission_runner import start_mission_agent
    from control.models import AgentRole, Mission, MissionPhase

    mission = Mission(
        id="m1",
        title="T",
        description="Do work",
        role=AgentRole.BACKEND_ENGINEER,
        worktree_path=str(tmp_path),
        branch="swify/run-x/m1",
        verification_command="true",
    )
    events: list[str] = []

    def on_event(m, msg, kind="info", data=None):
        events.append(msg)

    def on_complete(m):
        assert m.status in {MissionStatus.COMPLETED, MissionStatus.FAILED}

    class FakeProc:
        process = type("P", (), {"pid": 123})()

    def fake_async(**kwargs):
        kwargs["on_exit"](0)
        return FakeProc()

    mock_async.side_effect = fake_async
    start_mission_agent(
        mission,
        goal="goal",
        repo_root=tmp_path,
        model="m",
        cursor_api_key=None,
        log_dir=tmp_path / "logs",
        on_event=on_event,
        on_complete=on_complete,
    )
    assert events


def test_finalize_mission_verification_receives_repo_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Regression: finalize_mission referenced repo_root without a parameter (NameError)."""
    from control.mission_runner import finalize_mission
    from control.models import AgentRole, Mission

    repo_root = tmp_path / "repo"
    worktree = repo_root / "worktree"
    worktree.mkdir(parents=True)
    subprocess_init_git(worktree)
    (worktree / "backend").mkdir()
    pytest_bin = repo_root / "backend" / ".venv" / "bin" / "pytest"
    pytest_bin.parent.mkdir(parents=True)
    pytest_bin.write_text("#!/bin/sh\necho '1 passed'\nexit 0\n", encoding="utf-8")
    pytest_bin.chmod(0o755)

    mission = Mission(
        id="m-verify",
        title="Verify",
        description="run pytest",
        role=AgentRole.BACKEND_ENGINEER,
        worktree_path=str(worktree),
        branch="swify/run-x/m-verify",
        verification_command="cd backend && .venv/bin/pytest -q",
    )

    finalize_mission(
        mission,
        worktree,
        repo_root=repo_root,
        goal="goal",
        model="auto",
        provider="cursor",
        cursor_api_key=None,
        log_dir=repo_root / "logs",
        on_event=lambda *args, **kwargs: None,
    )
    assert mission.status == MissionStatus.COMPLETED
    assert mission.test_status is not None
    assert mission.test_status.passed
    assert str(pytest_bin) in mission.test_status.command
