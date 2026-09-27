from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from cli import main as cli_main
from graph.builder import build_graph
from graph.context import OrchestratorContext
from graph.routing import route_after_implement
from llm.protocol import Message
from llm.stub import StubLLMProvider
from state.models import FileEdit, ImplementOutput, RunConfig
from state.schema import initial_state
from tools.base import WorkspaceSandbox
from tools.filesystem import FilesystemTools
from tools.registry import build_registry


class PreviewEditsLLM(StubLLMProvider):
    def __init__(self, edits: list[FileEdit]) -> None:
        self._edits = edits

    def complete_structured(
        self,
        messages: list[Message],
        schema: type[BaseModel],
        *,
        temperature: float | None = None,
    ) -> BaseModel:
        if schema is ImplementOutput:
            return ImplementOutput(file_edits=self._edits)
        return super().complete_structured(messages, schema, temperature=temperature)


def test_preview_file_edits_does_not_write(tmp_path: Path):
    fs = FilesystemTools(WorkspaceSandbox(tmp_path))
    target = tmp_path / "docs" / "preview-note.md"
    edits = [FileEdit(path="docs/preview-note.md", content="hello preview\n")]

    results = fs.preview_file_edits(edits)
    assert len(results) == 1
    assert results[0].valid is True
    assert results[0].size_bytes == len("hello preview\n".encode("utf-8"))
    assert not target.exists()


def test_preview_marks_protected_apps_path_invalid(tmp_path: Path):
    fs = FilesystemTools(WorkspaceSandbox(tmp_path))
    edit = FileEdit.model_construct(path="apps/desktop/foo.md", content="x")
    results = fs.preview_file_edits([edit])
    assert results[0].valid is False
    assert "protected" in (results[0].error or "").lower()


def test_route_after_implement_preview_ends_without_verify():
    config = RunConfig(repo_root=Path("/tmp/repo"), preview=True)
    state = {
        "run_config": config.model_dump(mode="json"),
        "implement_error": None,
    }
    assert route_after_implement(state) == "summarize"


def test_graph_preview_populates_preview_edits_without_writes(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "apps" / "desktop").mkdir(parents=True)
    (tmp_path / "backend").mkdir(parents=True)
    (tmp_path / "shared").mkdir(parents=True)
    edits = [FileEdit(path="docs/from-preview.md", content="content\n")]
    config = RunConfig(
        repo_root=tmp_path,
        preview=True,
        llm_provider_name="stub",
    )
    ctx = OrchestratorContext(
        llm=PreviewEditsLLM(edits),
        config=config,
        tools=build_registry(tmp_path, []),
    )
    result = build_graph(ctx).invoke(initial_state("Preview goal", config))

    assert result.get("preview_edits")
    assert not (tmp_path / "docs" / "from-preview.md").exists()


def test_cli_preview_output(capsys, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    conflict = tmp_path / "apps" / "prototypes" / "desktop-overlay"
    conflict.mkdir(parents=True)
    (tmp_path / "docs").mkdir()
    desktop = tmp_path / "apps" / "desktop"
    desktop.mkdir(parents=True)
    (desktop / ".gitkeep").write_text("\n", encoding="utf-8")
    (tmp_path / "backend").mkdir(parents=True)
    (tmp_path / "shared").mkdir(parents=True)

    edits = [
        FileEdit(path="docs/ok.md", content="abcdef"),
        FileEdit.model_construct(path="../escape.md", content="bad"),
    ]
    config = RunConfig(
        repo_root=tmp_path,
        preview=True,
        llm_provider_name="stub",
    )
    monkeypatch.setattr("cli.load_config", lambda: config)
    monkeypatch.setattr("runner.create_llm_provider", lambda _cfg, **_kw: PreviewEditsLLM(edits))

    exit_code = cli_main(["--dry-run", "--preview", "Preview overlay"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Preview mode (no files written)" in captured.out
    assert "Generated tasks:" in captured.out
    assert "task-1" in captured.out
    assert "docs/ok.md" in captured.out
    assert "size: 6 bytes" in captured.out
    assert "sandbox: OK" in captured.out
    assert "../escape.md" in captured.out
    assert "sandbox: FAILED" in captured.out
    assert not (tmp_path / "docs" / "ok.md").exists()


def test_dry_run_without_preview_unchanged(capsys, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "apps" / "desktop").mkdir(parents=True)
    (tmp_path / "backend").mkdir(parents=True)
    (tmp_path / "shared").mkdir(parents=True)
    config = RunConfig(repo_root=tmp_path, llm_provider_name="stub")
    monkeypatch.setattr("cli.load_config", lambda: config)
    monkeypatch.setattr("runner.create_llm_provider", lambda _cfg, **_kw: StubLLMProvider())

    exit_code = cli_main(["--dry-run", "Regular dry run"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Preview mode" not in captured.out
    assert "Audit log:" in captured.out
