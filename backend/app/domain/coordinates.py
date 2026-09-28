"""The one coordinate contract. Every transform in Swify is a named function here.

Five spaces exist. Only the conversions below are legal, and nothing else in the
codebase may divide by a scale factor or add a menu-bar offset.

1. SCREENSHOT PIXELS   Origin at the captured display's top-left. Physical pixels,
                       so 2x on Retina. Only VLM element bounds live here.
2. PHYSICAL DISPLAY    Origin at the virtual-screen top-left. Physical pixels.
                       `CapturedFrame.origin_x/y` is a display's origin in this space.
3. LOGICAL GLOBAL      Origin at the virtual-screen top-left. Points (scale-independent).
                       *macOS Accessibility reports bounds here.* This is Swify's
                       canonical space: `TargetBounds` is always LOGICAL GLOBAL.
4. OVERLAY WINDOW      Origin at the overlay window's top-left. Points. The overlay is
                       positioned at the display origin, so this is space 3 minus that
                       origin.
5. CSS PIXELS          Identical to space 4: the webview's CSS pixel is one point. No
                       conversion, which is precisely why the overlay is sized in
                       logical units.

Choosing LOGICAL GLOBAL as canonical is what removes the Retina bug class: the
dominant source (Accessibility) and the consumer (the overlay window) already agree,
so no scaling happens on the primary path at all.
"""

from __future__ import annotations

from app.domain.observation import CapturedFrame, DisplayInfo
from app.schemas.common import TargetBounds

#: The coordinate space of every `TargetBounds` that leaves the backend.
CANONICAL_SPACE = "logical_global"


def screenshot_to_logical_global(
    bounds: TargetBounds,
    frame: CapturedFrame,
) -> TargetBounds:
    """SCREENSHOT PIXELS → LOGICAL GLOBAL.

    Divides by the capture's scale factor, then offsets by the display origin. The
    origin is physical, so it is converted too — that is the step a bare `/2` misses
    on a secondary display whose origin is not zero.
    """
    scale = frame.scale_factor if frame.scale_factor > 0 else 1.0
    origin_x = frame.origin_x / scale
    origin_y = frame.origin_y / scale
    return TargetBounds(
        x=int(round(bounds.x / scale + origin_x)),
        y=int(round(bounds.y / scale + origin_y)),
        width=int(round(bounds.width / scale)),
        height=int(round(bounds.height / scale)),
    )


def logical_global_to_overlay(
    bounds: TargetBounds,
    display: DisplayInfo,
) -> TargetBounds:
    """LOGICAL GLOBAL → OVERLAY WINDOW (== CSS PIXELS).

    The frontend applies this; it lives here so the rule has one definition and one
    test suite. See `frontend/src/lib/coordinates.ts`, which mirrors it.
    """
    return TargetBounds(
        x=int(round(bounds.x - display.logical_x)),
        y=int(round(bounds.y - display.logical_y)),
        width=bounds.width,
        height=bounds.height,
    )


def logical_global_to_screenshot(
    bounds: TargetBounds,
    frame: CapturedFrame,
) -> TargetBounds:
    """LOGICAL GLOBAL → SCREENSHOT PIXELS. Used to crop a frame around a known element."""
    scale = frame.scale_factor if frame.scale_factor > 0 else 1.0
    return TargetBounds(
        x=int(round(bounds.x * scale - frame.origin_x)),
        y=int(round(bounds.y * scale - frame.origin_y)),
        width=int(round(bounds.width * scale)),
        height=int(round(bounds.height * scale)),
    )


def bounds_area(bounds: TargetBounds) -> int:
    return max(0, bounds.width) * max(0, bounds.height)


def covers_nearly_everything(
    bounds: TargetBounds,
    *,
    width: float,
    height: float,
    threshold: float = 0.85,
) -> bool:
    """True when a rect is so large that highlighting it teaches nothing.

    A target this size means the source failed to localise anything, so grounding must
    report TARGET NOT FOUND instead of framing the whole screen.
    """
    if width <= 0 or height <= 0:
        return False
    return (
        bounds.width >= width * threshold
        and bounds.height >= height * threshold
    )


def is_within(
    bounds: TargetBounds,
    *,
    x: float,
    y: float,
    width: float,
    height: float,
    min_fraction: float = 0.6,
) -> bool:
    """True when `min_fraction` of `bounds` lies inside the given rect."""
    area = bounds_area(bounds)
    if area <= 0:
        return False
    if width <= 0 or height <= 0:
        return True
    overlap_w = min(bounds.x + bounds.width, x + width) - max(bounds.x, x)
    overlap_h = min(bounds.y + bounds.height, y + height) - max(bounds.y, y)
    if overlap_w <= 0 or overlap_h <= 0:
        return False
    return (overlap_w * overlap_h) / area >= min_fraction
