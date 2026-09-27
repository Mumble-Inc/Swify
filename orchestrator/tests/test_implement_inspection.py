from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from agents.edit_validation import validate_implement_file_edits
from agents.implement_inspection import gather_implement_inspection
from agents.worker import implement_task
from graph.context import OrchestratorContext
from graph.nodes import make_implement_node
from llm.protocol import Message
from llm.stub import StubLLMProvider
from state.models import FileEdit, RunConfig, Task, TaskStatus
from state.schema import initial_state, set_tasks
from tools.base import WorkspaceSandbox
from tools.filesystem import FilesystemTools
from tools.registry import build_registry


class RecordingLLM(StubLLMProvider):
    last_messages: list[Message] = []

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
    ) -> BaseModel:
        RecordingLLM.last_messages = messages
        return super().complete_structured(messages, schema, temperature=temperature)


def _backend_sources(tmp_path: Path) -> FilesystemTools:
    app = tmp_path / "backend" / "app"
    app.mkdir(parents=True)
    (app / "service.py").write_text("class S: pass\n", encoding="utf-8")
    (app / "main.py").write_text("from service import S\n", encoding="utf-8")
    return FilesystemTools(WorkspaceSandbox(tmp_path))


def test_gather_reads_explicit_related_files(tmp_path: Path):
    fs = _backend_sources(tmp_path)
    task = Task(
        id="t1",
        title="Service update",
        description="Extend backend/app/service.py.",
        related_paths=[
            "backend/app/service.py",
            "backend/app/main.py",
        ],
    )
    inspection = gather_implement_inspection(fs, tmp_path, task, "Extend backend service")

    assert "backend/app/service.py" in inspection.inspected_paths
    assert "class S" in inspection.context


def test_validate_rejects_overwrite_without_inspection(tmp_path: Path):
    _backend_sources(tmp_path)
    edits = [
        FileEdit(
            path="backend/app/service.py",
            content="class S: ...\n",
        )
    ]
    with pytest.raises(ValueError, match="read before overwrite"):
        validate_implement_file_edits(
            edits,
            tmp_path,
            "Extend backend",
            inspected_paths=frozenset(),
        )


def test_validate_allows_overwrite_when_file_was_inspected(tmp_path: Path):
    _backend_sources(tmp_path)
    edits = [
        FileEdit(
            path="backend/app/service.py",
            content="class S: pass\n# updated\n",
        )
    ]
    validate_implement_file_edits(
        edits,
        tmp_path,
        "Extend backend",
        inspected_paths=frozenset({"backend/app/service.py"}),
    )


class OverwriteServiceLLM(StubLLMProvider):
    def complete_structured(self, messages, schema, *, temperature=None):
        from state.models import ImplementOutput

        if schema.__name__ == "ImplementOutput":
            return ImplementOutput(
                file_edits=[
                    FileEdit(
                        path="backend/app/service.py",
                        content="class S: pass\n",
                    )
                ]
            )
        return super().complete_structured(messages, schema, temperature=temperature)


def test_implement_node_blocks_uninspected_overwrite(tmp_path: Path):
    _backend_sources(tmp_path)
    config = RunConfig(
        repo_root=tmp_path,
        preview=True,
        llm_provider_name="test",
        max_attempts=1,
    )
    ctx = OrchestratorContext(
        llm=OverwriteServiceLLM(),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    task = Task(
        id="task-1",
        title="Service",
        description="Change service.py",
        related_paths=["backend/other/"],
        status=TaskStatus.IN_PROGRESS,
    )
    state = initial_state("Extend backend API", config)
    state["tasks"] = set_tasks([task])
    state["current_task_id"] = task.id

    result = make_implement_node(ctx)(state)
    assert result.get("implement_error")
    assert "read before overwrite" in (result.get("implement_error") or "").lower()
