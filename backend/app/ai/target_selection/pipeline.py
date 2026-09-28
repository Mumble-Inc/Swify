"""Authoritative per-step target selection (semantic fusion of VLM, AX, CV)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from app.ai.deterministic.google_search import NAV_ENTER_GOOGLE, NAV_OPEN_ADDRESS
from app.ai.grounding import _empty_grounded, _grounded_from_element
from app.ai.platform.macos_accessibility import enumerate_safari_address_fields
from app.ai.target_selection.semantics import (
    StepSemantics,
    TargetSemantic,
    semantics_for_step,
)
from app.ai.vision.address_candidates import generate_address_bar_candidates, pick_address_bar_candidate
from app.ai.vision.chrome_bounds import (
    browser_address_bar_max_center_y,
    browser_chrome_top_min,
    chrome_field_geometry_valid,
)
from app.schemas.common import GroundedTarget, GuidanceAction, TaskStep


@dataclass
class ScoredCandidate:
    source: str
    role: str
    label: str
    bounds: dict[str, int]
    confidence: float
    score: float
    semantic_match: float
    geometry_match: float
    ax_match: float
    negative_evidence: list[str]
    positive_evidence: list[str]
    rejected: bool = False
    reject_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "role": self.role,
            "label": self.label,
            "bounds": self.bounds,
            "confidence": round(self.confidence, 3),
            "score": round(self.score, 3),
            "semantic_match": round(self.semantic_match, 3),
            "geometry_match": round(self.geometry_match, 3),
            "ax_match": round(self.ax_match, 3),
            "positive_evidence": self.positive_evidence,
            "negative_evidence": self.negative_evidence,
            "rejected": self.rejected,
            "reject_reason": self.reject_reason,
        }


def _safari_address_geometry_score(
    bounds: dict[str, int],
    *,
    image_width: int,
    image_height: int,
) -> tuple[float, list[str], list[str]]:
    """Relational geometry priors — no fixed coordinates."""
    x = int(bounds.get("x", 0))
    y = int(bounds.get("y", 0))
    w = int(bounds.get("width", 0))
    h = int(bounds.get("height", 0))
    if w <= 0 or h <= 0:
        return 0.0, [], ["empty_bounds"]

    pos: list[str] = []
    neg: list[str] = []
    score = 0.0
    cx = x + w / 2
    width_frac = w / image_width
    height_frac = h / image_height
    center_x_frac = cx / image_width

    # Central address field vs left navigation cluster
    if 0.32 <= center_x_frac <= 0.78:
        score += 0.42
        pos.append("center_toolbar")
    elif center_x_frac < 0.22:
        score -= 0.55
        neg.append("left_nav_cluster")
    elif center_x_frac < 0.30:
        score -= 0.35
        neg.append("left_toolbar")

    if 0.20 <= width_frac <= 0.52:
        score += 0.38
        pos.append("address_width")
    elif width_frac > 0.58:
        score -= 0.5
        neg.append("giant_toolbar_strip")
    elif width_frac < 0.12:
        score -= 0.45
        neg.append("tiny_control")

    if w < 100 and center_x_frac < 0.35:
        score -= 0.6
        neg.append("small_left_icon")

    if 18 <= h <= 52:
        score += 0.2
        pos.append("field_height")
    elif h < 14:
        score -= 0.4
        neg.append("too_short")

    aspect = w / max(h, 1)
    if aspect >= 6:
        score += 0.12
        pos.append("wide_field_aspect")

    menu_bottom = max(52, int(round(image_height * 0.034)))
    if y < menu_bottom:
        score -= 0.7
        neg.append("menu_bar")

    chrome_top = browser_chrome_top_min(image_height)
    max_cy = browser_address_bar_max_center_y(image_height)
    cy = y + h / 2
    if cy < chrome_top:
        score -= 0.35
        neg.append("above_chrome")
    if cy > max_cy:
        score -= 0.25
        neg.append("below_chrome_band")

    return score, pos, neg


def _element_to_candidate(
    el: dict[str, Any],
    *,
    source: str,
    image_width: int,
    image_height: int,
    step_sem: StepSemantics,
) -> ScoredCandidate | None:
    role = str(el.get("role") or "unknown").lower()
    bounds_raw = el.get("bounds") or {}
    try:
        bounds = {
            "x": int(bounds_raw["x"]),
            "y": int(bounds_raw["y"]),
            "width": int(bounds_raw["width"]),
            "height": int(bounds_raw["height"]),
        }
    except (KeyError, TypeError, ValueError):
        return None

    label = str(el.get("label") or el.get("text") or "")
    conf = float(el.get("confidence", 0.5))

    semantic = step_sem.semantic
    allowed = step_sem.allowed_roles
    sem = 0.0
    if semantic == TargetSemantic.BROWSER_ADDRESS_FIELD:
        if role in allowed:
            sem += 0.45
        if role in {"button", "icon", "tab", "link"}:
            sem -= 0.5
    elif role in allowed:
        sem += 0.35

    geom, pos_g, neg_g = _safari_address_geometry_score(
        bounds, image_width=image_width, image_height=image_height
    )
    ax_match = 0.0
    if source.startswith("macos_accessibility"):
        ax_match = 0.55
    if source == "vlm_chrome_refine":
        geom += 0.15

    neg = list(neg_g)
    pos = list(pos_g)

    score = conf * 0.25 + sem + geom * 0.55 + ax_match
    rejected = False
    reason = None

    width_frac = bounds["width"] / image_width
    if source == "content_run_cluster" and width_frac > 0.35:
        neg.append("content_run_wide")
        rejected = True
        reason = "content_run_wide"
        score -= 0.85

    if semantic == TargetSemantic.BROWSER_ADDRESS_FIELD:
        ok, vreason = chrome_field_geometry_valid(
            bounds,
            image_width=image_width,
            image_height=image_height,
            role="address_bar",
        )
        if not ok:
            rejected = True
            reason = vreason
            score -= 0.4
        if "left_nav_cluster" in neg or "small_left_icon" in neg:
            if center_x := bounds["x"] + bounds["width"] // 2:
                if center_x < image_width * 0.28 and bounds["width"] < image_width * 0.15:
                    rejected = True
                    reason = "left_icon_control"

    return ScoredCandidate(
        source=source,
        role=role if role != "unknown" else "address_bar",
        label=label or "Address field",
        bounds=bounds,
        confidence=conf,
        score=score,
        semantic_match=sem,
        geometry_match=geom,
        ax_match=ax_match,
        positive_evidence=pos,
        negative_evidence=neg,
        rejected=rejected,
        reject_reason=reason,
    )


def _collect_candidates(
    step: TaskStep,
    understanding: dict[str, Any],
    *,
    image_path: Path | None,
) -> list[ScoredCandidate]:
    step_sem = semantics_for_step(step.id)
    image_width = int(understanding.get("image_width") or 0)
    image_height = int(understanding.get("image_height") or 0)
    if (image_width <= 0 or image_height <= 0) and image_path and image_path.is_file():
        try:
            with Image.open(image_path) as img:
                image_width, image_height = img.size
        except OSError:
            pass
    if image_width <= 0 or image_height <= 0:
        return []

    pool: list[ScoredCandidate] = []

    for el in understanding.get("elements") or []:
        src = str(el.get("_recovery_source") or understanding.get("source") or "vlm")
        cand = _element_to_candidate(
            el,
            source=src,
            image_width=image_width,
            image_height=image_height,
            step_sem=step_sem,
        )
        if cand:
            pool.append(cand)

    if step_sem.semantic == TargetSemantic.BROWSER_ADDRESS_FIELD:
        ox = int(understanding.get("capture_origin_x") or 0)
        oy = int(understanding.get("capture_origin_y") or 0)
        for row in enumerate_safari_address_fields():
            raw_b = dict(row["bounds"])
            ax_bounds = {
                "x": int(raw_b["x"]) - ox,
                "y": int(raw_b["y"]) - oy,
                "width": int(raw_b["width"]),
                "height": int(raw_b["height"]),
            }
            cand = _element_to_candidate(
                {
                    "role": row.get("role", "text_field"),
                    "label": row.get("label", "Safari address field"),
                    "bounds": ax_bounds,
                    "confidence": float(row.get("confidence", 0.9)),
                },
                source="macos_accessibility",
                image_width=image_width,
                image_height=image_height,
                step_sem=step_sem,
            )
            if cand:
                pool.append(cand)

        if image_path and image_path.is_file():
            try:
                with Image.open(image_path) as img:
                    rgb = img.convert("RGB")
                chrome_top = browser_chrome_top_min(image_height)
                chrome_max = browser_address_bar_max_center_y(image_height)
                raw_cands, _ = generate_address_bar_candidates(
                    rgb,
                    chrome_top=chrome_top,
                    chrome_bottom=chrome_max,
                    include_accessibility=False,
                )
                winner, _ = pick_address_bar_candidate(
                    [c for c in raw_cands if not c.rejected],
                    min_score=0.55,
                )
                for c in raw_cands:
                    el = c.to_element()
                    cand = _element_to_candidate(
                        el,
                        source=str(c.source),
                        image_width=image_width,
                        image_height=image_height,
                        step_sem=step_sem,
                    )
                    if cand:
                        pool.append(cand)
            except OSError:
                pass

    return pool


def select_authoritative_target(
    step: TaskStep,
    understanding: dict[str, Any] | None,
    *,
    image_path: Path | None = None,
    default_action: GuidanceAction = GuidanceAction.CLICK,
) -> tuple[GroundedTarget, dict[str, Any]]:
    """Pick one target for the active step semantics."""
    t0 = time.perf_counter()
    meta: dict[str, Any] = {
        "step_id": step.id,
        "step_semantics": semantics_for_step(step.id).semantic.value,
        "frame_ref": understanding.get("image_ref") if understanding else None,
    }
    if not understanding:
        return _empty_grounded(step, default_action, reason="no_understanding"), meta

    if image_path is None:
        fp = understanding.get("frame_path") or understanding.get("image_ref")
        if fp:
            image_path = Path(str(fp))

    candidates = _collect_candidates(step, understanding, image_path=image_path)
    meta["candidate_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    meta["candidates"] = [c.to_dict() for c in sorted(candidates, key=lambda c: c.score, reverse=True)]

    viable = [c for c in candidates if not c.rejected]
    viable.sort(key=lambda c: (c.score, -c.bounds["width"]), reverse=True)

    step_sem = semantics_for_step(step.id)
    min_score = step_sem.min_score

    if not viable or viable[0].score < min_score:
        fallback_source = str(understanding.get("source") or "")
        if fallback_source == "deterministic_fallback" and understanding.get("elements"):
            el = understanding["elements"][0]
            grounded = _grounded_from_element(step, el, default_action)
            grounded.element_role = "deterministic_fallback"
            meta["winner"] = {"source": fallback_source, "role": el.get("role")}
            meta["outcome"] = "deterministic_fallback"
            return grounded, meta
        meta["winner"] = None
        meta["outcome"] = "no_confident_target"
        return _empty_grounded(step, default_action, reason="no_confident_target"), meta

    # Prefer narrower among near-tied top scores (tight highlight)
    top = viable[0].score
    close = [c for c in viable if c.score >= top - 0.06]
    close.sort(key=lambda c: (c.bounds["width"], -c.score))
    winner = close[0]
    meta["winner"] = winner.to_dict()
    meta["outcome"] = "selected"
    meta["target_confidence_tier"] = (
        "high" if winner.score >= 0.85 and winner.ax_match > 0 else "medium"
    )

    element = {
        "role": winner.role,
        "label": winner.label,
        "bounds": winner.bounds,
        "confidence": min(0.98, winner.score),
    }
    grounded = _grounded_from_element(step, element, default_action, confidence=winner.score)
    grounded.element_role = f"{winner.source}:{winner.role}"
    return grounded, meta


def is_browser_address_step(step_id: str) -> bool:
    return step_id in {NAV_OPEN_ADDRESS, NAV_ENTER_GOOGLE}
