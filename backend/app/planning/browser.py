"""Plans for browser tasks, derived from observed state rather than goal keywords.

The current page is read from the address field's Accessibility *value*, which is the
live URL. That makes "are we already on Google?" a fact rather than a guess, and it
lets the plan skip navigation steps that are already satisfied.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from app.domain.observation import Observation
from app.domain.plan import (
    Plan,
    PlannedStep,
    ValueMatchMode,
    VerificationKind,
    VerificationSpec,
)
from app.grounding.engine import select_target
from app.planning.queries import BROWSER_ADDRESS_FIELD, PAGE_SEARCH_INPUT
from app.schemas.common import GuidanceAction

#: Apps whose chrome exposes an address bar. Used only to decide whether a *browser*
#: plan applies at all, never to locate anything.
BROWSER_APPS = ("safari", "chrome", "firefox", "edge", "brave", "arc", "orion")

SEARCH_ENGINE_HOSTS = ("google.", "bing.", "duckduckgo.", "ecosia.", "startpage.")


def is_browser(observation: Observation) -> bool:
    """True when the observed app is a browser or exposes a browser address bar."""
    names = [
        (observation.ax.app_name or "").lower(),
        (observation.focus.app_name if observation.focus else "").lower(),
    ]
    if any(name and any(token in name for token in BROWSER_APPS) for name in names):
        return True
    if current_url(observation).strip():
        return True
    if observation.ax.usable and select_target(observation, BROWSER_ADDRESS_FIELD).found:
        return True
    return False


def current_url(observation: Observation) -> str:
    """The URL shown in the address bar, from Accessibility. Empty when unknown."""
    grounded = select_target(observation, BROWSER_ADDRESS_FIELD)
    if not grounded.found:
        return ""
    for element in observation.ax.elements:
        if element.bounds == grounded.target and element.value:
            return element.value.strip()
    return ""


def _host(url: str) -> str:
    if not url:
        return ""
    candidate = url if "//" in url else f"https://{url}"
    try:
        return (urlparse(candidate).hostname or "").lower()
    except ValueError:
        return ""


#: Engine names as they appear in a page title.
SEARCH_ENGINE_TITLES = ("google", "bing", "duckduckgo", "ecosia", "startpage")


def window_title(observation: Observation) -> str:
    """Title for page-state checks; focus polls can be fresher than the last snapshot."""
    if observation.focus and observation.focus.window_title:
        return observation.focus.window_title
    return observation.ax.window_title or ""


def on_search_engine(observation: Observation) -> bool:
    """Whether a search engine is already open.

    Checks the window title as well as the URL. While the address bar is being edited
    its Accessibility value is the text the user is typing rather than the current
    page, so a URL-only check can report "not on Google" for a window that plainly
    is — and then the plan and the step verifier, which reads the title, disagree.
    """
    host = _host(current_url(observation))
    if any(engine in host for engine in SEARCH_ENGINE_HOSTS):
        return True
    title = window_title(observation).lower()
    return any(engine in title for engine in SEARCH_ENGINE_TITLES)


def showing_search_results(observation: Observation) -> bool:
    url = current_url(observation).lower()
    if "/search" in url or "?q=" in url:
        return True
    title = window_title(observation).lower()
    return any(f"- {engine}" in title and "search" in title for engine in SEARCH_ENGINE_TITLES)


def extract_search_query(goal: str) -> str:
    """The thing the user wants to look up, if they said it.

    "search google for swift tutorials" → "swift tutorials". Returns empty when the
    goal is generic ("use google to find information"), in which case the instruction
    asks the user what to search for instead of inventing a query.
    """
    text = goal.strip()
    lowered = text.lower()
    for pattern in (
        r"(?:search|look\s*up|find|google)\s+(?:for\s+)?(?:google\s+for\s+)?[\"'“](.+?)[\"'”]",
        r"(?:search|look\s*up)\s+(?:on\s+\w+\s+)?for\s+(.+)$",
        r"(?:search|google)\s+(?:google\s+)?for\s+(.+)$",
        r"(?:find\s+out\s+about|look\s*up)\s+(.+)$",
    ):
        match = re.search(pattern, lowered)
        if match:
            start, end = match.span(1)
            query = text[start:end].strip(" .?!\"'")
            if query.lower() in {"information", "something", "anything", "stuff"}:
                continue
            if query:
                return query
    return ""


def _open_search_engine_steps(index: int) -> list[PlannedStep]:
    return [
        PlannedStep(
            id="focus-address-bar",
            index=index,
            title="Open the address bar",
            instruction="Click the address bar",
            action=GuidanceAction.CLICK,
            target=BROWSER_ADDRESS_FIELD,
            verify=VerificationSpec(
                kind=VerificationKind.TARGET_FOCUSED,
                pending_hint="Click the highlighted address bar to put the cursor in it.",
            ),
        ),
        PlannedStep(
            id="navigate-to-google",
            index=index + 1,
            title="Go to Google",
            instruction="Type google.com and press Return",
            action=GuidanceAction.TYPE,
            target=BROWSER_ADDRESS_FIELD,
            verify=VerificationSpec(
                kind=VerificationKind.WINDOW_TITLE_CONTAINS,
                expected=["google"],
                pending_hint="Type google.com in the address bar, then press Return.",
            ),
        ),
    ]


def _search_steps(index: int, query: str) -> list[PlannedStep]:
    if query:
        type_instruction = f"Type “{query}” and press Return"
        pending = f"Type “{query}” into the search box, then press Return."
    else:
        type_instruction = "Type what you want to find, then press Return"
        pending = "Type your search into the box, then press Return."

    return [
        PlannedStep(
            id="focus-search-box",
            index=index,
            title="Focus the search box",
            instruction="Click the search box",
            action=GuidanceAction.CLICK,
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(
                kind=VerificationKind.TARGET_FOCUSED,
                pending_hint="Click the highlighted search box to start typing.",
            ),
        ),
        PlannedStep(
            id="run-search",
            index=index + 1,
            title="Run the search",
            instruction=type_instruction,
            action=GuidanceAction.TYPE,
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(
                kind=VerificationKind.SEARCH_QUERY_SUBMITTED,
                expected_value=query,
                value_match=(
                    ValueMatchMode.SEMANTIC if query else ValueMatchMode.UNCONSTRAINED
                ),
                pending_hint=pending,
                mismatch_hint=(
                    f"That search doesn't match the requested topic. "
                    f"Try searching for “{query}”."
                    if query
                    else "That doesn't look like the search we need. Try again."
                ),
            ),
        ),
    ]


def plan_web_search(goal: str, observation: Observation) -> Plan:
    """Compatibility wrapper — prefer `compose_plan` via `build_plan`."""
    from app.planning.compose import compose_plan
    from app.planning.understand import understand_goal

    return compose_plan(understand_goal(goal), observation)


def plan_open_site(goal: str, site: str, observation: Observation) -> Plan:
    """Steps to navigate to a named site."""
    host = _host(site) or site
    return Plan(
        intent="open_site",
        summary=f"Open {host}",
        goal=goal,
        steps=[
            PlannedStep(
                id="focus-address-bar",
                index=0,
                title="Open the address bar",
                instruction="Click the address bar",
                action=GuidanceAction.CLICK,
                target=BROWSER_ADDRESS_FIELD,
                verify=VerificationSpec(
                    kind=VerificationKind.TARGET_FOCUSED,
                    pending_hint="Click the highlighted address bar to put the cursor in it.",
                ),
            ),
            PlannedStep(
                id="navigate-to-site",
                index=1,
                title=f"Go to {host}",
                instruction=f"Type {host} and press Return",
                action=GuidanceAction.TYPE,
                target=BROWSER_ADDRESS_FIELD,
                verify=VerificationSpec(
                    kind=VerificationKind.WINDOW_TITLE_CONTAINS,
                    expected=[p for p in host.replace("www.", "").split(".") if len(p) > 2][:1],
                    pending_hint=f"Type {host} in the address bar, then press Return.",
                ),
            ),
        ],
    )
