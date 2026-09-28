"""Full-screen bounds must never become UI targets."""

from app.ai.bounds_validation import (
    bounds_cover_nearly_full_screen,
    filter_ui_elements,
)
from app.ai.vision.detect import detect_ui_elements
from PIL import Image


def test_reject_full_screen_bounds():
    assert bounds_cover_nearly_full_screen(
        {"width": 2940, "height": 1912},
        image_width=2940,
        image_height=1912,
    )


def test_detect_drops_full_frame_ink_blob():
    img = Image.new("RGB", (2940, 1912), (255, 255, 255))
    # sparse dark pixels spanning frame (simulates Safari text ink bbox)
    for x in range(0, 2940, 40):
        img.putpixel((x, 100), (0, 0, 0))
    for y in range(0, 1912, 40):
        img.putpixel((100, y), (0, 0, 0))
    elements = detect_ui_elements(img)
    assert not any(
        bounds_cover_nearly_full_screen(el["bounds"], image_width=2940, image_height=1912)
        for el in elements
    )


def test_filter_ui_elements():
    elements = [
        {"bounds": {"x": 0, "y": 0, "width": 100, "height": 40}, "role": "button"},
        {"bounds": {"x": 0, "y": 0, "width": 900, "height": 900}, "role": "text"},
    ]
    out = filter_ui_elements(elements, image_width=1000, image_height=1000)
    assert len(out) == 1
    assert out[0]["role"] == "button"
