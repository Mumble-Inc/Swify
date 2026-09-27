"""UI element detection from screenshots (Pillow heuristics + optional Tesseract)."""

from __future__ import annotations

import logging
import re
from typing import Any

from PIL import Image, ImageDraw, ImageOps

logger = logging.getLogger(__name__)

COORDINATE_SPACE = "virtual_screen_primary"


def _luminance(rgb: tuple[int, ...]) -> float:
    r, g, b = rgb[0], rgb[1], rgb[2]
    return 0.299 * r + 0.587 * g + 0.114 * b


def _bounds_dict(x: int, y: int, width: int, height: int) -> dict[str, int]:
    return {"x": x, "y": y, "width": width, "height": height}


def _element(
    *,
    role: str,
    label: str,
    x: int,
    y: int,
    width: int,
    height: int,
    confidence: float,
) -> dict[str, Any]:
    return {
        "role": role,
        "label": label,
        "bounds": _bounds_dict(x, y, width, height),
        "confidence": confidence,
    }


def _ocr_word_elements(image: Image.Image) -> list[dict[str, Any]]:
    try:
        import pytesseract
    except ImportError:
        return []

    try:
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    except Exception as exc:  # ponytail: tesseract binary missing
        logger.debug("pytesseract failed: %s", exc)
        return []

    elements: list[dict[str, Any]] = []
    n = len(data.get("text", []))
    for i in range(n):
        text = (data["text"][i] or "").strip()
        if not text or int(data["conf"][i]) < 40:
            continue
        x, y, w, h = (
            int(data["left"][i]),
            int(data["top"][i]),
            int(data["width"][i]),
            int(data["height"][i]),
        )
        if w < 4 or h < 4:
            continue
        role = _role_for_label(text)
        elements.append(
            _element(
                role=role,
                label=text,
                x=x,
                y=y,
                width=w,
                height=h,
                confidence=min(0.99, int(data["conf"][i]) / 100.0),
            )
        )
    return elements


def _role_for_label(text: str) -> str:
    lowered = text.lower()
    if lowered in {"google search", "search"} and len(lowered) > 6:
        return "search_button"
    if "search" in lowered:
        return "search_box"
    return "text"


def _text_blob_elements(image: Image.Image) -> list[dict[str, Any]]:
    """Bounding boxes for dark pixel clusters (works without Tesseract)."""
    gray = ImageOps.grayscale(image)
    # Dark strokes → white on black for getbbox
    ink = gray.point(lambda p: 255 if p < 120 else 0)
    bbox = ink.getbbox()
    if not bbox:
        return []
    x0, y0, x1, y1 = bbox
    width, height = x1 - x0, y1 - y0
    if width < 8 or height < 8:
        return []
    return [
        _element(
            role="text",
            label="",
            x=x0,
            y=y0,
            width=width,
            height=height,
            confidence=0.55,
        )
    ]


def _field_like_regions(image: Image.Image) -> list[dict[str, Any]]:
    """Find wide, shallow light-gray rectangles (common search/input fields)."""
    rgb = image.convert("RGB")
    w, h = rgb.size
    pixels = rgb.load()
    min_field_width = max(80, w // 5)
    min_field_height = 18
    max_field_height = max(60, h // 12)

    regions: list[tuple[int, int, int, int]] = []
    y = 0
    while y < h:
        row_gray = 0
        x = 0
        while x < w:
            lum = _luminance(pixels[x, y])
            if 205 <= lum <= 248:
                row_gray += 1
            x += 1
        if row_gray >= int(w * 0.25):
            y_start = y
            while y < h:
                gray_count = 0
                for x in range(0, w, max(1, w // 200)):
                    if 205 <= _luminance(pixels[x, y]) <= 248:
                        gray_count += 1
                if gray_count < int((w // max(1, w // 200)) * 0.2):
                    break
                y += 1
            band_h = y - y_start
            if min_field_height <= band_h <= max_field_height:
                x_min, x_max = w, 0
                for yy in range(y_start, y):
                    for x in range(w):
                        if 205 <= _luminance(pixels[x, yy]) <= 248:
                            x_min = min(x_min, x)
                            x_max = max(x_max, x)
                if x_max - x_min >= min_field_width:
                    regions.append((x_min, y_start, x_max - x_min, band_h))
        y += 1

    elements: list[dict[str, Any]] = []
    for x, y, width, height in regions:
        elements.append(
            _element(
                role="search_box",
                label="Search field",
                x=x,
                y=y,
                width=width,
                height=height,
                confidence=0.65,
            )
        )
    return elements


def _merge_labels_into_fields(
    fields: list[dict[str, Any]], labels: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not fields:
        return labels
    for field in fields:
        fb = field["bounds"]
        fx, fy = fb["x"], fb["y"]
        fw, fh = fb["width"], fb["height"]
        for label_el in labels:
            lb = label_el["bounds"]
            cx = lb["x"] + lb["width"] // 2
            cy = lb["y"] + lb["height"] // 2
            if fx <= cx <= fx + fw and fy - 30 <= cy <= fy + fh + 10:
                text = label_el.get("label") or ""
                if text:
                    field["label"] = text
                    if "search" in text.lower():
                        field["role"] = "search_box"
    return fields


def detect_ui_elements(image: Image.Image) -> list[dict[str, Any]]:
    """Return detected elements in virtual-screen pixel coordinates (image space)."""
    ocr_els = _ocr_word_elements(image)
    text_blobs = _text_blob_elements(image)
    labels = [e for e in ocr_els if e.get("label")] or [
        {**e, "label": "text"} for e in text_blobs if e.get("label") == ""
    ]
    fields = _field_like_regions(image)
    merged_fields = _merge_labels_into_fields(fields, labels)

    elements: list[dict[str, Any]] = []
    seen: set[tuple[int, int, int, int]] = set()

    def add_unique(el: dict[str, Any]) -> None:
        b = el["bounds"]
        key = (b["x"], b["y"], b["width"], b["height"])
        if key in seen:
            return
        seen.add(key)
        elements.append(el)

    for el in merged_fields:
        add_unique(el)
    for el in ocr_els:
        add_unique(el)
    for el in labels:
        if el.get("role") == "search_button":
            add_unique(el)

    elements.sort(key=lambda e: float(e.get("confidence", 0)), reverse=True)
    return elements


def normalize_label(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())
