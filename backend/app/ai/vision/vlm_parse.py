"""Parse and validate VLM JSON responses."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from app.ai.vision.elements import (
    DetectedUIElement,
    ElementBounds,
    VlmAnalysisResult,
    VlmPageContext,
)

logger = logging.getLogger(__name__)


def extract_json_payload(raw: str) -> Any:
    text = (raw or "").strip()
    if not text:
        raise ValueError("empty VLM response")
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text)


def parse_vlm_page_context(raw: str) -> dict[str, Any] | None:
    """Extract optional page block from VLM JSON."""
    try:
        payload = extract_json_payload(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(payload, list):
        return None
    if not isinstance(payload, dict):
        return None
    page = payload.get("page")
    if not isinstance(page, dict):
        return None
    try:
        parsed = VlmPageContext.model_validate(page)
    except ValidationError:
        return {
            key: page.get(key)
            for key in ("visible_site_or_url_hint", "is_google_search_homepage", "summary")
            if key in page
        }
    return parsed.model_dump(mode="json")


def parse_vlm_elements(
    raw: str,
    *,
    image_width: int,
    image_height: int,
) -> list[DetectedUIElement]:
    """Parse VLM output; drop invalid elements instead of raising."""
    page, elements = parse_vlm_analysis(
        raw,
        image_width=image_width,
        image_height=image_height,
    )
    return elements


def parse_vlm_analysis(
    raw: str,
    *,
    image_width: int,
    image_height: int,
) -> tuple[dict[str, Any] | None, list[DetectedUIElement]]:
    """Parse page context and validated elements from VLM JSON."""
    try:
        payload = extract_json_payload(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("VLM JSON parse failed: %s", exc)
        return None, []

    if isinstance(payload, list):
        payload = {"elements": payload}

    page = parse_vlm_page_context(raw)

    try:
        parsed = VlmAnalysisResult.model_validate(payload)
    except ValidationError as exc:
        logger.warning("VLM schema validation failed: %s", exc)
        return page, _parse_elements_loose(
            payload, image_width=image_width, image_height=image_height
        )

    if page is None and parsed.page is not None:
        page = parsed.page.model_dump(mode="json")

    elements = [
        el
        for el in parsed.elements
        if _bounds_valid(el.bounds, image_width=image_width, image_height=image_height)
    ]
    return page, elements


def _parse_elements_loose(
    payload: Any,
    *,
    image_width: int,
    image_height: int,
) -> list[DetectedUIElement]:
    if not isinstance(payload, dict):
        return []
    items = payload.get("elements")
    if not isinstance(items, list):
        return []
    valid: list[DetectedUIElement] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            el = DetectedUIElement.model_validate(item)
        except ValidationError:
            continue
        if _bounds_valid(el.bounds, image_width=image_width, image_height=image_height):
            valid.append(el)
    return valid


def _bounds_valid(bounds: ElementBounds, *, image_width: int, image_height: int) -> bool:
    if image_width <= 0 or image_height <= 0:
        return bounds.width > 0 and bounds.height > 0
    if bounds.x >= image_width or bounds.y >= image_height:
        return False
    if bounds.x + bounds.width > image_width:
        return False
    if bounds.y + bounds.height > image_height:
        return False
    return True
