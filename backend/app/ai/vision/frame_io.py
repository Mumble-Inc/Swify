"""Resolve desktop ``frame_ref`` values to readable image files."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse

from app.frames import get_frames_directory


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

    name = Path(ref).name
    if name:
        under = get_frames_directory() / name
        if under.is_file():
            return under

    under = get_frames_directory() / ref
    if under.is_file():
        return under

    return None


def load_frame_bytes(path: Path) -> bytes:
    return path.read_bytes()
