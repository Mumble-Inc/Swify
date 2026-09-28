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
        from app.ai.vision.pipeline import layer_label

        last: dict[str, Any] | None = None
        errors: list[str] = []
        attempts: list[dict[str, Any]] = []
        preserved_chrome_validation: dict[str, Any] | None = None
        for layer in self._layers:
            result = await layer.analyze_frame(image_ref, context)
            last = result
            if result.get("chrome_validation"):
                preserved_chrome_validation = result["chrome_validation"]
            attempt_row: dict[str, Any] = {
                "layer": layer_label(layer),
                "source": result.get("source"),
                "error": result.get("error"),
                "message": result.get("message"),
                "element_count": len(result.get("elements") or []),
            }
            if result.get("vlm_attempts"):
                attempt_row["vlm_attempts"] = result.get("vlm_attempts")
                attempt_row["vlm_trace"] = result.get("vlm_trace")
                attempt_row["vlm_success_model"] = result.get("vlm_success_model")
            attempts.append(attempt_row)
            if result.get("elements"):
                out = {**result, "layer_attempts": attempts}
                if preserved_chrome_validation and not out.get("chrome_validation"):
                    out["chrome_validation"] = preserved_chrome_validation
                return out
            err = result.get("error")
            if err:
                errors.append(str(err))
        if last is None:
            return {"elements": [], "error": "no_layers", "layer_attempts": attempts}
        merged = {**(last or {}), "layer_attempts": attempts}
        if preserved_chrome_validation:
            merged["chrome_validation"] = preserved_chrome_validation
        if errors:
            merged["layer_errors"] = errors
        return merged
