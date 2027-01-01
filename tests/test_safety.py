"""Unit tests for Aaro SafetyGate."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aaro.safety import SafetyGate


class TestSafetyGate(unittest.TestCase):
    def test_destructive_shell_is_high_risk(self) -> None:
        gate = SafetyGate(mode="balanced", approval_callback=lambda *_: "deny")
        ok, risk, _ = gate.check_approval({"action": "run_shell", "command": "Remove-Item -Recurse -Force C:\\x"})
        self.assertEqual(risk, "high")
        self.assertFalse(ok)

    def test_session_grant_skips_second_moderate_shell(self) -> None:
        calls = {"n": 0}

        def _cb(_a, _r, _w):
            calls["n"] += 1
            return "allow_session"

        gate = SafetyGate(mode="strict", approval_callback=_cb)
        self.assertTrue(gate.check_approval({"action": "run_shell", "command": "Get-Date"})[0])
        self.assertTrue(gate.check_approval({"action": "run_shell", "command": "whoami"})[0])
        self.assertEqual(calls["n"], 1)

    def test_never_mode_skips_prompts(self) -> None:
        gate = SafetyGate(mode="never", approval_callback=lambda *_: "deny")
        ok, _, _ = gate.check_approval({"action": "run_shell", "command": "Get-Date"})
        self.assertTrue(ok)

    def test_audit_log_persists_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            gate = SafetyGate(mode="balanced", audit_log_path=path)
            gate.check_approval({"action": "minimize_window"}, goal="min", step=1)
            gate.record_outcome("min", 1, {"action": "minimize_window"}, "Minimized")
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["event"], "approval")
            self.assertEqual(json.loads(lines[1])["event"], "outcome")


if __name__ == "__main__":
    unittest.main()
