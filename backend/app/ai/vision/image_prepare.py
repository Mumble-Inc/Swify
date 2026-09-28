"""Preserve aspect ratio when preparing frames for VLM (Clicky-style)."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Any

from PIL import Image


@dataclass(frozen=True)
class ImagePrepareResult:
    png_bytes: bytes
    source_width: int
    source_height: int
    sent_width: int
    sent_height: int
    scale_x: float
    scale_y: float

    def to_meta(self) -> dict[str, Any]:
        sw, sh = self.source_width, self.source_height
        return {
            "source_width": sw,
            "source_height": sh,
            "sent_width": self.sent_width,
            "sent_height": self.sent_height,
            "source_aspect_ratio": round(sw / max(sh, 1), 4),
            "sent_aspect_ratio": round(self.sent_width / max(self.sent_height, 1), 4),
            "scale_x": self.scale_x,
            "scale_y": self.scale_y,
            "resized": self.scale_x != 1.0 or self.scale_y != 1.0,
        }

    def map_bounds_to_source(self, bounds: dict[str, int]) -> dict[str, int]:
        if self.scale_x == 1.0 and self.scale_y == 1.0:
            return dict(bounds)
        return {
            "x": int(round(bounds["x"] / self.scale_x)),
            "y": int(round(bounds["y"] / self.scale_y)),
            "width": int(round(bounds["width"] / self.scale_x)),
            "height": int(round(bounds["height"] / self.scale_y)),
        }


def prepare_frame_for_vlm(
    image: Image.Image,
    *,
    max_edge: int = 1568,
) -> ImagePrepareResult:
    """Encode RGB image for VLM; downscale only if needed, keeping aspect ratio."""
    rgb = image.convert("RGB")
    sw, sh = rgb.size
    scale = 1.0
    longest = max(sw, sh)
    if longest > max_edge:
        scale = max_edge / longest
    sent_w = max(1, int(round(sw * scale)))
    sent_h = max(1, int(round(sh * scale)))
    if sent_w != sw or sent_h != sh:
        out = rgb.resize((sent_w, sent_h), Image.Resampling.LANCZOS)
    else:
        out = rgb
    buf = BytesIO()
    out.save(buf, format="PNG")
    sx = sent_w / sw
    sy = sent_h / sh
    return ImagePrepareResult(
        png_bytes=buf.getvalue(),
        source_width=sw,
        source_height=sh,
        sent_width=sent_w,
        sent_height=sent_h,
        scale_x=sx,
        scale_y=sy,
    )
