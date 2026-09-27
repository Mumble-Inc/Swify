"""Pytest defaults for orchestrator control plane."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _allow_agent_stubs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SWIFY_ALLOW_AGENT_STUBS", "1")
    monkeypatch.setenv("SWIFY_MISSION_VERIFY_STUB", "pass")
    monkeypatch.setenv("SWIFY_REVIEW_STUB", "approved")
