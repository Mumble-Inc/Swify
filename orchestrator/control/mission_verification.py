"""Independent mission verification (requirements + tests)."""

from __future__ import annotations

import os
from pathlib import Path

from control.inventory import inventory_context_block
from control.models import (
    Mission,
    MissionVerificationResult,
    MissionVerificationVerdict,
    TestResult,
)
from harness.cursor_agent import run_cursor_agent
from harness.ecc_prompt import build_mission_verifier_prompt
from worktrees.manager import diff_against_base, list_changed_files

# Reuse review JSON extraction (no circular import of private helper).
from control.review_pipeline import _extract_json_object


def run_mission_requirements_verification(
    mission: Mission,
    worktree_path: Path,
    *,
    goal: str,
    repo_root: Path,
    model: str,
    log_path: Path,
    cursor_api_key: str | None,
    attempt: int,
    test_result: TestResult | None = None,
    previous_feedback: str = "",
) -> MissionVerificationResult:
    from control.runtime_stubs import mission_verify_stub_enabled

    stub = os.environ.get("SWIFY_MISSION_VERIFY_STUB", "").strip().lower()
    if mission_verify_stub_enabled() and stub in {"1", "true", "pass", "approved"}:
        return MissionVerificationResult(
            requirements_checked=_default_requirements_checked(mission),
            requirements_satisfied=True,
            missing_requirements=[],
            implementation_issues=[],
            final_verdict=MissionVerificationVerdict.PASS,
            summary="Stub mission verification passed",
            attempt=attempt,
        )
    if mission_verify_stub_enabled() and stub in {"fail", "rejected"}:
        return MissionVerificationResult(
            requirements_checked=_default_requirements_checked(mission),
            requirements_satisfied=False,
            missing_requirements=["Stub verification failure"],
            implementation_issues=[],
            final_verdict=MissionVerificationVerdict.FAIL,
            summary="Stub mission verification failed",
            attempt=attempt,
        )

    changed = mission.changed_files or list_changed_files(worktree_path)
    diff = diff_against_base(worktree_path)
    prompt = build_mission_verifier_prompt(
        mission=mission,
        goal=goal,
        repo_root=repo_root,
        diff=diff,
        changed_files=changed,
        inventory_block=inventory_context_block(repo_root),
        test_result=test_result,
        previous_feedback=previous_feedback,
    )
    code, output = run_cursor_agent(
        worktree_path=worktree_path,
        prompt=prompt,
        model=model,
        log_path=log_path,
        mode="ask",
        read_only=True,
        api_key=cursor_api_key,
    )
    parsed = parse_verification_json(output)
    parsed.raw_log_path = str(log_path)
    parsed.attempt = attempt
    if code != 0 and parsed.final_verdict != MissionVerificationVerdict.PASS:
        parsed.final_verdict = MissionVerificationVerdict.FAIL
        parsed.implementation_issues.append(
            f"Verifier agent exited with code {code}",
        )
    return parsed


def parse_verification_json(text: str) -> MissionVerificationResult:
    blob = _extract_json_object(text)
    if not blob:
        return MissionVerificationResult(
            requirements_checked=[],
            requirements_satisfied=False,
            missing_requirements=[],
            implementation_issues=["Verifier output did not contain valid JSON"],
            final_verdict=MissionVerificationVerdict.FAIL,
            summary="Could not parse verifier JSON",
        )

    def _str_list(key: str) -> list[str]:
        raw = blob.get(key) or []
        if not isinstance(raw, list):
            return []
        return [str(x) for x in raw if str(x).strip()]

    verdict_raw = str(blob.get("final_verdict", "FAIL")).upper()
    try:
        verdict = MissionVerificationVerdict(verdict_raw)
    except ValueError:
        verdict = MissionVerificationVerdict.FAIL

    return MissionVerificationResult(
        requirements_checked=_str_list("requirements_checked"),
        requirements_satisfied=bool(blob.get("requirements_satisfied")),
        missing_requirements=_str_list("missing_requirements"),
        implementation_issues=_str_list("implementation_issues"),
        tests_run=_coerce_int(blob.get("tests_run")),
        tests_passed=bool(blob.get("tests_passed")),
        tests_failed=_coerce_int(blob.get("tests_failed")),
        regression_findings=_str_list("regression_findings"),
        final_verdict=verdict,
        summary=str(blob.get("summary", "")),
    )


def merge_test_results(
    verification: MissionVerificationResult,
    test_result: TestResult | None,
) -> MissionVerificationResult:
    if test_result is None:
        return verification
    data = verification.model_copy(deep=True)
    data.tests_run = test_result.tests_run
    data.tests_failed = test_result.failures
    data.tests_passed = test_result.passed
    if not test_result.passed:
        data.final_verdict = MissionVerificationVerdict.FAIL
        msg = (
            f"Automated verification command failed (exit {test_result.exit_code})"
        )
        if msg not in data.regression_findings:
            data.regression_findings.append(msg)
        if test_result.stderr and test_result.stderr.strip():
            snippet = test_result.stderr.strip()[-500:]
            data.implementation_issues.append(f"Test stderr: {snippet}")
    elif data.final_verdict == MissionVerificationVerdict.PASS:
        if not data.requirements_satisfied or data.missing_requirements or data.implementation_issues:
            data.final_verdict = MissionVerificationVerdict.FAIL
    return data


def verification_passed(verification: MissionVerificationResult) -> bool:
    return verification.final_verdict == MissionVerificationVerdict.PASS


def format_verification_feedback(verification: MissionVerificationResult) -> str:
    parts = [
        f"Verdict: {verification.final_verdict.value}",
        f"Summary: {verification.summary}",
    ]
    if verification.missing_requirements:
        parts.append("Missing requirements:\n- " + "\n- ".join(verification.missing_requirements))
    if verification.implementation_issues:
        parts.append("Implementation issues:\n- " + "\n- ".join(verification.implementation_issues))
    if verification.regression_findings:
        parts.append("Regressions:\n- " + "\n- ".join(verification.regression_findings))
    return "\n\n".join(parts)


def _default_requirements_checked(mission: Mission) -> list[str]:
    items = [mission.description.strip()] if mission.description.strip() else []
    if mission.acceptance_criteria.strip():
        items.append(mission.acceptance_criteria.strip())
    return items


def _coerce_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
