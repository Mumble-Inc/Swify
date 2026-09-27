"""Vision screen understanding and semantic grounding pipeline."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.ai.deterministic.google_search import (
    GoogleSearchFallbackScreenUnderstanding,
    GoogleSearchGuidanceGenerator,
)
from app.ai.grounding import SemanticTargetGrounding
from app.ai.guidance_common import DEFAULT_COORDINATE_SPACE
from app.ai.vision.detect import detect_ui_elements
from app.ai.vision.understanding import VisionScreenUnderstanding
from app.schemas.common import GuidanceAction, TaskStep


def _google_steps() -> list[TaskStep]:
    from app.ai.deterministic.google_search import google_search_steps

    return google_search_steps()


def _synthetic_search_screenshot(path: Path) -> None:
    """White page with a gray search field (vision detects field, not hardcoded coords)."""
    img = Image.new("RGB", (800, 600), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    field_x, field_y, field_w, field_h = 120, 280, 360, 44
    draw.rectangle(
        (field_x, field_y, field_x + field_w, field_y + field_h),
        fill=(232, 232, 232),
        outline=(200, 200, 200),
    )
    draw.text((field_x + 12, field_y + 10), "Search", fill=(30, 30, 30))
    img.save(path)


def test_detect_finds_search_field_region(tmp_path: Path):
    png = tmp_path / "screen.png"
    _synthetic_search_screenshot(png)
    with Image.open(png) as img:
        elements = detect_ui_elements(img)
    assert elements, "expected at least one detected element"
    field = next((e for e in elements if e.get("role") == "search_box"), elements[0])
    bounds = field["bounds"]
    assert bounds["width"] >= 200
    assert bounds["height"] >= 18
    assert bounds["x"] >= 100
    assert bounds["y"] >= 250


@pytest.mark.asyncio
async def test_vision_understanding_from_frame_ref(tmp_path: Path):
    png = tmp_path / "capture.png"
    _synthetic_search_screenshot(png)
    vision = VisionScreenUnderstanding()
    result = await vision.analyze_frame(
        str(png),
        {"goal": "search Google", "step_id": "step-1", "scenario_id": "google_search"},
    )
    assert result.get("source") == "heuristic"
    assert result.get("coordinate_space") == DEFAULT_COORDINATE_SPACE
    assert len(result["elements"]) >= 1


@pytest.mark.asyncio
async def test_semantic_grounding_to_guidance(tmp_path: Path):
    png = tmp_path / "capture.png"
    _synthetic_search_screenshot(png)
    vision = VisionScreenUnderstanding()
    understanding = await vision.analyze_frame(
        str(png),
        {"goal": "Teach me how to search Google", "step_id": "step-1"},
    )
    step = _google_steps()[0]
    grounding = SemanticTargetGrounding(default_action=GuidanceAction.CLICK)
    grounded = await grounding.ground_target(step, understanding)
    assert grounded.bounds is not None
    assert grounded.bounds.width > 0
    assert grounded.action == GuidanceAction.CLICK

    guide = await GoogleSearchGuidanceGenerator().generate_guidance(
        step, understanding, grounded
    )
    assert guide.target is not None
    assert guide.coordinate_space == DEFAULT_COORDINATE_SPACE
    assert guide.action == GuidanceAction.CLICK
    assert guide.target.x == grounded.bounds.x


@pytest.mark.asyncio
async def test_grounding_fails_without_elements():
    step = TaskStep(
        id="step-1",
        index=0,
        title="Click something",
        description="No UI on screen",
    )
    grounding = SemanticTargetGrounding()
    grounded = await grounding.ground_target(step, {"elements": []})
    assert grounded.bounds is None
    assert grounded.confidence == 0.0


@pytest.mark.asyncio
async def test_google_fallback_still_provides_bounds_without_screenshot():
    """Regression: demo flow without frame_ref uses deterministic fallback."""
    fallback = GoogleSearchFallbackScreenUnderstanding()
    understanding = await fallback.analyze_frame("", {"step_id": "step-1"})
    assert understanding.get("source") == "deterministic_fallback"
    step = _google_steps()[0]
    grounded = await SemanticTargetGrounding().ground_target(step, understanding)
    guide = await GoogleSearchGuidanceGenerator().generate_guidance(
        step, understanding, grounded
    )
    assert guide.target is not None
    assert guide.target.x == 420
