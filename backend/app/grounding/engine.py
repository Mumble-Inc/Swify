"""Target grounding: CANDIDATES → EVIDENCE → SCORING → AUTHORITATIVE WINNER.

The result is either a target with exact bounds or `found=False`. There is no third
option: grounding never returns an approximate region so the overlay has something to
draw. If nothing clears the bar, the UI says so and tells the user what to change.

Candidate sources, in order of trust:

1. macOS Accessibility — the application's own description of its controls. Exact
   bounds, real roles, real labels.
2. A vision-language model over a captured frame — used only when Accessibility is
   unavailable or describes nothing matching the step.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from app.domain.coordinates import covers_nearly_everything, is_within
from app.domain.observation import AxElement, Observation
from app.domain.plan import Region, TargetQuery
from app.grounding.evidence import (
    MIN_WINNING_SCORE,
    TIE_BAND,
    Disqualified,
    Evidence,
    score_for,
)
from app.schemas.common import TargetBounds


@dataclass
class Candidate:
    """One possible target, with the evidence behind it."""

    source: str
    role: str
    label: str
    bounds: TargetBounds
    evidence: list[Evidence] = field(default_factory=list)
    disqualified: Disqualified | None = None
    depth: int = 0
    in_web_area: bool = False

    @property
    def score(self) -> float:
        return round(score_for(self.evidence), 4)

    @property
    def area(self) -> int:
        return max(0, self.bounds.width) * max(0, self.bounds.height)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "role": self.role,
            "label": self.label,
            "bounds": self.bounds.model_dump(),
            "score": self.score,
            "evidence": [e.value for e in self.evidence],
            "disqualified": self.disqualified.value if self.disqualified else None,
            "depth": self.depth,
            "in_web_area": self.in_web_area,
        }


@dataclass
class GroundingResult:
    """Authoritative answer for one step against one observation."""

    found: bool
    query_semantic: str
    observation_id: str
    target: TargetBounds | None = None
    label: str = ""
    role: str = ""
    source: str = ""
    confidence: float = 0.0
    #: Populated when `found` is False. A machine reason, mapped to user copy upstream.
    reason: str = ""
    candidates: list[Candidate] = field(default_factory=list)
    elapsed_ms: float = 0.0

    def diagnostics(self) -> dict[str, Any]:
        return {
            "found": self.found,
            "semantic": self.query_semantic,
            "observation_id": self.observation_id,
            "target": self.target.model_dump() if self.target else None,
            "label": self.label,
            "role": self.role,
            "source": self.source,
            "confidence": self.confidence,
            "reason": self.reason,
            "elapsed_ms": self.elapsed_ms,
            "candidates": [c.to_dict() for c in self.candidates[:12]],
        }


def _region_of(element: AxElement) -> Region:
    return Region.CONTENT if element.in_web_area else Region.CHROME


def _text_matches(haystack: str, needles: list[str]) -> bool:
    return any(n in haystack for n in needles if n)


def _shallowest_chrome_depth(elements: list[AxElement], roles: set[str]) -> int | None:
    depths = [e.depth for e in elements if not e.in_web_area and e.role in roles]
    return min(depths) if depths else None


def _evaluate_ax_element(
    element: AxElement,
    query: TargetQuery,
    *,
    shallowest_chrome: int | None,
) -> Candidate:
    roles = {r for r in query.roles}
    text = element.searchable_text()
    evidence: list[Evidence] = []
    disqualified: Disqualified | None = None

    if roles and element.role in roles:
        evidence.append(Evidence.ROLE_MATCH)
    elif roles:
        evidence.append(Evidence.ROLE_MISMATCH)
        disqualified = Disqualified.WRONG_ROLE

    if query.text_none and _text_matches(text, query.text_none):
        evidence.append(Evidence.TEXT_EXCLUDED)
        disqualified = disqualified or Disqualified.EXCLUDED_TEXT

    if query.text_any and _text_matches(text, query.text_any):
        evidence.append(Evidence.TEXT_MATCH)

    if query.region == Region.ANY:
        pass
    elif _region_of(element) == query.region:
        evidence.append(Evidence.REGION_MATCH)
    else:
        evidence.append(Evidence.REGION_MISMATCH)
        disqualified = disqualified or Disqualified.WRONG_REGION

    evidence.append(Evidence.ACCESSIBILITY_SOURCE)

    if element.enabled:
        evidence.append(Evidence.ENABLED)
    else:
        evidence.append(Evidence.DISABLED)

    if not element.label.strip():
        evidence.append(Evidence.NO_LABEL)

    if (
        query.prefer_shallow
        and shallowest_chrome is not None
        and not element.in_web_area
        and element.depth == shallowest_chrome
    ):
        evidence.append(Evidence.SHALLOW_IN_CHROME)

    bounds = element.bounds
    if bounds.width <= 0 or bounds.height <= 0:
        disqualified = disqualified or Disqualified.DEGENERATE_BOUNDS

    return Candidate(
        source="accessibility",
        role=element.role,
        label=element.label,
        bounds=bounds,
        evidence=evidence,
        disqualified=disqualified,
        depth=element.depth,
        in_web_area=element.in_web_area,
    )


def ax_candidates(observation: Observation, query: TargetQuery) -> list[Candidate]:
    snapshot = observation.ax
    if not snapshot.usable:
        return []
    shallowest = (
        _shallowest_chrome_depth(snapshot.elements, {r for r in query.roles})
        if query.prefer_shallow
        else None
    )
    return [
        _evaluate_ax_element(el, query, shallowest_chrome=shallowest)
        for el in snapshot.elements
    ]


def _reject_unusable(
    candidates: list[Candidate],
    observation: Observation,
) -> list[Candidate]:
    """Applies geometry rules that hold regardless of the step."""
    display = observation.display
    for candidate in candidates:
        if candidate.disqualified:
            continue
        if covers_nearly_everything(
            candidate.bounds,
            width=display.logical_width,
            height=display.logical_height,
        ):
            candidate.disqualified = Disqualified.COVERS_SCREEN
            continue
        if display.logical_width > 0 and not is_within(
            candidate.bounds,
            x=display.logical_x,
            y=display.logical_y,
            width=display.logical_width,
            height=display.logical_height,
        ):
            candidate.disqualified = Disqualified.OFF_DISPLAY
    return candidates


def select_target(
    observation: Observation,
    query: TargetQuery,
    *,
    extra_candidates: list[Candidate] | None = None,
) -> GroundingResult:
    """Pick the one control the user should act on, or report that none qualifies."""
    started = time.perf_counter()

    candidates = ax_candidates(observation, query)
    if extra_candidates:
        candidates.extend(extra_candidates)
    candidates = _reject_unusable(candidates, observation)
    candidates.sort(key=lambda c: c.score, reverse=True)

    def finish(result: GroundingResult) -> GroundingResult:
        result.elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        result.candidates = candidates
        return result

    if not candidates:
        reason = (
            "accessibility_unavailable"
            if not observation.ax.usable
            else "no_candidates"
        )
        return finish(
            GroundingResult(
                found=False,
                query_semantic=query.semantic,
                observation_id=observation.observation_id,
                reason=reason,
            )
        )

    viable = [c for c in candidates if not c.disqualified]
    if not viable or viable[0].score < MIN_WINNING_SCORE:
        return finish(
            GroundingResult(
                found=False,
                query_semantic=query.semantic,
                observation_id=observation.observation_id,
                reason="no_confident_match",
            )
        )

    # Among near-ties prefer the smallest rect: a nested control beats the group that
    # contains it, which is what keeps the highlight on the field itself.
    leader = viable[0].score
    tied = [c for c in viable if c.score >= leader - TIE_BAND]
    winner = min(tied, key=lambda c: c.area)

    return finish(
        GroundingResult(
            found=True,
            query_semantic=query.semantic,
            observation_id=observation.observation_id,
            target=winner.bounds,
            label=winner.label,
            role=winner.role,
            source=winner.source,
            confidence=min(0.99, winner.score),
        )
    )
