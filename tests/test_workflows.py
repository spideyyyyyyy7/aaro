"""Unit tests for reusable saved workflows."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from aaro.workflows import WorkflowStore


class TestWorkflowStore(unittest.TestCase):
    def test_save_replace_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = WorkflowStore(Path(tmp) / "workflows.json")
            self.assertEqual(store.list_workflows(), [])
            store.save_workflow("Morning", "open browser")
            store.save_workflow("morning", "open chrome")  # case-insensitive replace
            items = store.list_workflows()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["goal"], "open chrome")
            self.assertTrue(store.delete_workflow("Morning"))
            self.assertEqual(store.list_workflows(), [])


if __name__ == "__main__":
    unittest.main()
