"""Allowlisted shell execution for verification."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from state.models import VerifyResult, truncate_output
from tools.base import ToolError


class ShellTools:
    def __init__(self, repo_root: Path, allowed_commands: list[str]) -> None:
        self._repo_root = Path(repo_root).resolve()
        self._allowed = set(allowed_commands)

    def run_verify_commands(self, commands: list[str]) -> list[VerifyResult]:
        if not commands:
            return [
                VerifyResult(
                    skipped=True,
                    skip_reason="No verify commands configured",
                )
            ]

        results: list[VerifyResult] = []
        for command in commands:
            self._assert_allowed(command)
            completed = subprocess.run(
                command,
                shell=True,
                cwd=self._repo_root,
                capture_output=True,
                text=True,
            )
            results.append(
                VerifyResult(
                    command=command,
                    skipped=False,
                    exit_code=completed.returncode,
                    stdout=truncate_output(completed.stdout),
                    stderr=truncate_output(completed.stderr),
                )
            )
        return results

    def _assert_allowed(self, command: str) -> None:
        if command not in self._allowed:
            raise ToolError(
                f"Command not in verify allowlist: {command!r}. "
                f"Configure via ORCHESTRATOR_VERIFY_COMMANDS."
            )
        tokens = shlex.split(command)
        if not tokens:
            raise ToolError("Empty command")
