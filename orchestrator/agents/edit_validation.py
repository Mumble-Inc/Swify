"""Validate implementer file edits against repository structure."""

from __future__ import annotations

from pathlib import Path

from tools.inspection import iter_files_under, relative_path_is_inspection_excluded
from tools.path_policy import assert_writable_file_edit_path
from state.models import FileEdit

ENTRYPOINT_BASENAMES_JS = frozenset({"index.js", "main.js", "app.js"})
ENTRYPOINT_BASENAMES_TS = frozenset({"index.tsx", "index.ts", "main.tsx", "app.tsx"})


def detect_desktop_stack(repo_root: Path) -> str:
    desktop = repo_root / "apps" / "desktop"
    if not desktop.exists():
        return "missing"
    ts_files = list(desktop.rglob("*.tsx")) + list(desktop.rglob("*.ts"))
    js_files = [p for p in desktop.rglob("*.js") if p.name not in {".gitkeep"}]
    if ts_files:
        return "typescript"
    if js_files:
        return "javascript"
    files = [p for p in desktop.rglob("*") if p.is_file()]
    if not files or all(p.name == ".gitkeep" for p in files):
        return "empty_scaffold"
    return "unknown"


def list_apps_desktop_files(repo_root: Path) -> list[str]:
    desktop = repo_root / "apps" / "desktop"
    if not desktop.exists():
        return []
    return sorted(
        path.relative_to(repo_root).as_posix()
        for path in iter_files_under(desktop)
        if path.name not in {".DS_Store"}
        and not relative_path_is_inspection_excluded(
            path.relative_to(repo_root).as_posix()
        )
    )


def validate_implement_file_edits(
    edits: list[FileEdit],
    repo_root: Path,
    goal: str,
    *,
    inspected_paths: frozenset[str] | None = None,
) -> None:
    if not edits:
        return

    _validate_no_conflicting_entrypoints(edits)

    for edit in edits:
        _validate_existing_file_was_inspected(edit, repo_root, inspected_paths)
        _validate_edit_path_parent_exists(edit, repo_root)


def _validate_existing_file_was_inspected(
    edit: FileEdit,
    repo_root: Path,
    inspected_paths: frozenset[str] | None,
) -> None:
    if inspected_paths is None:
        return
    target = repo_root / edit.path
    if not target.is_file():
        return
    normalized = assert_writable_file_edit_path(edit.path)
    if normalized not in inspected_paths:
        raise ValueError(
            f"Existing file must be read before overwrite: {edit.path}. "
            "The implementer cannot replace a file based on its path alone."
        )


def _validate_no_conflicting_entrypoints(edits: list[FileEdit]) -> None:
    basenames = [Path(edit.path).name for edit in edits]
    has_js_entry = any(name in ENTRYPOINT_BASENAMES_JS for name in basenames)
    has_ts_entry = any(name in ENTRYPOINT_BASENAMES_TS for name in basenames)
    if has_js_entry and has_ts_entry:
        raise ValueError(
            "Conflicting entrypoints: do not propose both JavaScript and TypeScript entry files "
            "(e.g. index.js and index.tsx) in the same change set."
        )


def _validate_edit_path_parent_exists(edit: FileEdit, repo_root: Path) -> None:
    target = repo_root / edit.path
    if target.exists():
        return
    parent = target.parent
    if not parent.exists():
        raise ValueError(
            f"Cannot create {edit.path}: parent directory does not exist. "
            "Do not invent deep directory trees."
        )
