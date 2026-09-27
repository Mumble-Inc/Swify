"""Exclude generated and dependency paths from repository inspection for LLM context."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

# Directory names omitted recursively from planner/repository inspection.
INSPECTION_SKIP_DIR_NAMES = frozenset(
    {
        ".git",
        "node_modules",
        "dist",
        "target",
        "build",
        "coverage",
        "__pycache__",
        ".venv",
    }
)

# Extra names only skipped in shallow directory-tree rendering.
TREE_EXTRA_SKIP_DIR_NAMES = frozenset({".pytest_cache"})


def relative_path_is_inspection_excluded(relative: str) -> bool:
    normalized = relative.strip().replace("\\", "/").strip("/")
    if not normalized:
        return False
    return any(part in INSPECTION_SKIP_DIR_NAMES for part in Path(normalized).parts)


def iter_files_under(root: Path) -> Iterator[Path]:
    """Yield files under root, never descending into excluded directory names."""
    if not root.is_dir():
        return

    def walk(current: Path) -> Iterator[Path]:
        try:
            children = sorted(current.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        for child in children:
            if child.is_dir():
                if child.name in INSPECTION_SKIP_DIR_NAMES:
                    continue
                yield from walk(child)
            elif child.is_file():
                yield child

    yield from walk(root)


def filter_inspection_dir_names(names: list[str]) -> list[str]:
    return [name for name in names if name not in INSPECTION_SKIP_DIR_NAMES]
