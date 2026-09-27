"""ScreenUnderstanding backed by a vision-language model."""

from __future__ import annotations

import logging
from io import BytesIO
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.ai.vision.detect import COORDINATE_SPACE
from app.ai.vision.frame_io import load_frame_bytes, resolve_frame_path
from app.ai.vision.vlm_factory import get_vlm_provider
from app.ai.vision.vlm_protocol import VisionLanguageModel

logger = logging.getLogger(__name__)


class VlmScreenUnderstanding:
    def __init__(self, vlm: VisionLanguageModel | None = None) -> None:
        self._vlm = vlm if vlm is not None else get_vlm_provider()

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
        if self._vlm is None:
            return {
                **base,
                "elements": [],
                "error": "vlm_unavailable",
                "message": "VLM provider not configured.",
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

        try:
            detected = await self._vlm.analyze_screen(
                image_bytes,
                goal=goal,
                step_title=step_title,
                step_description=step_description,
                image_width=width,
                image_height=height,
            )
        except Exception as exc:
            logger.warning("VLM analyze_screen failed: %s", exc)
            return {
                **base,
                "elements": [],
                "error": "vlm_failed",
                "message": str(exc),
            }

        elements = [el.to_element_dict() for el in detected]
        return {
            **base,
            "elements": elements,
            "frame_path": str(path),
            "vlm": True,
            "image_width": width,
            "image_height": height,
        }
