"""Risk assessment, session approval grants, and persistent JSONL audit log for Aaro."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

HIGH_RISK_SHELL_PATTERNS = [
    r"\brm\s+(-[rf]+\s+)+",
    r"\bdel\b.*(/s|/q)",
    r"\brd\b.*(/s|/q)",
    r"\brmdir\b.*(/s|/q)",
    r"\bremove-item\b.*(-recurse|-force)",
    r"\bformat(-volume)?\b",
    r"\bdiskpart\b",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\bstop-computer\b",
    r"\breboot\b",
    r"\breg\s+(delete|add)\b",
    r"\bnet\s+(user|localgroup)\b",
    r"\bset-executionpolicy\b",
    r"\b-enc(odedcommand)?\b",
    r"\binvoke-expression\b",
    r"\biex\b",
    r"\binvoke-webrequest\b.*\|\s*iex",
    r"\bcurl\b.*\|\s*(sh|bash|powershell)",
    r"\bbcdedit\b",
    r"\bcipher\s+/w",
]

HIGH_RISK_HOTKEYS = [
    {"alt", "f4"},
    {"ctrl", "alt", "delete"},
    {"ctrl", "alt", "del"},
    {"ctrl", "shift", "esc"},
    {"win", "l"},
]

SENSITIVE_APP_NAMES = ("regedit", "taskmgr", "diskmgmt", "mmc", "gpedit")

PROTECTED_PATH_PARTS = (
    "\\windows\\",
    "\\program files",
    "\\system32\\",
    "\\start menu\\programs\\startup",
    "\\appdata\\roaming\\microsoft\\windows\\start menu",
)

ApprovalCallback = Callable[[dict[str, Any], str, str], str]


class SafetyGate:
    def __init__(
        self,
        mode: str = "balanced",
        approval_callback: ApprovalCallback | None = None,
        audit_log_path: Path | None = None,
    ) -> None:
        self.mode = mode if mode in {"never", "balanced", "strict", "ask_all"} else "balanced"
        self.approval_callback = approval_callback
        self.audit_log_path = audit_log_path
        self.audit_log: list[dict[str, Any]] = []
        self.allow_moderate_shell_session = False

    def set_mode(self, mode: str) -> None:
        if mode in {"never", "balanced", "strict", "ask_all"}:
            self.mode = mode

    def reset_session_grants(self) -> None:
        self.allow_moderate_shell_session = False

    def assess_risk(self, action_dict: dict[str, Any] | None) -> tuple[str, str]:
        data = action_dict or {}
        action = str(data.get("action", "")).strip().lower()

        if action == "run_shell":
            cmd = str(data.get("command") or "").lower()
            for pat in HIGH_RISK_SHELL_PATTERNS:
                if re.search(pat, cmd):
                    return "high", f"Destructive/elevated shell pattern: {pat}"
            return "moderate", "PowerShell command execution."

        if action == "open_app":
            target = str(data.get("target") or "").lower()
            if any(name in target for name in SENSITIVE_APP_NAMES):
                return "moderate", f"System utility launch: {target}"
            return "safe", "Standard app launch."

        if action == "hotkey":
            keys = {str(k).strip().lower() for k in (data.get("keys") or [])}
            for combo in HIGH_RISK_HOTKEYS:
                if combo.issubset(keys):
                    return "high", f"High-risk hotkey: {'+'.join(sorted(keys))}"
            return "safe", "Standard hotkey."

        if action == "write_file":
            path = str(data.get("path") or "").replace("/", "\\").lower()
            if any(part in path for part in PROTECTED_PATH_PARTS):
                return "high", f"Protected system path write: {path}"
            return "moderate", f"Write file: {data.get('path', '')}"

        if action == "read_file":
            path = str(data.get("path") or "").lower()
            if path.endswith(".env") or "id_rsa" in path or "credentials" in path:
                return "high", f"Sensitive credential file read: {path}"
            return "safe", "File read."

        if action in {
            "click",
            "move",
            "drag",
            "type",
            "press",
            "scroll",
            "focus_window",
            "minimize_window",
            "maximize_window",
            "screenshot",
            "highlight",
            "wait",
            "ask_user",
        }:
            return "safe", "Routine UI action."

        return "moderate", f"Custom/unknown action: {action}"

    def _needs_approval(self, action: str, risk: str) -> bool:
        if action in {"wait", "highlight", "ask_user", "screenshot"}:
            return False
        if self.mode == "never":
            return False
        if self.mode == "ask_all":
            return True
        if risk == "high":
            return True
        if risk == "moderate" and action == "run_shell" and self.allow_moderate_shell_session:
            return False
        if self.mode == "strict" and risk == "moderate":
            return action in {"run_shell", "write_file", "open_app"}
        return False

    def check_approval(
        self, action_dict: dict[str, Any], goal: str = "", step: int = 0
    ) -> tuple[bool, str, str]:
        action = str((action_dict or {}).get("action", "")).strip().lower()
        risk, reason = self.assess_risk(action_dict)

        if not self._needs_approval(action, risk):
            self._record(goal, step, action_dict, risk, True, "auto", reason)
            return True, risk, reason

        if callable(self.approval_callback):
            verdict = self.approval_callback(action_dict, risk, reason)
            if isinstance(verdict, bool):
                approved = verdict
                decision_mode = "prompt"
            else:
                v = str(verdict).strip().lower()
                approved = v in {"allow", "allow_session", "yes", "true"}
                decision_mode = v
                if v == "allow_session" and risk == "moderate" and action == "run_shell":
                    self.allow_moderate_shell_session = True
        else:
            print(f"\n[SAFETY - {risk.upper()}] {reason}")
            print("Action:", json.dumps(action_dict, ensure_ascii=False))
            ans = input("Allow? (y/n): ").strip().lower()
            approved = ans in {"y", "yes"}
            decision_mode = "cli"

        self._record(goal, step, action_dict, risk, approved, decision_mode, reason)
        return approved, risk, reason

    def record_outcome(self, goal: str, step: int, action_dict: dict[str, Any], result: str) -> None:
        self._persist(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "event": "outcome",
                "goal": goal,
                "step": step,
                "action": action_dict.get("action"),
                "result": str(result)[:400],
            }
        )

    def _record(
        self,
        goal: str,
        step: int,
        action_dict: dict[str, Any],
        risk: str,
        approved: bool,
        decision_mode: str,
        risk_reason: str,
    ) -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": "approval",
            "goal": goal,
            "step": step,
            "action": action_dict.get("action"),
            "risk": risk,
            "approved": approved,
            "mode": decision_mode,
            "risk_reason": risk_reason,
        }
        self.audit_log.append(entry)
        self._persist(entry)

    def _persist(self, entry: dict[str, Any]) -> None:
        if self.audit_log_path is None:
            return
        try:
            self.audit_log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass
