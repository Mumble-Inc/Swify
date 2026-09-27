"""Select verification commands for backend/AI tasks."""

from __future__ import annotations

from state.models import RunConfig, Task
from tools.path_policy import related_path_is_under_backend

DEFAULT_BACKEND_VERIFY_COMMAND = "cd backend && .venv/bin/pytest -q"

BACKEND_VERIFY_ALLOWLIST = frozenset({DEFAULT_BACKEND_VERIFY_COMMAND})


def merged_verify_allowlist(configured: list[str]) -> list[str]:
    """Commands the shell tool may run (configured + built-in backend default)."""
    merged = list(configured)
    for command in BACKEND_VERIFY_ALLOWLIST:
        if command not in merged:
            merged.append(command)
    return merged


def resolve_verify_commands(config: RunConfig, task: Task | None) -> list[str]:
    if config.verify_commands:
        return list(config.verify_commands)
    if task and related_path_is_under_backend(task.related_paths):
        return [DEFAULT_BACKEND_VERIFY_COMMAND]
    return []
