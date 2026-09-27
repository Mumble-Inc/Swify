"""Legacy desktop bootstrap helpers (read-only detection; not used in backend orchestrator path)."""

from __future__ import annotations

from pathlib import Path

from agents.edit_validation import detect_desktop_stack


def desktop_needs_bootstrap(repo_root: Path) -> bool:
    return detect_desktop_stack(repo_root) == "empty_scaffold"


def overlay_goal_requires_bootstrap_decision(goal: str, repo_root: Path) -> bool:
    return False


def bootstrap_required_report(goal: str) -> str:
    return (
        "Desktop bootstrap is out of scope for the backend/AI orchestrator. "
        f"Goal: {goal}"
    )
