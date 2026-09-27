"""Deterministic VLM for tests and local demos (no network)."""

from __future__ import annotations

from app.ai.vision.elements import DetectedUIElement, ElementBounds, UIRole


class MockVisionLanguageModel:
    """Returns configured elements or a default Google search box."""

    def __init__(self, elements: list[DetectedUIElement] | None = None) -> None:
        self._elements = elements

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
        if self._elements is not None:
            return list(self._elements)
        return [
            DetectedUIElement(
                role=UIRole.SEARCH_BOX,
                description="Google search input field",
                text="Search",
                bounds=ElementBounds(x=150, y=260, width=380, height=44),
                confidence=0.92,
            )
        ]
