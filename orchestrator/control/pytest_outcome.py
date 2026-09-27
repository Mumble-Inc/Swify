"""Parse and validate pytest command outcomes."""

from __future__ import annotations

import re

from control.models import TestResult

_NO_TESTS = re.compile(r"no tests ran", re.I)
_PASSED = re.compile(r"(\d+)\s+passed")
_FAILED = re.compile(r"(\d+)\s+failed")
_ERROR = re.compile(r"(\d+)\s+error", re.I)
_PASSED_IN = re.compile(r"(\d+)\s+passed\s+in\s+", re.I)


def command_expects_pytest(command: str) -> bool:
    return "pytest" in command.lower()


def parse_pytest_summary(stdout: str, stderr: str) -> tuple[int | None, int | None]:
    text = f"{stdout}\n{stderr}"
    if _NO_TESTS.search(text):
        return 0, 0

    failures = 0
    failed_match = _FAILED.search(text)
    if failed_match:
        failures += int(failed_match.group(1))
    err_match = _ERROR.search(text)
    if err_match:
        failures += int(err_match.group(1))

    passed_match = _PASSED.search(text) or _PASSED_IN.search(text)
    passed = int(passed_match.group(1)) if passed_match else None

    if passed is not None:
        return passed + failures, failures
    if failures:
        return None, failures
    return None, None


def validate_pytest_result(result: TestResult, *, require_counts: bool) -> TestResult:
    if not require_counts or not command_expects_pytest(result.command):
        return result

    data = result.model_dump()
    if not result.passed:
        return result

    if result.tests_run is None:
        data["passed"] = False
        data["exit_code"] = max(result.exit_code, 1)
        data["stderr"] = (
            (result.stderr or "").rstrip()
            + "\nSWIFY_VERIFY: pytest reported success but test counts could not be parsed from output."
        ).strip()
        return TestResult.model_validate(data)

    if result.tests_run == 0:
        data["passed"] = False
        data["exit_code"] = max(result.exit_code, 1)
        data["stderr"] = (
            (result.stderr or "").rstrip()
            + "\nSWIFY_VERIFY: pytest ran zero tests; backend verification requires a non-empty test run."
        ).strip()
        return TestResult.model_validate(data)

    return result


def effective_pytest_passed(result: TestResult) -> bool:
    """Authoritative pass bit for pytest commands (includes parseable counts)."""
    checked = validate_pytest_result(
        result,
        require_counts=command_expects_pytest(result.command),
    )
    return checked.passed


def format_test_summary(result: TestResult) -> str:
    if result.tests_run is not None:
        fail = result.failures if result.failures is not None else 0
        return f"{result.tests_run} tests, {fail} failed"
    if result.passed:
        return "passed (test count unknown — invalid for completion)"
    return f"failed (exit {result.exit_code})"
