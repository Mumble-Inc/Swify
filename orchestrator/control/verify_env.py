"""Mission worktree verification: pytest command + import source pinning."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

ENV_MISMATCH_PREFIX = "SWIFY_ENV_MISMATCH"


class VerificationEnvironmentError(RuntimeError):
    pass


@dataclass(frozen=True)
class PreparedVerification:
    command: str
    env: dict[str, str]
    uses_main_venv: bool
    python_bin: Path | None


def worktree_backend_src(worktree_path: Path) -> Path:
    return worktree_path.resolve() / "backend"


def verification_env(worktree_path: Path) -> dict[str, str]:
    """Pin `app` imports to the mission worktree backend tree."""
    env = os.environ.copy()
    backend_src = str(worktree_backend_src(worktree_path))
    prev = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = backend_src if not prev else f"{backend_src}{os.pathsep}{prev}"
    return env


def resolve_verification_command(worktree_path: Path, repo_root: Path, command: str) -> tuple[str, bool]:
    """Return (shell command, uses_main_repo_venv). Prefer worktree-local .venv."""
    worktree_path = worktree_path.resolve()
    repo_root = repo_root.resolve()
    local_pytest = worktree_path / "backend" / ".venv" / "bin" / "pytest"
    if local_pytest.exists():
        return command, False
    root_pytest = repo_root / "backend" / ".venv" / "bin" / "pytest"
    if root_pytest.exists() and "pytest" in command:
        return f"cd backend && {root_pytest} -q", True
    return command, False


def probe_app_module_file(
    worktree_path: Path,
    python_bin: Path,
    env: dict[str, str],
) -> Path:
    worktree_path = worktree_path.resolve()
    completed = subprocess.run(
        [
            str(python_bin),
            "-c",
            "import app; from pathlib import Path; print(Path(app.__file__).resolve())",
        ],
        cwd=worktree_path,
        env=env,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise VerificationEnvironmentError(
            f"{ENV_MISMATCH_PREFIX}: could not import app from worktree: {detail}"
        )
    line = completed.stdout.strip().splitlines()[-1].strip()
    return Path(line)


def assert_imports_worktree_backend(
    worktree_path: Path,
    python_bin: Path,
    env: dict[str, str],
) -> Path:
    backend = worktree_backend_src(worktree_path)
    app_file = probe_app_module_file(worktree_path, python_bin, env)
    try:
        app_file.resolve().relative_to(backend.resolve())
    except ValueError:
        raise VerificationEnvironmentError(
            f"{ENV_MISMATCH_PREFIX}: app imports from {app_file}, "
            f"expected under mission worktree backend {backend}"
        ) from None
    return app_file


def prepare_verification_run(worktree_path: Path, repo_root: Path, command: str) -> PreparedVerification:
    resolved, uses_main = resolve_verification_command(worktree_path, repo_root, command)
    env = verification_env(worktree_path)
    python_bin: Path | None = None
    local_py = worktree_path / "backend" / ".venv" / "bin" / "python"
    root_py = repo_root / "backend" / ".venv" / "bin" / "python"
    if local_py.exists():
        python_bin = local_py
    elif uses_main and root_py.exists():
        python_bin = root_py
    if python_bin is not None and (worktree_path / "backend" / "app").is_dir():
        assert_imports_worktree_backend(worktree_path, python_bin, env)
    return PreparedVerification(
        command=resolved,
        env=env,
        uses_main_venv=uses_main,
        python_bin=python_bin,
    )
