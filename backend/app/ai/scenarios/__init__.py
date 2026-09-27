"""Scenario detection and registry."""

from __future__ import annotations

from app.ai.scenario_ids import GOOGLE_SEARCH_SCENARIO, IRCTC_SCENARIO
from app.ai.scenarios.registry import resolve_scenario, scenario_id_for_goal


def is_google_search_demo(goal: str) -> bool:
    lowered = goal.lower()
    return "google" in lowered and "search" in lowered


def scenario_for_goal(goal: str) -> str | None:
    scenario = resolve_scenario(goal)
    if scenario.id == "generic":
        return None
    return scenario.id


__all__ = [
    "GOOGLE_SEARCH_SCENARIO",
    "IRCTC_SCENARIO",
    "is_google_search_demo",
    "scenario_for_goal",
    "resolve_scenario",
    "scenario_id_for_goal",
]
