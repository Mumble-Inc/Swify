"""Resolve desktop ``frame_ref`` values to readable image files."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlparse


def resolve_frame_path(frame_ref: str) -> Path | None:
    """Return a local path for ``frame_ref``, or None if not loadable."""
    ref = (frame_ref or "").strip()
    if not ref:
        return None

    if ref.startswith("file://"):
        parsed = urlparse(ref)
        path = Path(unquote(parsed.path))
        if path.is_file():
            return path
        return None

    candidate = Path(ref)
    if candidate.is_file():
        return candidate

    frames_dir = os.environ.get("SWIFY_FRAMES_DIR", "").strip()
    if frames_dir:
        under = Path(frames_dir) / ref
        if under.is_file():
            return under

    return None


def load_frame_bytes(path: Path) -> bytes:
    return path.read_bytes()
