"""Align guidance targets with desktop capture pixel space (primary monitor MVP)."""

from __future__ import annotations

from app.schemas.common import ScreenCaptureMeta, TargetBounds


def align_bounds_to_capture_space(
    bounds: TargetBounds | None,
    *,
    understanding: dict | None,
    screen: ScreenCaptureMeta | None,
) -> TargetBounds | None:
    """
    Guidance targets must live in the same pixel space as the captured PNG.

    - VLM / heuristic: bounds already in screenshot pixels (see ``image_width``).
    - Deterministic fallback: legacy logical coords (~100% scale); scale up for Retina captures.
    """
    if bounds is None:
        return None

    source = str((understanding or {}).get("source") or "")
    scale = float(screen.scale_factor if screen and screen.scale_factor else 1.0)

    if source == "deterministic_fallback" and scale > 1.0:
        return TargetBounds(
            x=int(round(bounds.x * scale)),
            y=int(round(bounds.y * scale)),
            width=int(round(bounds.width * scale)),
            height=int(round(bounds.height * scale)),
        )

    return bounds
