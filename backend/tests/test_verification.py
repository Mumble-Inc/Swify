"""Step verification: right requirement, real evidence, no self-reported success."""

from __future__ import annotations

from app.domain.observation import AxAvailability, AxFocus, AxSnapshot
from app.domain.plan import (
    PlannedStep,
    VerificationKind,
    VerificationSpec,
)
from app.planning.queries import BROWSER_ADDRESS_FIELD, PAGE_SEARCH_INPUT
from app.schemas.common import TargetBounds
from app.verification.engine import Outcome, verify_step
from tests.conftest import (
    SAFARI_ADDRESS_BAR,
    element,
    focus_nowhere,
    focus_on,
    observation,
    safari_snapshot,
)

ADDRESS_BOUNDS = TargetBounds(x=460, y=55, width=541, height=31)


def focus_step() -> PlannedStep:
    return PlannedStep(
        id="focus-address-bar",
        index=0,
        title="Open the address bar",
        instruction="Click the address bar",
        target=BROWSER_ADDRESS_FIELD,
        verify=VerificationSpec(kind=VerificationKind.TARGET_FOCUSED),
    )


class TestTargetFocused:
    def test_passes_when_the_taught_control_has_focus(self):
        outcome = verify_step(
            focus_step(),
            observation(focus=focus_on(SAFARI_ADDRESS_BAR)),
            taught_target=ADDRESS_BOUNDS,
        )
        assert outcome.outcome == Outcome.PASSED
        assert "focus_role_match" in outcome.evidence

    def test_pending_before_the_user_clicks(self):
        outcome = verify_step(
            focus_step(),
            observation(focus=focus_nowhere()),
            taught_target=ADDRESS_BOUNDS,
        )
        assert outcome.outcome == Outcome.PENDING

    def test_pending_when_a_different_text_field_has_focus(self):
        # Focus landed in a page search box, not the address bar we taught.
        other = element(
            "AXTextField", "Search", 435, 340, 600, 44, depth=9, in_web_area=True
        )
        outcome = verify_step(
            focus_step(),
            observation(focus=focus_on(other)),
            taught_target=ADDRESS_BOUNDS,
        )
        assert outcome.outcome == Outcome.PENDING

    def test_passes_on_label_match_even_if_the_rect_moved(self):
        # The window was dragged between guidance and the click; the label still
        # identifies the same control.
        moved = SAFARI_ADDRESS_BAR.model_copy(update={"x": 900.0, "y": 300.0})
        outcome = verify_step(
            focus_step(),
            observation(focus=focus_on(moved)),
            taught_target=ADDRESS_BOUNDS,
        )
        assert outcome.outcome == Outcome.PASSED
        assert "focus_label_match" in outcome.evidence

    def test_excluded_label_cannot_satisfy_a_page_search_step(self):
        # Regression: Safari's address bar is labelled "smart search field", and a
        # step targeting the *page* search box accepts AXTextField and matches on
        # "search". Without honouring `text_none` the address bar satisfied it, so
        # focusing the address bar advanced two extra steps.
        page_step = PlannedStep(
            id="focus-search-box",
            index=2,
            title="Focus the search box",
            instruction="Click the search box",
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(kind=VerificationKind.TARGET_FOCUSED),
        )
        outcome = verify_step(
            page_step,
            observation(focus=focus_on(SAFARI_ADDRESS_BAR)),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PENDING
        assert "focus_label_excluded" in outcome.evidence

    def test_the_real_page_search_box_still_passes(self):
        page_step = PlannedStep(
            id="focus-search-box",
            index=2,
            title="Focus the search box",
            instruction="Click the search box",
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(kind=VerificationKind.TARGET_FOCUSED),
        )
        box = element(
            "AXTextField", "Search", 435, 340, 600, 44, depth=9, in_web_area=True
        )
        outcome = verify_step(
            page_step,
            observation(focus=focus_on(box, window_title="Google")),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PASSED

    def test_role_alone_is_not_enough(self):
        unlabelled = element("AXTextField", "", 20, 700, 300, 24)
        outcome = verify_step(
            focus_step(),
            observation(focus=focus_on(unlabelled)),
            taught_target=ADDRESS_BOUNDS,
        )
        assert outcome.outcome == Outcome.PENDING

    def test_fails_when_accessibility_is_revoked(self):
        # Waiting would never resolve, so this is a failure rather than pending.
        denied = AxFocus(availability=AxAvailability.PERMISSION_DENIED)
        outcome = verify_step(
            focus_step(), observation(focus=denied), taught_target=ADDRESS_BOUNDS
        )
        assert outcome.outcome == Outcome.FAILED
        assert "accessibility_denied" in outcome.evidence


class TestNoSelfReportedSuccess:
    """The client cannot assert that a step is done."""

    def test_client_supplied_confirmation_fields_are_ignored(self):
        obs = observation(focus=focus_nowhere())
        # Fields the old verifier honoured: user_confirmed_step, address_bar_focused,
        # and a click event for the step. They are not part of the schema any more, so
        # attaching them changes nothing.
        payload = obs.model_dump()
        payload["user_confirmed_step"] = True
        payload["address_bar_focused"] = True
        outcome = verify_step(
            focus_step(), obs, taught_target=ADDRESS_BOUNDS
        )
        assert outcome.outcome == Outcome.PENDING

    def test_a_step_is_verified_against_its_own_requirement(self):
        # Google being open does not prove the address bar was focused.
        obs = observation(
            safari_snapshot(url="https://www.google.com/", window_title="Google"),
            focus=focus_nowhere(window_title="Google"),
        )
        outcome = verify_step(focus_step(), obs, taught_target=ADDRESS_BOUNDS)
        assert outcome.outcome == Outcome.PENDING


class TestWindowTitle:
    def step(self) -> PlannedStep:
        return PlannedStep(
            id="navigate-to-google",
            index=1,
            title="Go to Google",
            instruction="Type google.com and press Return",
            target=BROWSER_ADDRESS_FIELD,
            verify=VerificationSpec(
                kind=VerificationKind.WINDOW_TITLE_CONTAINS, expected=["google"]
            ),
        )

    def test_passes_once_the_page_title_matches(self):
        outcome = verify_step(
            self.step(),
            observation(focus=focus_nowhere(window_title="Google")),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PASSED

    def test_pending_on_a_different_page(self):
        outcome = verify_step(
            self.step(),
            observation(focus=focus_nowhere(window_title="Example Domain")),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PENDING

    def test_search_results_require_matching_query_not_generic_title(self):
        step = PlannedStep(
            id="run-search",
            index=3,
            title="Run the search",
            instruction="Type swift tutorial",
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(
                kind=VerificationKind.SEARCH_QUERY_SUBMITTED,
                expected_value="swift tutorial",
            ),
        )
        homepage = verify_step(
            step, observation(focus=focus_nowhere(window_title="Google")), taught_target=None
        )
        wrong = verify_step(
            step,
            observation(
                focus=focus_nowhere(window_title="cute puppy pictures - Google Search")
            ),
            taught_target=None,
        )
        right = verify_step(
            step,
            observation(
                focus=focus_nowhere(window_title="swift tutorial - Google Search")
            ),
            taught_target=None,
        )
        assert homepage.outcome == Outcome.PENDING
        assert wrong.outcome == Outcome.MISMATCH
        assert right.outcome == Outcome.PASSED


class TestRequestedValue:
    def test_chennai_not_delhi(self):
        step = PlannedStep(
            id="from-station",
            index=0,
            title="From",
            instruction="Enter Chennai",
            target=BROWSER_ADDRESS_FIELD,
            verify=VerificationSpec(
                kind=VerificationKind.REQUESTED_VALUE,
                expected_value="Chennai",
            ),
        )
        assert (
            verify_step(
                step,
                observation(focus=focus_on(SAFARI_ADDRESS_BAR, value="Delhi")),
                taught_target=ADDRESS_BOUNDS,
            ).outcome
            == Outcome.MISMATCH
        )
        assert (
            verify_step(
                step,
                observation(focus=focus_on(SAFARI_ADDRESS_BAR, value="Chennai")),
                taught_target=ADDRESS_BOUNDS,
            ).outcome
            == Outcome.PASSED
        )


class TestFocusValue:
    def test_value_contains_passes_on_match(self):
        step = PlannedStep(
            id="type-url",
            index=1,
            title="Type the address",
            instruction="Type google.com",
            target=BROWSER_ADDRESS_FIELD,
            verify=VerificationSpec(
                kind=VerificationKind.FOCUS_VALUE_CONTAINS, expected=["google.com"]
            ),
        )
        outcome = verify_step(
            step,
            observation(focus=focus_on(SAFARI_ADDRESS_BAR, value="google.com")),
            taught_target=ADDRESS_BOUNDS,
        )
        assert outcome.outcome == Outcome.PASSED

    def test_value_present_passes_for_user_authored_text(self):
        step = PlannedStep(
            id="type-query",
            index=1,
            title="Type your search",
            instruction="Type what you want to find",
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(kind=VerificationKind.FOCUS_VALUE_PRESENT),
        )
        empty = verify_step(
            step,
            observation(focus=focus_on(SAFARI_ADDRESS_BAR, value="")),
            taught_target=None,
        )
        typed = verify_step(
            step,
            observation(focus=focus_on(SAFARI_ADDRESS_BAR, value="anything")),
            taught_target=None,
        )
        assert empty.outcome == Outcome.PENDING
        assert typed.outcome == Outcome.PASSED


class TestTargetPresent:
    def test_passes_when_the_control_appears(self):
        step = PlannedStep(
            id="confirm-google",
            index=2,
            title="Confirm Google is open",
            instruction="Wait for Google to load",
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(kind=VerificationKind.TARGET_PRESENT),
        )
        without = verify_step(step, observation(), taught_target=None)
        with_box = verify_step(
            step,
            observation(
                safari_snapshot(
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
                    ]
                )
            ),
            taught_target=None,
        )
        assert without.outcome == Outcome.PENDING
        assert with_box.outcome == Outcome.PASSED


class TestAppFrontmost:
    def test_checks_the_frontmost_application(self):
        step = PlannedStep(
            id="open-safari",
            index=0,
            title="Open Safari",
            instruction="Click Safari in the Dock",
            target=BROWSER_ADDRESS_FIELD,
            verify=VerificationSpec(
                kind=VerificationKind.APP_FRONTMOST, expected=["safari"]
            ),
        )
        assert (
            verify_step(step, observation(focus=focus_nowhere()), taught_target=None).outcome
            == Outcome.PASSED
        )
        other = AxFocus(availability=AxAvailability.OK, app_name="Notes")
        assert (
            verify_step(step, observation(focus=other), taught_target=None).outcome
            == Outcome.PENDING
        )


def test_focus_only_observation_still_verifies():
    # The cheap poll carries no element list; verification must not need one.
    obs = observation(
        AxSnapshot(availability=AxAvailability.OK),
        focus=focus_on(SAFARI_ADDRESS_BAR),
    )
    outcome = verify_step(focus_step(), obs, taught_target=ADDRESS_BOUNDS)
    assert outcome.outcome == Outcome.PASSED
