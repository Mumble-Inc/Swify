"""Format verification and review failures for the implement worker."""

from __future__ import annotations

from state.models import ReviewResult, VerifyResult, truncate_output


def format_verify_feedback(results: list[VerifyResult]) -> str:
    lines: list[str] = []
    for item in results:
        if item.skipped:
            continue
        if item.exit_code == 0:
            continue
        lines.append(f"Command: {item.command!r} (exit_code={item.exit_code})")
        if item.stdout:
            lines.append(f"stdout:\n{truncate_output(item.stdout, 4000)}")
        if item.stderr:
            lines.append(f"stderr:\n{truncate_output(item.stderr, 4000)}")
    if not lines:
        return ""
    return "## Verification failures (fix before retrying)\n" + "\n".join(lines)


def format_review_feedback(review: ReviewResult) -> str:
    if review.approved:
        return ""
    lines = [
        "## Review rejected",
        review.summary,
    ]
    for issue in review.issues:
        lines.append(f"- {issue}")
    return "\n".join(lines)


def compose_fix_feedback(
    *,
    verify_results: list[VerifyResult] | None = None,
    review: ReviewResult | None = None,
    implement_error: str | None = None,
) -> str:
    sections: list[str] = []
    if implement_error:
        sections.append(f"## Implementation error\n{implement_error}")
    if verify_results:
        verify_text = format_verify_feedback(verify_results)
        if verify_text:
            sections.append(verify_text)
    if review:
        review_text = format_review_feedback(review)
        if review_text:
            sections.append(review_text)
    return "\n\n".join(sections).strip()
