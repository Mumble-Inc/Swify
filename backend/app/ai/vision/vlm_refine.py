"""Focused VLM pass on browser chrome for tight address-bar bounds."""

from __future__ import annotations

import time
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.ai.deterministic.google_search import NAV_ENTER_GOOGLE, NAV_OPEN_ADDRESS
from app.ai.vision.chrome_bounds import chrome_field_geometry_valid
from app.ai.vision.vlm_factory import get_vlm_provider
from app.ai.vision.vlm_protocol import VisionLanguageModel


def _chrome_crop_box(image_width: int, image_height: int) -> tuple[int, int, int, int]:
    y1 = min(int(image_height * 0.16), max(220, int(image_height * 0.12)))
    return (0, 0, image_width, y1)


def _pick_refined_address(
    elements: list[Any],
    *,
    image_width: int,
    image_height: int,
) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_w = image_width
    for el in elements:
        row = el.to_element_dict() if hasattr(el, "to_element_dict") else dict(el)
        role = str(row.get("role") or "").lower()
        if role not in {"address_bar", "text_field", "search_box"}:
            continue
        bounds = dict(row.get("bounds") or {})
        ok, _ = chrome_field_geometry_valid(
            bounds,
            image_width=image_width,
            image_height=image_height,
            role="address_bar",
        )
        if not ok:
            continue
        w = int(bounds.get("width", 0))
        if w < best_w:
            best_w = w
            best = {**row, "role": "address_bar", "bounds": bounds}
    return best


async def refine_nav_open_address_bar(
    elements: list[dict[str, Any]],
    *,
    context: dict[str, Any],
    image_path: Path,
    image_width: int,
    image_height: int,
    vlm: VisionLanguageModel | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run a chrome-crop VLM pass when the address target is missing or too wide."""
    meta: dict[str, Any] = {"ran": False}
    step_id = str(context.get("step_id") or "")
    if step_id not in {NAV_OPEN_ADDRESS, NAV_ENTER_GOOGLE}:
        return elements, meta

    current = next(
        (e for e in elements if str(e.get("role") or "").lower() == "address_bar"),
        None,
    )
    if current:
        w = int((current.get("bounds") or {}).get("width", 0))
        if w > 0 and w / image_width <= 0.55:
            meta["skipped"] = "address_bar_already_tight"
            return elements, meta

    provider = vlm if vlm is not None else get_vlm_provider()
    if provider is None:
        meta["skipped"] = "vlm_unavailable"
        return elements, meta

    try:
        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
    except (OSError, UnidentifiedImageError) as exc:
        meta["error"] = str(exc)
        return elements, meta

    crop_box = _chrome_crop_box(image_width, image_height)
    crop = rgb.crop(crop_box)
    buf = BytesIO()
    crop.save(buf, format="PNG")
    crop_bytes = buf.getvalue()
    cw, ch = crop.size

    goal = str(context.get("goal") or "Open Google in Safari")
    t0 = time.perf_counter()
    try:
        detected = await provider.analyze_screen(
            crop_bytes,
            goal=goal,
            step_title="Ground Safari address/search field",
            step_description=(
                "This crop shows only Safari's top browser chrome. Return exactly ONE element: "
                "the interactive Safari address/search field where a URL or search query is entered. "
                "Tight bounds around that field only. "
                "REJECT and do not return: back button, forward button, sidebar, bookmarks, tabs, "
                "share, new tab, toolbar background, menu bar, or small icon controls on the left."
            ),
            image_width=cw,
            image_height=ch,
        )
    except Exception as exc:
        meta["error"] = str(exc)
        return elements, meta

    meta["ran"] = True
    meta["refine_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    meta["crop"] = {"box": crop_box, "width": cw, "height": ch}

    picked = _pick_refined_address(detected, image_width=cw, image_height=ch)
    if not picked:
        meta["outcome"] = "no_tight_candidate"
        return elements, meta

    bounds = dict(picked["bounds"])
    bounds["x"] = int(bounds.get("x", 0))
    bounds["y"] = int(bounds.get("y", 0)) + crop_box[1]
    ok, reason = chrome_field_geometry_valid(
        bounds,
        image_width=image_width,
        image_height=image_height,
        role="address_bar",
    )
    if not ok:
        meta["outcome"] = f"refined_geometry_invalid:{reason}"
        return elements, meta

    refined = {
        "role": "address_bar",
        "label": str(picked.get("label") or picked.get("text") or "Address field"),
        "text": picked.get("text"),
        "bounds": bounds,
        "confidence": float(picked.get("confidence", 0.86)),
        "_recovery_source": "vlm_chrome_refine",
    }
    meta["outcome"] = "success"
    meta["chosen_bounds"] = bounds
    without = [e for e in elements if str(e.get("role") or "").lower() != "address_bar"]
    return without + [refined], meta
