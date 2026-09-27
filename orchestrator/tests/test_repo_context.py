from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from agents.plan_validation import validate_plan_tasks
from agents.repo_context import (
    DOCUMENTATION_FILES,
    build_planning_context,
    build_repository_context,
    build_repository_inventory,
    gather_existing_files_context,
    inspect_backend_structure,
    inspect_related_paths,
)
from agents.worker import implement_task, plan_tasks
from llm.protocol import Message
from llm.stub import StubLLMProvider
from state.models import FileEdit, Task, TaskStatus
from tools.base import WorkspaceSandbox
from tools.filesystem import FilesystemTools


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


def _seed_swify_docs(tmp_path: Path) -> FilesystemTools:
    for relative in DOCUMENTATION_FILES:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"content for {relative}\n", encoding="utf-8")
    backend = tmp_path / "backend"
    backend.mkdir()
    (backend / "README.md").write_text("# backend\n", encoding="utf-8")
    app = backend / "app"
    app.mkdir()
    (app / "main.py").write_text("print('ok')\n", encoding="utf-8")
    return FilesystemTools(WorkspaceSandbox(tmp_path))


def test_build_repository_context_includes_docs_and_tree(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    context = build_repository_context(fs, tmp_path)

    assert "**existing** monorepo" in context
    assert "## AGENTS.md" in context
    assert "content for docs/STATUS.md" in context
    assert "## Directory tree" in context


def test_planning_context_includes_backend_readme(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    planning = build_planning_context(fs, tmp_path, "Add ScreenFrame to backend API")
    assert "backend/README.md" in planning
    assert "backend inspection" in planning


def test_repository_inventory_reports_backend(tmp_path: Path):
    _seed_swify_docs(tmp_path)
    inventory = build_repository_inventory(tmp_path)
    assert "backend/" in inventory


def test_plan_tasks_receives_inventory_and_planning_instructions(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    llm = RecordingLLM()
    plan_tasks(
        llm,
        "Extend backend verify endpoint",
        build_planning_context(fs, tmp_path, "Extend backend verify endpoint"),
    )

    user_message = RecordingLLM.last_messages[-1].content
    assert "Repository inventory" in user_message
    assert "backend/" in user_message
    assert "Planning instructions" in user_message


def test_stub_plan_targets_backend(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    llm = StubLLMProvider()
    plan = plan_tasks(
        llm,
        "Extend backend verify endpoint",
        build_planning_context(fs, tmp_path, "Extend backend verify endpoint"),
    )
    assert plan.tasks[0].related_paths
    assert any(path.startswith("backend") for path in plan.tasks[0].related_paths)


def test_validate_plan_rejects_documentation_only_tasks_for_backend_goal(tmp_path: Path):
    _seed_swify_docs(tmp_path)
    doc_task = Task(
        id="task-docs",
        title="Update STATUS.md",
        description="Refresh docs/STATUS.md",
        related_paths=["docs/STATUS.md"],
    )
    with pytest.raises(ValueError, match="documentation-only"):
        validate_plan_tasks("Extend backend verify endpoint", [doc_task], tmp_path)


def test_inspect_related_paths_lists_backend_directory(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    inspected = inspect_related_paths(fs, tmp_path, ["backend/"])
    assert "### Directory: backend/" in inspected


def test_implement_task_includes_inspected_related_paths(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    task = Task(
        id="t1",
        title="Add schema",
        description="Add pydantic model under backend.",
        related_paths=["backend/app/main.py", "docs/STATUS.md"],
        status=TaskStatus.IN_PROGRESS,
    )
    llm = RecordingLLM()
    implement_task(
        llm,
        "Extend backend API",
        task,
        build_repository_context(fs, tmp_path),
        gather_existing_files_context(fs, tmp_path, task, "Extend backend API"),
    )

    user_message = RecordingLLM.last_messages[-1].content
    assert "Existing files (read before editing" in user_message
    assert "main.py" in user_message


def test_file_edit_rejects_directory_paths():
    with pytest.raises(ValidationError, match="extension"):
        FileEdit(path="backend/app", content="x")

    edit = FileEdit(path="docs/STATUS.md", content="ok")
    assert edit.path == "docs/STATUS.md"


def test_task_rejects_shell_style_plan_items():
    with pytest.raises(ValidationError, match="git init"):
        Task(
            id="1",
            title="Setup",
            description="Run git init and npm install in a new folder",
            related_paths=["backend/"],
        )


def test_backend_inspection_reads_focus_files(tmp_path: Path):
    fs = _seed_swify_docs(tmp_path)
    report = inspect_backend_structure(fs, tmp_path)
    assert "backend/README.md" in report
