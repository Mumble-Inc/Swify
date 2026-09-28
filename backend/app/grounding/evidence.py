"""Scoring weights, in one table.

Every number that influences target selection lives here with a stated reason. The
previous implementation spread ~30 bare constants across three files that scored the
same candidate in contradictory ways (`grounding._score_element`,
`target_selection._safari_address_geometry_score`, and a separate CV scorer).

Weights are additive and evidence is named, so any decision can be explained by
listing which signals fired rather than by re-deriving arithmetic.
"""

from __future__ import annotations

from enum import StrEnum


class Evidence(StrEnum):
    """A named signal about one candidate."""

    # Positive
    ROLE_MATCH = "role_match"
    TEXT_MATCH = "text_match"
    REGION_MATCH = "region_match"
    ACCESSIBILITY_SOURCE = "accessibility_source"
    SHALLOW_IN_CHROME = "shallow_in_chrome"
    ENABLED = "enabled"

    # Negative
    ROLE_MISMATCH = "role_mismatch"
    TEXT_EXCLUDED = "text_excluded"
    REGION_MISMATCH = "region_mismatch"
    DISABLED = "disabled"
    NO_LABEL = "no_label"
    VLM_SOURCE = "vlm_source"


#: Reasons a candidate is removed from consideration entirely, whatever its score.
class Disqualified(StrEnum):
    WRONG_ROLE = "wrong_role"
    EXCLUDED_TEXT = "excluded_text"
    WRONG_REGION = "wrong_region"
    DEGENERATE_BOUNDS = "degenerate_bounds"
    COVERS_SCREEN = "covers_screen"
    OFF_DISPLAY = "off_display"


WEIGHTS: dict[Evidence, float] = {
    # An exact Accessibility role is the strongest single signal that a control is the
    # right *kind* of thing, so it carries the most weight.
    Evidence.ROLE_MATCH: 0.40,
    # A matching label ("smart search field", "Search") identifies the specific control.
    Evidence.TEXT_MATCH: 0.30,
    # Chrome-vs-content separates a browser's address bar from a search box on the page.
    Evidence.REGION_MATCH: 0.15,
    # Accessibility bounds are reported by the app itself, so they are exact. VLM bounds
    # are estimated from pixels; prefer the former whenever both describe a control.
    Evidence.ACCESSIBILITY_SOURCE: 0.10,
    # In app chrome, the outermost control with the right role is the real one.
    Evidence.SHALLOW_IN_CHROME: 0.05,
    Evidence.ENABLED: 0.02,
    # A disabled control cannot be the next action.
    Evidence.DISABLED: -0.50,
    # An unlabelled control cannot be described to the user with confidence.
    Evidence.NO_LABEL: -0.15,
    # VLM candidates are admissible but never outrank an Accessibility match.
    Evidence.VLM_SOURCE: -0.10,
    # These three normally disqualify; the weights only matter in diagnostics.
    Evidence.ROLE_MISMATCH: -0.40,
    Evidence.TEXT_EXCLUDED: -0.40,
    Evidence.REGION_MISMATCH: -0.20,
}

#: Minimum score to declare TARGET FOUND.
#:
#: A candidate clears this only with a role match plus either a text match or a region
#: match. Role alone (0.40 + 0.10 source + 0.02 enabled = 0.52) is deliberately not
#: enough: "some text field somewhere" is not a teachable target.
MIN_WINNING_SCORE = 0.60

#: Scores within this of the leader are treated as tied, and the tie is broken by
#: choosing the smallest rect. That is what keeps highlights tight when a control is
#: nested inside a larger group that matches equally well.
TIE_BAND = 0.08


def score_for(evidence: list[Evidence]) -> float:
    return sum(WEIGHTS.get(item, 0.0) for item in evidence)
