"""Runtime dependencies for graph nodes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from llm.errors import LLMUsageTrace
from llm.protocol import LLMProvider
from state.models import RunConfig
from tools.registry import ToolRegistry

if TYPE_CHECKING:
    from events import EventSink


@dataclass
class OrchestratorContext:
    llm: LLMProvider
    config: RunConfig
    tools: ToolRegistry
    run_id: str | None = None
    event_sink: EventSink | None = None
    llm_usage: LLMUsageTrace | None = None
