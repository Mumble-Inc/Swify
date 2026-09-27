"""Shared guidance construction from grounded targets."""

from __future__ import annotations

from app.schemas.common import (
    GroundedTarget,
    GuidanceAction,
    GuidanceInstruction,
    TargetBounds,
    TaskStep,
)

DEFAULT_COORDINATE_SPACE = "virtual_screen_primary"


def guidance_from_grounded(
    step: TaskStep,
    grounded: GroundedTarget | None,
    *,
    instruction: str,
    fallback_action: GuidanceAction = GuidanceAction.CLICK,
) -> GuidanceInstruction:
    action = grounded.action if grounded and grounded.action else fallback_action
    target = grounded.bounds if grounded and grounded.bounds else None
    target_description = (
        grounded.description if grounded and grounded.description else step.title
    )
    return GuidanceInstruction(
        step_id=step.id,
        instruction=instruction,
        target=target,
        target_description=target_description,
        action=action,
        wait_for="user_action",
        coordinate_space=DEFAULT_COORDINATE_SPACE,
    )


def bounds_from_element(element: dict) -> TargetBounds | None:
    raw = element.get("bounds") or {}
    w = int(raw.get("width", 0))
    h = int(raw.get("height", 0))
    if w <= 0 or h <= 0:
        return None
    return TargetBounds(
        x=int(raw.get("x", 0)),
        y=int(raw.get("y", 0)),
        width=w,
        height=h,
    )
