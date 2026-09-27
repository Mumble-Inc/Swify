from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from agents.edit_validation import validate_implement_file_edits
from state.models import FileEdit


def _backend_tree(tmp_path: Path) -> Path:
    app = tmp_path / "backend" / "app"
    app.mkdir(parents=True)
    (app / "main.py").write_text("print('ok')\n", encoding="utf-8")
    return tmp_path


def test_rejects_conflicting_js_and_tsx_entrypoints(tmp_path: Path):
    root = _backend_tree(tmp_path)
    edits = [
        FileEdit(path="backend/app/index.js", content="// js"),
        FileEdit(path="backend/app/index.tsx", content="// tsx"),
    ]
    with pytest.raises(ValueError, match="Conflicting entrypoints"):
        validate_implement_file_edits(edits, root, "Backend API change")


def test_allows_existing_file_edit(tmp_path: Path):
    root = _backend_tree(tmp_path)
    edits = [FileEdit(path="backend/app/main.py", content="print('updated')\n")]
    validate_implement_file_edits(
        edits,
        root,
        "Backend change",
        inspected_paths=frozenset({"backend/app/main.py"}),
    )


def test_rejects_apps_path_at_model_layer():
    with pytest.raises(ValidationError, match="Protected"):
        FileEdit(path="apps/desktop/foo.md", content="x")
