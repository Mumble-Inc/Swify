"""Scenario fallback must not fake targets when a real capture exists."""

import pytest
from PIL import Image

from app.ai.deterministic.google_search import google_search_steps
from app.ai.grounding import SemanticTargetGrounding
from app.ai.vision.layered import LayeredScreenUnderstanding
from app.ai.vision.understanding import VisionScreenUnderstanding
from app.ai.vision.vlm_understanding import VlmScreenUnderstanding
from app.ai.deterministic.google_search import GoogleSearchFallbackScreenUnderstanding
from app.ai.deterministic.google_search import GoogleSearchGuidanceGenerator
from app.schemas.common import GuidanceAction, ScreenCaptureMeta
from app.services.guidance_pipeline import (
    apply_live_analysis_failure_messaging,
    suppress_scenario_fallback_grounding,
)
from app.ai.vision.pipeline import resolve_pipeline_source


@pytest.mark.asyncio
async def test_scenario_fallback_suppressed_with_live_frame(tmp_path):
    png = tmp_path / "safari.png"
    Image.new("RGB", (2940, 1912), (255, 255, 255)).save(png)

    stack = LayeredScreenUnderstanding(
        VlmScreenUnderstanding(vlm=None),
        VisionScreenUnderstanding(),
        GoogleSearchFallbackScreenUnderstanding(),
    )
    understanding = await stack.analyze_frame(
        str(png),
        {"goal": "search Google", "step_id": "step-1"},
    )
    assert resolve_pipeline_source(understanding) == "scenario_fallback"
    step = google_search_steps()[0]
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is not None

    screen = ScreenCaptureMeta(frame_ref=str(png), display_width=2940, display_height=1912)
    grounded = suppress_scenario_fallback_grounding(
        grounded,
        pipeline_source="scenario_fallback",
        screen=screen,
    )
    assert grounded.bounds is None

    guide = await GoogleSearchGuidanceGenerator().generate_guidance(step, understanding, grounded)
    guide = apply_live_analysis_failure_messaging(
        guide,
        pipeline_source="scenario_fallback",
        screen=screen,
        understanding=understanding,
        step=step,
    )
    assert guide.target is None
    assert "couldn't" in guide.instruction.lower()
