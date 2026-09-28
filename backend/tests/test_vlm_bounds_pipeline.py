"""VLM element bounds must pass validation before grounding / guide targets."""

from pathlib import Path

import pytest
from PIL import Image

from app.ai.deterministic.google_search import (
    GoogleSearchGuidanceGenerator,
    google_search_steps,
)
from app.ai.grounding import SemanticTargetGrounding
from app.ai.vision.elements import DetectedUIElement, ElementBounds, UIRole
from app.ai.vision.layered import LayeredScreenUnderstanding
from app.ai.vision.providers.mock import MockVisionLanguageModel
from app.ai.vision.vlm_understanding import VlmScreenUnderstanding
from app.ai.bounds_validation import bounds_cover_nearly_full_screen
from app.schemas.common import GuidanceAction, ScreenCaptureMeta
from app.services.guidance_pipeline import strip_invalid_guidance_target


@pytest.mark.asyncio
async def test_vlm_full_screen_element_rejected_no_fullscreen_target(tmp_path: Path):
    """Full-frame VLM bounds are filtered; guide must not keep a full-screen target."""
    png = tmp_path / "screen.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(png)

    full_screen_vlm = MockVisionLanguageModel(
        [
            DetectedUIElement(
                role=UIRole.SEARCH_BOX,
                description="bogus full frame",
                text="",
                bounds=ElementBounds(x=0, y=0, width=800, height=600),
                confidence=0.99,
            )
        ]
    )
    stack = LayeredScreenUnderstanding(VlmScreenUnderstanding(vlm=full_screen_vlm))
    understanding = await stack.analyze_frame(
        str(png),
        {
            "goal": "How do I search something on Google?",
            "step_id": "step-1",
            "step_title": "Focus the Google search box",
        },
    )
    assert understanding.get("source") == "vlm"
    assert len(understanding.get("elements") or []) == 1

    step = google_search_steps()[0]
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is None
    assert grounded.element_role in {
        "no_valid_elements_after_filter",
        "no_confident_target",
    }

    guide = await GoogleSearchGuidanceGenerator().generate_guidance(
        step, understanding, grounded
    )
    assert guide.target is None

    screen = ScreenCaptureMeta(
        frame_ref=str(png),
        display_width=800,
        display_height=600,
        scale_factor=1.0,
    )
    stripped, reason = strip_invalid_guidance_target(guide, screen=screen)
    assert stripped.target is None
    assert reason is None


@pytest.mark.asyncio
async def test_vlm_valid_google_search_element_survives_grounding(tmp_path: Path):
    """A normal-sized VLM search control is grounded and kept on the guide."""
    png = tmp_path / "screen.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(png)

    search_box = DetectedUIElement(
        role=UIRole.SEARCH_BOX,
        description="Google search field",
        text="Search",
        bounds=ElementBounds(x=155, y=265, width=360, height=42),
        confidence=0.94,
    )
    vlm = VlmScreenUnderstanding(vlm=MockVisionLanguageModel([search_box]))
    understanding = await vlm.analyze_frame(
        str(png),
        {
            "goal": "How do I search something on Google?",
            "step_id": "step-1",
            "step_title": "Focus the Google search box",
            "step_description": "Click the search field",
        },
    )
    assert understanding["source"] == "vlm"
    assert understanding["image_width"] == 800
    assert len(understanding["elements"]) == 1

    step = google_search_steps()[0]
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is not None
    assert grounded.bounds.x == 155
    assert grounded.bounds.width == 360
    assert not bounds_cover_nearly_full_screen(
        grounded.bounds,
        image_width=800,
        image_height=600,
    )

    guide = await GoogleSearchGuidanceGenerator().generate_guidance(
        step, understanding, grounded
    )
    assert guide.target is not None
    assert guide.target.x == 155

    screen = ScreenCaptureMeta(
        frame_ref=str(png),
        display_width=800,
        display_height=600,
        scale_factor=2.0,
    )
    stripped, reason = strip_invalid_guidance_target(guide, screen=screen)
    assert reason is None
    assert stripped.target is not None
    assert stripped.target.x == 155


@pytest.mark.asyncio
async def test_vlm_valid_google_search_button_survives_grounding(tmp_path: Path):
    png = tmp_path / "screen.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(png)

    button = DetectedUIElement(
        role=UIRole.BUTTON,
        description="Google Search",
        text="Google Search",
        bounds=ElementBounds(x=520, y=265, width=120, height=40),
        confidence=0.91,
    )
    understanding = await VlmScreenUnderstanding(vlm=MockVisionLanguageModel([button])).analyze_frame(
        str(png),
        {
            "goal": "How do I search something on Google?",
            "step_id": "step-2",
            "step_title": "Run the search",
            "step_description": "Press Enter or click Google Search",
        },
    )
    step = google_search_steps()[1]
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is not None
    assert grounded.bounds.x == 520
    assert grounded.element_role.endswith("button")
