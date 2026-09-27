"""Scenario detection for routing AI implementations."""

from __future__ import annotations

GOOGLE_SEARCH_SCENARIO = "google_search"


def is_google_search_demo(goal: str) -> bool:
    lowered = goal.lower()
    return "google" in lowered and "search" in lowered


def scenario_for_goal(goal: str) -> str | None:
    if is_google_search_demo(goal):
        return GOOGLE_SEARCH_SCENARIO
    return None
