"""Page-state detection and Google search step planning."""

from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from app.ai.deterministic.google_page_state import (
    GOOGLE_HOME,
    NOT_GOOGLE,
    detect_page_state,
    plan_page_state_for_task,
)
from app.ai.deterministic.google_search import (
    GoogleSearchGuidanceGenerator,
    GoogleSearchTaskPlanner,
    NAV_OPEN_ADDRESS,
    google_search_nav_steps,
    google_search_steps,
)
from app.schemas.common import TaskStep, StepStatus


def test_detect_page_state_google_from_vlm_page_block():
    understanding = {
        "page": {"is_google_search_homepage": True, "summary": "Google search homepage"},
        "elements": [],
    }
    assert detect_page_state(understanding) == GOOGLE_HOME


def test_detect_page_state_not_google_safari_address_bar():
    understanding = {
        "page": {
            "is_google_search_homepage": False,
            "visible_site_or_url_hint": "chatgpt.com",
            "summary": "Safari showing ChatGPT",
        },
        "elements": [
            {
                "role": "address_bar",
                "label": "Search or enter website name",
                "bounds": {"x": 10, "y": 10, "width": 400, "height": 30},
            }
        ],
    }
    assert detect_page_state(understanding) == NOT_GOOGLE


def test_plan_page_state_without_frame_defaults_google_home():
    assert plan_page_state_for_task(frame_ref="", detected=NOT_GOOGLE) == GOOGLE_HOME


def test_plan_page_state_with_frame_uses_detection():
    assert (
        plan_page_state_for_task(frame_ref="/tmp/frame.png", detected=NOT_GOOGLE)
        == NOT_GOOGLE
    )


@pytest.mark.asyncio
async def test_planner_two_steps_on_google_home():
    steps = await GoogleSearchTaskPlanner().plan_steps(
        "How do I search something on Google?",
        page_state=GOOGLE_HOME,
    )
    assert [s.id for s in steps] == ["step-1", "step-2"]


@pytest.mark.asyncio
async def test_planner_nav_path_when_not_google():
    steps = await GoogleSearchTaskPlanner().plan_steps(
        "How do I search something on Google?",
        page_state=NOT_GOOGLE,
    )
    assert len(steps) == 5
    assert steps[0].id == NAV_OPEN_ADDRESS


@pytest.mark.asyncio
async def test_guidance_nav_step_mentions_open_google():
    step = google_search_nav_steps()[0]
    instruction = await GoogleSearchGuidanceGenerator().generate_guidance(
        step,
        {
            "source": "vlm",
            "elements": [
                {
                    "role": "address_bar",
                    "label": "Search or enter website name",
                    "bounds": {"x": 1, "y": 2, "width": 3, "height": 4},
                }
            ],
        },
        None,
    )
    assert "First, open Google" in instruction.instruction
    assert "Search or enter website name" in instruction.instruction


@pytest.mark.asyncio
async def test_guidance_google_search_step_uses_on_screen_label():
    step = TaskStep(
        id="step-1",
        index=0,
        title="Focus the Google search box",
        description="",
        status=StepStatus.PENDING,
    )
    instruction = await GoogleSearchGuidanceGenerator().generate_guidance(
        step,
        {
            "source": "vlm",
            "elements": [
                {
                    "role": "search_box",
                    "label": "Search",
                    "bounds": {"x": 1, "y": 2, "width": 3, "height": 4},
                }
            ],
        },
        None,
    )
    assert instruction.instruction == "Click the Google search box (Search)."


def test_start_with_live_frame_and_tutor_google_scenario_not_generic_planner_crash(
    client,
    tmp_path: Path,
):
    """
    Regression: OpenRouter tutor can normalize goal without the substring 'search'.
    start_task must still use google_search planner (via scenario_id), not crash with
    page_state passed to GenericTaskPlanner.
    """
    from app.ai.tutor.models import TutorTurnResult

    png = tmp_path / "safari.png"
    Image.new("RGB", (800, 600), (230, 230, 230)).save(png)

    async def tutor_google_goal(_user_request: str) -> TutorTurnResult:
        return TutorTurnResult(
            response="Sure — I'll walk you through it.",
            goal="Use Google to find information",
            scenario_id="google_search",
            needs_clarification=False,
        )

    with (
        patch(
            "app.services.task_service.normalize_tutoring_request",
            tutor_google_goal,
        ),
        patch(
            "app.ai.deterministic.google_page_state.plan_page_state_for_task",
            return_value=NOT_GOOGLE,
        ),
    ):
        session_id = client.post("/api/v1/sessions", json={}).json()["id"]
        task_id = client.post(
            "/api/v1/tasks",
            json={
                "session_id": session_id,
                "goal": "How do I search something on Google?",
            },
        ).json()["task_id"]

        state = client.get(f"/api/v1/tasks/{task_id}").json()
        assert state["scenario_id"] == "google_search"

        client.post(
            f"/api/v1/tasks/{task_id}/screen",
            json={
                "screen": {
                    "frame_ref": str(png),
                    "display_width": 800,
                    "display_height": 600,
                    "scale_factor": 2.0,
                }
            },
        )
        started = client.post(f"/api/v1/tasks/{task_id}/start")
        assert started.status_code == 200, started.text
        body = started.json()
        assert body["current_step_id"] == "nav-open-address"
        guide = body["steps"][0]["guidance"]
        assert guide.get("target") is not None or "couldn't" in guide["instruction"].lower()
