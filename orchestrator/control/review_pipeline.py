"""Final read-only review, fix loop, and verification."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from control.models import (
    ControlRun,
    FinalReviewResult,
    ReviewIssue,
    ReviewSeverity,
    RunPhase,
    RunStatus,
    TestResult,
)
from control.policy import paths_from_diff, validate_mission_paths
from harness.cursor_agent import run_cursor_agent
from harness.ecc_prompt import build_fix_prompt, build_reviewer_prompt
from worktrees.manager import diff_against_base, ensure_committed, list_changed_files


MAX_REVIEW_FIX_CYCLES = 2
FINAL_VERIFY_CMD = "cd backend && .venv/bin/pytest -q"


def review_and_fix_loop(run: ControlRun, repo_root: Path) -> tuple[bool, str]:
    integration_wt = Path(run.integration_worktree or "")
    if not integration_wt.exists():
        return False, "Integration worktree missing"

    for cycle in range(MAX_REVIEW_FIX_CYCLES + 1):
        run.run_phase = RunPhase.REVIEW
        run.status = RunStatus.FINAL_REVIEW
        review = run_final_review(run, integration_wt, repo_root)
        run.final_review = review
        if review.status == "approved":
            run.status = RunStatus.FINAL_TEST
            return True, review.summary or "Review approved"

        if cycle >= MAX_REVIEW_FIX_CYCLES:
            run.status = RunStatus.CHANGES_REQUIRED
            return False, "Review requested changes after maximum fix cycles"

        run.status = RunStatus.FIXING
        run.review_fix_cycles += 1
        ok, err = run_fix_agent(run, integration_wt, repo_root, review)
        if not ok:
            return False, err or "Fix agent failed"

    return False, "Review loop exhausted"


def run_final_review(run: ControlRun, integration_wt: Path, repo_root: Path) -> FinalReviewResult:
    from control.runtime_stubs import review_stub_enabled

    from control.runtime_stubs import STUB_REVIEW_SUMMARY

    if review_stub_enabled():
        return FinalReviewResult(status="approved", summary=STUB_REVIEW_SUMMARY, issues=[])

    log_dir = repo_root / ".worktrees" / run.run_id / "_logs"
    log_path = log_dir / f"final-review-{run.review_fix_cycles}.log"
    diff = diff_against_base(integration_wt)
    prompt = build_reviewer_prompt(goal=run.goal, diff=diff, missions=run.missions)
    code, output = run_cursor_agent(
        worktree_path=integration_wt,
        prompt=prompt,
        model=run.model,
        log_path=log_path,
        mode="ask",
        read_only=True,
    )
    parsed = _parse_review_json(output)
    parsed.raw_log_path = str(log_path)
    if code != 0 and parsed.status != "approved":
        parsed.status = "changes_required"
        parsed.issues.append(
            ReviewIssue(
                severity=ReviewSeverity.CRITICAL,
                file="",
                description=f"Reviewer agent exited with code {code}",
            )
        )
    return parsed


def run_fix_agent(
    run: ControlRun,
    integration_wt: Path,
    repo_root: Path,
    review: FinalReviewResult,
) -> tuple[bool, str | None]:
    log_dir = repo_root / ".worktrees" / run.run_id / "_logs"
    log_path = log_dir / f"final-fix-{run.review_fix_cycles}.log"
    diff = diff_against_base(integration_wt)
    prompt = build_fix_prompt(goal=run.goal, diff=diff, review=review, missions=run.missions)
    code, _output = run_cursor_agent(
        worktree_path=integration_wt,
        prompt=prompt,
        model=run.model,
        log_path=log_path,
        mode="agent",
    )
    if code != 0:
        return False, f"Fix agent exited with code {code}"

    ensure_committed(integration_wt, f"swify review fix cycle {run.review_fix_cycles}")
    changed = list_changed_files(integration_wt)
    paths = paths_from_diff(diff_against_base(integration_wt))
    violations = validate_mission_paths(paths)
    if violations:
        return False, "Fix agent path policy violation: " + "; ".join(violations)

    from control.mission_runner import run_verification

    verify = run_verification(integration_wt, FINAL_VERIFY_CMD, repo_root=repo_root)
    if not verify.passed:
        return False, f"Fix verification failed (exit {verify.exit_code})"
    return True, None


def run_final_verification(run: ControlRun, integration_wt: Path, repo_root: Path) -> TestResult:
    from control.mission_runner import run_verification
    from control.pytest_outcome import validate_pytest_result

    run.run_phase = RunPhase.FINAL_VERIFICATION
    run.status = RunStatus.FINAL_TEST
    result = run_verification(integration_wt, FINAL_VERIFY_CMD, repo_root=repo_root)
    result = validate_pytest_result(result, require_counts=True)
    run.final_verification = result
    return result


def _parse_review_json(text: str) -> FinalReviewResult:
    blob = _extract_json_object(text)
    if not blob:
        return FinalReviewResult(
            status="changes_required",
            summary="Could not parse reviewer JSON",
            issues=[
                ReviewIssue(
                    severity=ReviewSeverity.MAJOR,
                    file="",
                    description="Reviewer output did not contain valid JSON",
                )
            ],
        )
    status = str(blob.get("status", "changes_required")).lower()
    if status not in {"approved", "changes_required"}:
        status = "changes_required"
    issues_raw = blob.get("issues") or []
    issues: list[ReviewIssue] = []
    for item in issues_raw:
        if not isinstance(item, dict):
            continue
        sev = str(item.get("severity", "minor")).lower()
        try:
            severity = ReviewSeverity(sev)
        except ValueError:
            severity = ReviewSeverity.MINOR
        issues.append(
            ReviewIssue(
                severity=severity,
                file=str(item.get("file", "")),
                description=str(item.get("description", "")),
            )
        )
    return FinalReviewResult(
        status=status,
        issues=issues,
        summary=str(blob.get("summary", "")),
    )


def _extract_json_object(text: str) -> dict | None:
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for idx in range(start, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                chunk = text[start : idx + 1]
                try:
                    data = json.loads(chunk)
                except json.JSONDecodeError:
                    return None
                if isinstance(data, dict):
                    return data
                return None
    return None
