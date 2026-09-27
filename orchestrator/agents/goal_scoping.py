"""Goal-specific planning scope rules for backend/AI work."""

from __future__ import annotations

from state.models import Task


def build_goal_scoping_instructions(goal: str) -> str:
    return """
## Goal scoping (backend + AI orchestrator)

Prefer the **smallest useful increment** for the stated goal in `backend/` (and `shared/` only for API contracts).

Do not plan desktop UI, overlay, Tauri, or `apps/desktop/` work.
Do not plan changes under `orchestrator/`.
Do not invent file paths that are not present in the inspected repository unless a single concrete new file is required under `backend/`.
"""


def validate_plan_scope(goal: str, tasks: list[Task]) -> None:
    """Additional plan checks beyond path policy (extensible)."""
    return
