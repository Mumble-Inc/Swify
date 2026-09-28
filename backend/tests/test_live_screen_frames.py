"""Desktop frame_ref → screen stack → guide integration."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.ai.vision.frame_io import resolve_frame_path
from app.frames import clear_frames_directory_cache, get_frames_directory


def _write_search_png(path: Path) -> None:
    img = Image.new("RGB", (800, 600), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle((120, 280, 480, 324), fill=(232, 232, 232), outline=(200, 200, 200))
    draw.text((132, 290), "Search", fill=(30, 30, 30))
    img.save(path)


def test_resolve_absolute_frame_path(tmp_path: Path):
    png = tmp_path / "shot.png"
    _write_search_png(png)
    assert resolve_frame_path(str(png)) == png


def test_frames_directory_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SWIFY_FRAMES_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    clear_frames_directory_cache()
    assert get_frames_directory() == tmp_path.resolve()
    clear_frames_directory_cache()


def test_start_task_grounds_from_on_disk_frame_not_deterministic_fallback(client, tmp_path: Path):
    """Real PNG path → vision heuristic → bounds differ from 420,310 fallback."""
    png = tmp_path / "google.png"
    _write_search_png(png)

    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "How do I search something on Google?"},
    ).json()["task_id"]

    client.post(
        f"/api/v1/tasks/{task_id}/screen",
        json={
            "screen": {
                "frame_ref": str(png),
                "display_width": 800,
                "display_height": 600,
                "scale_factor": 1.0,
            }
        },
    )

    started = client.post(f"/api/v1/tasks/{task_id}/start").json()
    assert started["steps"][0]["id"] == "nav-open-address"
    guide = started["steps"][0]["guidance"]
    assert "First, open Google" in guide["instruction"]
    assert guide["target"] is not None
    assert guide["target"]["x"] != 420
    assert guide["target"]["x"] >= 100


def test_refresh_guide_rebuilds_from_new_frame(client, tmp_path: Path):
    png = tmp_path / "screen.png"
    _write_search_png(png)

    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "search on Google"},
    ).json()["task_id"]
    fallback_start = client.post(f"/api/v1/tasks/{task_id}/start").json()
    assert fallback_start["steps"][0]["guidance"]["target"]["x"] == 420

    updated = client.post(
        f"/api/v1/tasks/{task_id}/screen",
        json={
            "screen": {
                "frame_ref": str(png),
                "display_width": 800,
                "display_height": 600,
            },
            "refresh_guide": True,
        },
    ).json()
    step = next(s for s in updated["steps"] if s["id"] == updated["current_step_id"])
    assert step["guidance"]["target"]["x"] != 420
