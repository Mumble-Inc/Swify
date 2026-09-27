"""Lightweight JSON persistence for UI run history."""

from __future__ import annotations

import json
from pathlib import Path

from ui.models import RunListItem

_DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "run_history.json"


class RunHistoryStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or _DEFAULT_PATH

    def load(self) -> list[RunListItem]:
        if not self._path.exists():
            return []
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        return [RunListItem.model_validate(item) for item in raw]

    def save_all(self, items: list[RunListItem]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = [item.model_dump(mode="json") for item in items]
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def upsert(self, item: RunListItem) -> None:
        items = self.load()
        replaced = False
        for index, existing in enumerate(items):
            if existing.run_id == item.run_id:
                items[index] = item
                replaced = True
                break
        if not replaced:
            items.insert(0, item)
        self.save_all(items[:200])
