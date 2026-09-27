"""Target grounding — map screen understanding to overlay targets."""

from __future__ import annotations

from typing import Any, Protocol

from app.schemas.common import GroundedTarget, GuidanceAction, TaskStep, TargetBounds


class TargetGrounding(Protocol):
    async def ground_target(
        self,
        step: TaskStep,
        understanding: dict[str, Any] | None,
    ) -> GroundedTarget:
        """Resolve the UI target for a step from structured screen understanding."""


class PassthroughGrounding:
    """Use the first high-confidence element when present; otherwise no bounds."""

    def __init__(self, *, default_action: GuidanceAction = GuidanceAction.CLICK) -> None:
        self._default_action = default_action

    async def ground_target(
        self,
        step: TaskStep,
        understanding: dict[str, Any] | None,
    ) -> GroundedTarget:
        if not understanding or not understanding.get("elements"):
            return GroundedTarget(
                step_id=step.id,
                description=step.description or step.title,
                action=self._default_action,
                bounds=None,
                confidence=0.0,
            )
        element = understanding["elements"][0]
        bounds_raw = element.get("bounds") or {}
        bounds = TargetBounds(
            x=int(bounds_raw.get("x", 0)),
            y=int(bounds_raw.get("y", 0)),
            width=int(bounds_raw.get("width", 0)),
            height=int(bounds_raw.get("height", 0)),
        )
        return GroundedTarget(
            step_id=step.id,
            description=str(element.get("label") or step.title),
            action=self._default_action,
            bounds=bounds,
            confidence=float(element.get("confidence", 0.5)),
            element_role=str(element.get("role", "")),
        )
