"""Shared logic for the live VLM debugging harness (imported by CLI and tests)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.ai.router import bundle_for_goal
from app.ai.scenarios.registry import scenario_id_for_goal
from app.ai.vision.detect import COORDINATE_SPACE
from app.ai.vision.frame_io import load_frame_bytes, resolve_frame_path
from app.ai.vision.providers.openrouter_errors import (
    OpenRouterVlmExhaustedError,
    OpenRouterVlmHttpError,
)
from app.ai.vision.vlm_factory import get_vlm_provider
from app.ai.vision.vlm_protocol import VisionLanguageModel
from app.ai.vision.vlm_understanding import VlmScreenUnderstanding
from app.config import get_settings
from app.schemas.common import GroundedTarget, GuidanceInstruction, TaskStep


class HarnessError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class HarnessResult:
    image_path: str
    image_width: int
    image_height: int
    provider: str
    model: str
    vlm_elements: list[dict[str, Any]] = field(default_factory=list)
    understanding: dict[str, Any] = field(default_factory=dict)
    grounded_target: GroundedTarget | None = None
    guidance: GuidanceInstruction | None = None
    warnings: list[str] = field(default_factory=list)
    vlm_trace: list[str] = field(default_factory=list)
    vlm_success_model: str | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "image": {
                "path": self.image_path,
                "width": self.image_width,
                "height": self.image_height,
            },
            "provider": self.provider,
            "model": self.model,
            "elements": self.vlm_elements,
            "understanding": self.understanding,
            "grounded_target": (
                self.grounded_target.model_dump(mode="json") if self.grounded_target else None
            ),
            "guidance": self.guidance.model_dump(mode="json") if self.guidance else None,
            "warnings": self.warnings,
            "vlm_trace": self.vlm_trace,
            "vlm_success_model": self.vlm_success_model,
        }


def derive_step_defaults(goal: str) -> tuple[str, str]:
    lowered = goal.lower()
    if "google" in lowered and "search" in lowered:
        return (
            "Find the Google search box",
            "Click the Google search box and enter your search",
        )
    return ("Complete the next action", f"Follow the guidance for your goal: {goal}")


def validate_vlm_configuration() -> tuple[str, str]:
    settings = get_settings()
    provider = (settings.vlm_provider or "").strip().lower()
    model = (settings.vlm_model or "").strip()
    if not provider:
        raise HarnessError(
            "provider_not_configured",
            "SWIFY_VLM_PROVIDER is not set. Use 'openrouter' or 'mock' for this harness.",
        )
    if provider not in {"openrouter", "mock"}:
        raise HarnessError(
            "provider_unknown",
            f"Unknown SWIFY_VLM_PROVIDER '{provider}'. Expected openrouter or mock.",
        )
    if provider == "openrouter":
        if not os.environ.get("OPENROUTER_API_KEY", "").strip():
            raise HarnessError(
                "missing_api_key",
                "OPENROUTER_API_KEY is not set (required for SWIFY_VLM_PROVIDER=openrouter).",
            )
        if not model:
            raise HarnessError(
                "model_not_configured",
                "SWIFY_VLM_MODEL is empty. Set a vision-capable OpenRouter model id.",
            )
    return provider, model


def load_image_metadata(image_path: Path) -> tuple[bytes, int, int]:
    if not image_path.is_file():
        raise HarnessError("missing_image", f"Image not found: {image_path}")
    try:
        raw = load_frame_bytes(image_path)
        with Image.open(BytesIO(raw)) as img:
            rgb = img.convert("RGB")
            width, height = rgb.size
    except (OSError, UnidentifiedImageError) as exc:
        raise HarnessError("invalid_image", f"Could not read image: {exc}") from exc
    if width <= 0 or height <= 0:
        raise HarnessError("invalid_image", "Image has invalid dimensions.")
    return raw, width, height


def _element_to_dict(el: Any) -> dict[str, Any]:
    if hasattr(el, "to_element_dict"):
        return el.to_element_dict()
    return dict(el)


async def run_live_vlm_harness(
    *,
    image: str | Path,
    goal: str,
    step_title: str | None = None,
    step_description: str | None = None,
    vlm: VisionLanguageModel | None = None,
) -> HarnessResult:
    """Run direct VLM + VlmScreenUnderstanding + bundle grounding/guidance."""
    goal = (goal or "").strip()
    if not goal:
        raise HarnessError("missing_goal", "--goal is required.")

    provider, model = validate_vlm_configuration()
    image_path = Path(image).expanduser().resolve()
    image_bytes, width, height = load_image_metadata(image_path)

    frame_ref = str(image_path)
    if resolve_frame_path(frame_ref) is None:
        raise HarnessError(
            "frame_resolve_failed",
            f"frame loader could not resolve path: {image_path}",
        )

    default_title, default_desc = derive_step_defaults(goal)
    title = (step_title or default_title).strip()
    description = (step_description or default_desc).strip()

    bundle = bundle_for_goal(goal)
    steps = await bundle.planner.plan_steps(goal)
    if not steps:
        raise HarnessError("planner_empty", "Task planner returned no steps for this goal.")
    step = steps[0]
    step = TaskStep(
        id=step.id,
        index=step.index,
        title=title,
        description=description,
        status=step.status,
        guidance=step.guidance,
    )

    context = {
        "goal": goal,
        "step_id": step.id,
        "step_title": title,
        "step_description": description,
        "scenario_id": scenario_id_for_goal(goal),
        "phase": "guide",
    }

    vlm_impl = vlm if vlm is not None else get_vlm_provider(strict_http_errors=True)
    if vlm_impl is None:
        raise HarnessError(
            "vlm_unavailable",
            "VLM provider could not be constructed (check SWIFY_VLM_PROVIDER and OPENROUTER_API_KEY).",
        )

    warnings: list[str] = []
    trace_session = hasattr(vlm_impl, "begin_vlm_attempt_trace")
    if trace_session:
        vlm_impl.begin_vlm_attempt_trace()

    try:
        try:
            detected = await vlm_impl.analyze_screen(
                image_bytes,
                goal=goal,
                step_title=title,
                step_description=description,
                image_width=width,
                image_height=height,
            )
        except OpenRouterVlmExhaustedError as exc:
            trace = getattr(vlm_impl, "attempt_log", None)
            lines = trace.format_lines() if trace else [str(exc)]
            raise HarnessError("openrouter_exhausted", "\n".join(lines)) from exc
        except OpenRouterVlmHttpError as exc:
            raise HarnessError(
                "openrouter_http_error",
                exc.message if hasattr(exc, "message") else str(exc),
            ) from exc
        except Exception as exc:
            raise HarnessError("vlm_request_failed", f"VLM analyze_screen raised: {exc}") from exc

        vlm_elements = [_element_to_dict(el) for el in detected]
        if not vlm_elements:
            raise HarnessError(
                "no_vlm_elements",
                "VLM returned zero elements (empty screen or model output could not be parsed). "
                "If OpenRouter returned HTTP 402/403/429, you should have seen an explicit HTTP error above.",
            )

        screen = VlmScreenUnderstanding(vlm=vlm_impl)
        understanding = await screen.analyze_frame(frame_ref, context)
        if understanding.get("error"):
            raise HarnessError(
                str(understanding["error"]),
                str(understanding.get("message") or understanding["error"]),
            )
        if not understanding.get("elements"):
            raise HarnessError(
                "no_detected_elements",
                "Screen understanding returned no elements after VLM (see warnings).",
            )

        grounded = await bundle.grounding.ground_target(step, understanding)
        if grounded.bounds is None:
            warnings.append("SemanticTargetGrounding produced no target bounds for this step.")

        guidance = await bundle.guidance.generate_guidance(step, understanding, grounded)

        vlm_trace: list[str] = []
        vlm_success_model: str | None = None
        if hasattr(vlm_impl, "attempt_log"):
            vlm_trace = vlm_impl.attempt_log.format_lines()
            vlm_success_model = vlm_impl.attempt_log.success_model

        return HarnessResult(
            image_path=str(image_path),
            image_width=width,
            image_height=height,
            provider=provider,
            model=model,
            vlm_elements=vlm_elements,
            understanding=understanding,
            grounded_target=grounded,
            guidance=guidance,
            warnings=warnings,
            vlm_trace=vlm_trace,
            vlm_success_model=vlm_success_model,
        )
    finally:
        if trace_session:
            vlm_impl.end_vlm_attempt_trace()


def format_human_report(result: HarnessResult) -> str:
    lines: list[str] = []
    lines.append("=== Swify live VLM harness ===")
    lines.append(f"Image: {result.image_path}")
    lines.append(f"Dimensions: {result.image_width} x {result.image_height}")
    lines.append(f"Provider: {result.provider}")
    lines.append(f"Model: {result.model}")
    if result.vlm_success_model:
        lines.append(f"VLM success model: {result.vlm_success_model}")
    if result.vlm_trace:
        lines.append("")
        lines.append("--- VLM attempt trace ---")
        lines.extend(result.vlm_trace)
    lines.append("")
    lines.append("--- Direct VLM elements ---")
    if not result.vlm_elements:
        lines.append("(none)")
    for i, el in enumerate(result.vlm_elements, start=1):
        b = el.get("bounds") or {}
        lines.append(f"[{i}] role={el.get('role')}")
        lines.append(f"    text={el.get('text')!r}")
        lines.append(f"    description={el.get('description')!r}")
        lines.append(f"    confidence={el.get('confidence')}")
        lines.append(
            f"    bounds: x={b.get('x')}, y={b.get('y')}, "
            f"width={b.get('width')}, height={b.get('height')}"
        )
    lines.append("")
    lines.append("--- Pipeline understanding (VlmScreenUnderstanding) ---")
    lines.append(f"source={result.understanding.get('source')}")
    lines.append(f"elements={len(result.understanding.get('elements') or [])}")
    lines.append("")
    lines.append("--- Grounded target ---")
    g = result.grounded_target
    if g is None:
        lines.append("(none)")
    else:
        if g.bounds:
            lines.append(
                f"bounds: x={g.bounds.x}, y={g.bounds.y}, "
                f"width={g.bounds.width}, height={g.bounds.height}"
            )
        else:
            lines.append("bounds: (none)")
        lines.append(f"description: {g.description}")
        lines.append(f"action: {g.action.value}")
        lines.append(f"coordinate_space: {COORDINATE_SPACE}")
        lines.append(f"confidence: {g.confidence}")
    lines.append("")
    lines.append("--- GuidanceInstruction (desktop overlay) ---")
    if result.guidance:
        lines.append(result.guidance.model_dump_json(indent=2))
    else:
        lines.append("(none)")
    if result.warnings:
        lines.append("")
        lines.append("--- Warnings ---")
        for w in result.warnings:
            lines.append(f"! {w}")
    return "\n".join(lines)
