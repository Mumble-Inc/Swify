from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from cli import main as cli_main
from graph.builder import build_graph
from graph.context import OrchestratorContext
from graph.routing import route_after_implement
from llm.protocol import Message
from llm.stub import StubLLMProvider
from state.models import FileEdit, ImplementOutput, RunConfig, Task, TaskStatus
from state.schema import get_tasks, initial_state, set_tasks
from tools.base import ToolError, WorkspaceSandbox
from tools.registry import build_registry


class InvalidEditLLM(StubLLMProvider):
    """Returns a file edit that fails sandbox validation."""

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
    ) -> BaseModel:
        if schema is ImplementOutput:
            return ImplementOutput(
                file_edits=[FileEdit(path="../escape.md", content="invalid\n")]
            )
        return super().complete_structured(messages, schema, temperature=temperature)


def test_validate_rejects_protected_apps_path(tmp_path: Path):
    sandbox = WorkspaceSandbox(tmp_path)
    with pytest.raises(ToolError, match="Protected"):
        sandbox.validate_file_edit_path("apps/desktop/foo.md")


def test_validate_rejects_path_traversal(tmp_path: Path):
    sandbox = WorkspaceSandbox(tmp_path)
    with pytest.raises(ToolError, match="traversal"):
        sandbox.validate_file_edit_path("../escape.txt")


def test_graph_records_failed_task_after_invalid_edit(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    for doc in ("AGENTS.md", "docs/STATUS.md", "docs/ARCHITECTURE.md", "docs/DECISIONS.md"):
        path = tmp_path / doc
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("doc\n", encoding="utf-8")
    (tmp_path / "backend").mkdir(parents=True)

    config = RunConfig(
        repo_root=tmp_path,
        max_attempts=1,
        verify_commands=[],
        llm_provider_name="stub",
    )
    llm = InvalidEditLLM()
    ctx = OrchestratorContext(
        llm=llm,
        config=config,
        tools=build_registry(tmp_path, []),
    )
    graph = build_graph(ctx)
    result = graph.invoke(initial_state("Extend backend API", config))

    tasks = get_tasks(result)
    assert len(tasks) == 1
    assert tasks[0].status == TaskStatus.FAILED
    assert result.get("implement_error")
    audit = "\n".join(result.get("audit_log") or [])
    assert "Implement task" in audit
    assert "failed" in audit


def test_route_after_implement_retries_when_attempts_remain():
    config = RunConfig(repo_root=Path("/tmp/repo"), max_attempts=3)
    task = Task(
        id="t1",
        title="t",
        description="d",
        related_paths=["backend/"],
        status=TaskStatus.IN_PROGRESS,
        attempts=1,
    )
    state = {
        "run_config": config.model_dump(mode="json"),
        "tasks": set_tasks([task]),
        "current_task_id": "t1",
        "implement_error": "Path is an existing directory",
    }
    assert route_after_implement(state) == "retry"


def test_cli_does_not_crash_on_implement_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    (tmp_path / "docs").mkdir()
    for doc in ("AGENTS.md", "docs/STATUS.md", "docs/ARCHITECTURE.md", "docs/DECISIONS.md"):
        path = tmp_path / doc
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("doc\n", encoding="utf-8")
    (tmp_path / "backend").mkdir(parents=True)

    config = RunConfig(
        repo_root=tmp_path,
        max_attempts=1,
        verify_commands=[],
        llm_provider_name="stub",
    )
    llm = InvalidEditLLM()

    monkeypatch.setattr("cli.load_config", lambda: config)
    monkeypatch.setattr("runner.create_llm_provider", lambda _cfg, **_kw: llm)

    exit_code = cli_main(["--dry-run", "Extend backend API"])
    assert exit_code == 0
