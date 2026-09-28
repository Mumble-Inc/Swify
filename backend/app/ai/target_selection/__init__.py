"""Authoritative per-step target selection from multi-source candidates."""

from app.ai.target_selection.pipeline import (
    _element_to_candidate,
    _safari_address_geometry_score,
    is_browser_address_step,
    select_authoritative_target,
)
from app.ai.target_selection.semantics import (
    StepSemantics,
    TargetSemantic,
    semantics_for_step,
)

# Legacy names (older call sites / docs)
select_step_target = select_authoritative_target


def target_selection_diagnostics(meta: dict) -> dict:
    """Shrink selection meta for API responses."""
    return {
        "step_id": meta.get("step_id"),
        "step_semantics": meta.get("step_semantics"),
        "frame_ref": meta.get("frame_ref"),
        "outcome": meta.get("outcome"),
        "target_confidence_tier": meta.get("target_confidence_tier"),
        "winner": meta.get("winner"),
        "candidate_count": len(meta.get("candidates") or []),
    }


__all__ = [
    "StepSemantics",
    "TargetSemantic",
    "semantics_for_step",
    "select_authoritative_target",
    "select_step_target",
    "target_selection_diagnostics",
    "is_browser_address_step",
    "_element_to_candidate",
    "_safari_address_geometry_score",
]
