"""Generate and score address-bar candidates from one screenshot frame."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

Pixels = Any

from app.ai.vision.detect import (
    _luminance,
    _ocr_word_elements,
    detect_browser_chrome_fields,
    detect_ui_elements,
)

_URL_LIKE = re.compile(r"[a-z0-9][-a-z0-9.]*\.[a-z]{2,}", re.I)


@dataclass
class AddressCandidate:
    role: str
    label: str
    bounds: dict[str, int]
    confidence: float
    source: str
    evidence: list[str] = field(default_factory=list)
    score: float = 0.0
    rejected: bool = False
    reject_reason: str | None = None

    def to_element(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "role": self.role,
            "label": self.label,
            "bounds": self.bounds,
            "confidence": min(0.95, self.confidence),
            "_recovery_source": self.source,
            "_evidence": self.evidence,
            "_score": round(self.score, 3),
        }
        return out


def _bounds_dict(x: int, y: int, width: int, height: int) -> dict[str, int]:
    return {"x": x, "y": y, "width": width, "height": height}


def _horizontal_runs(
    pixels: Pixels,
    y: int,
    width: int,
    *,
    min_lum: float = 12.0,
    step: int = 2,
) -> list[tuple[int, int]]:
    runs: list[tuple[int, int]] = []
    x = 0
    while x < width:
        if _luminance(pixels[x, y]) >= min_lum:
            x0 = x
            while x < width and _luminance(pixels[x, y]) >= min_lum:
                x += step
            run_w = min(width, x - x0 + step)
            if run_w >= 40:
                runs.append((x0, run_w))
        else:
            x += step
    return runs


def _detect_fields_from_content_runs(
    image: Image.Image,
    *,
    chrome_top: int,
    chrome_bottom: int,
    toolbar_band_y: int | None = None,
) -> list[AddressCandidate]:
    """Find URL/search fields as non-full-width horizontal content bands in chrome."""
    rgb = image.convert("RGB")
    w, h = rgb.size
    pixels = rgb.load()
    # Address field sits directly under the full-width toolbar — not the page body.
    band_anchor = chrome_top
    if toolbar_band_y is not None and toolbar_band_y >= chrome_top - 10:
        band_anchor = toolbar_band_y
    y_scan_end = min(h, band_anchor + 58)
    y_end = min(h, chrome_bottom, y_scan_end)
    step = max(1, w // 800)

    row_best: list[tuple[int, int, int]] = []
    for y in range(chrome_top, y_end):
        runs = _horizontal_runs(pixels, y, w, step=step)
        if not runs:
            continue
        x0, run_w = max(runs, key=lambda r: r[1])
        if run_w >= int(w * 0.88):
            continue
        if run_w < int(w * 0.18):
            continue
        row_best.append((y, x0, run_w))

    if not row_best:
        return []

    clusters: list[dict[str, Any]] = []
    tol_x = max(24, int(w * 0.012))
    tol_w = max(40, int(w * 0.02))

    for y, x0, run_w in row_best:
        placed = False
        for cluster in clusters:
            if (
                abs(cluster["x"] - x0) <= tol_x
                and abs(cluster["width"] - run_w) <= tol_w
                and y <= cluster["y1"] + 4
            ):
                cluster["y1"] = y
                cluster["x"] = (cluster["x"] + x0) // 2
                cluster["width"] = (cluster["width"] + run_w) // 2
                placed = True
                break
        if not placed:
            clusters.append({"y0": y, "y1": y, "x": x0, "width": run_w})

    out: list[AddressCandidate] = []
    for cluster in clusters:
        height = cluster["y1"] - cluster["y0"] + 1
        if height < 3 or height > 56:
            continue
        bounds = _bounds_dict(cluster["x"], cluster["y0"], cluster["width"], height)
        out.append(
            AddressCandidate(
                role="address_bar",
                label="Address field",
                bounds=bounds,
                confidence=0.72,
                source="content_run_cluster",
                evidence=["content_run", "non_full_width"],
            )
        )
    return out


def _ocr_chrome_candidates(
    image: Image.Image,
    *,
    chrome_top: int,
    chrome_bottom: int,
    url_hint: str | None,
) -> tuple[list[AddressCandidate], dict[str, Any]]:
    """OCR only the browser chrome band (optionally upscaled for small text)."""
    meta: dict[str, Any] = {"ocr_ran": True, "ocr_hits": []}
    w, h = image.size
    y1 = min(h, chrome_bottom + 24)
    crop = image.crop((0, max(0, chrome_top - 8), w, y1))
    scale = 2 if crop.height < 180 else 1
    if scale > 1:
        crop = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.LANCZOS)
    words = _ocr_word_elements(crop)
    meta["ocr_word_count"] = len(words)
    hint = (url_hint or "").strip().lower()
    candidates: list[AddressCandidate] = []

    for el in words:
        text = str(el.get("label") or "").strip()
        if not text:
            continue
        b = dict(el["bounds"])
        if scale > 1:
            b = {k: int(b[k] / scale) for k in ("x", "y", "width", "height")}
        b["y"] += max(0, chrome_top - 8)
        meta["ocr_hits"].append({"text": text, "bounds": b})
        if hint and hint not in text.lower() and text.lower() not in hint:
            if not _URL_LIKE.search(text):
                continue
        pad_x = max(48, int(b["width"] * 1.8))
        pad_y = max(10, int(b["height"] * 0.9))
        field = _bounds_dict(
            max(0, b["x"] - pad_x),
            max(chrome_top, b["y"] - pad_y),
            min(w - max(0, b["x"] - pad_x), b["width"] + pad_x * 2),
            min(52, b["height"] + pad_y * 2),
        )
        candidates.append(
            AddressCandidate(
                role="address_bar",
                label=text,
                bounds=field,
                confidence=0.82,
                source="ocr_text_anchor",
                evidence=["ocr_text", "url_hint" if hint else "url_shape"],
            )
        )
    return candidates, meta


def _try_macos_accessibility_candidate() -> AddressCandidate | None:
    """Optional Safari address field via Accessibility (no hard dependency)."""
    import platform
    import subprocess

    if platform.system() != "Darwin":
        return None
    script = """
    tell application "System Events"
      if not (exists process "Safari") then return ""
      tell process "Safari"
        try
          set tb to first toolbar of front window
          repeat with c in (every UI element of tb)
            try
              set r to value of attribute "AXRole" of c
              if r is "AXTextField" or r is "AXComboBox" then
                set p to position of c
                set s to size of c
                return (item 1 of p as text) & "," & (item 2 of p as text) & "," & (item 1 of s as text) & "," & (item 2 of s as text)
              end if
            end try
          end repeat
        end try
      end tell
    end tell
    return ""
    """
    try:
        out = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=1.2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    raw = (out.stdout or "").strip()
    if not raw or "," not in raw:
        return None
    parts = raw.split(",")
    if len(parts) != 4:
        return None
    try:
        x, y, width, height = (int(float(p)) for p in parts)
    except ValueError:
        return None
    if width < 80 or height < 10:
        return None
    return AddressCandidate(
        role="address_bar",
        label="Safari address field",
        bounds=_bounds_dict(x, y, width, height),
        confidence=0.88,
        source="macos_accessibility",
        evidence=["accessibility", "AXTextField"],
    )


def _score_candidate(
    cand: AddressCandidate,
    *,
    image_width: int,
    image_height: int,
    url_hint: str | None,
    toolbar_band_y: int | None,
) -> None:
    b = cand.bounds
    w = int(b.get("width", 0))
    h = int(b.get("height", 0))
    x = int(b.get("x", 0))
    y = int(b.get("y", 0))
    if w <= 0 or h <= 0:
        cand.rejected = True
        cand.reject_reason = "empty_bounds"
        return

    width_frac = w / image_width
    height_frac = h / image_height
    center_y = y + h / 2
    center_x_frac = (x + w / 2) / image_width

    score = float(cand.confidence)
    evidence = list(cand.evidence)

    if 0.32 <= center_x_frac <= 0.78:
        score += 0.28
        evidence.append("center_toolbar")
    elif center_x_frac < 0.22:
        score -= 0.55
        evidence.append("left_nav_cluster")
    elif center_x_frac < 0.30:
        score -= 0.3
        evidence.append("left_toolbar")

    if w < 100 and center_x_frac < 0.35:
        score -= 0.5
        evidence.append("small_left_control")

    if 0.22 <= width_frac <= 0.58:
        score += 0.32
        evidence.append("field_width")
    elif width_frac > 0.72:
        score -= 0.45
        evidence.append("too_wide")
    elif width_frac < 0.15:
        score -= 0.2

    if 20 <= h <= 48:
        score += 0.22
        evidence.append("field_height")
    elif h > 56:
        score -= 0.35
        evidence.append("too_tall")

    aspect = w / max(h, 1)
    if aspect >= 8:
        score += 0.12
        evidence.append("field_aspect")

    if toolbar_band_y is not None and y >= toolbar_band_y + 6:
        score += 0.14
        evidence.append("below_toolbar")
    elif toolbar_band_y is not None and y <= toolbar_band_y + 2:
        score -= 0.28
        evidence.append("toolbar_row")

    hint = (url_hint or "").strip().lower()
    label_l = cand.label.lower()
    if hint and hint in label_l:
        score += 0.34
        evidence.append("vlm_text_match")
    elif _URL_LIKE.search(label_l):
        score += 0.18
        evidence.append("url_label")

    if cand.source == "chrome_toolbar_scan":
        score -= 0.38
        evidence.append("toolbar_scan_penalty")
    if cand.source == "content_run_cluster":
        score -= 0.35
        evidence.append("content_run_penalty")
    if cand.source == "ocr_text_anchor":
        score += 0.2
    if cand.source == "macos_accessibility":
        score += 0.35

    if width_frac > 0.58:
        cand.rejected = True
        cand.reject_reason = "too_wide_for_address_field"
    if center_x_frac < 0.24 and width_frac < 0.14:
        cand.rejected = True
        cand.reject_reason = "left_icon_control"
    if height_frac > 0.06:
        cand.rejected = True
        cand.reject_reason = "too_tall_for_address_field"
    if center_y > image_height * 0.14 and image_height >= 1200:
        score -= 0.05

    cand.score = score
    cand.evidence = evidence


def _find_toolbar_band_y(pixels: Pixels, width: int, chrome_top: int, chrome_bottom: int) -> int | None:
    step = max(1, width // 600)
    for y in range(max(0, chrome_top - 12), min(chrome_bottom, chrome_top + 80)):
        runs = _horizontal_runs(pixels, y, width, step=step)
        if not runs:
            continue
        _, run_w = max(runs, key=lambda r: r[1])
        if run_w >= int(width * 0.88):
            return y
    return None


def generate_address_bar_candidates(
    image: Image.Image,
    *,
    chrome_top: int,
    chrome_bottom: int,
    url_hint: str | None = None,
    include_accessibility: bool = True,
) -> tuple[list[AddressCandidate], dict[str, Any]]:
    """Collect address-bar candidates and score them."""
    t0 = time.perf_counter()
    w, h = image.size
    rgb = image.convert("RGB")
    pixels = rgb.load()
    toolbar_y = _find_toolbar_band_y(pixels, w, chrome_top, chrome_bottom)

    meta: dict[str, Any] = {
        "toolbar_band_y": toolbar_y,
        "generators": {},
    }
    pool: list[AddressCandidate] = []

    if include_accessibility:
        ax = _try_macos_accessibility_candidate()
        if ax:
            pool.append(ax)
            meta["generators"]["accessibility"] = 1

    content = _detect_fields_from_content_runs(
        rgb,
        chrome_top=chrome_top,
        chrome_bottom=chrome_bottom,
        toolbar_band_y=toolbar_y,
    )
    pool.extend(content)
    meta["generators"]["content_run"] = len(content)

    chrome_fields = detect_browser_chrome_fields(
        rgb,
        chrome_top=chrome_top,
        chrome_bottom=chrome_bottom,
        max_band_height=40,
    )
    for el in chrome_fields:
        pool.append(
            AddressCandidate(
                role="address_bar",
                label=str(el.get("label") or "Browser chrome"),
                bounds=dict(el["bounds"]),
                confidence=float(el.get("confidence", 0.6)),
                source="chrome_toolbar_scan",
                evidence=["chrome_band_scan"],
            )
        )
    meta["generators"]["chrome_toolbar_scan"] = len(chrome_fields)

    for cand in pool:
        _score_candidate(
            cand,
            image_width=w,
            image_height=h,
            url_hint=url_hint,
            toolbar_band_y=toolbar_y,
        )
    quick_winner, quick_reason = pick_address_bar_candidate(
        [c for c in pool if not c.rejected],
        min_score=0.62,
    )
    meta["generators"]["quick_pass"] = quick_reason

    if quick_winner is None:
        ocr_cands, ocr_meta = _ocr_chrome_candidates(
            rgb, chrome_top=chrome_top, chrome_bottom=chrome_bottom, url_hint=url_hint
        )
        pool.extend(ocr_cands)
        meta["generators"]["ocr"] = ocr_meta

        for el in detect_ui_elements(rgb):
            role = str(el.get("role") or "").lower()
            if role not in {"search_box", "text_field", "address_bar"}:
                continue
            cy = int(el["bounds"]["y"]) + int(el["bounds"]["height"]) // 2
            if cy < chrome_top or cy > chrome_bottom:
                continue
            pool.append(
                AddressCandidate(
                    role="address_bar",
                    label=str(el.get("label") or "Input field"),
                    bounds=dict(el["bounds"]),
                    confidence=float(el.get("confidence", 0.55)),
                    source="detect_ui_elements",
                    evidence=["legacy_field_detect"],
                )
            )
    else:
        meta["generators"]["ocr"] = {"ocr_ran": False, "skipped": "quick_pass_winner"}
    meta["generators"]["detect_ui_elements"] = len(pool)

    deduped: list[AddressCandidate] = []
    seen: set[tuple[int, int, int, int]] = set()
    for cand in pool:
        b = cand.bounds
        key = (
            int(b["x"]) // 12,
            int(b["y"]) // 6,
            int(b["width"]) // 24,
            int(b["height"]) // 4,
        )
        if key in seen:
            continue
        seen.add(key)
        if cand.score == 0.0 and not cand.evidence:
            _score_candidate(
                cand,
                image_width=w,
                image_height=h,
                url_hint=url_hint,
                toolbar_band_y=toolbar_y,
            )
        deduped.append(cand)

    deduped.sort(key=lambda c: c.score, reverse=True)
    meta["candidate_reports"] = [
        {
            "role": c.role,
            "label": c.label,
            "bounds": c.bounds,
            "source": c.source,
            "score": round(c.score, 3),
            "evidence": c.evidence,
            "rejected": c.rejected,
            "reject_reason": c.reject_reason,
        }
        for c in deduped
    ]
    meta["generation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    return deduped, meta


def pick_address_bar_candidate(
    candidates: list[AddressCandidate],
    *,
    min_score: float = 0.62,
) -> tuple[AddressCandidate | None, str]:
    viable = [c for c in candidates if not c.rejected and c.score >= min_score]
    if not viable:
        return None, "no_candidate_above_threshold"

    top_score = viable[0].score
    close = [c for c in viable if c.score >= top_score - 0.08]
    close.sort(key=lambda c: (int(c.bounds["width"]), -c.score))
    return close[0], "selected"
