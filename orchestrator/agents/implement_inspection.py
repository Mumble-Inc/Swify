"""Read existing product files before the implementer proposes overwrites."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from agents.plan_validation import goal_targets_documentation
from state.models import Task, truncate_output
from tools.base import ToolError
from tools.filesystem import FilesystemTools
from tools.inspection import iter_files_under, relative_path_is_inspection_excluded
from tools.path_policy import normalize_relative_path

PATH_CANDIDATE_RE = re.compile(
    r"(?<![\w./-])([A-Za-z0-9_][\w./-]*\.[A-Za-z0-9]+)(?![\w./-])"
)

DOCUMENTATION_FILES = (
    "AGENTS.md",
    "docs/STATUS.md",
    "docs/ARCHITECTURE.md",
    "docs/DECISIONS.md",
)


@dataclass(frozen=True)
class ImplementInspection:
    context: str
    inspected_paths: frozenset[str]


def gather_implement_inspection(
    filesystem: FilesystemTools,
    repo_root: Path,
    task: Task,
    goal: str,
    *,
    max_files: int = 30,
    max_chars_per_file: int = 8000,
) -> ImplementInspection:
    """Read on-disk files the implementer may overwrite before calling the LLM."""
    targets = resolve_implement_inspection_targets(
        repo_root, task, goal, max_files=max_files
    )
    sections: list[str] = []
    inspected: set[str] = set()

    if targets:
        sections.append(
            "## Existing files (read before editing; overwrites require these contents)"
        )

    for relative in targets:
        try:
            body = filesystem.read_file(relative)
        except ToolError as exc:
            sections.append(f"### File: {relative}\n(unreadable: {exc})")
            continue
        normalized = normalize_relative_path(relative)
        inspected.add(normalized)
        sections.append(
            f"### File: {relative}\n{truncate_output(body, limit=max_chars_per_file)}"
        )

    if not sections:
        context = "(No existing files could be read for this task.)"
    else:
        context = "\n\n".join(sections)

    return ImplementInspection(context=context, inspected_paths=frozenset(inspected))


def gather_existing_files_context(
    filesystem: FilesystemTools,
    repo_root: Path,
    task: Task,
    goal: str,
    *,
    max_files: int = 30,
    max_chars_per_file: int = 8000,
) -> str:
    return gather_implement_inspection(
        filesystem,
        repo_root,
        task,
        goal,
        max_files=max_files,
        max_chars_per_file=max_chars_per_file,
    ).context


def resolve_implement_inspection_targets(
    repo_root: Path,
    task: Task,
    goal: str,
    *,
    max_files: int = 30,
) -> list[str]:
    task_text = (
        f"{goal}\n{task.title}\n{task.description}\n{task.acceptance_criteria}"
    ).lower()
    ordered: list[str] = []
    seen: set[str] = set()

    def add(path: str, *, priority: bool = False) -> None:
        normalized = normalize_relative_path(path).rstrip("/")
        if not normalized or normalized in seen:
            return
        if relative_path_is_inspection_excluded(normalized):
            return
        if not (repo_root / normalized).is_file():
            return
        seen.add(normalized)
        if priority:
            ordered.insert(0, normalized)
        else:
            ordered.append(normalized)

    for raw in task.related_paths:
        relative = raw.strip().lstrip("/").rstrip("/")
        if not relative:
            continue
        absolute = repo_root / relative
        if absolute.is_file():
            add(relative, priority=True)
            continue
        if absolute.is_dir():
            dir_files = [
                child.relative_to(repo_root).as_posix()
                for child in iter_files_under(absolute)
            ]
            dir_files.sort(
                key=lambda path: (
                    path.lower() not in task_text
                    and Path(path).name.lower() not in task_text,
                    path,
                )
            )
            for path in dir_files:
                add(path)
                if len(ordered) >= max_files:
                    return ordered[:max_files]

    include_docs = goal_targets_documentation(goal)
    for path in _collect_path_candidates(task, goal, include_docs=include_docs):
        add(path, priority=True)
        if len(ordered) >= max_files:
            break

    return ordered[:max_files]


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
