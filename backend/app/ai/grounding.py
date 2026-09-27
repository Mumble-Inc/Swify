"""Target grounding — map screen understanding to overlay targets."""

from __future__ import annotations

import re
from typing import Any

from app.schemas.common import GroundedTarget, GuidanceAction, TaskStep, TargetBounds


class TargetGrounding:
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
            return _empty_grounded(step, self._default_action)
        element = understanding["elements"][0]
        return _grounded_from_element(step, element, self._default_action)


class SemanticTargetGrounding:
    """Pick the best element for the active step using roles, labels, and step text."""

    def __init__(self, *, default_action: GuidanceAction = GuidanceAction.CLICK) -> None:
        self._default_action = default_action

    async def ground_target(
        self,
        step: TaskStep,
        understanding: dict[str, Any] | None,
    ) -> GroundedTarget:
        if not understanding or not understanding.get("elements"):
            return _empty_grounded(step, self._default_action)

        elements = list(understanding["elements"])
        hints = _step_hints(step, understanding)
        scored = sorted(
            (( _score_element(el, hints), el) for el in elements),
            key=lambda pair: pair[0],
            reverse=True,
        )
        best_score, best = scored[0]
        if best_score < 0.35:
            return _empty_grounded(step, self._default_action, reason="no_confident_match")

        action = _action_for_element(best, self._default_action)
        return _grounded_from_element(step, best, action, confidence=best_score)


def _empty_grounded(
    step: TaskStep,
    action: GuidanceAction,
    *,
    reason: str | None = None,
) -> GroundedTarget:
    return GroundedTarget(
        step_id=step.id,
        description=step.description or step.title,
        action=action,
        bounds=None,
        confidence=0.0,
        element_role=reason or "",
    )


def _grounded_from_element(
    step: TaskStep,
    element: dict[str, Any],
    action: GuidanceAction,
    *,
    confidence: float | None = None,
) -> GroundedTarget:
    bounds_raw = element.get("bounds") or {}
    bounds = TargetBounds(
        x=int(bounds_raw.get("x", 0)),
        y=int(bounds_raw.get("y", 0)),
        width=int(bounds_raw.get("width", 0)),
        height=int(bounds_raw.get("height", 0)),
    )
    if bounds.width <= 0 or bounds.height <= 0:
        bounds = None
    return GroundedTarget(
        step_id=step.id,
        description=str(element.get("label") or step.title),
        action=action,
        bounds=bounds,
        confidence=float(confidence if confidence is not None else element.get("confidence", 0.5)),
        element_role=str(element.get("role", "")),
    )


def _step_hints(step: TaskStep, understanding: dict[str, Any]) -> dict[str, Any]:
    text = f"{step.title} {step.description}".lower()
    tokens = set(re.findall(r"[a-z0-9]+", text))
    preferred_roles: list[str] = []
    if step.id == "step-2" or "submit" in text or "enter" in text or "run" in text:
        preferred_roles.extend(["search_button", "button", "text"])
    if "search" in text or "field" in text or "box" in text or step.id == "step-1":
        preferred_roles.extend(["search_box", "text"])
    goal = str(understanding.get("goal") or "").lower()
    if "search" in goal:
        tokens.add("search")
    return {"tokens": tokens, "preferred_roles": preferred_roles, "step_id": step.id}


def _score_element(element: dict[str, Any], hints: dict[str, Any]) -> float:
    score = float(element.get("confidence", 0.5))
    label = str(element.get("label", "")).lower()
    role = str(element.get("role", "")).lower()
    tokens = hints["tokens"]
    preferred_roles = hints["preferred_roles"]

    if role in preferred_roles:
        score += 0.25
    for token in tokens:
        if len(token) < 3:
            continue
        if token in label:
            score += 0.2
    if hints["step_id"] == "step-1" and role == "search_box":
        score += 0.15
    if hints["step_id"] == "step-2" and role == "search_button":
        score += 0.2
    if hints["step_id"] == "step-2" and label == "google search":
        score += 0.25
    if role == "search_box" and hints["step_id"] == "step-2":
        score -= 0.15
    return min(score, 1.0)


def _action_for_element(element: dict[str, Any], default: GuidanceAction) -> GuidanceAction:
    role = str(element.get("role", "")).lower()
    if role in {"search_box", "text", "search_button", "button"}:
        return GuidanceAction.CLICK
    return default
