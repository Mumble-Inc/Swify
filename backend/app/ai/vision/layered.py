"""Chain multiple screen understanding strategies in priority order."""

from __future__ import annotations

from typing import Any

from app.ai.protocols import ScreenUnderstanding


class LayeredScreenUnderstanding:
    """Try each layer until one returns elements (VLM → heuristic → scenario fallback)."""

    def __init__(self, *layers: ScreenUnderstanding) -> None:
        if not layers:
            raise ValueError("LayeredScreenUnderstanding requires at least one layer")
        self._layers = layers

    async def analyze_frame(self, image_ref: str, context: dict[str, Any]) -> dict[str, Any]:
        last: dict[str, Any] | None = None
        errors: list[str] = []
        for layer in self._layers:
            result = await layer.analyze_frame(image_ref, context)
            last = result
            if result.get("elements"):
                return result
            err = result.get("error")
            if err:
                errors.append(str(err))
        if last is None:
            return {"elements": [], "error": "no_layers"}
        if errors:
            last = {**last, "layer_errors": errors}
        return last
