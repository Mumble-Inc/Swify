"""Assemble guide payloads + pipeline diagnostics for clients."""

from __future__ import annotations

from typing import Any

from app.ai.bounds_validation import bounds_cover_nearly_full_screen
from app.ai.grounding import grounding_candidates
from app.ai.vision.pipeline import resolve_pipeline_source
from app.schemas.common import (
    GroundedTarget,
    GuidanceInstruction,
    ScreenCaptureMeta,
    TaskStep,
)


def _has_live_capture(screen: ScreenCaptureMeta | None) -> bool:
    return bool(screen and (screen.frame_ref or "").strip())


def suppress_scenario_fallback_grounding(
    grounded: GroundedTarget,
    *,
    pipeline_source: str,
    screen: ScreenCaptureMeta | None,
) -> GroundedTarget:
    """Never treat hardcoded demo bounds as detections when a real PNG was captured."""
    if pipeline_source != "scenario_fallback" or not _has_live_capture(screen):
        return grounded
    if grounded.bounds is None:
        return grounded
    return GroundedTarget(
        step_id=grounded.step_id,
        description=grounded.description,
        action=grounded.action,
        bounds=None,
        confidence=0.0,
        element_role="scenario_fallback_suppressed",
    )


def _targetless_instruction_for_step(step: TaskStep) -> str:
    from app.ai.deterministic.google_search import NAV_ENTER_GOOGLE, NAV_OPEN_ADDRESS

    if step.id == NAV_OPEN_ADDRESS:
        return (
            "I couldn't locate Safari's address bar. "
            "Keep Safari in front, then try again."
        )
    if step.id == NAV_ENTER_GOOGLE:
        return "I couldn't find the address field. Keep Safari visible and try again."
    return "I couldn't find the next control on screen. Adjust the window and try again."


def apply_live_analysis_failure_messaging(
    instruction: GuidanceInstruction,
    *,
    pipeline_source: str,
    screen: ScreenCaptureMeta | None,
    understanding: dict[str, Any],
    step: TaskStep,
) -> GuidanceInstruction:
    if instruction.target is not None:
        return instruction
    if not _has_live_capture(screen):
        return instruction

    return instruction.model_copy(
        update={
            "target": None,
            "instruction": _targetless_instruction_for_step(step),
        }
    )


def strip_invalid_guidance_target(
    instruction: GuidanceInstruction,
    *,
    screen: ScreenCaptureMeta | None,
) -> tuple[GuidanceInstruction, str | None]:
    target = instruction.target
    if target is None:
        return instruction, None

    image_width = int(screen.display_width or 0) if screen else 0
    image_height = int(screen.display_height or 0) if screen else 0
    if image_width <= 0 or image_height <= 0:
        return instruction, None

    if bounds_cover_nearly_full_screen(
        target,
        image_width=image_width,
        image_height=image_height,
    ):
        message = (
            "I couldn't identify the target on screen. Please retry with the "
            "relevant app visible, or check Screen Recording permission."
        )
        return (
            instruction.model_copy(
                update={
                    "target": None,
                    "instruction": message,
                }
            ),
            "invalid_bounds_full_screen",
        )
    return instruction, None


def build_pipeline_meta(
    *,
    understanding: dict[str, Any],
    grounded: GroundedTarget,
    step: TaskStep,
    target_stripped_reason: str | None,
) -> dict[str, Any]:
    source = resolve_pipeline_source(understanding)
    layer_attempts = understanding.get("layer_attempts") or []
    vlm_attempts = understanding.get("vlm_attempts")
    vlm_trace = understanding.get("vlm_trace")
    vlm_success_model = understanding.get("vlm_success_model")
    for row in layer_attempts:
        if row.get("layer") == "vlm":
            vlm_attempts = vlm_attempts or row.get("vlm_attempts")
            vlm_trace = vlm_trace or row.get("vlm_trace")
            vlm_success_model = vlm_success_model or row.get("vlm_success_model")
            break

    grounding_reason = grounded.element_role or None
    if grounded.bounds is None and not grounding_reason:
        grounding_reason = "grounding_failed"
    if target_stripped_reason:
        grounding_reason = target_stripped_reason

    return {
        "source": source,
        "understanding_source": understanding.get("source"),
        "layer_attempts": layer_attempts,
        "vlm_error": understanding.get("error"),
        "vlm_message": understanding.get("message"),
        "vlm_attempts": vlm_attempts,
        "vlm_trace": vlm_trace,
        "vlm_success_model": vlm_success_model,
        "detected_elements": understanding.get("elements") or [],
        "grounding_candidates": grounding_candidates(step, understanding),
        "grounded_target": (
            grounded.bounds.model_dump(mode="json") if grounded.bounds else None
        ),
        "grounding_reason": grounding_reason,
        "image_width": understanding.get("image_width"),
        "image_height": understanding.get("image_height"),
        "chrome_validation": understanding.get("chrome_validation"),
        "vlm_raw_elements": (understanding.get("chrome_validation") or {}).get(
            "vlm_raw_elements"
        ),
        "recovery": (understanding.get("chrome_validation") or {}).get("recovery"),
        "target_selection": understanding.get("target_selection"),
        "image_prepare": understanding.get("image_prepare"),
        "frame_ref": understanding.get("image_ref"),
    }


def merge_performance_into_pipeline(
    pipeline: dict[str, Any],
    performance: dict[str, Any] | None,
) -> dict[str, Any]:
    if not performance:
        return pipeline
    return {**pipeline, "performance": performance}


def guide_payload_with_pipeline(
    instruction: GuidanceInstruction,
    pipeline: dict[str, Any],
) -> dict[str, Any]:
    return {**instruction.model_dump(mode="json"), "pipeline": pipeline}
