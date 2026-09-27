"""Bounded filesystem tools."""

from __future__ import annotations

from pathlib import Path

from state.models import FileEdit, PreviewEditResult
from tools.base import ToolError, WorkspaceSandbox


class FilesystemTools:
    def __init__(self, sandbox: WorkspaceSandbox) -> None:
        self._sandbox = sandbox

    def read_file(self, relative_path: str) -> str:
        path = self._sandbox.resolve_relative(relative_path)
        if not path.is_file():
            raise ToolError(f"Not a file: {relative_path}")
        return path.read_text(encoding="utf-8")

    def list_dir(self, relative_path: str = ".") -> list[str]:
        path = self._sandbox.resolve_relative(relative_path)
        if not path.is_dir():
            raise ToolError(f"Not a directory: {relative_path}")
        entries: list[str] = []
        for child in sorted(path.iterdir()):
            rel = child.relative_to(self._sandbox.repo_root).as_posix()
            suffix = "/" if child.is_dir() else ""
            entries.append(f"{rel}{suffix}")
        return entries

    def validate_file_edit(self, edit: FileEdit) -> Path:
        return self._sandbox.validate_file_edit_path(edit.path)

    def write_file(self, relative_path: str, content: str) -> None:
        path = self._sandbox.validate_file_edit_path(relative_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            raise ToolError(f"Failed to write file {relative_path}: {exc}") from exc

    def preview_file_edits(self, edits: list[FileEdit]) -> list[PreviewEditResult]:
        results: list[PreviewEditResult] = []
        for edit in edits:
            size_bytes = len(edit.content.encode("utf-8"))
            try:
                self.validate_file_edit(edit)
                results.append(
                    PreviewEditResult(
                        path=edit.path,
                        size_bytes=size_bytes,
                        valid=True,
                    )
                )
            except ToolError as exc:
                results.append(
                    PreviewEditResult(
                        path=edit.path,
                        size_bytes=size_bytes,
                        valid=False,
                        error=str(exc),
                    )
                )
        return results

    def apply_file_edits(self, edits: list[FileEdit]) -> list[str]:
        validated: list[tuple[FileEdit, Path]] = []
        for edit in edits:
            path = self.validate_file_edit(edit)
            validated.append((edit, path))

        written: list[str] = []
        for edit, _path in validated:
            self.write_file(edit.path, edit.content)
            written.append(edit.path)
        return written
