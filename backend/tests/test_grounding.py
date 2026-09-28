"""Target selection: precision, confidence, and refusing to invent a target."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.domain.observation import AxAvailability, AxSnapshot
from app.domain.plan import Region, TargetQuery
from app.grounding.engine import select_target
from app.grounding.evidence import Disqualified, Evidence
from app.planning.queries import BROWSER_ADDRESS_FIELD, PAGE_SEARCH_INPUT
from app.schemas.common import TargetBounds
from tests.conftest import element, observation, safari_snapshot


class TestAddressBarGrounding:
    def test_finds_safari_address_bar_with_exact_bounds(self):
        result = select_target(observation(), BROWSER_ADDRESS_FIELD)
        assert result.found
        # Exactly what Accessibility reported — no estimation, no rounding drift.
        assert result.target == TargetBounds(x=460, y=55, width=541, height=31)
        assert result.source == "accessibility"

    def test_unlabelled_chrome_search_field_still_matches(self):
        # Safari sometimes reports the field with an AXSearchField subrole and no
        # description. Role + humanized subrole + chrome region must still win.
        bar = element("AXTextField", "", 460, 55, 541, 31, depth=3).model_copy(
            update={"subrole": "AXSearchField"}
        )
        snapshot = AxSnapshot(
            availability=AxAvailability.OK,
            app_name="Safari",
            window_width=1470,
            window_height=839,
            elements=[bar],
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert result.found
        assert result.target == TargetBounds(x=460, y=55, width=541, height=31)

    def test_does_not_highlight_the_whole_toolbar(self):
        # A toolbar group spanning the window is present and could plausibly match.
        snapshot = safari_snapshot(
            extra=[element("AXTextField", "toolbar", 0, 37, 1470, 52, depth=2)]
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert result.found
        assert result.target.width == 541, "should prefer the field, not the strip"

    def test_rejects_left_toolbar_buttons(self):
        result = select_target(observation(), BROWSER_ADDRESS_FIELD)
        winner_label = result.label
        assert winner_label == "smart search field"
        back = next(c for c in result.candidates if c.label == "Go back")
        assert back.disqualified == Disqualified.WRONG_ROLE

    def test_prefers_nested_field_over_containing_group(self):
        # Same label and role at two depths: the smaller rect must win.
        snapshot = safari_snapshot(
            extra=[
                element("AXTextField", "smart search field", 434, 37, 603, 52, depth=2)
            ]
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert result.target == TargetBounds(x=460, y=55, width=541, height=31)

    def test_chrome_region_excludes_page_content(self):
        # A page search box must never be offered as the address bar.
        snapshot = safari_snapshot(
            extra=[
                element(
                    "AXTextField",
                    "Search",
                    400,
                    400,
                    600,
                    44,
                    depth=9,
                    in_web_area=True,
                )
            ]
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert result.target.y == 55
        page_box = next(
            c for c in result.candidates if c.in_web_area and c.label == "Search"
        )
        assert page_box.disqualified == Disqualified.WRONG_REGION


class TestPageSearchGrounding:
    def test_finds_google_search_box_in_content(self):
        snapshot = safari_snapshot(
            window_title="Google",
            extra=[
                element(
                    "AXTextField",
                    "Search",
                    435,
                    340,
                    600,
                    44,
                    depth=9,
                    in_web_area=True,
                )
            ],
        )
        result = select_target(observation(snapshot), PAGE_SEARCH_INPUT)
        assert result.found
        assert result.target == TargetBounds(x=435, y=340, width=600, height=44)

    def test_address_bar_is_excluded_by_text_none(self):
        # Only the address bar exists; the page-search query must find nothing rather
        # than settle for the nearest text field.
        result = select_target(observation(), PAGE_SEARCH_INPUT)
        assert not result.found
        address = next(c for c in result.candidates if c.label == "smart search field")
        assert address.disqualified in {
            Disqualified.EXCLUDED_TEXT,
            Disqualified.WRONG_REGION,
        }


class TestTargetNotFound:
    def test_permission_denied_reports_accessibility_unavailable(self):
        snapshot = AxSnapshot(availability=AxAvailability.PERMISSION_DENIED)
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found
        assert result.reason == "accessibility_unavailable"
        assert result.target is None

    def test_empty_snapshot_finds_nothing(self):
        snapshot = AxSnapshot(availability=AxAvailability.OK, elements=[])
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found
        assert result.target is None

    def test_no_matching_role_is_not_a_target(self):
        snapshot = AxSnapshot(
            availability=AxAvailability.OK,
            app_name="Notes",
            window_width=1470,
            window_height=839,
            elements=[element("AXButton", "New Note", 20, 60, 100, 30)],
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found
        assert result.reason == "no_confident_match"

    def test_role_alone_is_insufficient(self):
        # An unlabelled text field in an unknown region must not become the target.
        snapshot = AxSnapshot(
            availability=AxAvailability.OK,
            window_width=1470,
            window_height=839,
            elements=[element("AXTextField", "", 300, 300, 200, 24, in_web_area=True)],
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found

    def test_full_screen_candidate_is_disqualified(self):
        snapshot = AxSnapshot(
            availability=AxAvailability.OK,
            window_width=1470,
            window_height=956,
            elements=[
                element("AXTextField", "smart search field", 0, 0, 1470, 956, depth=1)
            ],
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found
        assert result.candidates[0].disqualified == Disqualified.COVERS_SCREEN

    def test_offscreen_candidate_is_disqualified(self):
        snapshot = AxSnapshot(
            availability=AxAvailability.OK,
            window_width=1470,
            window_height=839,
            elements=[
                element("AXTextField", "smart search field", 3000, 55, 541, 31)
            ],
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found
        assert result.candidates[0].disqualified == Disqualified.OFF_DISPLAY

    def test_disabled_control_does_not_win(self):
        snapshot = AxSnapshot(
            availability=AxAvailability.OK,
            window_width=1470,
            window_height=839,
            elements=[
                element(
                    "AXTextField",
                    "smart search field",
                    460,
                    55,
                    541,
                    31,
                    enabled=False,
                )
            ],
        )
        result = select_target(observation(snapshot), BROWSER_ADDRESS_FIELD)
        assert not result.found


class TestEvidence:
    def test_winner_exposes_its_signals(self):
        result = select_target(observation(), BROWSER_ADDRESS_FIELD)
        winner = next(
            c for c in result.candidates if c.label == "smart search field"
        )
        assert Evidence.ROLE_MATCH in winner.evidence
        assert Evidence.TEXT_MATCH in winner.evidence
        assert Evidence.REGION_MATCH in winner.evidence
        assert Evidence.ACCESSIBILITY_SOURCE in winner.evidence

    def test_diagnostics_are_serialisable(self):
        import json

        result = select_target(observation(), BROWSER_ADDRESS_FIELD)
        json.dumps(result.diagnostics())

    def test_confidence_is_bounded(self):
        result = select_target(observation(), BROWSER_ADDRESS_FIELD)
        assert 0.0 < result.confidence <= 0.99


class TestVlmCandidatesRankBelowAccessibility:
    def test_accessibility_wins_when_both_present(self):
        from app.grounding.engine import Candidate

        vlm = Candidate(
            source="vlm",
            role="AXTextField",
            label="address",
            bounds=TargetBounds(x=400, y=50, width=600, height=40),
            evidence=[
                Evidence.ROLE_MATCH,
                Evidence.TEXT_MATCH,
                Evidence.VLM_SOURCE,
                Evidence.ENABLED,
            ],
        )
        result = select_target(
            observation(), BROWSER_ADDRESS_FIELD, extra_candidates=[vlm]
        )
        assert result.source == "accessibility"

    def test_vlm_wins_when_accessibility_is_empty(self):
        from app.grounding.engine import Candidate

        snapshot = AxSnapshot(availability=AxAvailability.PERMISSION_DENIED)
        vlm = Candidate(
            source="vlm",
            role="AXTextField",
            label="address",
            bounds=TargetBounds(x=460, y=55, width=541, height=31),
            evidence=[
                Evidence.ROLE_MATCH,
                Evidence.TEXT_MATCH,
                Evidence.VLM_SOURCE,
                Evidence.ENABLED,
            ],
        )
        result = select_target(
            observation(snapshot), BROWSER_ADDRESS_FIELD, extra_candidates=[vlm]
        )
        assert result.found
        assert result.source == "vlm"


def test_query_without_roles_is_rejected_at_construction():
    # Scoring cannot reach the confidence bar without a role match, so a roleless
    # query is a spec error rather than something that silently finds nothing.
    with pytest.raises(ValidationError):
        TargetQuery(semantic="anything", text_any=["smart search"], region=Region.CHROME)


def test_ax_subrole_is_humanized_for_matching():
    from app.domain.observation import _humanize_ax

    assert _humanize_ax("AXSearchField") == "search field"
    assert _humanize_ax("smart search field") == "smart search field"
