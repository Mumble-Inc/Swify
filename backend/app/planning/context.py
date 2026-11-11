"""Whether an observed application fits a parsed goal."""

from __future__ import annotations

import re

from app.domain.goal import GoalIntent, ParsedGoal
from app.domain.observation import Observation
from app.planning import browser
from app.planning.state import host_matches
from app.planning.understand import _IRCTC_HOST, _journey_match, _train_journey_context, understand_goal

BROWSER_TASK_INTENTS = frozenset(
    {
        GoalIntent.WEB_SEARCH,
        GoalIntent.OPEN_SITE,
        GoalIntent.TRAIN_JOURNEY,
    }
)


def is_browser_context_task(parsed: ParsedGoal) -> bool:
    return parsed.intent in BROWSER_TASK_INTENTS


def browser_supports_task(parsed: ParsedGoal, observation: Observation) -> bool:
    """Browser or site tasks are valid while a browser (or the target site) is visible."""
    if not is_browser_context_task(parsed):
        return False
    if browser.is_browser(observation):
        return True
    if parsed.destination_host and host_matches(observation, parsed.destination_host):
        return True
    if parsed.site and host_matches(observation, parsed.site):
        return True
    return not observation.ax.usable


def refine_goal_for_observation(raw: str, observation: Observation) -> ParsedGoal:
    """Re-read the goal using what is on screen (browser page, IRCTC, etc.)."""
    parsed = understand_goal(raw)
    if is_browser_context_task(parsed):
        return parsed
    if not browser.is_browser(observation) and not host_matches(observation, _IRCTC_HOST):
        return parsed

    lowered = raw.strip().lower()
    on_irctc = "irctc" in lowered or host_matches(observation, _IRCTC_HOST)
    if not on_irctc:
        return parsed

    journey = _journey_match(raw.strip())
    booking_words = bool(
        re.search(r"\b(book|ticket|train|journey|from|to|station)\b", lowered)
    )
    if journey or _train_journey_context(lowered) or booking_words:
        origin = _clean_station(journey.group(1)) if journey else ""
        dest = _clean_station(journey.group(2)) if journey else ""
        return ParsedGoal(
            raw=raw.strip(),
            normalized=re.sub(r"\s+", " ", raw.strip()),
            intent=GoalIntent.TRAIN_JOURNEY,
            from_station=origin,
            to_station=dest,
            destination_host=_IRCTC_HOST,
            success_condition=(
                f"Train search results for {origin} to {dest} are visible"
                if origin and dest
                else "Train search is ready on IRCTC"
            ),
            constraints=["no_payment", "no_booking_submit"],
        )
    return parsed


def _clean_station(name: str) -> str:
    cleaned = name.strip(" .,\"'")
    cleaned = re.sub(
        r"\s+(on|for|using|with|via|in|at)\s+.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip()
