"""Read search state from Accessibility (title, URL, focus)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from app.domain.observation import Observation
from app.planning.browser import current_url, showing_search_results

_TITLE_SUFFIXES = (
    " - google search",
    " - bing",
    " at duckduckgo",
    " - search",
)


def observed_search_query(observation: Observation) -> str:
    """Best-effort query string from the current browser state."""
    title = (
        observation.focus.window_title
        if observation.focus and observation.focus.window_title
        else observation.ax.window_title
    ) or ""
    lowered = title.lower()
    for suffix in _TITLE_SUFFIXES:
        idx = lowered.find(suffix)
        if idx > 0:
            return title[:idx].strip()

    url = current_url(observation)
    if url:
        try:
            parsed = urlparse(url if "//" in url else f"https://{url}")
            for key in ("q", "query", "p"):
                values = parse_qs(parsed.query).get(key)
                if values and values[0].strip():
                    return values[0].strip()
        except ValueError:
            pass

    if observation.focus and observation.focus.value.strip():
        value = observation.focus.value.strip()
        if "http" not in value.lower():
            return value
    return ""


def on_search_results_page(observation: Observation) -> bool:
    return showing_search_results(observation)
