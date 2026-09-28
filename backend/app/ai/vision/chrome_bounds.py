"""Sanity-check browser-chrome element bounds and recover from the same screenshot."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from PIL import Image

from app.ai.deterministic.google_search import NAV_OPEN_ADDRESS
from app.ai.vision.address_candidates import (
    generate_address_bar_candidates,
    pick_address_bar_candidate,
)

CHROME_FIELD_ROLES = frozenset({"address_bar", "search_box", "text_field"})

_URL_LIKE = re.compile(r"^[a-z0-9][-a-z0-9.]*\.[a-z]{2,}", re.I)


def menu_bar_band_bottom(image_height: int) -> int:
    """Bottom of the macOS menu bar in capture pixels (conservative)."""
    return max(52, int(round(image_height * 0.034)))


def browser_chrome_top_min(image_height: int) -> int:
    """Minimum top edge y for a browser URL/search field (below menu bar)."""
    return menu_bar_band_bottom(image_height) + 4


def browser_chrome_max_center_y(image_height: int) -> int:
    """Address/search fields in the top chrome rarely sit below this y-center."""
    return int(min(image_height * 0.22, max(380, image_height * 0.16)))


def browser_address_bar_max_center_y(image_height: int) -> int:
    """Safari/Chrome URL field — tight upper-chrome band (not page content)."""
    if image_height >= 1200:
        return int(min(image_height * 0.12, 220))
    return int(image_height * 0.22)


def chrome_field_geometry_valid(
    bounds: dict[str, Any],
    *,
    image_width: int,
    image_height: int,
    role: str = "address_bar",
) -> tuple[bool, str]:
    y = int(bounds.get("y", 0))
    h = int(bounds.get("height", 0))
    w = int(bounds.get("width", 0))
    if w <= 0 or h <= 0:
        return False, "empty_bounds"

    role_l = str(role or "").lower()
    center_y = y + h / 2
    menu_bottom = menu_bar_band_bottom(image_height)

    if role_l == "address_bar":
        if y < menu_bottom - 2:
            return False, "top_inside_menu_bar_band"
        if center_y <= menu_bottom:
            return False, "center_in_menu_bar_band"
        if center_y > browser_address_bar_max_center_y(image_height):
            return False, "below_browser_chrome_band"
        min_w = max(80, int(image_width * 0.12))
        max_w = int(image_width * 0.58)
        if w < min_w:
            return False, "too_narrow_for_address_bar"
        if w > max_w:
            return False, "too_wide_for_address_bar"
        if h < 8 or h > max(52, int(image_height * 0.045)):
            return False, "implausible_chrome_height"
        return True, "ok"

    if center_y <= menu_bottom:
        return False, "center_in_menu_bar_band"
    if w < 40 or h < 8:
        return False, "too_small"
    return True, "ok"


def _url_hint_from_elements(elements: list[dict[str, Any]]) -> str | None:
    for el in elements:
        for key in ("text", "label"):
            raw = str(el.get(key) or "").strip()
            if raw and (_URL_LIKE.match(raw) or "." in raw):
                return raw
    return None


def recover_browser_address_bar(
    image: Image.Image,
    *,
    url_hint: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Same-frame recovery: scored candidates from content runs, OCR, chrome scan, optional AX.
    """
    width, height = image.size
    chrome_top = browser_chrome_top_min(height)
    chrome_max_cy = browser_address_bar_max_center_y(height)

    scan_meta: dict[str, Any] = {
        "detect_ui_elements_ran": True,
        "chrome_field_scan_ran": True,
        "candidates": [],
        "rejections": [],
    }

    t0 = time.perf_counter()
    candidates, gen_meta = generate_address_bar_candidates(
        image,
        chrome_top=chrome_top,
        chrome_bottom=chrome_max_cy,
        url_hint=url_hint,
    )
    scan_meta["generation"] = gen_meta
    scan_meta["candidate_reports"] = gen_meta.get("candidate_reports")

    winner, outcome = pick_address_bar_candidate(candidates)
    scan_meta["outcome_reason"] = outcome

    for report in gen_meta.get("candidate_reports") or []:
        if report.get("rejected"):
            scan_meta["rejections"].append(report)

    if winner is None:
        scan_meta["recovery_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return [], scan_meta

    bounds = dict(winner.bounds)
    ok, reason = chrome_field_geometry_valid(
        bounds,
        image_width=width,
        image_height=height,
        role="address_bar",
    )
    if not ok:
        scan_meta["outcome_reason"] = f"winner_geometry_invalid:{reason}"
        scan_meta["rejections"].append(
            {"bounds": bounds, "reason": reason, "source": winner.source}
        )
        scan_meta["recovery_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return [], scan_meta

    recovered = winner.to_element()
    recovered["role"] = "address_bar"
    recovered["_recovery_source"] = winner.source
    scan_meta["candidates"] = [
        {
            "score": round(c.score, 3),
            "role": c.role,
            "label": c.label,
            "bounds": c.bounds,
            "source": c.source,
            "evidence": c.evidence,
        }
        for c in candidates[:8]
    ]
    scan_meta["selected"] = {
        "bounds": bounds,
        "label": winner.label,
        "score": round(winner.score, 3),
        "source": winner.source,
        "evidence": winner.evidence,
    }
    scan_meta["recovery_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return [recovered], scan_meta


def validate_and_recover_vlm_elements(
    elements: list[dict[str, Any]],
    context: dict[str, Any],
    image_path: Path,
    image_width: int,
    image_height: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Filter impossible chrome bounds from VLM output; for nav-open-address, recover
    on the same PNG when the VLM address_bar fails validation.
    """
    t0 = time.perf_counter()
    step_id = str(context.get("step_id") or "")
    nav_open = step_id == NAV_OPEN_ADDRESS

    meta: dict[str, Any] = {
        "step_id": step_id,
        "image_width": image_width,
        "image_height": image_height,
        "vlm_raw_elements": [dict(el) for el in elements],
        "vlm_checks": [],
        "rejected_vlm": [],
        "recovery": None,
        "final_target_source": "vlm",
    }

    kept: list[dict[str, Any]] = []
    rejected_address_bars: list[dict[str, Any]] = []

    for el in elements:
        role = str(el.get("role") or "").lower()
        bounds = dict(el.get("bounds") or {})
        if role not in CHROME_FIELD_ROLES:
            kept.append(el)
            continue

        valid, reason = chrome_field_geometry_valid(
            bounds,
            image_width=image_width,
            image_height=image_height,
            role=role,
        )
        meta["vlm_checks"].append(
            {
                "role": role,
                "label": el.get("label"),
                "bounds": bounds,
                "valid": valid,
                "reason": reason,
            }
        )
        if valid:
            kept.append(el)
            continue

        rejected_address_bars.append({**el, "rejection_reason": reason})
        meta["rejected_vlm"].append(
            {
                "role": role,
                "label": el.get("label"),
                "text": el.get("text"),
                "bounds": bounds,
                "reason": reason,
            }
        )

    has_valid_address = any(
        str(e.get("role") or "").lower() == "address_bar" for e in kept
    )

    if nav_open and not has_valid_address:
        url_hint = _url_hint_from_elements(rejected_address_bars or elements)
        try:
            with Image.open(image_path) as img:
                recovered, scan = recover_browser_address_bar(
                    img.convert("RGB"),
                    url_hint=url_hint,
                )
        except OSError:
            recovered = []
            scan = {"outcome_reason": "frame_load_failed"}

        if recovered:
            final = recovered[0]
            meta["recovery"] = {
                "method": final.get("_recovery_source", "heuristic_same_frame"),
                "outcome": "success",
                "url_hint": url_hint,
                "chosen_bounds": final.get("bounds"),
                "chosen_label": final.get("label"),
                "chosen_evidence": final.get("_evidence"),
                "scan": scan,
            }
            meta["final_target_source"] = "heuristic_recovery"
            kept = [e for e in kept if str(e.get("role") or "").lower() != "address_bar"]
            kept.extend(recovered)
        else:
            meta["recovery"] = {
                "method": "heuristic_same_frame",
                "outcome": "no_confident_candidate",
                "url_hint": url_hint,
                "scan": scan,
            }
            meta["final_target_source"] = "none"
            kept = [e for e in kept if str(e.get("role") or "").lower() != "address_bar"]

    elif rejected_address_bars:
        meta["final_target_source"] = "vlm" if kept else "none"

    meta["final_element_count"] = len(kept)
    if kept and meta["final_target_source"] == "vlm":
        top = max(kept, key=lambda e: float(e.get("confidence", 0)))
        meta["final_bounds"] = top.get("bounds")
    elif (meta.get("recovery") or {}).get("chosen_bounds"):
        meta["final_bounds"] = meta["recovery"]["chosen_bounds"]

    meta["validation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return kept, meta
