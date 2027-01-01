"""Reusable saved desktop workflows stored in local JSON (inspired by OpenSky)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class WorkflowStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def list_workflows(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def save_workflow(self, name: str, goal: str) -> dict[str, Any]:
        clean_name = (name or "").strip()
        clean_goal = (goal or "").strip()
        if not clean_name or not clean_goal:
            raise ValueError("Workflow name and command are required.")
        items = self.list_workflows()
        entry = {"name": clean_name, "goal": clean_goal}
        # Replace existing workflow with same name (case-insensitive)
        items = [w for w in items if str(w.get("name", "")).lower() != clean_name.lower()]
        items.append(entry)
        self._write(items)
        return entry

    def delete_workflow(self, name: str) -> bool:
        target = (name or "").strip().lower()
        items = self.list_workflows()
        kept = [w for w in items if str(w.get("name", "")).lower() != target]
        if len(kept) == len(items):
            return False
        self._write(kept)
        return True

    def _write(self, items: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
