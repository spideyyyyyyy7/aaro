"""Headless stdio JSON-lines bridge connecting Aaro's Electron glass UI to the Python engine.

Protocol:
  Electron -> Python (one JSON line on stdin):
    {"id": 1, "cmd": "get_state"}
    {"id": 2, "cmd": "save_settings", "settings": {...}}
    {"id": 3, "cmd": "fetch_models", "api_key": "..."}
    {"id": 4, "cmd": "run_goal", "goal": "..."}
    {"id": 5, "cmd": "steer", "note": "..."}
    {"id": 6, "cmd": "stop"}
    {"id": 7, "cmd": "resume"}
    {"id": 8, "cmd": "approve", "verdict": "allow"|"allow_session"|"deny"}
    {"id": 9, "cmd": "answer_user", "answer": "...|null"}
    {"id": 10, "cmd": "mic_listen"}
    {"id": 11, "cmd": "list_windows"}
    {"id": 12, "cmd": "focus_window", "title": "..."}
    {"id": 13, "cmd": "save_workflow", "name": "...", "goal": "..."}
    {"id": 14, "cmd": "delete_workflow", "name": "..."}
    {"id": 15, "cmd": "analyze_video", "source": "...", "mode": "notes", "custom": "..."}
    {"id": 16, "cmd": "test_cursor"}
    {"id": 17, "cmd": "open_path", "target": "logs"|"shots"|"notes"}

  Python -> Electron (one JSON line on stdout):
    {"type": "reply", "id": 1, "ok": true, "data": ...}
    {"type": "event", "event": "state"|"feed"|"overlay"|"bubble"|"approval"|"ask"|"voice"|"yield"|"kill", ...}
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from aaro import __version__, config
from aaro.actions import dispatch_action
from aaro.brain import AgentBrain, list_available_models_with_meta
from aaro.input_monitor import InputMonitor, is_same_instruction
from aaro.local_commands import parse_local_command
from aaro.models import OverlayHint, RunState
from aaro.safety import SafetyGate
from aaro.system_control import SystemController, get_cursor_pos
from aaro.ui_inspector import inspect_foreground_controls
from aaro.video_reader import analyze_video, is_youtube_url
from aaro.voice import VoiceEngine
from aaro.workflows import WorkflowStore

_out_lock = threading.Lock()


def emit(payload: dict[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=False)
    with _out_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def emit_event(name: str, **fields: Any) -> None:
    emit({"type": "event", "event": name, **fields})


def hint_to_dict(h: OverlayHint) -> dict[str, Any]:
    return {
        "kind": h.kind,
        "x": h.x,
        "y": h.y,
        "x2": h.x2,
        "y2": h.y2,
        "w": h.w,
        "h": h.h,
        "label": h.label,
        "color": h.color,
        "duration_ms": h.duration_ms,
        "badges": h.badges,
    }


def settings_to_dict(s: config.Settings) -> dict[str, Any]:
    return {
        "ai_provider": s.ai_provider,
        "api_base_url": s.api_base_url,
        "api_key": s.api_key,
        "model_name": s.model_name,
        "monitor_index": s.monitor_index,
        "capture_max_edge": s.capture_max_edge,
        "capture_quality": s.capture_quality,
        "max_steps": s.max_steps,
        "step_delay_seconds": s.step_delay_seconds,
        "action_pause": s.action_pause,
        "mouse_yield_enabled": s.mouse_yield_enabled,
        "redact_sensitive_windows": s.redact_sensitive_windows,
        "show_ai_cursor": s.show_ai_cursor,
        "show_border_glow": s.show_border_glow,
        "safety_mode": s.safety_mode,
        "voice_language": s.voice_language,
        "voice_pause_seconds": s.voice_pause_seconds,
        "tts_enabled": s.tts_enabled,
        "hide_overlay_from_capture": s.hide_overlay_from_capture,
        "ui_theme": s.ui_theme,
        "show_in_mode": s.show_in_mode,
    }


class AaroBridge:
    def __init__(self) -> None:
        self.settings = config.Settings.load()
        self.workflows = WorkflowStore(config.WORKFLOWS_PATH)
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()
        self._steer_lock = threading.Lock()
        self._steer_queue: list[str] = []
        self._worker: threading.Thread | None = None
        self._recent_goals: list[str] = []
        self._badges: list[dict[str, Any]] = []
        self._current_goal = ""
        self._approval_done = threading.Event()
        self._approval_verdict = "deny"
        self._ask_done = threading.Event()
        self._ask_answer: str | None = None

        self.monitor = InputMonitor(
            get_cursor_fn=get_cursor_pos,
            on_user_yield=self._on_yield,
            on_kill_switch=self._on_kill,
        )
        self.controller = SystemController(
            monitor_index=self.settings.monitor_index,
            capture_max_edge=self.settings.capture_max_edge,
            capture_quality=self.settings.capture_quality,
            failsafe=self.settings.failsafe,
            action_pause=self.settings.action_pause,
            redact_sensitive_windows=self.settings.redact_sensitive_windows,
            ai_move_callback=self.monitor.notify_ai_move,
            set_dpi_awareness=True,
        )
        self.brain = AgentBrain(
            api_key=self.settings.api_key,
            model_name=self.settings.model_name,
            provider=self.settings.ai_provider,
            base_url=self.settings.api_base_url,
        )
        self.voice = VoiceEngine(language=self.settings.voice_language, tts_enabled=self.settings.tts_enabled)
        self.voice.set_pause_threshold(self.settings.voice_pause_seconds)
        self.safety = SafetyGate(
            mode=self.settings.safety_mode,
            approval_callback=self._approval_cb,
            audit_log_path=config.AUDIT_LOG_PATH,
        )
        self.monitor.start()

    def _set_state(self, state: RunState) -> None:
        emit_event("state", state=state.value)

    def _emit_hint(self, hint: OverlayHint) -> None:
        reg = self.controller._last_region
        emit_event(
            "overlay",
            hint=hint_to_dict(hint),
            region={"left": reg.left, "top": reg.top, "width": reg.width, "height": reg.height},
        )

    def _on_yield(self) -> None:
        if self._worker and self._worker.is_alive() and self.pause_event.is_set():
            self.pause_event.clear()
            self._set_state(RunState.YIELDED)
            emit_event("yield")

    def _on_kill(self) -> None:
        if self._worker and self._worker.is_alive():
            self.stop_goal()
            emit_event("kill")

    def _approval_cb(self, action_dict: dict[str, Any], risk: str, reason: str) -> str:
        if self.stop_event.is_set():
            return "deny"
        self._approval_done.clear()
        self._approval_verdict = "deny"
        self.monitor.set_agent_active(False)
        self._set_state(RunState.WAITING_APPROVAL)
        emit_event("approval", action=action_dict, risk=risk, reason=reason)
        self._approval_done.wait()
        if not self.stop_event.is_set():
            self.monitor.set_agent_active(True, self.settings.mouse_yield_enabled)
        return self._approval_verdict

    def stop_goal(self) -> None:
        self.stop_event.set()
        self.pause_event.set()
        self.monitor.set_agent_active(False)
        self._approval_verdict = "deny"
        self._approval_done.set()
        self._ask_answer = None
        self._ask_done.set()
        self._emit_hint(OverlayHint(kind="clear"))
        self._set_state(RunState.IDLE)

    def resume_goal(self) -> None:
        self.pause_event.set()
        self.monitor.set_agent_active(True, self.settings.mouse_yield_enabled)
        self._set_state(RunState.THINKING)

    def steer_goal(self, note: str) -> None:
        cleaned = " ".join((note or "").strip().split())
        if not cleaned:
            return
        if is_same_instruction(cleaned, self._current_goal):
            if not self.pause_event.is_set():
                self.resume_goal()
            return
        with self._steer_lock:
            self._steer_queue.append(cleaned)
        emit_event("feed", text=f"↳ {cleaned}")
        if not self.pause_event.is_set():
            self.resume_goal()

    def run_goal(self, goal: str) -> dict[str, Any]:
        goal = (goal or "").strip()
        if not goal:
            return {"started": False}
        if is_youtube_url(goal):
            emit_event("open_video", url=goal)
            return {"started": False, "routed": "video"}

        local = parse_local_command(goal)
        if local is not None:
            reg = self.controller.get_monitor_region()
            res = dispatch_action(
                self.controller, local, reg, self._emit_hint, badges_cache=self._badges
            )
            self.safety.record_outcome(goal, 0, local, res)
            emit_event("feed", text=f"⚡ {res}")
            if local["action"] in {"show_numbers", "click_number"} and (
                "No classic" in res or "not found" in res
            ):
                emit_event("bubble", text=res, kind="warn")
            elif "failed" in res.lower() or "error" in res.lower():
                emit_event("bubble", text=res, kind="error")
            return {"started": False, "local": True, "result": res}

        if not self.settings.api_key and self.settings.ai_provider != "ollama":
            emit_event("bubble", text="Add API key in Logo › Your AI (or choose Ollama for offline).", kind="warn")
            return {"started": False, "error": "missing_key"}

        if self._worker and self._worker.is_alive():
            self.steer_goal(goal)
            return {"started": False, "steered": True}

        self._current_goal = goal
        if goal not in self._recent_goals:
            self._recent_goals.append(goal)
            if len(self._recent_goals) > 20:
                self._recent_goals.pop(0)

        self.stop_event.clear()
        self.pause_event.set()
        with self._steer_lock:
            self._steer_queue.clear()
        self.brain.reset()
        self.safety.reset_session_grants()
        emit_event("feed", text=f"▶ {goal}")
        self._set_state(RunState.THINKING)
        self._worker = threading.Thread(target=self._loop, args=(goal,), daemon=True)
        self._worker.start()
        return {"started": True}

    def _wait_paused(self) -> bool:
        while not self.pause_event.is_set():
            if self.stop_event.is_set():
                return False
            time.sleep(0.1)
        return not self.stop_event.is_set()

    def _drain_steer(self) -> str:
        with self._steer_lock:
            if not self._steer_queue:
                return ""
            txt = " | ".join(self._steer_queue)
            self._steer_queue.clear()
            return txt

    def _loop(self, goal: str) -> None:
        last_obs = ""
        try:
            for turn in range(1, self.settings.max_steps + 1):
                if not self._wait_paused():
                    break
                self.monitor.set_agent_active(True, self.settings.mouse_yield_enabled)
                self._set_state(RunState.THINKING)
                img_bytes, region, changed, redacted = self.controller.capture_screen()
                if redacted and turn == 1:
                    emit_event("bubble", text=f"Privacy: blacked out {', '.join(redacted)}.", kind="warn")

                batch = self.brain.plan_batch(
                    goal=goal,
                    screenshot_jpeg_bytes=img_bytes,
                    screen_w=region.width,
                    screen_h=region.height,
                    active_window=self.controller.get_active_window_title(),
                    visible_windows=self.controller.list_visible_windows(),
                    ui_elements=inspect_foreground_controls(region),
                    running_apps=self.controller.list_running_apps(),
                    last_observation=last_obs,
                    steering_note=self._drain_steer(),
                    screen_changed=changed,
                )
                if self.stop_event.is_set():
                    break
                if batch.error:
                    emit_event("feed", text=f"[ERROR] {batch.error}")
                    emit_event("bubble", text=batch.error, kind="error")
                    self._set_state(RunState.ERROR)
                    return

                if batch.status:
                    emit_event("feed", text=f"[{turn} · {batch.latency_ms}ms] {batch.status}")

                obs_parts: list[str] = []
                aborted = False
                for act in batch.actions:
                    if not self._wait_paused():
                        aborted = True
                        break
                    if act.get("action") == "ask_user":
                        q = str(act.get("question", "Input needed:"))
                        self.monitor.set_agent_active(False)
                        self._set_state(RunState.WAITING_USER)
                        self._ask_done.clear()
                        self._ask_answer = None
                        emit_event("ask", question=q)
                        self._ask_done.wait()
                        if self._ask_answer is None:
                            aborted = True
                            break
                        obs_parts.append(f"User answered: {self._ask_answer}")
                        self.brain.record_step(turn, act, obs_parts[-1])
                        break

                    approved, risk, reason = self.safety.check_approval(act, goal=goal, step=turn)
                    if not approved:
                        msg = f"Denied ({risk}: {reason})"
                        obs_parts.append(msg)
                        self.brain.record_step(turn, act, msg)
                        break

                    if not self._wait_paused():
                        aborted = True
                        break
                    self._set_state(RunState.ACTING)
                    res = dispatch_action(
                        self.controller, act, region, self._emit_hint, badges_cache=self._badges
                    )
                    obs_parts.append(res)
                    self.brain.record_step(turn, act, res)
                    self.safety.record_outcome(goal, turn, act, res)
                    emit_event("feed", text=f"  → {res}")

                last_obs = " | ".join(obs_parts)
                if aborted or self.stop_event.is_set():
                    break
                if batch.mode == "answer" and batch.answer:
                    emit_event("bubble", text=batch.answer, kind="info")
                    self._set_state(RunState.DONE)
                    return
                if batch.answer:
                    emit_event("bubble", text=batch.answer, kind="warn")
                if batch.done:
                    self._set_state(RunState.DONE)
                    return
                if self.settings.step_delay_seconds > 0:
                    time.sleep(self.settings.step_delay_seconds)
            else:
                emit_event("bubble", text=f"Stopped after max turns ({self.settings.max_steps}).", kind="warn")
            self._set_state(RunState.IDLE)
        except Exception as exc:
            emit_event("bubble", text=str(exc), kind="error")
            self._set_state(RunState.ERROR)
        finally:
            self.monitor.set_agent_active(False)

    def handle(self, req: dict[str, Any]) -> Any:
        cmd = req.get("cmd")
        if cmd == "get_state":
            return {
                "version": __version__,
                "settings": settings_to_dict(self.settings),
                "providers": config.PROVIDERS,
                "provider_models": config.PROVIDER_DEFAULT_MODELS,
                "provider_urls": config.PROVIDER_DEFAULT_URLS,
                "model_labels": config.MODEL_LABELS,
                "models": config.PROVIDER_DEFAULT_MODELS.get(self.settings.ai_provider, config.DEFAULT_MODELS),
                "mic_available": self.voice.stt_available,
                "windows": self.controller.list_visible_windows(),
                "workflows": self.workflows.list_workflows(),
                "recent": list(self._recent_goals),
            }

        if cmd == "save_settings":
            patch = req.get("settings") or {}
            s = self.settings
            for field in (
                "ai_provider", "api_base_url", "api_key", "model_name", "safety_mode", "voice_language", "ui_theme", "show_in_mode"
            ):
                if field in patch and patch[field] is not None:
                    setattr(s, field, str(patch[field]).strip())
            for field in ("monitor_index", "max_steps", "capture_max_edge"):
                if field in patch:
                    setattr(s, field, int(patch[field]))
            for field in ("step_delay_seconds", "voice_pause_seconds"):
                if field in patch:
                    setattr(s, field, float(patch[field]))
            for field in (
                "mouse_yield_enabled",
                "redact_sensitive_windows",
                "show_ai_cursor",
                "show_border_glow",
                "tts_enabled",
                "hide_overlay_from_capture",
            ):
                if field in patch:
                    setattr(s, field, bool(patch[field]))
            s.persist()
            self.controller.update_settings(
                monitor_index=s.monitor_index,
                capture_max_edge=s.capture_max_edge,
                capture_quality=s.capture_quality,
                failsafe=s.failsafe,
                action_pause=s.action_pause,
                redact_sensitive_windows=s.redact_sensitive_windows,
            )
            self.brain.configure(s.api_key, s.model_name, provider=s.ai_provider, base_url=s.api_base_url)
            self.safety.set_mode(s.safety_mode)
            self.voice.set_language(s.voice_language)
            self.voice.set_tts_enabled(s.tts_enabled)
            self.voice.set_pause_threshold(s.voice_pause_seconds)
            return settings_to_dict(s)

        if cmd == "fetch_models":
            prov = str(req.get("provider") or self.settings.ai_provider).strip().lower()
            url = str(req.get("base_url") if req.get("base_url") is not None else self.settings.api_base_url).strip()
            key = str(req.get("api_key") if req.get("api_key") is not None else self.settings.api_key).strip()
            models, hidden_count, err = list_available_models_with_meta(key, provider=prov, base_url=url)
            return {
                "models": models,
                "hidden_count": hidden_count,
                "model_labels": config.MODEL_LABELS,
                "error": err,
            }

        if cmd == "run_goal":
            return self.run_goal(str(req.get("goal", "")))

        if cmd == "steer":
            self.steer_goal(str(req.get("note", "")))
            return {"ok": True}

        if cmd == "stop":
            self.stop_goal()
            return {"ok": True}

        if cmd == "resume":
            self.resume_goal()
            return {"ok": True}

        if cmd == "approve":
            self._approval_verdict = str(req.get("verdict", "deny"))
            self._approval_done.set()
            return {"ok": True}

        if cmd == "answer_user":
            val = req.get("answer")
            self._ask_answer = None if val is None else str(val)
            self._ask_done.set()
            return {"ok": True}

        if cmd == "mic_listen":
            def _work() -> None:
                self._set_state(RunState.LISTENING)
                text, err = self.voice.listen_once()
                emit_event("voice", text=text or "", error=err or "")
                if text:
                    self.run_goal(text)
                else:
                    if err:
                        emit_event("bubble", text=err, kind="warn")
                    self._set_state(RunState.IDLE)

            threading.Thread(target=_work, daemon=True).start()
            return {"listening": True}

        if cmd == "list_windows":
            return {"windows": self.controller.list_visible_windows()}

        if cmd == "focus_window":
            res = self.controller.focus_window(str(req.get("title", "")))
            return {"result": res}

        if cmd == "save_workflow":
            entry = self.workflows.save_workflow(str(req.get("name", "")), str(req.get("goal", "")))
            return {"workflow": entry, "workflows": self.workflows.list_workflows()}

        if cmd == "delete_workflow":
            self.workflows.delete_workflow(str(req.get("name", "")))
            return {"workflows": self.workflows.list_workflows()}

        if cmd == "analyze_video":
            text, saved, err = analyze_video(
                api_key=self.settings.api_key,
                model_name=self.settings.model_name,
                source=str(req.get("source", "")),
                mode=str(req.get("mode", "notes")),  # type: ignore[arg-type]
                custom_prompt=str(req.get("custom", "")),
                save_dir=config.VIDEO_NOTES_DIR,
            )
            return {"text": text, "saved": str(saved) if saved else "", "error": err}

        if cmd == "test_cursor":
            reg = self.controller.get_monitor_region()

            def _demo() -> None:
                self._set_state(RunState.ACTING)
                for x, y, lbl in ((320, 360, "Aaro"), (660, 420, "Click"), (500, 560, "Ready")):
                    rx, ry = reg.to_real_xy(x, y)
                    self._emit_hint(OverlayHint(kind="click", x=rx, y=ry, label=lbl))
                    time.sleep(0.55)
                self._set_state(RunState.IDLE)

            threading.Thread(target=_demo, daemon=True).start()
            return {"ok": True}

        if cmd == "open_path":
            mapping = {
                "logs": (config.AUDIT_LOG_PATH, False),
                "shots": (config.SCREENSHOTS_DIR, True),
                "notes": (config.VIDEO_NOTES_DIR, True),
            }
            target = mapping.get(str(req.get("target", "logs")))
            if target:
                path, is_dir = target
                if is_dir:
                    path.mkdir(parents=True, exist_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if not path.exists():
                        path.write_text("", encoding="utf-8")
                if sys.platform == "win32":
                    os.startfile(str(path))  # type: ignore[attr-defined]
            return {"ok": True}

        raise ValueError(f"Unknown command: {cmd}")

    def shutdown(self) -> None:
        self.stop_event.set()
        self.monitor.stop()


def main() -> None:
    bridge = AaroBridge()
    emit_event("ready", version=__version__)
    try:
        for raw_line in sys.stdin:
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                req = json.loads(raw_line)
                req_id = req.get("id")
                data = bridge.handle(req)
                if req_id is not None:
                    emit({"type": "reply", "id": req_id, "ok": True, "data": data})
            except Exception as exc:
                req_id = req.get("id") if isinstance(locals().get("req"), dict) else None
                emit({"type": "reply", "id": req_id, "ok": False, "error": str(exc)})
    finally:
        bridge.shutdown()


if __name__ == "__main__":
    main()
