"""Read task-relevant state from a live observation."""

from __future__ import annotations

from app.domain.observation import Observation
from app.domain.plan import TargetQuery
from app.grounding.engine import select_target
from app.planning import browser
from app.verification.search_state import observed_search_query
from app.verification.value_match import value_matches
from app.domain.plan import ValueMatchMode


def host_matches(observation: Observation, host_fragment: str) -> bool:
    if not host_fragment:
        return False
    needle = host_fragment.lower().lstrip(".")
    url = browser.current_url(observation).lower()
    if needle in url:
        return True
    title = browser.window_title(observation).lower()
    return needle.split(".")[0] in title


def field_value(observation: Observation, query: TargetQuery) -> str:
    grounded = select_target(observation, query)
    if not grounded.found:
        return ""
    for element in observation.ax.elements:
        if element.bounds == grounded.target and element.value:
            return element.value.strip()
    return ""


def field_satisfied(
    observation: Observation,
    query: TargetQuery,
    expected: str,
) -> bool:
    if not expected:
        return False
    value = field_value(observation, query)
    return bool(value) and value_matches(expected, value, ValueMatchMode.SEMANTIC)


def web_search_satisfied(observation: Observation, query: str) -> bool:
    if not browser.showing_search_results(observation):
        return False
    if not query:
        return bool(observed_search_query(observation).strip())
    observed = observed_search_query(observation)
    return bool(observed) and value_matches(query, observed, ValueMatchMode.SEMANTIC)


def page_signals(observation: Observation, needles: tuple[str, ...]) -> bool:
    title = browser.window_title(observation).lower()
    if any(n in title for n in needles):
        return True
    for element in observation.ax.elements:
        blob = f"{element.label} {element.description} {element.value}".lower()
        if any(n in blob for n in needles):
            return True
    return False
