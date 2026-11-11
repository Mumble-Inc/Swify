"""Structured representation of what the user asked for.

Instruction strings are for humans; this model is the source of truth for planning
and verification.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class GoalIntent(StrEnum):
    WEB_SEARCH = "web_search"
    OPEN_SITE = "open_site"
    TRAIN_JOURNEY = "train_journey"
    GENERAL = "general"


class ParsedGoal(BaseModel):
    raw: str
    normalized: str
    intent: GoalIntent
    #: Web search query when intent is WEB_SEARCH.
    search_query: str = ""
    #: Host or URL fragment for OPEN_SITE / navigation.
    site: str = ""
    from_station: str = ""
    to_station: str = ""
    journey_date: str = ""
    #: Where the journey should be completed (semantic host, not a scenario id).
    destination_host: str = ""
    success_condition: str = ""
    constraints: list[str] = Field(default_factory=list)
