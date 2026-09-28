"""Browser chrome bounds validation and same-frame recovery."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.ai.deterministic.google_search import NAV_OPEN_ADDRESS
from app.ai.grounding import SemanticTargetGrounding
from app.ai.tutor.heuristic import normalize_heuristic
from app.ai.vision.chrome_bounds import (
    chrome_field_geometry_valid,
    recover_browser_address_bar,
    validate_and_recover_vlm_elements,
)
from app.ai.vision.elements import DetectedUIElement, ElementBounds, UIRole
from app.ai.vision.providers.mock import MockVisionLanguageModel
from app.ai.vision.vlm_understanding import VlmScreenUnderstanding
from app.schemas.common import GuidanceAction, TaskStep, StepStatus


def test_valid_address_bar_bounds_in_browser_chrome():
    ok, reason = chrome_field_geometry_valid(
        {"x": 300, "y": 120, "width": 580, "height": 45},
        image_width=2940,
        image_height=1912,
    )
    assert ok is True
    assert reason == "ok"


def test_menu_bar_band_address_bar_rejected():
    ok, reason = chrome_field_geometry_valid(
        {"x": 300, "y": 38, "width": 580, "height": 45},
        image_width=2940,
        image_height=1912,
    )
    assert ok is False
    assert reason == "top_inside_menu_bar_band"


def _chrome_field_png(path: Path) -> None:
    img = Image.new("RGB", (800, 600), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 800, 48), fill=(40, 40, 40))
    draw.rectangle((140, 110, 540, 146), fill=(232, 232, 232), outline=(200, 200, 200))
    draw.text((132, 118), "chatgpt.com", fill=(30, 30, 30))
    img.save(path)


def test_recovery_finds_field_below_menu_bar(tmp_path: Path):
    png = tmp_path / "safari-like.png"
    _chrome_field_png(png)
    with Image.open(png) as img:
        recovered, scan = recover_browser_address_bar(img, url_hint="chatgpt.com")
    assert len(recovered) == 1
    assert scan.get("outcome_reason") == "selected"
    b = recovered[0]["bounds"]
    assert b["y"] >= 60
    assert recovered[0]["role"] == "address_bar"


@pytest.mark.asyncio
async def test_vlm_menu_bar_address_bar_rejected_without_recovery(tmp_path: Path):
    png = tmp_path / "blank.png"
    Image.new("RGB", (800, 600), (255, 255, 255)).save(png)

    bad = DetectedUIElement(
        role=UIRole.ADDRESS_BAR,
        description="address",
        text="chatgpt.com",
        bounds=ElementBounds(x=300, y=38, width=580, height=45),
        confidence=0.95,
    )
    vlm = VlmScreenUnderstanding(vlm=MockVisionLanguageModel([bad]))
    understanding = await vlm.analyze_frame(
        str(png),
        {
            "goal": "Search on Google",
            "step_id": NAV_OPEN_ADDRESS,
            "step_title": "Open Safari address bar",
        },
    )
    chrome = understanding.get("chrome_validation") or {}
    assert chrome.get("rejected_vlm")
    assert understanding.get("elements") == []
    assert understanding.get("error") == "chrome_bounds_rejected"

    step = TaskStep(
        id=NAV_OPEN_ADDRESS,
        index=0,
        title="Open address bar",
        description="Click Safari address bar",
        status=StepStatus.ACTIVE,
    )
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is None


@pytest.mark.asyncio
async def test_vlm_bad_bounds_recovered_on_same_frame(tmp_path: Path):
    png = tmp_path / "safari-like.png"
    _chrome_field_png(png)

    bad = DetectedUIElement(
        role=UIRole.ADDRESS_BAR,
        description="address",
        text="chatgpt.com",
        bounds=ElementBounds(x=300, y=38, width=580, height=45),
        confidence=0.95,
    )
    vlm = VlmScreenUnderstanding(vlm=MockVisionLanguageModel([bad]))
    understanding = await vlm.analyze_frame(
        str(png),
        {
            "goal": "Search on Google",
            "step_id": NAV_OPEN_ADDRESS,
        },
    )
    chrome = understanding.get("chrome_validation") or {}
    assert chrome.get("recovery", {}).get("outcome") == "success"
    assert chrome.get("final_target_source") == "heuristic_recovery"
    assert len(understanding.get("elements") or []) == 1
    y = understanding["elements"][0]["bounds"]["y"]
    assert y >= 60

    step = TaskStep(
        id=NAV_OPEN_ADDRESS,
        index=0,
        title="Open address bar",
        description="Click Safari address bar",
        status=StepStatus.ACTIVE,
    )
    grounded = await SemanticTargetGrounding(default_action=GuidanceAction.CLICK).ground_target(
        step, understanding
    )
    assert grounded.bounds is not None
    assert grounded.bounds.y >= 60


def test_tutor_routes_use_google_to_find_information():
    turn = normalize_heuristic("Use Google to find information")
    assert turn.scenario_id == "google_search"
    assert turn.goal == "Search for something using Google"


def test_validate_and_recover_records_original_vlm_bounds(tmp_path: Path):
    png = tmp_path / "blank.png"
    Image.new("RGB", (2940, 1912), (255, 255, 255)).save(png)
    elements = [
        {
            "role": "address_bar",
            "label": "chatgpt.com",
            "bounds": {"x": 300, "y": 38, "width": 580, "height": 45},
            "confidence": 0.95,
        }
    ]
    out, meta = validate_and_recover_vlm_elements(
        elements,
        {"step_id": NAV_OPEN_ADDRESS},
        png,
        2940,
        1912,
    )
    assert meta["rejected_vlm"][0]["bounds"]["y"] == 38
    assert out == []
