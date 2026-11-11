"""Regression: wrong search queries must not complete the lesson."""

from __future__ import annotations

from app.domain.plan import (
    PlannedStep,
    ValueMatchMode,
    VerificationKind,
    VerificationSpec,
)
from app.planning.browser import extract_search_query, plan_web_search
from app.planning.queries import PAGE_SEARCH_INPUT
from app.verification.engine import Outcome, verify_step
from tests.conftest import focus_nowhere, observation, safari_snapshot


def run_search_step(query: str) -> PlannedStep:
    return plan_web_search(f"Search for {query}", observation()).steps[-1]


class TestExtractSearchQuery:
    def test_preserves_casing(self):
        assert extract_search_query("Search for beginner Swift tutorials") == (
            "beginner Swift tutorials"
        )


class TestSearchStepVerification:
    def test_puppy_title_fails_for_swift_goal(self):
        step = run_search_step("beginner Swift tutorials")
        assert step.verify.kind == VerificationKind.SEARCH_QUERY_SUBMITTED
        assert step.verify.expected_value == "beginner Swift tutorials"

        outcome = verify_step(
            step,
            observation(
                safari_snapshot(
                    url="https://www.google.com/search?q=cute+puppy+pictures",
                    window_title="cute puppy pictures - Google Search",
                ),
                focus=focus_nowhere(window_title="cute puppy pictures - Google Search"),
            ),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.MISMATCH
        assert "search_query_mismatch" in outcome.evidence

    def test_correct_query_passes(self):
        step = run_search_step("beginner Swift tutorials")
        outcome = verify_step(
            step,
            observation(
                safari_snapshot(
                    url="https://www.google.com/search?q=beginner+Swift+tutorials",
                    window_title="beginner Swift tutorials - Google Search",
                ),
                focus=focus_nowhere(
                    window_title="beginner Swift tutorials - Google Search"
                ),
            ),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PASSED

    def test_semantic_equivalent_passes(self):
        step = run_search_step("beginner Swift tutorials")
        outcome = verify_step(
            step,
            observation(
                safari_snapshot(
                    url="https://www.google.com/search?q=Swift+tutorials+for+beginners",
                    window_title="Swift tutorials for beginners - Google Search",
                ),
                focus=focus_nowhere(
                    window_title="Swift tutorials for beginners - Google Search"
                ),
            ),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PASSED

    def test_python_query_fails(self):
        step = run_search_step("beginner Swift tutorials")
        outcome = verify_step(
            step,
            observation(
                safari_snapshot(
                    window_title="python tutorials - Google Search",
                ),
                focus=focus_nowhere(window_title="python tutorials - Google Search"),
            ),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.MISMATCH

    def test_homepage_stays_pending(self):
        step = PlannedStep(
            id="run-search",
            index=1,
            title="Run the search",
            instruction="Type query",
            target=PAGE_SEARCH_INPUT,
            verify=VerificationSpec(
                kind=VerificationKind.SEARCH_QUERY_SUBMITTED,
                expected_value="beginner Swift tutorials",
                value_match=ValueMatchMode.SEMANTIC,
            ),
        )
        outcome = verify_step(
            step,
            observation(focus=focus_nowhere(window_title="Google")),
            taught_target=None,
        )
        assert outcome.outcome == Outcome.PENDING


class TestGeneralizationMatrix:
    """Smoke checks that plans carry query semantics, not just instruction text."""

    cases = (
        ("Search for beginner Swift tutorials", "beginner Swift tutorials"),
        ("Search for cute puppy pictures", "cute puppy pictures"),
        ("Search for SRM exam timetable", "SRM exam timetable"),
    )

    def test_planned_search_steps_embed_expected_query(self):
        for goal, query in self.cases:
            plan = plan_web_search(goal, observation())
            last = plan.steps[-1]
            assert last.verify.expected_value == query
            assert query in last.instruction
