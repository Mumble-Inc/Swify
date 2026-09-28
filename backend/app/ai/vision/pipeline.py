"""Normalize screen-understanding pipeline metadata for clients."""

from __future__ import annotations

from typing import Any

_LAYER_SOURCE = {
    "VlmScreenUnderstanding": "vlm",
    "VisionScreenUnderstanding": "heuristic",
    "GoogleSearchFallbackScreenUnderstanding": "scenario_fallback",
    "GenericScreenUnderstanding": "scenario_fallback",
    "IrctcScreenUnderstanding": "scenario_fallback",
}


def layer_label(layer: Any) -> str:
    return _LAYER_SOURCE.get(type(layer).__name__, type(layer).__name__)


def resolve_pipeline_source(understanding: dict[str, Any] | None) -> str:
    if not understanding:
        return "analysis_failed"
    raw = str(understanding.get("source") or "").strip().lower()
    if raw in {"vlm", "heuristic", "deterministic_fallback", "scenario_fallback"}:
        if raw == "deterministic_fallback":
            return "scenario_fallback"
        return raw
    if understanding.get("error"):
        err = str(understanding.get("error"))
        if err in {"vlm_unavailable", "vlm_exhausted", "vlm_empty", "vlm_failed"}:
            return err
        return "analysis_failed"
    elements = understanding.get("elements") or []
    if not elements:
        return "no_elements"
    return "unknown"
