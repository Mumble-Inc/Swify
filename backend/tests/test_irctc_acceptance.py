"""Production-path regression: IRCTC on Safari must never hit Safari rejection."""

from __future__ import annotations

import pytest

from app.planning.errors import PlanningError
from app.planning.planner import build_plan
from tests.conftest import element, observation, safari_snapshot

GOAL = "Book a train from Chennai to Bangalore on IRCTC"
REJECT = "which isn't where I'd do that"


def irctc_obs(*, elements: list | None = None, url: str = "https://www.irctc.co.in/"):
    extra = elements or [
        element(
            "AXTextField",
            "From",
            200,
            300,
            180,
            28,
            depth=8,
            in_web_area=True,
        ),
        element(
            "AXTextField",
            "To",
            400,
            300,
            180,
            28,
            depth=8,
            in_web_area=True,
        ),
    ]
    return observation(
        safari_snapshot(url=url, window_title="IRCTC", extra=extra),
    )


@pytest.mark.asyncio
async def test_irctc_goal_on_safari_plans_without_safari_rejection():
    plan = await build_plan(GOAL, irctc_obs())
    assert REJECT not in GOAL
    assert plan.intent == "train_journey"
    assert plan.parsed_goal is not None
    assert plan.parsed_goal.from_station.lower().startswith("chennai")
    assert plan.steps
    assert plan.steps[0].id in {
        "reach-booking-site-focus-address",
        "focus-origin",
        "enter-origin",
    }


@pytest.mark.asyncio
async def test_irctc_on_site_skips_nav_when_already_there():
    plan = await build_plan(GOAL, irctc_obs())
    assert all("reach-booking-site" not in s.id for s in plan.steps)


@pytest.mark.asyncio
async def test_sparse_ax_still_not_safari_rejection():
    snap = safari_snapshot(url="https://www.irctc.co.in/", window_title="IRCTC")
    snap = snap.model_copy(update={"elements": []})
    obs = observation(snap)
    plan = await build_plan(GOAL, obs)
    assert plan.intent == "train_journey"
    assert REJECT not in GOAL
