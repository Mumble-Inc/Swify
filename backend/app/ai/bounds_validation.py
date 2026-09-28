"""Reject non-interactive bounds (e.g. full-screen ink blobs)."""

from __future__ import annotations

from typing import Any

from app.schemas.common import TargetBounds

MAX_SCREEN_FRACTION = 0.9


def bounds_cover_nearly_full_screen(
    bounds: TargetBounds | dict[str, Any],
    *,
    image_width: int,
    image_height: int,
) -> bool:
    if image_width <= 0 or image_height <= 0:
        return False
    if isinstance(bounds, TargetBounds):
        w, h = bounds.width, bounds.height
    else:
        w = int(bounds.get("width", 0))
        h = int(bounds.get("height", 0))
    if w <= 0 or h <= 0:
        return False
    return w >= image_width * MAX_SCREEN_FRACTION and h >= image_height * MAX_SCREEN_FRACTION


def element_bounds_valid(
    element: dict[str, Any],
    *,
    image_width: int,
    image_height: int,
) -> bool:
    raw = element.get("bounds") or {}
    w = int(raw.get("width", 0))
    h = int(raw.get("height", 0))
    if w < 8 or h < 8:
        return False
    return not bounds_cover_nearly_full_screen(raw, image_width=image_width, image_height=image_height)


def filter_ui_elements(
    elements: list[dict[str, Any]],
    *,
    image_width: int,
    image_height: int,
) -> list[dict[str, Any]]:
    return [
        el
        for el in elements
        if element_bounds_valid(el, image_width=image_width, image_height=image_height)
    ]
