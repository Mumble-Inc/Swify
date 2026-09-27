"""Vision-language model interface for screen understanding."""

from __future__ import annotations

from typing import Protocol

from app.ai.vision.elements import DetectedUIElement


class VisionLanguageModel(Protocol):
    async def analyze_screen(
        self,
        image: bytes,
        *,
        goal: str,
        step_title: str,
        step_description: str,
        image_width: int,
        image_height: int,
    ) -> list[DetectedUIElement]:
        """Return detected interactive UI elements in screenshot pixel coordinates."""
