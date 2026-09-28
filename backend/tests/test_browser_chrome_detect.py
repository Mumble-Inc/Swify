"""Dark/light browser chrome band detection for address-bar recovery."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.ai.vision.chrome_bounds import (
    chrome_field_geometry_valid,
    recover_browser_address_bar,
    validate_and_recover_vlm_elements,
)
from app.ai.vision.detect import detect_browser_chrome_fields
from app.ai.deterministic.google_search import NAV_OPEN_ADDRESS
from app.ai.tutor.heuristic import normalize_heuristic


def _dark_safari_chrome_png(path: Path) -> None:
    img = Image.new("RGB", (2940, 1912), (18, 18, 18))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 2940, 56), fill=(28, 28, 28))
    draw.rectangle((876, 82, 2069, 124), fill=(45, 45, 48))
    draw.text((920, 90), "google.com", fill=(220, 220, 220))
    img.save(path)


def test_detect_browser_chrome_fields_dark_theme(tmp_path: Path):
    png = tmp_path / "dark.png"
    _dark_safari_chrome_png(png)
    with Image.open(png) as img:
        recovered, _ = recover_browser_address_bar(img, url_hint="google.com")
    assert recovered
    b = recovered[0]["bounds"]
    assert 75 <= b["y"] <= 130
    assert b["width"] < 2940 * 0.72


def test_recovery_on_desktop_like_frame(tmp_path: Path):
    png = tmp_path / "dark.png"
    _dark_safari_chrome_png(png)
    with Image.open(png) as img:
        recovered, scan = recover_browser_address_bar(img, url_hint="google.com")
    assert recovered
    assert scan.get("selected", {}).get("bounds", {}).get("width", 0) < 2940 * 0.72
    assert recovered[0]["bounds"]["y"] >= 60


def test_validate_rejects_menu_bar_then_recovers(tmp_path: Path):
    png = tmp_path / "dark.png"
    _dark_safari_chrome_png(png)
    bad_vlm = [
        {
            "role": "address_bar",
            "label": "google.com",
            "bounds": {"x": 300, "y": 38, "width": 580, "height": 45},
            "confidence": 0.95,
        }
    ]
    out, meta = validate_and_recover_vlm_elements(
        bad_vlm,
        {"step_id": NAV_OPEN_ADDRESS},
        png,
        2940,
        1912,
    )
    assert meta["rejected_vlm"]
    assert out
    assert out[0]["bounds"]["y"] >= 60
    assert meta["final_target_source"] == "heuristic_recovery"


def test_real_desktop_frame_recovery_bounds_if_present():
    frame = Path.home() / ".swify" / "frames" / "frame-18d946d00681fd58.png"
    if not frame.is_file():
        pytest.skip("desktop capture not available")
    with Image.open(frame) as img:
        recovered, scan = recover_browser_address_bar(
            img.convert("RGB"), url_hint="chatgpt.com"
        )
    assert recovered, scan.get("outcome_reason")
    b = recovered[0]["bounds"]
    assert 75 <= b["y"] <= 120
    assert 700 <= b["width"] <= 1500
    assert b["width"] < 2940 * 0.72
    assert scan["selected"]["source"] == "content_run_cluster"


def test_tutor_google_phrasing_variants():
    for phrase in (
        "Use Google to find information",
        "Search Google for something",
        "Find information using Google",
        "Use Google to search for something",
    ):
        turn = normalize_heuristic(phrase)
        assert turn.scenario_id == "google_search"
