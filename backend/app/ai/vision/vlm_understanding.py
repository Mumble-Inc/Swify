"""ScreenUnderstanding backed by a vision-language model."""

from __future__ import annotations

import logging
import time
from io import BytesIO
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.ai.vision.detect import COORDINATE_SPACE
from app.ai.vision.frame_io import load_frame_bytes, resolve_frame_path
from app.ai.vision.chrome_bounds import validate_and_recover_vlm_elements
from app.ai.vision.vlm_refine import refine_nav_open_address_bar
from app.ai.vision.vlm_factory import get_vlm_provider
from app.ai.vision.vlm_protocol import VisionLanguageModel

logger = logging.getLogger(__name__)


def _vlm_attempt_trace(vlm: VisionLanguageModel | None) -> dict[str, Any]:
    if vlm is None or not hasattr(vlm, "attempt_log"):
        return {}
    log = vlm.attempt_log
    return {
        "vlm_attempts": [
            {
                "model": a.model,
                "outcome": a.outcome,
                "http_status": a.http_status,
                "reason": a.reason,
                "next_model": a.next_model,
            }
            for a in log.attempts
        ],
        "vlm_success_model": log.success_model,
        "vlm_trace": log.format_lines(),
    }


class VlmScreenUnderstanding:
    def __init__(self, vlm: VisionLanguageModel | None = None) -> None:
        # ponytail: resolve provider per request so import-time env does not stick vlm_unavailable
        self._vlm_override = vlm

    def _resolve_vlm(self) -> VisionLanguageModel | None:
        if self._vlm_override is not None:
            return self._vlm_override
        return get_vlm_provider()

    async def analyze_frame(self, image_ref: str, context: dict[str, Any]) -> dict[str, Any]:
        base: dict[str, Any] = {
            "image_ref": image_ref,
            "source": "vlm",
            "coordinate_space": COORDINATE_SPACE,
            "goal": context.get("goal"),
            "step_id": context.get("step_id"),
            "scenario_id": context.get("scenario_id"),
            "phase": context.get("phase"),
        }
        vlm = self._resolve_vlm()
        if vlm is None:
            return {
                **base,
                "elements": [],
                "error": "vlm_unavailable",
                "message": (
                    "VLM provider not configured (set SWIFY_VLM_PROVIDER=openrouter "
                    "and OPENROUTER_API_KEY)."
                ),
            }

        path = resolve_frame_path(image_ref)
        if path is None:
            return {
                **base,
                "elements": [],
                "error": "frame_not_found",
                "message": "No readable image for frame_ref.",
            }

        try:
            image_bytes = load_frame_bytes(path)
            with Image.open(BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")
                width, height = rgb.size
            from app.ai.vision.image_prepare import prepare_frame_for_vlm

            prepared = prepare_frame_for_vlm(rgb)
            image_bytes = prepared.png_bytes
            sent_w, sent_h = prepared.sent_width, prepared.sent_height
            image_prep_meta = prepared.to_meta()
        except (OSError, UnidentifiedImageError) as exc:
            return {
                **base,
                "elements": [],
                "error": "frame_load_failed",
                "message": str(exc),
            }

        goal = str(context.get("goal") or "")
        step_title = str(context.get("step_title") or context.get("step_id") or "")
        step_description = str(context.get("step_description") or "")

        vlm_ms: float | None = None
        try:
            t_vlm = time.perf_counter()
            detected = await vlm.analyze_screen(
                image_bytes,
                goal=goal,
                step_title=step_title,
                step_description=step_description,
                image_width=sent_w,
                image_height=sent_h,
            )
            vlm_ms = round((time.perf_counter() - t_vlm) * 1000, 2)
        except Exception as exc:
            logger.warning("VLM analyze_screen failed: %s", exc)
            return {
                **base,
                "elements": [],
                "error": "vlm_failed",
                "message": str(exc),
                **_vlm_attempt_trace(vlm),
            }

        elements = []
        for el in detected:
            row = el.to_element_dict()
            b = dict(row.get("bounds") or {})
            if b and image_prep_meta.get("resized"):
                mapped = prepared.map_bounds_to_source(b)
                row["bounds"] = mapped
            elements.append(row)
        page = getattr(vlm, "last_page_context", None)
        trace = _vlm_attempt_trace(vlm)
        if not elements:
            return {
                **base,
                "elements": [],
                "frame_path": str(path),
                "vlm": True,
                "image_width": width,
                "image_height": height,
                "error": "vlm_exhausted" if trace.get("vlm_attempts") else "vlm_empty",
                "message": (
                    "All configured free vision models failed or returned no UI elements."
                    if trace.get("vlm_attempts")
                    else "VLM returned zero elements."
                ),
                **trace,
            }
        elements, chrome_meta = validate_and_recover_vlm_elements(
            elements,
            context,
            path,
            width,
            height,
        )
        elements, refine_meta = await refine_nav_open_address_bar(
            elements,
            context=context,
            image_path=path,
            image_width=width,
            image_height=height,
            vlm=vlm,
        )
        if refine_meta.get("ran"):
            chrome_meta = {**chrome_meta, "vlm_refine": refine_meta}
            if refine_meta.get("outcome") == "success":
                chrome_meta["final_target_source"] = "vlm_chrome_refine"
                chrome_meta["final_bounds"] = refine_meta.get("chosen_bounds")
        out = {
            **base,
            "elements": elements,
            "frame_path": str(path),
            "vlm": True,
            "image_width": width,
            "image_height": height,
            "image_prepare": image_prep_meta,
            "chrome_validation": chrome_meta,
            "vlm_ms": vlm_ms,
            **trace,
        }
        if page:
            out["page"] = page
        if not elements and chrome_meta.get("rejected_vlm"):
            out["error"] = "chrome_bounds_rejected"
            out["message"] = "Browser chrome targets failed validation; no confident recovery."
        return out
