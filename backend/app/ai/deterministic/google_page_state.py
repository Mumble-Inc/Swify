"""Infer whether the captured screen shows Google Search vs another site (e.g. Safari)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

GOOGLE_HOME = "google_home"
NOT_GOOGLE = "not_google"
UNKNOWN = "unknown"

SAFARI_ADDRESS_HINTS = (
    "search or enter website",
    "enter website name",
    "address bar",
    "address field",
)

GOOGLE_HOME_HINTS = (
    "google search",
    "i'm feeling lucky",
    "feeling lucky",
    "search google",
)


def _element_text_blob(understanding: dict[str, Any]) -> str:
    parts: list[str] = []
    page = understanding.get("page")
    if isinstance(page, dict):
        for key in ("visible_site_or_url_hint", "summary", "description"):
            value = page.get(key)
            if value:
                parts.append(str(value).lower())
    for el in understanding.get("elements") or []:
        if not isinstance(el, dict):
            continue
        for key in ("label", "description", "text", "role"):
            value = el.get(key)
            if value:
                parts.append(str(value).lower())
    return " ".join(parts)


def detect_page_state(understanding: dict[str, Any] | None) -> str:
    if not understanding:
        return UNKNOWN

    page = understanding.get("page")
    if isinstance(page, dict):
        if page.get("is_google_search_homepage") is True:
            return GOOGLE_HOME
        if page.get("is_google_search_homepage") is False:
            return NOT_GOOGLE

    blob = _element_text_blob(understanding)

    if any(hint in blob for hint in GOOGLE_HOME_HINTS):
        if "search or enter website" not in blob:
            return GOOGLE_HOME

    if re.search(r"\bchatgpt\b", blob):
        return NOT_GOOGLE
    if any(hint in blob for hint in SAFARI_ADDRESS_HINTS):
        return NOT_GOOGLE
    if "google.com" in blob and "search or enter" not in blob:
        return GOOGLE_HOME

    return UNKNOWN


def detect_page_state_from_frame(frame_ref: str) -> str:
    """
    Cheap page-state hint from the browser chrome band (no VLM).
    Used during task planning to avoid a second full VLM call on start.
    """
    path = Path(frame_ref).expanduser()
    if not path.is_file():
        return UNKNOWN
    try:
        from PIL import Image

        from app.ai.vision.address_candidates import _ocr_chrome_candidates
        from app.ai.vision.chrome_bounds import (
            browser_address_bar_max_center_y,
            browser_chrome_top_min,
        )
    except ImportError:
        return UNKNOWN

    try:
        with Image.open(path) as img:
            rgb = img.convert("RGB")
            h = rgb.size[1]
            top = browser_chrome_top_min(h)
            bottom = browser_address_bar_max_center_y(h)
            _, ocr_meta = _ocr_chrome_candidates(
                rgb, chrome_top=top, chrome_bottom=bottom, url_hint=None
            )
    except OSError:
        return UNKNOWN

    blob = " ".join(
        str(hit.get("text") or "").lower() for hit in ocr_meta.get("ocr_hits") or []
    )
    if not blob:
        return UNKNOWN

    if any(hint in blob for hint in GOOGLE_HOME_HINTS):
        return GOOGLE_HOME
    if re.search(r"\bchatgpt\b", blob) or re.search(r"\.(com|org|net|io)\b", blob):
        if "google search" not in blob and "i'm feeling lucky" not in blob:
            return NOT_GOOGLE
    return UNKNOWN


def plan_page_state_for_task(
    *,
    frame_ref: str,
    detected: str,
) -> str:
    """When no capture exists, keep legacy 2-step Google demo; else trust detection."""
    if not (frame_ref or "").strip():
        return GOOGLE_HOME
    if detected == UNKNOWN:
        return NOT_GOOGLE
    return detected
