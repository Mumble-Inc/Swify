"""Tests for examples/live_vlm_harness.py (no network)."""

import json
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

BACKEND_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = BACKEND_ROOT / "examples"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if str(EXAMPLES) not in sys.path:
    sys.path.insert(0, str(EXAMPLES))

from live_vlm_harness import (  # noqa: E402
    HarnessError,
    derive_step_defaults,
    run_live_vlm_harness,
    validate_vlm_configuration,
)
from app.ai.vision.elements import DetectedUIElement, ElementBounds, UIRole
from app.ai.vision.providers.mock import MockVisionLanguageModel
from app.config import get_settings


@pytest.fixture(autouse=True)
def _mock_vlm_env(monkeypatch):
    monkeypatch.setenv("SWIFY_VLM_PROVIDER", "mock")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_derive_step_defaults_google():
    title, desc = derive_step_defaults("Teach me how to search Google")
    assert "Google" in title
    assert "search" in desc.lower()


def test_validate_vlm_configuration_mock():
    provider, model = validate_vlm_configuration()
    assert provider == "mock"


def test_validate_openrouter_requires_key(monkeypatch):
    monkeypatch.setenv("SWIFY_VLM_PROVIDER", "openrouter")
    get_settings.cache_clear()
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(HarnessError) as exc:
        validate_vlm_configuration()
    assert exc.value.code == "missing_api_key"


@pytest.mark.asyncio
async def test_harness_pipeline_with_mock_vlm(tmp_path: Path):
    png = tmp_path / "screen.png"
    img = Image.new("RGB", (640, 480), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle((80, 200, 400, 240), fill=(230, 230, 230))
    img.save(png)

    mock = MockVisionLanguageModel(
        [
            DetectedUIElement(
                role=UIRole.SEARCH_BOX,
                description="Search input",
                text="Search",
                bounds=ElementBounds(x=90, y=205, width=300, height=30),
                confidence=0.9,
            )
        ]
    )
    result = await run_live_vlm_harness(
        image=png,
        goal="Teach me how to search Google",
        vlm=mock,
    )
    assert len(result.vlm_elements) == 1
    assert result.grounded_target is not None
    assert result.grounded_target.bounds is not None
    assert result.guidance is not None
    assert result.guidance.target is not None

    payload = result.to_json_dict()
    assert payload["provider"] == "mock"
    assert payload["elements"]
    assert payload["guidance"]["coordinate_space"] == "virtual_screen_primary"


@pytest.mark.asyncio
async def test_harness_missing_image(tmp_path: Path):
    with pytest.raises(HarnessError) as exc:
        await run_live_vlm_harness(
            image=tmp_path / "nope.png",
            goal="Teach me how to search Google",
            vlm=MockVisionLanguageModel(),
        )
    assert exc.value.code == "missing_image"


@pytest.mark.asyncio
async def test_harness_empty_vlm_elements_fails_pipeline(tmp_path: Path):
    png = tmp_path / "screen.png"
    Image.new("RGB", (100, 100), (255, 255, 255)).save(png)
    with pytest.raises(HarnessError) as exc:
        await run_live_vlm_harness(
            image=png,
            goal="Teach me how to search Google",
            vlm=MockVisionLanguageModel(elements=[]),
        )
    assert exc.value.code == "no_vlm_elements"
