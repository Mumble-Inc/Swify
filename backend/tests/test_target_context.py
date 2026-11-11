"""Browser vs native target acceptance for planning."""

from __future__ import annotations

import pytest

from app.planning.context import browser_supports_task
from app.planning.planner import PlanningError, build_plan
from app.planning.understand import understand_goal
from tests.conftest import observation, safari_snapshot


IRCTC_GOAL = "Book a train from Chennai to Bangalore on IRCTC"
SWIFT_GOAL = "Search for beginner Swift tutorials"
PUPPY_GOAL = "Search for cute puppy pictures"


def irctc_safari():
    return observation(
        safari_snapshot(url="https://www.irctc.co.in/", window_title="IRCTC"),
    )


def google_safari():
    return observation(
        safari_snapshot(url="https://www.google.com/", window_title="Google"),
    )


def chrome_irctc():
    snap = safari_snapshot(url="https://www.irctc.co.in/", window_title="IRCTC")
    snap = snap.model_copy(update={"app_name": "Google Chrome"})
    return observation(snap)


def finder_obs():
    from app.domain.observation import AxAvailability, AxSnapshot
    from tests.conftest import element

    return observation(
        AxSnapshot(
            availability=AxAvailability.OK,
            app_name="Finder",
            elements=[element("AXButton", "Documents", 40, 80, 80, 24)],
        )
    )


class TestBrowserSupportsTask:
    def test_safari_irctc_accepted(self):
        parsed = understand_goal(IRCTC_GOAL)
        assert browser_supports_task(parsed, irctc_safari())

    def test_safari_google_accepted(self):
        parsed = understand_goal(SWIFT_GOAL)
        assert browser_supports_task(parsed, google_safari())

    def test_chrome_irctc_accepted(self):
        parsed = understand_goal(IRCTC_GOAL)
        assert browser_supports_task(parsed, chrome_irctc())

    def test_finder_irctc_rejected(self):
        parsed = understand_goal(IRCTC_GOAL)
        assert not browser_supports_task(parsed, finder_obs())


@pytest.mark.asyncio
async def test_irctc_goal_plans_on_safari():
    plan = await build_plan(IRCTC_GOAL, irctc_safari())
    assert plan.intent == "train_journey"
    assert plan.steps


@pytest.mark.asyncio
async def test_swift_search_plans_on_safari():
    plan = await build_plan(SWIFT_GOAL, google_safari())
    assert plan.steps[-1].verify.expected_value == "beginner Swift tutorials"


@pytest.mark.asyncio
async def test_puppy_search_not_swift():
    plan = await build_plan(PUPPY_GOAL, google_safari())
    assert plan.steps[-1].verify.expected_value == "cute puppy pictures"


@pytest.mark.asyncio
async def test_vague_irctc_booking_on_irctc_page_not_safari_rejection():
    with pytest.raises(PlanningError) as exc:
        await build_plan("help me book a ticket", irctc_safari())
    assert "Safari" not in str(exc.value) or "station" in str(exc.value).lower()


@pytest.mark.asyncio
async def test_finder_irctc_raises():
    with pytest.raises(PlanningError) as exc:
        await build_plan(IRCTC_GOAL, finder_obs())
    assert "Safari" not in str(exc.value) or "browser" in str(exc.value).lower()
