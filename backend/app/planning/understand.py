"""Deterministic goal understanding before planning."""

from __future__ import annotations

import re

from app.domain.goal import GoalIntent, ParsedGoal
from app.planning.browser import extract_search_query

_JOURNEY_FROM_TO = re.compile(
    r"(?:from|between)\s+([a-zA-Z][a-zA-Z\s.-]{1,40}?)\s+(?:to|→)\s+([a-zA-Z][a-zA-Z\s.-]{1,40}?)"
    r"(?:\s+on|\s+for|\s+using|\s+with|\s+via|\s+in|\s*$|[,.])",
    re.IGNORECASE,
)
_TRAIN_CONTEXT = re.compile(r"\b(train|irctc|railway|rail\s+ticket)\b", re.IGNORECASE)
_IRCTC_HOST = "irctc.co.in"
_SITE_PATTERN = re.compile(
    r"(?:go\s+to|open|visit|navigate\s+to)\s+([a-z0-9][a-z0-9.-]*\.[a-z]{2,}(?:/\S*)?)",
    re.IGNORECASE,
)
_SEARCH_HINT = re.compile(
    r"\b(search|google|look\s*up|lookup|find\s+out|find\s+information)\b",
    re.IGNORECASE,
)


def _clean_station(name: str) -> str:
    cleaned = name.strip(" .,\"'")
    cleaned = re.sub(
        r"\s+(on|for|using|with|via|in|at)\s+.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip()


def _journey_match(normalized: str) -> re.Match[str] | None:
    journey = _JOURNEY_FROM_TO.search(normalized)
    if journey:
        return journey
    return re.search(
        r"\b([A-Za-z][A-Za-z\s.-]{2,30}?)\s+to\s+([A-Za-z][A-Za-z\s.-]{2,30}?)\b",
        normalized,
        re.IGNORECASE,
    )


def _train_journey_context(lowered: str) -> bool:
    if _TRAIN_CONTEXT.search(lowered):
        return True
    if "irctc" in lowered and re.search(r"\b(book|ticket|journey|train)\b", lowered):
        return True
    return False


def understand_goal(raw: str) -> ParsedGoal:
    text = (raw or "").strip()
    normalized = re.sub(r"\s+", " ", text).strip()
    lowered = normalized.lower()

    journey = _journey_match(normalized)
    if journey and _train_journey_context(lowered):
        origin = _clean_station(journey.group(1))
        dest = _clean_station(journey.group(2))
        host = _IRCTC_HOST if "irctc" in lowered else ""
        if not host and _train_journey_context(lowered):
            host = _IRCTC_HOST
        return ParsedGoal(
            raw=text,
            normalized=normalized,
            intent=GoalIntent.TRAIN_JOURNEY,
            from_station=origin,
            to_station=dest,
            destination_host=host,
            success_condition=(
                f"Train search results for {origin} to {dest} are visible"
            ),
            constraints=["no_payment", "no_booking_submit"],
        )

    site = _SITE_PATTERN.search(normalized)
    if site and not _SEARCH_HINT.search(normalized):
        host = site.group(1).strip().rstrip("/")
        return ParsedGoal(
            raw=text,
            normalized=normalized,
            intent=GoalIntent.OPEN_SITE,
            site=host,
            success_condition=f"Browser shows {host}",
        )

    query = extract_search_query(normalized)
    if query or _SEARCH_HINT.search(normalized):
        return ParsedGoal(
            raw=text,
            normalized=normalized,
            intent=GoalIntent.WEB_SEARCH,
            search_query=query,
            success_condition=(
                f"Search results for “{query}” are visible"
                if query
                else "Submitted web search results are visible"
            ),
        )

    return ParsedGoal(
        raw=text,
        normalized=normalized,
        intent=GoalIntent.GENERAL,
        success_condition="User goal is achieved in the observed application",
    )
