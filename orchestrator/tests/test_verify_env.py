from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from control.mission_runner import run_verification
from control.verify_env import (
    assert_imports_worktree_backend,
    prepare_verification_run,
    resolve_verification_command,
    verification_env,
)


def _write_minimal_backend(root: Path, marker: str) -> Path:
    backend = root / "backend"
    app = backend / "app"
    app.mkdir(parents=True)
    (app / "__init__.py").write_text(f'SOURCE_MARKER = "{marker}"\n', encoding="utf-8")
    (backend / "pyproject.toml").write_text(
        """
[project]
name = "swify-backend-test"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = []

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["app"]
""".strip(),
        encoding="utf-8",
    )
    return backend


def _venv_pip_install_editable(backend: Path) -> Path:
    venv_dir = backend / ".venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
    pip = venv_dir / "bin" / "pip"
    subprocess.run(
        [str(pip), "install", "-e", str(backend), "pytest"],
        check=True,
        capture_output=True,
    )
    return venv_dir


def test_prefers_worktree_local_venv(tmp_path: Path):
    repo_root = tmp_path / "main"
    worktree = tmp_path / "wt"
    _write_minimal_backend(repo_root, "main")
    _write_minimal_backend(worktree, "worktree")
    _venv_pip_install_editable(worktree / "backend")

    cmd, uses_main = resolve_verification_command(
        worktree,
        repo_root,
        "cd backend && .venv/bin/pytest -q",
    )
    assert uses_main is False
    assert cmd == "cd backend && .venv/bin/pytest -q"


def test_fallback_main_venv_pins_worktree_imports(tmp_path: Path):
    repo_root = tmp_path / "main"
    worktree = tmp_path / "wt"
    main_backend = _write_minimal_backend(repo_root, "main")
    _write_minimal_backend(worktree, "worktree")
    main_venv = _venv_pip_install_editable(main_backend)

    cmd, uses_main = resolve_verification_command(
        worktree,
        repo_root,
        "cd backend && .venv/bin/pytest -q",
    )
    assert uses_main is True
    assert str(main_venv / "bin" / "pytest") in cmd

    prepared = prepare_verification_run(
        worktree,
        repo_root,
        "cd backend && .venv/bin/pytest -q",
    )
    assert prepared.uses_main_venv is True
    python_bin = main_venv / "bin" / "python"
    app_file = assert_imports_worktree_backend(worktree, python_bin, prepared.env)
    assert app_file.is_relative_to(worktree / "backend")

    probe = subprocess.run(
        [
            str(python_bin),
            "-c",
            "import app; print(app.SOURCE_MARKER)",
        ],
        cwd=worktree,
        env=prepared.env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert probe.stdout.strip() == "worktree"


def test_run_verification_uses_worktree_source_with_main_venv(tmp_path: Path):
    repo_root = tmp_path / "main"
    worktree = tmp_path / "wt"
    main_backend = _write_minimal_backend(repo_root, "main")
    wt_backend = _write_minimal_backend(worktree, "worktree")
    main_venv = _venv_pip_install_editable(main_backend)

    test_file = wt_backend / "tests" / "test_marker.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        """
def test_marker():
    import app
    assert app.SOURCE_MARKER == "worktree"
""".strip(),
        encoding="utf-8",
    )

    result = run_verification(
        worktree,
        "cd backend && .venv/bin/pytest -q tests/test_marker.py",
        repo_root=repo_root,
    )
    assert not result.env_mismatch
    assert result.passed, (result.stdout, result.stderr)
    assert str(main_venv / "bin" / "pytest") in result.command


def test_without_pythonpath_main_editable_wins(tmp_path: Path):
    """Document old failure mode: main editable install shadows worktree without PYTHONPATH."""
    repo_root = tmp_path / "main"
    worktree = tmp_path / "wt"
    main_backend = _write_minimal_backend(repo_root, "main")
    _write_minimal_backend(worktree, "worktree")
    main_venv = _venv_pip_install_editable(main_backend)
    python_bin = main_venv / "bin" / "python"
    bare_env = __import__("os").environ.copy()

    probe = subprocess.run(
        [str(python_bin), "-c", "import app; print(app.SOURCE_MARKER)"],
        cwd=worktree,
        env=bare_env,
        capture_output=True,
        text=True,
    )
    assert probe.stdout.strip() == "main"

    pinned = verification_env(worktree)
    probe2 = subprocess.run(
        [str(python_bin), "-c", "import app; print(app.SOURCE_MARKER)"],
        cwd=worktree,
        env=pinned,
        capture_output=True,
        text=True,
    )
    assert probe2.stdout.strip() == "worktree"
