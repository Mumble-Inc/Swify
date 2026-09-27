import pytest
from pathlib import Path

from state.models import FileEdit
from tools.base import ToolError, WorkspaceSandbox
from tools.filesystem import FilesystemTools
from tools.registry import build_registry


def test_resolve_allows_docs_and_apps(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "apps" / "desktop").mkdir(parents=True)
    sandbox = WorkspaceSandbox(tmp_path)
    path = sandbox.resolve_relative("docs/STATUS.md")
    assert path == tmp_path / "docs" / "STATUS.md"
    path = sandbox.resolve_relative("apps/desktop/.gitkeep")
    assert path.parent.name == "desktop"


def test_rejects_path_traversal(tmp_path: Path):
    sandbox = WorkspaceSandbox(tmp_path)
    with pytest.raises(ToolError, match="traversal"):
        sandbox.resolve_relative("../outside")


def test_rejects_env_and_git_on_file_edits(tmp_path: Path):
    sandbox = WorkspaceSandbox(tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".env").write_text("SECRET=1", encoding="utf-8")
    with pytest.raises(ToolError, match="Protected"):
        sandbox.validate_file_edit_path(".env")
    with pytest.raises(ToolError, match="Protected"):
        sandbox.validate_file_edit_path(".git/config")


def test_apply_file_edits_writes_under_workspace(tmp_path: Path):
    tools = build_registry(tmp_path, [])
    tools.filesystem.apply_file_edits(
        [FileEdit(path="docs/NOTE.md", content="hello\n")]
    )
    assert (tmp_path / "docs" / "NOTE.md").read_text(encoding="utf-8") == "hello\n"
