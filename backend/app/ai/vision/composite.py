"""Try vision first, then scenario-specific fallback understanding."""

from __future__ import annotations

from typing import Any

from app.ai.protocols import ScreenUnderstanding


class CompositeScreenUnderstanding:
    def __init__(
        self,
        primary: ScreenUnderstanding,
        fallback: ScreenUnderstanding,
    ) -> None:
        self._primary = primary
        self._fallback = fallback

    async def analyze_frame(self, image_ref: str, context: dict[str, Any]) -> dict[str, Any]:
        primary = await self._primary.analyze_frame(image_ref, context)
        if primary.get("elements"):
            return primary
        fallback = await self._fallback.analyze_frame(image_ref, context)
        if primary.get("error") and fallback.get("elements"):
            fallback = {**fallback, "vision_error": primary.get("error")}
        elif primary.get("error"):
            fallback = {**fallback, "vision_error": primary.get("error")}
        return fallback
