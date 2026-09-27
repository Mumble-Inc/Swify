"""Regression tests for scope-gate negative constraint parsing."""

from __future__ import annotations

from agents.scope import evaluate_goal_scope

SCREENFRAME_UI_GOAL = """Implement the ScreenFrame ingestion pipeline for Swify.

Do not modify:
- apps/
- apps/desktop/
- orchestrator/
- repository root files

Only make changes under backend/, shared/ if genuinely required for the contract, and docs/ if relevant."""

SCREENFRAME_BACKEND_GOAL = """Implement the ScreenFrame ingestion pipeline for Swify.

Add a typed ScreenFrame contract containing:
- a frame/image reference
- required metadata

Accept ScreenFrame observations through the existing WebSocket/session
event architecture.

Validate incoming ScreenFrame data.

Pass the frame/image reference to the existing ScreenUnderstanding
protocol.

Add deterministic tests and update relevant backend documentation.

Do not modify:
- apps/
- apps/desktop/
- orchestrator/
- repository root files"""


def test_single_line_do_not_modify_orchestrator_allowed():
    goal = (
        "Implement ScreenFrame in backend/. "
        "Do not modify orchestrator/, or repository root files."
    )
    assert evaluate_goal_scope(goal).allowed is True


def test_multiline_do_not_modify_bullet_list_allowed():
    assert evaluate_goal_scope(SCREENFRAME_BACKEND_GOAL).allowed is True


def test_screenframe_ui_goal_with_scope_allowlist_allowed():
    decision = evaluate_goal_scope(SCREENFRAME_UI_GOAL)
    assert decision.allowed is True
    assert decision.blocker_message is None


def test_do_not_modify_blank_line_before_bullets_still_scrubs_orchestrator():
    goal = """Implement ScreenFrame in backend/.

Do not modify:

- apps/
- orchestrator/

Only change backend/."""
    decision = evaluate_goal_scope(goal)
    assert decision.allowed is True


def test_en_dash_exclusion_bullets_allowed():
    goal = """Implement ScreenFrame in backend/.

Do not modify:
– apps/
– apps/desktop/
– orchestrator/
– repository root files

Only change backend/."""
    assert evaluate_goal_scope(goal).allowed is True


def test_do_not_edit_bullet_list_allowed():
    goal = """Add backend API.

Do not edit:
- orchestrator/
- apps/desktop/"""
    assert evaluate_goal_scope(goal).allowed is True


def test_do_not_touch_bullet_list_allowed():
    goal = """Add backend WebSocket handler for frames.

Do not touch:
- apps/
- apps/desktop/
- orchestrator/
- repository root files"""
    assert evaluate_goal_scope(goal).allowed is True


def test_do_not_change_bullet_list_allowed():
    goal = """Extend backend session events for ScreenFrame.

Do not change:
- apps/
- orchestrator/"""
    assert evaluate_goal_scope(goal).allowed is True


def test_implement_feature_in_orchestrator_blocked():
    assert evaluate_goal_scope("Implement a feature in orchestrator/").allowed is False


def test_modify_orchestrator_graph_nodes_blocked():
    assert evaluate_goal_scope("Modify orchestrator/graph/nodes.py").allowed is False


def test_build_orchestrator_ui_blocked():
    assert evaluate_goal_scope("Build a new orchestrator UI").allowed is False


def test_apps_desktop_feature_blocked():
    assert evaluate_goal_scope("Add a frontend feature under apps/desktop/").allowed is False
