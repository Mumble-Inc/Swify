from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from state.models import FileEdit
from tools.base import WorkspaceSandbox
from tools.filesystem import FilesystemTools
from tools.path_policy import (
    assert_intentional_related_path,
    assert_writable_file_edit_path,
    assert_writable_related_path,
    diff_touches_protected_path,
)


def _fs(tmp_path: Path) -> FilesystemTools:
    (tmp_path / "backend" / "app").mkdir(parents=True)
    return FilesystemTools(WorkspaceSandbox(tmp_path))


def test_rejects_orchestrator_file_edit():
    with pytest.raises(ValidationError, match="Protected"):
        FileEdit(path="orchestrator/agents/worker.py", content="x")


def test_rejects_apps_file_edit():
    with pytest.raises(ValidationError, match="Protected"):
        FileEdit(path="apps/desktop/overlay.md", content="x")


def test_rejects_git_and_env_paths():
    with pytest.raises(ValidationError, match="Protected"):
        FileEdit(path=".git/config", content="x")

    with pytest.raises(ValidationError, match="Protected"):
        FileEdit(path=".env", content="x")


def test_rejects_repository_root_files():
    with pytest.raises(ValidationError, match="repository-root"):
        FileEdit(path="AGENTS.md", content="x")


def test_allows_backend_file_edit():
    edit = FileEdit(path="backend/app/main.py", content="ok")
    assert edit.path == "backend/app/main.py"


def test_preview_marks_orchestrator_edit_failed(tmp_path: Path):
    fs = _fs(tmp_path)
    edit = FileEdit.model_construct(
        path="orchestrator/state/models.py",
        content="bad",
    )
    results = fs.preview_file_edits([edit])
    assert results[0].valid is False


def test_preview_allows_backend_edit(tmp_path: Path):
    fs = _fs(tmp_path)
    target = tmp_path / "backend" / "app" / "note.md"
    results = fs.preview_file_edits([FileEdit(path="backend/app/note.md", content="hello")])
    assert results[0].valid is True
    assert not target.exists()


def test_related_path_rejects_apps():
    with pytest.raises(ValueError, match="Protected"):
        assert_writable_related_path("apps/desktop/src")


def test_related_path_rejects_dist_under_backend():
    with pytest.raises(ValueError, match="dist"):
        assert_writable_related_path("backend/dist/bundle.js")


def test_intentional_related_path_allows_backend(tmp_path: Path):
    (tmp_path / "backend" / "app").mkdir(parents=True)
    assert assert_intentional_related_path("backend/app", tmp_path) == "backend/app"


def test_diff_detects_protected_paths():
    diff = "+++ b/apps/desktop/foo.ts\n--- a/apps/desktop/foo.ts\n"
    assert "apps/desktop/foo.ts" in diff_touches_protected_path(diff)
