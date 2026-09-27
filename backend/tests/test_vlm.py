"""VLM parsing, providers, and layered screen understanding."""

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.ai.deterministic.google_search import (
    GoogleSearchFallbackScreenUnderstanding,
    GoogleSearchGuidanceGenerator,
    google_search_steps,
)
from app.ai.grounding import SemanticTargetGrounding
from app.ai.vision.elements import DetectedUIElement, ElementBounds, UIRole
from app.ai.vision.layered import LayeredScreenUnderstanding
from app.ai.vision.providers.mock import MockVisionLanguageModel
from app.ai.vision.understanding import VisionScreenUnderstanding
from app.ai.vision.vlm_parse import parse_vlm_elements
from app.ai.vision.vlm_understanding import VlmScreenUnderstanding
from app.config import get_settings
from app.schemas.common import GuidanceAction


def test_default_vlm_model_is_deepseek_openrouter():
    get_settings.cache_clear()
    assert get_settings().vlm_model == "deepseek/deepseek-v4.1-flash"


VALID_VLM_JSON = json.dumps(
    {
        "elements": [
            {
                "role": "search_box",
                "description": "Main search input",
                "text": "Search",
                "bounds": {"x": 100, "y": 200, "width": 300, "height": 40},
                "confidence": 0.91,
            },
            {
                "role": "button",
                "description": "Submit",
                "text": "Google Search",
                "bounds": {"x": 420, "y": 200, "width": 120, "height": 40},
                "confidence": 0.88,
            },
        ]
    }
)


def test_parse_valid_vlm_json():
    elements = parse_vlm_elements(VALID_VLM_JSON, image_width=800, image_height=600)
    assert len(elements) == 2
    assert elements[0].role == UIRole.SEARCH_BOX
    assert elements[0].bounds.width == 300


def test_parse_malformed_vlm_json_returns_empty():
    assert parse_vlm_elements("not json", image_width=800, image_height=600) == []
    assert parse_vlm_elements('{"elements": "bad"}', image_width=800, image_height=600) == []


def test_parse_invalid_bounding_boxes_filtered():
    raw = json.dumps(
        {
            "elements": [
                {
                    "role": "button",
                    "description": "off screen",
                    "text": "X",
                    "bounds": {"x": 900, "y": 10, "width": 50, "height": 20},
                    "confidence": 0.9,
                },
                {
                    "role": "search_box",
                    "description": "ok",
                    "text": "Search",
                    "bounds": {"x": 10, "y": 10, "width": 50, "height": 20},
                    "confidence": 0.8,
                },
            ]
        }
    )
    elements = parse_vlm_elements(raw, image_width=800, image_height=600)
    assert len(elements) == 1
    assert elements[0].role == UIRole.SEARCH_BOX


def test_parse_multiple_ui_elements():
    elements = parse_vlm_elements(VALID_VLM_JSON, image_width=800, image_height=600)
    roles = {el.role for el in elements}
    assert UIRole.SEARCH_BOX in roles
    assert UIRole.BUTTON in roles


@pytest.mark.asyncio
async def test_vlm_to_grounding_to_guidance(tmp_path: Path):
    png = tmp_path / "screen.png"
    img = Image.new("RGB", (800, 600), (255, 255, 255))
    img.save(png)

    mock = MockVisionLanguageModel(
        [
            DetectedUIElement(
                role=UIRole.SEARCH_BOX,
                description="Google search field",
                text="Search",
                bounds=ElementBounds(x=155, y=265, width=360, height=42),
                confidence=0.95,
            )
        ]
    )
    vlm = VlmScreenUnderstanding(vlm=mock)
    understanding = await vlm.analyze_frame(
        str(png),
        {
            "goal": "Teach me how to search Google",
            "step_id": "step-1",
            "step_title": "Focus the Google search box",
            "step_description": "Click the search field",
        },
    )
    assert understanding["source"] == "vlm"
    assert len(understanding["elements"]) == 1

    step = google_search_steps()[0]
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is not None
    assert grounded.bounds.x == 155

    guide = await GoogleSearchGuidanceGenerator().generate_guidance(step, understanding, grounded)
    assert guide.target is not None
    assert guide.target.x == 155
    assert guide.coordinate_space == "virtual_screen_primary"


@pytest.mark.asyncio
async def test_vlm_unavailable_falls_through_to_heuristic(tmp_path: Path):
    png = tmp_path / "screen.png"
    img = Image.new("RGB", (800, 600), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle((120, 280, 480, 324), fill=(232, 232, 232))
    draw.text((132, 290), "Search", fill=(0, 0, 0))
    img.save(png)

    stack = LayeredScreenUnderstanding(
        VlmScreenUnderstanding(vlm=None),
        VisionScreenUnderstanding(),
        GoogleSearchFallbackScreenUnderstanding(),
    )
    result = await stack.analyze_frame(
        str(png),
        {"step_id": "step-1", "goal": "search Google"},
    )
    assert result.get("elements")
    assert result.get("source") == "heuristic"


@pytest.mark.asyncio
async def test_vlm_empty_falls_through_to_scenario_fallback():
    empty_vlm = MockVisionLanguageModel(elements=[])
    stack = LayeredScreenUnderstanding(
        VlmScreenUnderstanding(vlm=empty_vlm),
        VisionScreenUnderstanding(),
        GoogleSearchFallbackScreenUnderstanding(),
    )
    result = await stack.analyze_frame("", {"step_id": "step-1"})
    assert result.get("source") == "deterministic_fallback"
    assert result["elements"][0]["bounds"]["x"] == 420


@pytest.mark.asyncio
async def test_vlm_mock_wins_over_heuristic(tmp_path: Path):
    png = tmp_path / "screen.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(png)
    mock = MockVisionLanguageModel(
        [
            DetectedUIElement(
                role=UIRole.SEARCH_BOX,
                description="from vlm",
                text="Search",
                bounds=ElementBounds(x=50, y=50, width=100, height=30),
                confidence=0.99,
            )
        ]
    )
    stack = LayeredScreenUnderstanding(
        VlmScreenUnderstanding(vlm=mock),
        VisionScreenUnderstanding(),
        GoogleSearchFallbackScreenUnderstanding(),
    )
    result = await stack.analyze_frame(str(png), {"step_id": "step-1", "goal": "google search"})
    assert result["source"] == "vlm"
    assert result["elements"][0]["bounds"]["x"] == 50
