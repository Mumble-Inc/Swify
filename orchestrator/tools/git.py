"""Read-only git helpers for review."""

from __future__ import annotations

import subprocess
from pathlib import Path

from tools.base import ToolError


class GitTools:
    def __init__(self, repo_root: Path) -> None:
        self._repo_root = Path(repo_root).resolve()

    def diff(self, paths: list[str] | None = None) -> str:
        try:
            command = ["git", "diff", "--no-color"]
            if paths:
                scoped = [p.rstrip("/") for p in paths if p.strip()]
                if scoped:
                    command.extend(["--", *scoped])
            completed = subprocess.run(
                command,
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError as exc:
            raise ToolError("git executable not found") from exc
        if completed.returncode not in (0, 1):
            raise ToolError(completed.stderr or "git diff failed")
        return completed.stdout

    def status_porcelain(self) -> str:
        try:
            completed = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=self._repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError as exc:
            raise ToolError("git executable not found") from exc
        if completed.returncode != 0:
            raise ToolError(completed.stderr or "git status failed")
        return completed.stdout
