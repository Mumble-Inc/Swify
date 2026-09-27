"""When agent stubs (review / mission verify) are allowed."""

from __future__ import annotations

import os


STUB_REVIEW_SUMMARY = "Stub review approved"


def agent_stubs_allowed() -> bool:
    """Stubs only when SWIFY_ALLOW_AGENT_STUBS=1 (set in orchestrator pytest conftest)."""
    return os.environ.get("SWIFY_ALLOW_AGENT_STUBS", "").strip().lower() in {"1", "true", "yes"}


def review_stub_enabled() -> bool:
    if not agent_stubs_allowed():
        return False
    return os.environ.get("SWIFY_REVIEW_STUB", "").strip().lower() in {"1", "true", "approved"}


def mission_verify_stub_enabled() -> bool:
    if not agent_stubs_allowed():
        return False
    stub = os.environ.get("SWIFY_MISSION_VERIFY_STUB", "").strip().lower()
    return stub in {"1", "true", "pass", "approved", "fail", "rejected"}
