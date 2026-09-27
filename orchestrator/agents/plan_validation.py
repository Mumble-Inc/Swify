"""Validate planner output for concrete, repo-aware tasks."""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from agents.goal_scoping import validate_plan_scope
from agents.scope import validate_task_related_paths_scope
from state.models import Task
from tools.path_policy import assert_intentional_related_path

DOC_MARKERS = (
    "status.md",
    "architecture.md",
    "decisions.md",
    "update documentation",
    "update docs",
)

VAGUE_TASK_PHRASES = (
    "create directory",
    "create subdirectory",
    "create files and directories",
    "create folder",
    "set up project structure",
    "create the desktop project structure",
)


def goal_targets_documentation(goal: str) -> bool:
    lowered = goal.lower()
    if any(
        token in lowered
        for token in (
            "documentation",
            "docs/",
            "status.md",
            "architecture.md",
            "decisions.md",
            "decision log",
        )
    ):
        return True
    import re

    return bool(re.search(r"\bdocs\b", lowered))


def task_is_documentation_only(task: Task) -> bool:
    if not task.related_paths:
        return False
    normalized = [path.rstrip("/") for path in task.related_paths]
    if all(path.startswith("docs/") for path in normalized):
        return True
    text = f"{task.title} {task.description}".lower()
    mentions_docs = any(marker in text for marker in DOC_MARKERS)
    mentions_product = any(
        path.startswith(prefix)
        for path in normalized
        for prefix in ("apps/", "backend/", "shared/")
    )
    return mentions_docs and not mentions_product


def task_is_vague_structure_task(task: Task) -> bool:
    text = f"{task.title} {task.description}".lower()
    return any(phrase in text for phrase in VAGUE_TASK_PHRASES)


def format_planning_failure(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        errors = exc.errors()
        if errors:
            first = errors[0]
            loc = ".".join(str(part) for part in first.get("loc", ()))
            msg = first.get("msg", str(exc))
            if loc:
                return f"Invalid planner output ({loc}): {msg}"
            return f"Invalid planner output: {msg}"
        return f"Invalid planner output: {exc}"
    return str(exc)


def validate_plan_tasks(goal: str, tasks: list[Task], repo_root: Path) -> None:
    if not tasks:
        raise ValueError("Planner must return at least one task.")

    doc_goal = goal_targets_documentation(goal)
    for task in tasks:
        if not task.related_paths:
            raise ValueError(f"Task {task.id} must include related_paths for repo inspection.")
        validate_task_related_paths_scope(task)
        for path in task.related_paths:
            assert_intentional_related_path(path, repo_root)
        if not doc_goal and task_is_documentation_only(task):
            raise ValueError(
                f"Task {task.id} is documentation-only but the goal is implementation-focused."
            )
        if task_is_vague_structure_task(task):
            raise ValueError(
                f"Task {task.id} is too vague; describe a concrete product outcome instead of creating directories."
            )

    validate_plan_scope(goal, tasks)
