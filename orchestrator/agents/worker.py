"""Single generic worker — plan, implement, and review via one LLM interface."""

from __future__ import annotations

import json

from agents.prompts import IMPLEMENT_SYSTEM, PLAN_SYSTEM, REVIEW_SYSTEM
from llm.call import complete_structured as llm_complete_structured
from llm.protocol import LLMProvider, Message
from state.models import (
    ImplementOutput,
    PlanOutput,
    ReviewOutput,
    ReviewResult,
    Task,
    VerifyResult,
)


def plan_tasks(llm: LLMProvider, goal: str, planning_context: str) -> PlanOutput:
    context = json.dumps({"mode": "plan", "goal": goal})
    messages = [
        Message(role="system", content=PLAN_SYSTEM),
        Message(
            role="user",
            content=(
                f"<context>{context}</context>\n\n"
                f"Goal:\n{goal}\n\n"
                f"{planning_context}"
            ),
        ),
    ]
    result = llm_complete_structured(llm, messages, PlanOutput, role="planner")
    assert isinstance(result, PlanOutput)
    return result


def implement_task(
    llm: LLMProvider,
    goal: str,
    task: Task,
    repository_context: str,
    existing_files_context: str,
    fix_feedback: str | None = None,
) -> ImplementOutput:
    context = json.dumps({"mode": "implement", "goal": goal, "task_id": task.id})
    feedback_block = ""
    if fix_feedback and fix_feedback.strip():
        feedback_block = f"\n\n## fix_feedback (address these failures)\n{fix_feedback.strip()}\n"
    messages = [
        Message(role="system", content=IMPLEMENT_SYSTEM),
        Message(
            role="user",
            content=(
                f"<context>{context}</context>\n\n"
                f"Goal: {goal}\n"
                f"Task: {task.title}\n"
                f"Description: {task.description}\n"
                f"Acceptance: {task.acceptance_criteria}\n\n"
                f"{repository_context}\n\n"
                f"## Inspected existing files (read before editing)\n{existing_files_context}"
                f"{feedback_block}"
            ),
        ),
    ]
    role = "fixer" if fix_feedback and fix_feedback.strip() else "implementer"
    result = llm_complete_structured(llm, messages, ImplementOutput, role=role)
    assert isinstance(result, ImplementOutput)
    return result


def review_task(
    llm: LLMProvider,
    goal: str,
    task: Task,
    git_diff: str,
    verify_results: list[VerifyResult],
    repository_context: str,
) -> ReviewResult:
    verify_summary = _format_verify_results(verify_results)
    context = json.dumps({"mode": "review", "goal": goal, "task_id": task.id})
    messages = [
        Message(role="system", content=REVIEW_SYSTEM),
        Message(
            role="user",
            content=(
                f"<context>{context}</context>\n\n"
                f"Goal: {goal}\n"
                f"Task: {task.title}\n\n"
                f"{repository_context}\n\n"
                f"Git diff:\n{git_diff or '(no diff)'}\n\n"
                f"Verification:\n{verify_summary}"
            ),
        ),
    ]
    result = llm_complete_structured(llm, messages, ReviewOutput, role="reviewer")
    assert isinstance(result, ReviewOutput)
    return ReviewResult(
        approved=result.approved,
        summary=result.summary,
        issues=result.issues,
    )


def _format_verify_results(results: list[VerifyResult]) -> str:
    if not results:
        return "No verification results."
    lines: list[str] = []
    for item in results:
        if item.skipped:
            lines.append(f"verification was skipped: {item.skip_reason}")
            continue
        lines.append(
            f"command={item.command!r} exit_code={item.exit_code}\n"
            f"stdout:\n{item.stdout}\nstderr:\n{item.stderr}"
        )
    return "\n---\n".join(lines)
