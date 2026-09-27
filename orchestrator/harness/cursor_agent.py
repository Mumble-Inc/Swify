"""Cursor Agent CLI harness (real subprocess, stream-json)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ui.runtime_config import sanitize_external_message


@dataclass
class AgentProcess:
    process: subprocess.Popen[str]
    log_path: Path
    _log_file: object = field(repr=False)

    def terminate(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()


def resolve_agent_binary() -> str:
    env = os.environ.get("SWIFY_CURSOR_AGENT_BIN", "").strip()
    if env:
        return env
    found = shutil.which("agent")
    if found:
        return found
    default = Path.home() / ".local" / "bin" / "agent"
    if default.exists():
        return str(default)
    raise FileNotFoundError(
        "Cursor Agent CLI not found. Install Cursor Agent or set SWIFY_CURSOR_AGENT_BIN."
    )


def run_cursor_agent(
    *,
    worktree_path: Path,
    prompt: str,
    model: str,
    log_path: Path,
    on_line: Callable[[str, dict | None], None] | None = None,
    api_key: str | None = None,
    mode: str | None = None,
    read_only: bool = False,
    timeout_sec: float | None = None,
) -> tuple[int, str]:
    """Run agent with --print stream-json; returns (exit_code, combined_output)."""
    agent_bin = resolve_agent_binary()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    use_stream = not read_only and mode != "ask"
    cmd = [agent_bin, "-p"]
    if not read_only:
        cmd.append("--force")
    if mode:
        cmd.extend(["--mode", mode])
    if use_stream:
        cmd.extend(
            [
                "--output-format",
                "stream-json",
                "--stream-partial-output",
            ]
        )
    else:
        cmd.extend(["--output-format", "text"])
    if model.strip():
        cmd.extend(["--model", model.strip()])
    cmd.append(prompt)

    env = os.environ.copy()
    if api_key:
        env["CURSOR_API_KEY"] = api_key
    env.pop("OPENROUTER_API_KEY", None)

    with log_path.open("w", encoding="utf-8") as log_file:
        proc = subprocess.Popen(
            cmd,
            cwd=worktree_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        combined: list[str] = []
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                safe = sanitize_external_message(line.rstrip("\n"))
                log_file.write(safe + "\n")
                log_file.flush()
                combined.append(safe)
                payload: dict | None = None
                if safe.startswith("{") and safe.endswith("}"):
                    try:
                        payload = json.loads(safe)
                    except json.JSONDecodeError:
                        payload = None
                if on_line:
                    on_line(safe, payload)
            if timeout_sec is not None:
                proc.wait(timeout=timeout_sec)
            else:
                proc.wait()
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            return 124, "\n".join(combined) + "\n[agent timed out]"
        return proc.returncode or 0, "\n".join(combined)


def run_cursor_agent_async(
    *,
    worktree_path: Path,
    prompt: str,
    model: str,
    log_path: Path,
    on_line: Callable[[str, dict | None], None],
    on_exit: Callable[[int], None],
    api_key: str | None = None,
) -> AgentProcess:
    agent_bin = resolve_agent_binary()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        agent_bin,
        "-p",
        "--force",
        "--output-format",
        "stream-json",
        "--stream-partial-output",
    ]
    if model.strip():
        cmd.extend(["--model", model.strip()])
    cmd.append(prompt)

    env = os.environ.copy()
    if api_key:
        env["CURSOR_API_KEY"] = api_key

    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=worktree_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )

    def reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            safe = sanitize_external_message(line.rstrip("\n"))
            log_file.write(safe + "\n")
            log_file.flush()
            payload: dict | None = None
            if safe.startswith("{") and safe.endswith("}"):
                try:
                    payload = json.loads(safe)
                except json.JSONDecodeError:
                    payload = None
            on_line(safe, payload)
        code = proc.wait()
        log_file.close()
        on_exit(code or 0)

    threading.Thread(target=reader, daemon=True).start()
    return AgentProcess(process=proc, log_path=log_path, _log_file=log_file)
