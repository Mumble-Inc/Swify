"""Vision-backed ``ScreenUnderstanding`` implementation."""

from __future__ import annotations

from typing import Any

from PIL import Image, UnidentifiedImageError

from app.ai.vision.detect import COORDINATE_SPACE, detect_ui_elements
from app.ai.vision.frame_io import resolve_frame_path


class VisionScreenUnderstanding:
    """Analyze a local screenshot and return structured UI element hypotheses."""

    async def analyze_frame(self, image_ref: str, context: dict[str, Any]) -> dict[str, Any]:
        path = resolve_frame_path(image_ref)
        base: dict[str, Any] = {
            "image_ref": image_ref,
            "source": "heuristic",
            "coordinate_space": COORDINATE_SPACE,
            "goal": context.get("goal"),
            "step_id": context.get("step_id"),
            "scenario_id": context.get("scenario_id"),
            "phase": context.get("phase"),
        }
        if path is None:
            return {
                **base,
                "elements": [],
                "error": "frame_not_found",
                "message": "No readable image for frame_ref.",
            }

        try:
            with Image.open(path) as img:
                image = img.convert("RGB")
                width, height = image.size
                elements = detect_ui_elements(image)
        except (OSError, UnidentifiedImageError) as exc:
            return {
                **base,
                "elements": [],
                "error": "frame_load_failed",
                "message": str(exc),
            }

        return {
            **base,
            "elements": elements,
            "frame_path": str(path),
            "vision": True,
            "image_width": width,
            "image_height": height,
        }
