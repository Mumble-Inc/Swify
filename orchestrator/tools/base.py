"""Workspace sandbox and protected-path rules."""

from __future__ import annotations

from pathlib import Path

from tools.path_policy import assert_writable_file_edit_path, normalize_relative_path


class ToolError(Exception):
    """Raised when a tool operation is rejected or fails."""


class WorkspaceSandbox:
    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root.resolve()

    def resolve_relative(self, relative_path: str) -> Path:
        """Resolve a path for read/list operations (orchestrator/ is readable)."""
        cleaned = normalize_relative_path(relative_path)
        if not cleaned:
            raise ToolError("Path must not be empty")
        if ".." in Path(cleaned).parts:
            raise ToolError(f"Path traversal not allowed: {relative_path}")

        candidate = (self.repo_root / cleaned).resolve()
        if not _is_within_repo(candidate, self.repo_root):
            raise ToolError(f"Path escapes workspace: {relative_path}")
        return candidate

    def validate_file_edit_path(self, relative_path: str) -> Path:
        """Ensure a file-edit path is safe, writable, and can be written as a file."""
        try:
            assert_writable_file_edit_path(relative_path)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        path = self.resolve_relative(relative_path)
        if not path.name or path.name in {".", ".."}:
            raise ToolError(f"Invalid file path: {relative_path}")

        if path.exists() and path.is_dir():
            raise ToolError(
                f"Path is an existing directory, not a file: {relative_path}"
            )

        parent = path.parent
        if parent.exists() and parent.is_file():
            raise ToolError(
                f"Parent path is an existing file, cannot create child: {relative_path}"
            )

        return path


def _is_within_repo(path: Path, repo_root: Path) -> bool:
    try:
        path.relative_to(repo_root)
        return True
    except ValueError:
        return False
