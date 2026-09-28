"""Resolve a captured frame only from the frames directory the desktop app writes."""

from __future__ import annotations

import os
from pathlib import Path


def frames_directory() -> Path:
    configured = os.environ.get("SWIFY_FRAMES_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return (Path.home() / ".swify" / "frames").resolve()


def frame_file(path: str) -> Path | None:
    """Return the file if it sits inside the frames directory. Otherwise None."""
    if not path or len(path) > 512:
        return None
    root = frames_directory()
    try:
        candidate = Path(path).expanduser().resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate
