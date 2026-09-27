from __future__ import annotations

from pathlib import Path

from agents.goal_scoping import build_goal_scoping_instructions
from agents.repo_context import build_planning_context, inspect_backend_structure
from tools.base import WorkspaceSandbox
from tools.filesystem import FilesystemTools


def test_planning_context_includes_backend_inspection(tmp_path: Path):
    (tmp_path / "backend" / "app").mkdir(parents=True)
    (tmp_path / "backend" / "README.md").write_text("# backend\n", encoding="utf-8")
    fs = FilesystemTools(WorkspaceSandbox(tmp_path))
    context = build_planning_context(fs, tmp_path, "Add screen frame schema to backend")

    assert "backend inspection" in context
    assert "Goal scoping" in context
    assert "apps/desktop" not in context.lower() or "read-only" in context.lower()


def test_backend_inspection_lists_readme(tmp_path: Path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "README.md").write_text("backend docs", encoding="utf-8")
    fs = FilesystemTools(WorkspaceSandbox(tmp_path))
    report = inspect_backend_structure(fs, tmp_path)
    assert "backend/README.md" in report


def test_goal_scoping_instructions_mention_backend():
    text = build_goal_scoping_instructions("Extend FastAPI verify endpoint")
    assert "backend" in text.lower()
    assert "apps/desktop" in text.lower() or "apps/" in text.lower()
