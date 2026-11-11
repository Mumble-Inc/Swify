"""Build identity for bundled vs dev backend processes."""

from __future__ import annotations

import os
from pathlib import Path


def read_build_id() -> str:
    env = os.environ.get("SWIFY_BUILD_ID", "").strip()
    if env:
        return env
    here = Path(__file__).resolve().parent
    for candidate in (here.parent / "BUILD_ID", here / "BUILD_ID"):
        try:
            text = candidate.read_text(encoding="utf-8").strip()
            if text:
                return text
        except OSError:
            continue
    return "dev"
