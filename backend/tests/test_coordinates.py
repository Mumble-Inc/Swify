"""Target bounds alignment with capture pixel space."""

from app.ai.coordinates import align_bounds_to_capture_space
from app.schemas.common import ScreenCaptureMeta, TargetBounds


def test_deterministic_fallback_scales_on_retina():
    bounds = TargetBounds(x=420, y=310, width=180, height=45)
    screen = ScreenCaptureMeta(
        frame_ref="/tmp/frame.png",
        display_width=3456,
        display_height=2234,
        scale_factor=2.0,
    )
    aligned = align_bounds_to_capture_space(
        bounds,
        understanding={"source": "deterministic_fallback"},
        screen=screen,
    )
    assert aligned is not None
    assert aligned.x == 840
    assert aligned.y == 620


def test_vlm_bounds_not_scaled():
    bounds = TargetBounds(x=800, y=400, width=200, height=40)
    screen = ScreenCaptureMeta(scale_factor=2.0, display_width=3456, display_height=2234)
    aligned = align_bounds_to_capture_space(
        bounds,
        understanding={"source": "vlm"},
        screen=screen,
    )
    assert aligned == bounds
