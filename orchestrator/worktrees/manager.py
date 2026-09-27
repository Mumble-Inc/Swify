"""Git worktree lifecycle for isolated agent missions."""

from __future__ import annotations

import subprocess
from pathlib import Path


class WorktreeError(RuntimeError):
    pass


def branch_name(run_id: str, mission_id: str) -> str:
    return f"swify/{run_id}/{mission_id}"


def worktree_dir(repo_root: Path, run_id: str, mission_id: str) -> Path:
    return repo_root.resolve() / ".worktrees" / run_id / mission_id


def create_worktree(repo_root: Path, run_id: str, mission_id: str) -> Path:
    root = repo_root.resolve()
    target = worktree_dir(root, run_id, mission_id)
    branch = branch_name(run_id, mission_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise WorktreeError(f"Worktree path already exists: {target}")
    _git(root, ["worktree", "add", "-b", branch, str(target), "HEAD"])
    return target


def remove_worktree(repo_root: Path, worktree_path: Path, *, force: bool = False) -> None:
    root = repo_root.resolve()
    path = worktree_path.resolve()
    if not path.exists():
        return
    args = ["worktree", "remove", str(path)]
    if force:
        args.append("--force")
    try:
        _git(root, args)
    except WorktreeError:
        if not force:
            raise


def list_changed_files(worktree_path: Path) -> dict[str, list[str]]:
    path = worktree_path.resolve()
    status = _git(path, ["status", "--porcelain"], check=False)
    added: list[str] = []
    modified: list[str] = []
    deleted: list[str] = []
    for line in status.splitlines():
        if len(line) < 4:
            continue
        code = line[:2]
        name = line[3:].strip()
        if " -> " in name:
            name = name.split(" -> ", 1)[1]
        if code.startswith("A") or code.endswith("A"):
            added.append(name)
        elif code.startswith("D"):
            deleted.append(name)
        else:
            modified.append(name)
    return {"added": sorted(set(added)), "modified": sorted(set(modified)), "deleted": sorted(set(deleted))}


def diff_against_base(worktree_path: Path, base_ref: str = "HEAD") -> str:
    return _git(worktree_path.resolve(), ["diff", base_ref], check=False)


def merge_branch(repo_root: Path, target_branch: str, source_branch: str) -> tuple[bool, str]:
    root = repo_root.resolve()
    try:
        _git(root, ["merge", "--no-edit", source_branch])
        return True, ""
    except WorktreeError as exc:
        _git(root, ["merge", "--abort"], check=False)
        return False, str(exc)


def add_worktree_existing_branch(repo_root: Path, run_id: str, worktree_id: str, branch: str) -> Path:
    root = repo_root.resolve()
    target = worktree_dir(root, run_id, worktree_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise WorktreeError(f"Worktree path already exists: {target}")
    _git(root, ["worktree", "add", str(target), branch])
    return target


def ensure_committed(worktree_path: Path, message: str) -> bool:
    path = worktree_path.resolve()
    status = _git(path, ["status", "--porcelain"], check=False).strip()
    if not status:
        return False
    _git(path, ["add", "-A"])
    _git(path, ["commit", "-m", message])
    return True


def merge_branch_into_worktree(
    worktree_path: Path,
    source_branch: str,
    *,
    leave_conflicts: bool = False,
) -> tuple[bool, str]:
    path = worktree_path.resolve()
    try:
        out = _git(path, ["merge", "--no-edit", source_branch])
        return True, out
    except WorktreeError as exc:
        detail = str(exc)
        if not leave_conflicts:
            _git(path, ["merge", "--abort"], check=False)
        return False, detail


def reset_worktree_hard(worktree_path: Path) -> None:
    _git(worktree_path.resolve(), ["reset", "--hard", "HEAD"], check=False)


def git_status(worktree_path: Path) -> str:
    return _git(worktree_path.resolve(), ["status"], check=False)


def list_conflict_files(worktree_path: Path) -> list[str]:
    path = worktree_path.resolve()
    out = _git(path, ["diff", "--name-only", "--diff-filter=U"], check=False)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _git(cwd: Path, args: list[str], *, check: bool = True) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    if check and completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise WorktreeError(detail or f"git {' '.join(args)} failed")
    return (completed.stdout or "") + (completed.stderr or "")
