"""Assemble Swify monorepo context for LLM planning and implementation."""

from __future__ import annotations

import re
from pathlib import Path

from agents.goal_scoping import build_goal_scoping_instructions
from agents.plan_validation import goal_targets_documentation
from state.models import Task, truncate_output
from tools.base import ToolError
from tools.filesystem import FilesystemTools
from tools.inspection import (
    INSPECTION_SKIP_DIR_NAMES,
    TREE_EXTRA_SKIP_DIR_NAMES,
    filter_inspection_dir_names,
    relative_path_is_inspection_excluded,
)

DOCUMENTATION_FILES = (
    "AGENTS.md",
    "docs/STATUS.md",
    "docs/ARCHITECTURE.md",
    "docs/DECISIONS.md",
)

KEY_REPO_AREAS = (
    "backend",
    "shared",
    "docs",
    "orchestrator",
)

BACKEND_FOCUS_FILES = (
    "backend/README.md",
    "backend/app/ai/protocols.py",
    "backend/app/ai/router.py",
    "backend/app/services/task_service.py",
    "backend/app/schemas/common.py",
)

TREE_SKIP_DIRS = INSPECTION_SKIP_DIR_NAMES | TREE_EXTRA_SKIP_DIR_NAMES

PATH_CANDIDATE_RE = re.compile(
    r"(?<![\w./-])([A-Za-z0-9_][\w./-]*\.[A-Za-z0-9]+)(?![\w./-])"
)

PLANNING_INSTRUCTIONS = """
## Planning instructions

1. Read the **repository inventory** and backend focus files first.
2. Produce **concrete implementation tasks** in `backend/`, `shared/` (contracts only), or `docs/`.
3. Do **not** plan work under `apps/` or `orchestrator/`.
4. Do **not** add documentation tasks unless the user goal explicitly requires documentation.
5. Each task must include `related_paths`: concrete files and/or directories to inspect before implementation.
6. Prefer **one minimal task** per small goal unless the user explicitly asks for multiple milestones.
"""


def build_repository_context(filesystem: FilesystemTools, repo_root: Path) -> str:
    sections: list[str] = [
        "# Swify monorepo context",
        "Swify is an **existing** monorepo. Work only within the current repository layout and architecture.",
        "Do not create a new Git repository, run `git init`, invent a new top-level project structure,",
        "or add arbitrary prototype directories (for example `apps/prototypes/*`) unless they already exist.",
        "Do not plan or run arbitrary `npm install`, `npm start`, or other shell setup commands.",
        "Writable areas for this orchestrator: `backend/`, `shared/` (contracts), `docs/`. "
        "`apps/` and `orchestrator/` are read-only.",
        "",
    ]

    for relative in DOCUMENTATION_FILES:
        sections.append(f"## {relative}")
        try:
            body = filesystem.read_file(relative)
        except ToolError:
            body = "(file not found or unreadable)"
        sections.append(truncate_output(body, limit=6000))
        sections.append("")

    sections.append("## Directory tree (partial)")
    sections.append(_build_directory_tree(repo_root))
    return "\n".join(sections)


def build_repository_inventory(repo_root: Path) -> str:
    lines: list[str] = [
        "## Repository inventory (inspected before planning)",
        "Use this to avoid greenfield setup tasks and to target existing locations.",
        "",
    ]
    for area in KEY_REPO_AREAS:
        path = repo_root / area
        if not path.exists():
            lines.append(f"- `{area}/`: **missing**")
            continue
        if path.is_file():
            lines.append(f"- `{area}`: file exists")
            continue
        files = sorted(child.name for child in path.iterdir() if child.is_file())
        dirs = sorted(
            filter_inspection_dir_names(
                [child.name for child in path.iterdir() if child.is_dir()]
            )
        )
        if not files and not dirs:
            lines.append(f"- `{area}/`: exists but **empty scaffold** (no application code yet)")
        else:
            lines.append(f"- `{area}/`: exists ({len(files)} file(s), {len(dirs)} subdir(s))")
            if files:
                lines.append(f"  files: {', '.join(files[:25])}")
            if dirs:
                lines.append(f"  subdirs: {', '.join(dirs[:25])}")

    return "\n".join(lines)


def inspect_backend_structure(filesystem: FilesystemTools, repo_root: Path) -> str:
    lines = [
        "## backend inspection (read before planning/implementing)",
        "",
    ]
    backend = repo_root / "backend"
    if not backend.exists():
        lines.append("- `backend/` is missing.")
        return "\n".join(lines)

    tests = repo_root / "backend" / "tests"
    if tests.exists():
        test_files = sorted(p.name for p in tests.glob("test_*.py"))[:20]
        lines.append(f"- tests/: {', '.join(test_files) if test_files else '(none)'}")
    lines.append("")
    for relative in BACKEND_FOCUS_FILES:
        path = repo_root / relative
        if not path.is_file():
            lines.append(f"- `{relative}`: (missing)")
            continue
        try:
            body = filesystem.read_file(relative)
        except ToolError:
            lines.append(f"- `{relative}`: (unreadable)")
            continue
        lines.append(f"### {relative}")
        lines.append(truncate_output(body, limit=3500))
        lines.append("")
    return "\n".join(lines)


def build_planning_context(filesystem: FilesystemTools, repo_root: Path, goal: str) -> str:
    return "\n\n".join(
        [
            build_repository_context(filesystem, repo_root),
            build_repository_inventory(repo_root),
            inspect_backend_structure(filesystem, repo_root),
            build_goal_scoping_instructions(goal),
            PLANNING_INSTRUCTIONS,
        ]
    )


def inspect_related_paths(
    filesystem: FilesystemTools,
    repo_root: Path,
    related_paths: list[str],
    *,
    max_files: int = 10,
    max_chars_per_file: int = 4000,
) -> str:
    """Inspect task-related paths (files and directories) before generating edits."""
    sections: list[str] = []
    files_read = 0

    for raw in related_paths:
        relative = raw.strip().lstrip("/").rstrip("/")
        if not relative:
            continue
        absolute = repo_root / relative
        if absolute.is_dir():
            sections.append(f"### Directory: {relative}/")
            try:
                listing = filesystem.list_dir(relative)
            except ToolError as exc:
                sections.append(f"(unable to list: {exc})")
                continue
            visible = [
                entry
                for entry in listing
                if not relative_path_is_inspection_excluded(
                    entry.rstrip("/")
                )
            ]
            if visible:
                sections.append("Contents:\n" + "\n".join(f"- {entry}" for entry in visible))
            else:
                sections.append("(empty directory)")
            for entry in visible:
                if entry.endswith("/") or files_read >= max_files:
                    continue
                child = entry if "/" in entry else f"{relative}/{entry}"
                if relative_path_is_inspection_excluded(child):
                    continue
                try:
                    content = filesystem.read_file(child)
                except ToolError:
                    continue
                files_read += 1
                sections.append(
                    f"#### File: {child}\n{truncate_output(content, limit=max_chars_per_file)}"
                )
        else:
            try:
                content = filesystem.read_file(relative)
            except ToolError as exc:
                sections.append(f"### File: {relative}\n(unreadable: {exc})")
                continue
            files_read += 1
            sections.append(
                f"### File: {relative}\n{truncate_output(content, limit=max_chars_per_file)}"
            )

    if not sections:
        return "(No related paths could be inspected.)"
    return "\n\n".join(sections)


def gather_existing_files_context(
    filesystem: FilesystemTools,
    repo_root: Path,
    task: Task,
    goal: str,
    *,
    max_files: int = 30,
    max_chars_per_file: int = 8000,
) -> str:
    from agents.implement_inspection import gather_implement_inspection

    return gather_implement_inspection(
        filesystem,
        repo_root,
        task,
        goal,
        max_files=max_files,
        max_chars_per_file=max_chars_per_file,
    ).context


def _collect_path_candidates(task: Task, goal: str, *, include_docs: bool) -> list[str]:
    combined = f"{goal}\n{task.title}\n{task.description}\n{task.acceptance_criteria}"
    found = PATH_CANDIDATE_RE.findall(combined)
    defaults = list(DOCUMENTATION_FILES) if include_docs else []
    merged: list[str] = list(task.related_paths)
    seen: set[str] = set(merged)
    for path in found + defaults:
        normalized = path.strip().lstrip("/")
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        merged.append(normalized)
    return merged


def _build_directory_tree(repo_root: Path, max_depth: int = 3) -> str:
    lines: list[str] = []

    def walk(current: Path, prefix: str, depth: int) -> None:
        if depth > max_depth:
            return
        try:
            children = sorted(
                current.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return
        for child in children:
            if child.name in TREE_SKIP_DIRS or child.name.endswith(".egg-info"):
                continue
            suffix = "/" if child.is_dir() else ""
            lines.append(f"{prefix}{child.name}{suffix}")
            if child.is_dir():
                walk(child, prefix + "  ", depth + 1)

    walk(repo_root, "", 0)
    return "\n".join(lines[:120]) if lines else "(empty)"
