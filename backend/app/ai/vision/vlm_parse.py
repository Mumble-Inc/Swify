"""Parse and validate VLM JSON responses."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import ValidationError

from app.ai.vision.elements import DetectedUIElement, ElementBounds, VlmAnalysisResult

logger = logging.getLogger(__name__)


def extract_json_payload(raw: str) -> Any:
    text = (raw or "").strip()
    if not text:
        raise ValueError("empty VLM response")
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text)


def parse_vlm_elements(
    raw: str,
    *,
    image_width: int,
    image_height: int,
) -> list[DetectedUIElement]:
    """Parse VLM output; drop invalid elements instead of raising."""
    try:
        payload = extract_json_payload(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("VLM JSON parse failed: %s", exc)
        return []

    if isinstance(payload, list):
        payload = {"elements": payload}

    try:
        parsed = VlmAnalysisResult.model_validate(payload)
    except ValidationError as exc:
        logger.warning("VLM schema validation failed: %s", exc)
        return _parse_elements_loose(payload, image_width=image_width, image_height=image_height)

    return [
        el
        for el in parsed.elements
        if _bounds_valid(el.bounds, image_width=image_width, image_height=image_height)
    ]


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
