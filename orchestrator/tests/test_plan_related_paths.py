"""Regression tests for planner related_paths validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from agents.plan_validation import format_planning_failure, validate_plan_tasks
from graph.builder import build_graph
from graph.context import OrchestratorContext
from state.models import PlanOutput, RunConfig, Task
from state.schema import get_tasks, initial_state
from tools.path_policy import assert_intentional_related_path, assert_writable_related_path
from tools.registry import build_registry


def _seed_backend(tmp_path: Path) -> Path:
    app = tmp_path / "backend" / "app"
    app.mkdir(parents=True)
    (app / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "docs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "STATUS.md").write_text("# status\n", encoding="utf-8")
    return tmp_path


OLLAMA_BAD_RELATED_PATHS = [
    "index.html",
    "backend/dist/assets/index.js",
    "backend/node_modules/react/dist/index.js",
]


def _ollama_style_bad_task() -> Task:
    return Task.model_construct(
        id="task-1",
        title="Backend change",
        description="Wire API using paths from build output.",
        acceptance_criteria="Tests pass.",
        related_paths=list(OLLAMA_BAD_RELATED_PATHS),
    )


def test_rejects_ollama_invalid_related_paths_bundle(tmp_path: Path):
    repo = _seed_backend(tmp_path)
    task = _ollama_style_bad_task()

    with pytest.raises(ValueError, match="repository-root|dist|node_modules"):
        validate_plan_tasks("Extend backend API", [task], repo)


def test_rejects_dist_and_node_modules_segments_under_backend(tmp_path: Path):
    with pytest.raises(ValueError, match="dist"):
        assert_writable_related_path("backend/dist/assets/index.js")

    with pytest.raises(ValueError, match="node_modules"):
        assert_writable_related_path("backend/node_modules/react/index.js")


def test_bare_index_html_rejected_at_task_validation():
    with pytest.raises(ValidationError, match="repository-root"):
        Task(
            id="t1",
            title="API",
            description="Use index",
            related_paths=["index.html"],
        )


def test_intentional_path_requires_existing_repo_path(tmp_path: Path):
    repo = _seed_backend(tmp_path)
    assert assert_intentional_related_path("backend/app/main.py", repo) == "backend/app/main.py"
    with pytest.raises(ValueError, match="existing repository path"):
        assert_intentional_related_path("backend/app/missing.py", repo)


class OllamaInvalidPathsLLM:
    def complete_structured(self, messages, schema, *, temperature=None):
        if schema is PlanOutput:
            return PlanOutput.model_construct(tasks=[_ollama_style_bad_task()])
        raise ValueError(f"unexpected schema {schema}")


def test_plan_node_returns_controlled_error_for_invalid_related_paths(tmp_path: Path):
    repo = _seed_backend(tmp_path)
    config = RunConfig(repo_root=repo, verify_commands=[], llm_provider_name="test")
    ctx = OrchestratorContext(
        llm=OllamaInvalidPathsLLM(),
        config=config,
        tools=build_registry(repo, []),
    )
    graph = build_graph(ctx)
    result = graph.invoke(initial_state("Extend backend API", config))

    assert result.get("error")
    assert "Planning failed" in "\n".join(result.get("audit_log") or [])
    assert get_tasks(result) == []


def test_format_planning_failure_from_validation_error():
    try:
        Task(
            id="t1",
            title="x",
            description="y",
            related_paths=["index.html"],
        )
    except ValidationError as exc:
        message = format_planning_failure(exc)
        assert "Invalid planner output" in message
    else:
        raise AssertionError("expected ValidationError")
