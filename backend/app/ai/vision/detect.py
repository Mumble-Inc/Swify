"""UI element detection from screenshots (Pillow heuristics + optional Tesseract)."""

from __future__ import annotations

import logging
import re
from typing import Any

from PIL import Image, ImageDraw, ImageOps

from app.ai.bounds_validation import bounds_cover_nearly_full_screen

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
    w_img, h_img = image.size
    if bounds_cover_nearly_full_screen(
        {"width": width, "height": height},
        image_width=w_img,
        image_height=h_img,
    ):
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


def _row_is_field_pixel(lum: float, *, dark: bool) -> bool:
    if dark:
        return 32 <= lum <= 118
    return 205 <= lum <= 248


def _longest_field_run_on_row(
    pixels: Any,
    y: int,
    width: int,
    *,
    dark: bool,
    sample_step: int = 1,
) -> tuple[int, int]:
    """Return (run_length, start_x) for the longest contiguous field-like span on row y."""
    best = 0
    best_start = 0
    cur = 0
    cur_start = 0
    x = 0
    while x < width:
        lum = _luminance(pixels[x, y])
        if _row_is_field_pixel(lum, dark=dark):
            if cur == 0:
                cur_start = x
            cur += sample_step
        else:
            if cur > best:
                best = cur
                best_start = cur_start
            cur = 0
        x += sample_step
    if cur > best:
        best = cur
        best_start = cur_start
    if sample_step > 1:
        best = min(width, best + sample_step)
    return best, best_start


def detect_browser_chrome_fields(
    image: Image.Image,
    *,
    chrome_top: int,
    chrome_bottom: int,
    max_band_height: int | None = None,
) -> list[dict[str, Any]]:
    """
    Wide toolbar/address bands in the browser chrome (light or dark theme).
    Does not use fixed Safari coordinates — only horizontal structure in the chrome band.
    """
    rgb = image.convert("RGB")
    w, h = rgb.size
    pixels = rgb.load()
    min_field_width = max(120, int(w * 0.18))
    min_field_height = 14
    max_field_height = max_band_height if max_band_height else max(72, int(h * 0.06))
    y_end = min(h, max(chrome_top + 1, chrome_bottom))

    menu_bottom = max(52, int(round(h * 0.034)))
    scan_start = max(0, menu_bottom - 4)
    row_hits: list[tuple[int, int, int, int]] = []
    y = scan_start
    while y < y_end:
        for dark in (True, False):
            run_len, run_x = _longest_field_run_on_row(
                pixels,
                y,
                w,
                dark=dark,
                sample_step=max(1, w // 400),
            )
            if run_len >= min_field_width:
                row_hits.append((y, run_x, run_len, 1 if dark else 0))
        y += 2

    if not row_hits:
        return []

    bands: list[tuple[int, int, int, int, int]] = []
    row_hits.sort(key=lambda item: (item[0], -item[2]))
    idx = 0
    while idx < len(row_hits):
        y0, x0, run_len, theme = row_hits[idx]
        y1 = y0 + 2
        x_min, x_max = x0, x0 + run_len
        j = idx + 1
        while j < len(row_hits) and row_hits[j][0] <= y1 + 2:
            y_row, rx, rlen, th = row_hits[j]
            if th == theme:
                x_min = min(x_min, rx)
                x_max = max(x_max, rx + rlen)
                y1 = y_row + 2
            j += 1
        band_h = y1 - y0
        band_w = x_max - x_min
        center_y = y0 + band_h / 2
        if center_y < chrome_top:
            idx = j
            continue
        if min_field_height <= band_h <= max_field_height and band_w >= min_field_width:
            bands.append((x_min, y0, band_w, band_h, theme))
        idx = j

    if not bands and row_hits:
        y_row, x_row, run_len, theme = max(row_hits, key=lambda item: item[2])
        est_h = min(max_field_height, max(min_field_height, 36))
        y_band = max(0, y_row - 2)
        if y_band + est_h / 2 >= chrome_top:
            bands.append((x_row, y_band, run_len, est_h, theme))

    elements: list[dict[str, Any]] = []
    seen: set[tuple[int, int, int, int]] = set()
    for x, y, width, height, theme in bands:
        key = (x // 8, y // 4, width // 16, height // 4)
        if key in seen:
            continue
        seen.add(key)
        elements.append(
            _element(
                role="address_bar",
                label="Browser address field",
                x=x,
                y=y,
                width=width,
                height=height,
                confidence=0.68 if theme else 0.64,
            )
        )
    elements.sort(key=lambda el: (-float(el.get("confidence", 0)), el["bounds"]["y"]))
    return elements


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

    w_img, h_img = image.size
    elements = [
        el
        for el in elements
        if not bounds_cover_nearly_full_screen(
            el.get("bounds") or {},
            image_width=w_img,
            image_height=h_img,
        )
    ]

    elements.sort(key=lambda e: float(e.get("confidence", 0)), reverse=True)
    return elements


def normalize_label(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())
