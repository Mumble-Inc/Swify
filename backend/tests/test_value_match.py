"""Adversarial value matching for typed and search steps."""

from __future__ import annotations

from app.domain.plan import ValueMatchMode
from app.verification.value_match import clearly_differs, value_matches


class TestSearchQueryMatching:
    expected = "beginner Swift tutorials"

    def test_exact_match(self):
        assert value_matches(self.expected, self.expected, ValueMatchMode.SEMANTIC)

    def test_semantic_reordering(self):
        assert value_matches(
            self.expected,
            "Swift tutorials for beginners",
            ValueMatchMode.SEMANTIC,
        )

    def test_puppy_query_fails(self):
        assert not value_matches(
            self.expected,
            "cute puppy pictures",
            ValueMatchMode.SEMANTIC,
        )
        assert clearly_differs(self.expected, "cute puppy pictures")

    def test_python_query_fails(self):
        assert clearly_differs(self.expected, "python tutorials")

    def test_puppy_goal_passes_when_expected_is_puppy(self):
        assert value_matches(
            "cute puppy pictures",
            "cute puppy pictures",
            ValueMatchMode.SEMANTIC,
        )


class TestFieldValueMatching:
    def test_chennai_vs_delhi(self):
        assert value_matches("Chennai", "Chennai", ValueMatchMode.SEMANTIC)
        assert clearly_differs("Chennai", "Delhi")

    def test_unconstrained_accepts_any_non_empty(self):
        assert value_matches("", "hello", ValueMatchMode.UNCONSTRAINED)
