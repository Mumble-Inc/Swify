"""Architecture tests: goal-driven plans, not scenario scripts."""

from __future__ import annotations

from app.domain.goal import GoalIntent
from app.planning.compose import compose_plan
from app.planning.understand import understand_goal
from app.planning.state import web_search_satisfied
from tests.conftest import focus_nowhere, observation, safari_snapshot


def test_swift_query_not_hardcoded_in_planner():
    a = understand_goal("Search for beginner Swift tutorials")
    b = understand_goal("Search for cute puppy pictures")
    assert a.search_query == "beginner Swift tutorials"
    assert b.search_query == "cute puppy pictures"
    assert a.search_query != b.search_query


def test_irctc_goal_parsed_without_scenario_class():
    parsed = understand_goal(
        "Teach me how to search for a train from Chennai to Bangalore on IRCTC"
    )
    assert parsed.intent == GoalIntent.TRAIN_JOURNEY
    assert parsed.from_station.lower().startswith("chennai")
    assert parsed.to_station.lower().startswith("bangalore")
    assert "irctc" in parsed.destination_host


def test_train_plan_has_semantic_steps_not_fixed_four():
    parsed = understand_goal(
        "Book a train from Chennai to Bangalore on IRCTC"
    )
    plan = compose_plan(parsed, observation())
    assert plan.intent == "train_journey"
    assert plan.parsed_goal is not None
    ids = [s.id for s in plan.steps]
    assert "enter-origin" in ids
    assert "enter-destination" in ids
    assert "booking-safety-stop" in ids
    assert all("irctc_scenario" not in i for i in ids)


def test_skip_navigation_when_already_on_google():
    parsed = understand_goal("Search for SRM exam timetable")
    assert parsed.search_query == "SRM exam timetable"
    google = safari_snapshot(url="https://www.google.com/", window_title="Google")
    plan = compose_plan(parsed, observation(google))
    assert all("navigate" not in s.id for s in plan.steps)
    assert plan.steps[0].id == "focus-search-input"


def test_goal_already_satisfied_when_query_matches():
    parsed = understand_goal("Search for beginner Swift tutorials")
    snap = safari_snapshot(
        url="https://www.google.com/search?q=beginner+Swift+tutorials",
        window_title="beginner Swift tutorials - Google Search",
    )
    obs = observation(snap, focus=focus_nowhere(window_title="beginner Swift tutorials - Google Search"))
    assert web_search_satisfied(obs, parsed.search_query)
    plan = compose_plan(parsed, obs)
    assert plan.goal_already_satisfied
    assert plan.steps == []
