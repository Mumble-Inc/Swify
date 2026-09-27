"""Deterministic LLM for tests and dry runs."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel

from llm.protocol import LLMRequestContext, Message
from state.models import (
    FileEdit,
    ImplementOutput,
    PlanOutput,
    ReviewOutput,
    Task,
    TaskStatus,
)


class StubLLMProvider:
    """Returns predictable structured outputs based on request context in messages."""

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> BaseModel:
        context = _extract_context(messages)
        if schema is PlanOutput:
            return _plan_output(context, messages)
        if schema is ImplementOutput:
            return _implement_output(context, messages)
        if schema is ReviewOutput:
            return _review_output(messages)
        raise ValueError(f"StubLLMProvider does not support schema {schema.__name__}")

    def complete_text(
        self,
        messages: list[Message],
        *,
        temperature: float | None = None,
        role: str | None = None,
    ) -> str:
        return messages[-1].content if messages else ""


def _extract_context(messages: list[Message]) -> LLMRequestContext:
    for message in reversed(messages):
        match = re.search(r"<context>(\{.*?\})</context>", message.content, re.DOTALL)
        if match:
            return LLMRequestContext.model_validate(json.loads(match.group(1)))
    return LLMRequestContext()


def _plan_output(context: LLMRequestContext, messages: list[Message]) -> PlanOutput:
    from agents.plan_validation import goal_targets_documentation

    goal = (context.goal or "development goal").lower()

    if goal_targets_documentation(context.goal or goal):
        return PlanOutput(
            tasks=[
                Task(
                    id="task-1",
                    title="Documentation update",
                    description="Update docs for the stated goal.",
                    acceptance_criteria="Docs reflect the requested change.",
                    related_paths=["docs/"],
                    status=TaskStatus.PENDING,
                )
            ]
        )

    return PlanOutput(
        tasks=[
            Task(
                id="task-1",
                title="Backend implementation step",
                description=f"Implement the goal within backend/: {context.goal or goal}",
                acceptance_criteria="Concrete code changes under backend/ with tests passing.",
                related_paths=["backend/"],
                status=TaskStatus.PENDING,
            )
        ]
    )


def _implement_output(context: LLMRequestContext, messages: list[Message]) -> ImplementOutput:
    combined = "\n".join(m.content for m in messages)
    edits: list[FileEdit] = []
    for match in re.finditer(
        r'<file_edit path="([^"]+)">(.*?)</file_edit>', combined, re.DOTALL
    ):
        edits.append(FileEdit(path=match.group(1), content=match.group(2)))
    if not edits and context.metadata.get("stub_write"):
        edits.append(
            FileEdit(
                path=context.metadata["stub_write"],
                content=context.metadata.get("stub_content", "stub\n"),
            )
        )
    if "fix_feedback" in combined.lower() and "verification failures" in combined.lower():
        if context.metadata.get("stub_write"):
            pass
        elif not edits:
            return ImplementOutput(
                file_edits=[],
                notes="stub: fix_feedback received; no automatic edits in stub mode",
            )
    return ImplementOutput(
        file_edits=edits,
        notes="stub implement",
    )


def _review_output(messages: list[Message]) -> ReviewOutput:
    combined = "\n".join(m.content for m in messages)
    if "protected path in diff" in combined.lower():
        return ReviewOutput(
            approved=False,
            summary="Review rejected protected paths.",
            issues=["Protected path in diff"],
        )
    if "verification failures" in combined.lower():
        return ReviewOutput(
            approved=False,
            summary="Review rejected due to failed verification.",
            issues=["Verification commands did not succeed."],
        )
    if "verification was skipped" in combined.lower():
        return ReviewOutput(
            approved=True,
            summary="Review passed with verification skipped (no commands configured).",
            issues=[],
        )
    if "exit_code=0" in combined or "all verify commands passed" in combined.lower():
        return ReviewOutput(approved=True, summary="Review approved.", issues=[])
    if "exit_code=" in combined:
        return ReviewOutput(
            approved=False,
            summary="Review rejected due to failed verification.",
            issues=["Verification commands did not succeed."],
        )
    return ReviewOutput(approved=True, summary="Review approved (stub default).", issues=[])
