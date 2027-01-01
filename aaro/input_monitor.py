"""'Your Mouse Wins' yield monitor, Escx2 kill switch, global hotkeys, and same-intent check."""

from __future__ import annotations

import math
import threading
import time
from typing import Callable

try:
    from pynput import keyboard as pynput_keyboard

    HAS_PYNPUT = True
except ImportError:
    pynput_keyboard = None
    HAS_PYNPUT = False


def has_user_taken_mouse(
    current_pos: tuple[int, int],
    last_ai_pos: tuple[int, int] | None,
    ai_grace_until: float,
    now: float,
    threshold_px: float = 70.0,
) -> bool:
    if last_ai_pos is None or now < ai_grace_until:
        return False
    return math.hypot(current_pos[0] - last_ai_pos[0], current_pos[1] - last_ai_pos[1]) >= threshold_px


def is_same_instruction(new_text: str, current_goal: str, overlap_threshold: float = 0.72) -> bool:
    """Return True when a follow-up utterance repeats the active instruction.

    Prevents unnecessary mid-speech aborts / 'instruction changed' interruptions.
    """
    a = {w.lower() for w in (new_text or "").split() if len(w) > 1}
    b = {w.lower() for w in (current_goal or "").split() if len(w) > 1}
    if not a or not b:
        return False
    return (len(a & b) / max(1, min(len(a), len(b)))) >= overlap_threshold


class InputMonitor:
    def __init__(
        self,
        get_cursor_fn: Callable[[], tuple[int, int]],
        on_user_yield: Callable[[], None] | None = None,
        on_kill_switch: Callable[[], None] | None = None,
        on_summon: Callable[[], None] | None = None,
        on_navigator: Callable[[], None] | None = None,
        threshold_px: float = 70.0,
    ) -> None:
        self._get_cursor = get_cursor_fn
        self.on_user_yield = on_user_yield
        self.on_kill_switch = on_kill_switch
        self.on_summon = on_summon
        self.on_navigator = on_navigator
        self.threshold_px = float(threshold_px)

        self._lock = threading.Lock()
        self._active = False
        self._yield_enabled = True
        self._stop_flag = threading.Event()
        self._last_ai_pos: tuple[int, int] | None = None
        self._ai_grace_until = 0.0
        self._last_esc_ts = 0.0
        self._poll_thread: threading.Thread | None = None
        self._hotkey_listener = None
        self._esc_listener = None

    def start(self) -> None:
        self._stop_flag.clear()
        if self._poll_thread is None or not self._poll_thread.is_alive():
            self._poll_thread = threading.Thread(target=self._poll_mouse, daemon=True)
            self._poll_thread.start()

        if HAS_PYNPUT and pynput_keyboard is not None:
            try:
                self._hotkey_listener = pynput_keyboard.GlobalHotKeys(
                    {
                        "<ctrl>+<shift>+<space>": self._handle_summon,
                        "<ctrl>+<shift>+k": self._handle_navigator,
                    }
                )
                self._hotkey_listener.daemon = True
                self._hotkey_listener.start()
            except Exception:
                self._hotkey_listener = None

            try:
                self._esc_listener = pynput_keyboard.Listener(on_press=self._on_key_press)
                self._esc_listener.daemon = True
                self._esc_listener.start()
            except Exception:
                self._esc_listener = None

    def stop(self) -> None:
        self._stop_flag.set()
        for listener in (self._hotkey_listener, self._esc_listener):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._hotkey_listener = None
        self._esc_listener = None

    def set_agent_active(self, active: bool, yield_enabled: bool = True) -> None:
        with self._lock:
            self._active = bool(active)
            self._yield_enabled = bool(yield_enabled)
            if active:
                self._last_ai_pos = self._get_cursor()
                self._ai_grace_until = time.monotonic() + 0.6
            else:
                self._last_ai_pos = None

    def notify_ai_move(self, x: int, y: int, grace_s: float = 0.5) -> None:
        with self._lock:
            self._last_ai_pos = (int(x), int(y))
            self._ai_grace_until = max(self._ai_grace_until, time.monotonic() + grace_s)

    def _poll_mouse(self) -> None:
        while not self._stop_flag.is_set():
            time.sleep(0.08)
            with self._lock:
                active = self._active
                yield_enabled = self._yield_enabled
                last_ai_pos = self._last_ai_pos
                grace_until = self._ai_grace_until
            if not active or not yield_enabled:
                continue
            cur = self._get_cursor()
            if has_user_taken_mouse(cur, last_ai_pos, grace_until, time.monotonic(), self.threshold_px):
                with self._lock:
                    self._active = False
                if callable(self.on_user_yield):
                    try:
                        self.on_user_yield()
                    except Exception:
                        pass

    def _on_key_press(self, key) -> None:
        try:
            if pynput_keyboard is not None and key == pynput_keyboard.Key.esc:
                now = time.monotonic()
                if now - self._last_esc_ts <= 0.55:
                    self._last_esc_ts = 0.0
                    with self._lock:
                        was_active = self._active
                        self._active = False
                    if was_active and callable(self.on_kill_switch):
                        self.on_kill_switch()
                else:
                    self._last_esc_ts = now
        except Exception:
            pass

    def _handle_summon(self) -> None:
        if callable(self.on_summon):
            try:
                self.on_summon()
            except Exception:
                pass

    def _handle_navigator(self) -> None:
        if callable(self.on_navigator):
            try:
                self.on_navigator()
            except Exception:
                pass
