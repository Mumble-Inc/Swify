from __future__ import annotations

from pathlib import Path

from agents.desktop_bootstrap import overlay_goal_requires_bootstrap_decision


def test_overlay_bootstrap_not_used_in_backend_orchestrator(tmp_path: Path):
    assert overlay_goal_requires_bootstrap_decision(
        "Create a basic desktop overlay prototype", tmp_path
    ) is False
