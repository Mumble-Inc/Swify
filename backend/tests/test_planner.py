"""Planning chooses a route from the goal and the live observation, never a demo script."""

from __future__ import annotations

from app.domain.observation import AxAvailability, AxSnapshot
from app.planning.planner import PlanningError, build_plan
from tests.conftest import element, observation


async def test_google_goal_on_safari_plans_web_search():
    plan = await build_plan("Use Google to find information", observation())
    assert plan.intent == "web_search"
    assert plan.steps[0].id == "reach-search-engine-focus-address"
    assert plan.steps[0].instruction == "Click the address bar"


async def test_google_goal_without_accessibility_still_plans_web_search():
    obs = observation(AxSnapshot(availability=AxAvailability.PERMISSION_DENIED))
    plan = await build_plan("Use Google to find information", obs)
    assert plan.intent == "web_search"


async def test_google_goal_in_finder_is_refused():
    obs = observation(
        AxSnapshot(
            availability=AxAvailability.OK,
            app_name="Finder",
            elements=[element("AXButton", "Documents", 40, 80, 80, 24)],
        )
    )
    try:
        await build_plan("Use Google to find information", obs)
        raise AssertionError("expected PlanningError")
    except PlanningError as exc:
        assert "Finder" in str(exc)


async def test_blank_goal_is_refused():
    try:
        await build_plan("   ", observation())
        raise AssertionError("expected PlanningError")
    except PlanningError as exc:
        assert "tell me what you'd like" in str(exc).lower()
