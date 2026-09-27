from __future__ import annotations

from pathlib import Path
import pytest

from agents.fix_feedback import compose_fix_feedback
from agents.scope import evaluate_goal_scope
from agents.tester import DEFAULT_BACKEND_VERIFY_COMMAND, resolve_verify_commands
from agents.worker import implement_task
from config import load_config
from graph.builder import build_graph
from graph.context import OrchestratorContext
from graph.routing import route_after_scope
from llm.factory import create_llm_provider
from llm.stub import StubLLMProvider
from state.models import ReviewResult, RunConfig, Task, TaskStatus, VerifyResult
from state.schema import initial_state
from tools.git import GitTools
from tools.registry import build_registry


def test_frontend_goal_blocked():
    decision = evaluate_goal_scope("Build a desktop overlay prototype in apps/desktop")
    assert decision.allowed is False
    assert "apps" in (decision.blocker_message or "").lower() or "desktop" in (
        decision.blocker_message or ""
    ).lower()


def test_orchestrator_goal_blocked():
    decision = evaluate_goal_scope("Modify orchestrator/graph/builder.py for new nodes")
    assert decision.allowed is False
    assert "orchestrator" in (decision.blocker_message or "").lower()


def test_backend_goal_accepted():
    decision = evaluate_goal_scope("Add ScreenFrame schema to backend API")
    assert decision.allowed is True


def test_screenframe_goal_with_do_not_modify_orchestrator_allowed():
    goal = (
        "Implement the ScreenFrame pipeline for Swify backend. "
        "Do not modify orchestrator/, or repository root files."
    )
    assert evaluate_goal_scope(goal).allowed is True


def test_backend_goal_with_do_not_modify_apps_allowed():
    goal = "Add ScreenFrame ingest endpoint in backend/. Do not modify apps/."
    assert evaluate_goal_scope(goal).allowed is True


def test_implement_the_orchestrator_blocked():
    assert evaluate_goal_scope("Implement the orchestrator").allowed is False


def test_build_tauri_desktop_frontend_blocked():
    assert evaluate_goal_scope("Build the Tauri desktop frontend").allowed is False


def test_modify_apps_desktop_overlay_blocked():
    assert evaluate_goal_scope("Modify apps/desktop overlay").allowed is False


def test_scope_route_blocked_goes_to_summarize():
    state = initial_state("desktop overlay", RunConfig(repo_root=Path(".")))
    state["scope_blocked"] = True
    assert route_after_scope(state) == "summarize"


def test_apps_plan_rejected(tmp_path: Path):
    from pydantic import ValidationError

    (tmp_path / "apps" / "desktop").mkdir(parents=True)
    with pytest.raises(ValidationError, match="Protected"):
        Task(
            id="1",
            title="UI",
            description="Change desktop",
            related_paths=["apps/desktop/"],
        )


def test_scoped_git_diff_only_includes_paths(tmp_path: Path):
    repo = tmp_path
    (repo / "backend").mkdir()
    (repo / "apps" / "desktop").mkdir(parents=True)
    (repo / "backend" / "a.py").write_text("a\n", encoding="utf-8")
    (repo / "apps" / "desktop" / "b.ts").write_text("b\n", encoding="utf-8")
    import subprocess

    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    (repo / "backend" / "a.py").write_text("a2\n", encoding="utf-8")
    (repo / "apps" / "desktop" / "b.ts").write_text("b2\n", encoding="utf-8")
    git = GitTools(repo)
    scoped = git.diff(["backend/"])
    assert "backend/a.py" in scoped or "a.py" in scoped
    assert "apps/desktop" not in scoped


def test_verification_failure_in_fix_feedback():
    results = [
        VerifyResult(command="pytest", skipped=False, exit_code=1, stdout="FAILED", stderr="")
    ]
    text = compose_fix_feedback(verify_results=results)
    assert "Verification failures" in text
    assert "FAILED" in text


def test_review_failure_in_fix_feedback():
    review = ReviewResult(approved=False, summary="bad", issues=["missing tests"])
    text = compose_fix_feedback(review=review)
    assert "Review rejected" in text
    assert "missing tests" in text


def test_worker_receives_fix_feedback():
    llm = StubLLMProvider()
    task = Task(id="t1", title="t", description="d", related_paths=["backend/"])
    captured: list[str] = []

    def spy_complete(messages, schema, **kwargs):
        captured.append(messages[-1].content)
        return StubLLMProvider().complete_structured(messages, schema, **kwargs)

    llm.complete_structured = spy_complete  # type: ignore[method-assign]
    implement_task(
        llm,
        "goal",
        task,
        "repo",
        "files",
        fix_feedback="## Verification failures\nstdout:\nFAILED",
    )
    assert "fix_feedback" in captured[0]
    assert "FAILED" in captured[0]


def test_backend_default_verification_command():
    config = RunConfig(repo_root=Path("."), verify_commands=[])
    task = Task(id="1", title="t", description="d", related_paths=["backend/app"])
    assert resolve_verify_commands(config, task) == [DEFAULT_BACKEND_VERIFY_COMMAND]


def test_no_verify_when_not_backend_task():
    config = RunConfig(repo_root=Path("."), verify_commands=[])
    task = Task(id="1", title="t", description="d", related_paths=["docs/"])
    assert resolve_verify_commands(config, task) == []


def test_run_summary_in_graph(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    config = RunConfig(repo_root=tmp_path, verify_commands=[], llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    result = build_graph(ctx).invoke(initial_state("Update docs/STATUS for backend milestone", config))
    assert result.get("run_summary")
    assert result["run_summary"]["goal"]


def test_ollama_requires_explicit_model():
    config = RunConfig(repo_root=Path("."), llm_provider_name="ollama", ollama_model="")
    with pytest.raises(ValueError, match="ORCHESTRATOR_OLLAMA_MODEL"):
        create_llm_provider(config)


def test_config_default_ollama_model_empty(monkeypatch):
    monkeypatch.delenv("ORCHESTRATOR_OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("ORCHESTRATOR_LLM_PROVIDER", "stub")
    config = load_config()
    assert config.ollama_model == ""


def test_blocked_run_has_summary_not_failed_implement(tmp_path: Path):
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    ctx = OrchestratorContext(
        llm=StubLLMProvider(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    result = build_graph(ctx).invoke(
        initial_state("Create desktop overlay prototype", config)
    )
    assert result.get("scope_blocked") is True
    assert not result.get("implement_error")
    assert result.get("run_summary", {}).get("blockers")
