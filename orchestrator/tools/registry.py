"""Bundle tool instances for graph nodes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tools.base import WorkspaceSandbox
from tools.filesystem import FilesystemTools
from tools.git import GitTools
from agents.tester import merged_verify_allowlist
from tools.shell import ShellTools


@dataclass
class ToolRegistry:
    sandbox: WorkspaceSandbox
    filesystem: FilesystemTools
    shell: ShellTools
    git: GitTools


def build_registry(repo_root: Path, verify_commands: list[str]) -> ToolRegistry:
    sandbox = WorkspaceSandbox(repo_root)
    allowlist = merged_verify_allowlist(verify_commands)
    return ToolRegistry(
        sandbox=sandbox,
        filesystem=FilesystemTools(sandbox),
        shell=ShellTools(repo_root, allowlist),
        git=GitTools(repo_root),
    )
