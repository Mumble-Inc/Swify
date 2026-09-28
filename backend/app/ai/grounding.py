"""Target grounding — map screen understanding to overlay targets."""

from __future__ import annotations

import re
from typing import Any

from app.ai.bounds_validation import (
    bounds_cover_nearly_full_screen,
    element_bounds_valid,
    filter_ui_elements,
)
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
        from pathlib import Path

        from app.ai.target_selection import select_authoritative_target

        image_path = None
        if understanding and understanding.get("frame_path"):
            image_path = Path(str(understanding["frame_path"]))

        grounded, selection_meta = select_authoritative_target(
            step,
            understanding,
            image_path=image_path,
            default_action=self._default_action,
        )
        if understanding is not None:
            understanding["target_selection"] = selection_meta

        image_width = int(understanding.get("image_width") or 0) if understanding else 0
        image_height = int(understanding.get("image_height") or 0) if understanding else 0
        if (
            grounded.bounds
            and image_width > 0
            and image_height > 0
            and bounds_cover_nearly_full_screen(
                grounded.bounds,
                image_width=image_width,
                image_height=image_height,
            )
        ):
            return _empty_grounded(
                step,
                self._default_action,
                reason="invalid_bounds_full_screen",
            )
        return grounded


def grounding_candidates(
    step: TaskStep,
    understanding: dict[str, Any] | None,
    *,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Scored elements for diagnostics (no side effects)."""
    if not understanding or not understanding.get("elements"):
        return []
    image_width = int(understanding.get("image_width") or 0)
    image_height = int(understanding.get("image_height") or 0)
    elements = list(understanding["elements"])
    if image_width > 0 and image_height > 0:
        elements = filter_ui_elements(
            elements,
            image_width=image_width,
            image_height=image_height,
        )
    hints = _step_hints(step, understanding)
    scored = sorted(
        (
            {
                "score": _score_element(el, hints),
                "role": el.get("role"),
                "label": el.get("label"),
                "bounds": el.get("bounds"),
                "valid": element_bounds_valid(
                    el,
                    image_width=image_width or 1,
                    image_height=image_height or 1,
                ),
            }
            for el in elements
        ),
        key=lambda item: float(item["score"]),
        reverse=True,
    )
    return scored[:limit]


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
    from app.ai.deterministic.google_search import NAV_ENTER_GOOGLE, NAV_OPEN_ADDRESS

    text = f"{step.title} {step.description}".lower()
    tokens = set(re.findall(r"[a-z0-9]+", text))
    preferred_roles: list[str] = []
    if step.id in {NAV_OPEN_ADDRESS, NAV_ENTER_GOOGLE}:
        preferred_roles.extend(["address_bar", "text_field", "search_box", "text"])
        tokens.update({"safari", "address", "website", "google", "enter"})
    elif step.id == "step-2" or "submit" in text or "enter" in text or "run" in text:
        preferred_roles.extend(["search_button", "button", "text"])
    if step.id == "step-1" or ("search" in text and step.id not in {NAV_OPEN_ADDRESS, NAV_ENTER_GOOGLE}):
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
    if hints["step_id"] in {"nav-open-address", "nav-enter-google"} and role == "address_bar":
        score += 0.35
    if hints["step_id"] == "step-1" and role == "search_box":
        score += 0.15
    if hints["step_id"] in {"nav-open-address", "nav-enter-google"} and role == "search_box":
        score -= 0.1
    if hints["step_id"] == "step-2" and role == "search_button":
        score += 0.2
    if hints["step_id"] == "step-2" and label == "google search":
        score += 0.25
    if role == "search_box" and hints["step_id"] == "step-2":
        score -= 0.15
    if hints["step_id"] == "step-2" and role == "text" and not label:
        score -= 0.45
    if role == "text" and not label:
        score -= 0.2
    return min(score, 1.0)


def _action_for_element(element: dict[str, Any], default: GuidanceAction) -> GuidanceAction:
    role = str(element.get("role", "")).lower()
    if role in {"search_box", "text", "search_button", "button"}:
        return GuidanceAction.CLICK
    return default
