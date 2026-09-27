"""Shared on-disk frame directory for desktop capture → VLM (local MVP)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from app.config import get_settings


@lru_cache
def get_frames_directory() -> Path:
    """Directory where the desktop writes PNG captures; backend reads by ``frame_ref``."""
    settings = get_settings()
    raw = (settings.frames_dir or os.environ.get("SWIFY_FRAMES_DIR") or "").strip()
    if raw:
        path = Path(raw).expanduser()
    else:
        path = Path.home() / ".swify" / "frames"
    path = path.resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def clear_frames_directory_cache() -> None:
    get_frames_directory.cache_clear()
