"""Fast DPI-aware Windows system controller with password blackout, window actions & screenshots."""

from __future__ import annotations

import ctypes
import hashlib
import io
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import mss
import psutil
import pyautogui
import pyperclip
from PIL import Image, ImageDraw

from aaro.models import ScreenRegion

try:
    import win32con
    import win32gui

    HAS_WIN32 = True
except ImportError:
    win32con = None
    win32gui = None
    HAS_WIN32 = False


WDA_EXCLUDEFROMCAPTURE = 0x00000011
MAX_FILE_READ_CHARS = 8000
MAX_SHELL_OUTPUT_CHARS = 2200

SENSITIVE_WINDOW_KEYWORDS = (
    "1password",
    "bitwarden",
    "keepass",
    "lastpass",
    "dashlane",
    "proton pass",
    "nordpass",
    "windows security",
    "credential manager",
    "keychain",
)


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def exclude_window_from_capture(hwnd: int, exclude: bool = True) -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        affinity = WDA_EXCLUDEFROMCAPTURE if exclude else 0
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(hwnd), affinity))
    except Exception:
        return False


def get_cursor_pos() -> tuple[int, int]:
    if sys.platform == "win32":
        try:
            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            pt = POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return int(pt.x), int(pt.y)
        except Exception:
            pass
    pos = pyautogui.position()
    return int(pos.x), int(pos.y)


class SystemController:
    def __init__(
        self,
        monitor_index: int = 1,
        capture_max_edge: int = 1280,
        capture_quality: int = 72,
        failsafe: bool = True,
        action_pause: float = 0.06,
        redact_sensitive_windows: bool = True,
        ai_move_callback: Callable[[int, int, float], None] | None = None,
        set_dpi_awareness: bool = True,
    ) -> None:
        if set_dpi_awareness:
            enable_dpi_awareness()
        self.monitor_index = monitor_index
        self.capture_max_edge = capture_max_edge
        self.capture_quality = capture_quality
        self.redact_sensitive_windows = redact_sensitive_windows
        self.ai_move_callback = ai_move_callback
        pyautogui.FAILSAFE = failsafe
        pyautogui.PAUSE = action_pause
        self._last_region = ScreenRegion(0, 0, 1920, 1080)
        self._last_frame_hash = ""

    def update_settings(
        self,
        monitor_index: int | None = None,
        capture_max_edge: int | None = None,
        capture_quality: int | None = None,
        failsafe: bool | None = None,
        action_pause: float | None = None,
        redact_sensitive_windows: bool | None = None,
    ) -> None:
        if monitor_index is not None:
            self.monitor_index = max(0, int(monitor_index))
        if capture_max_edge is not None:
            self.capture_max_edge = max(640, int(capture_max_edge))
        if capture_quality is not None:
            self.capture_quality = max(30, min(95, int(capture_quality)))
        if failsafe is not None:
            pyautogui.FAILSAFE = bool(failsafe)
        if action_pause is not None:
            pyautogui.PAUSE = max(0.0, float(action_pause))
        if redact_sensitive_windows is not None:
            self.redact_sensitive_windows = bool(redact_sensitive_windows)

    def _notify_ai_move(self, x: int, y: int, grace_s: float = 0.45) -> None:
        if callable(self.ai_move_callback):
            try:
                self.ai_move_callback(int(x), int(y), float(grace_s))
            except Exception:
                pass

    def _select_monitor(self, sct: mss.mss) -> dict:
        if 0 <= self.monitor_index < len(sct.monitors):
            return sct.monitors[self.monitor_index]
        return sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]

    def get_monitor_region(self) -> ScreenRegion:
        with mss.mss() as sct:
            mon = self._select_monitor(sct)
            reg = ScreenRegion(int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"]))
            self._last_region = reg
            return reg

    def _find_sensitive_rects(self, region: ScreenRegion) -> list[tuple[int, int, int, int, str]]:
        if not HAS_WIN32 or not self.redact_sensitive_windows:
            return []
        rects: list[tuple[int, int, int, int, str]] = []

        def _enum(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
                    return True
                title = (win32gui.GetWindowText(hwnd) or "").strip()
                if not any(k in title.lower() for k in SENSITIVE_WINDOW_KEYWORDS):
                    return True
                left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                cl = max(0, left - region.left)
                ct = max(0, top - region.top)
                cr = min(region.width, right - region.left)
                cb = min(region.height, bottom - region.top)
                if cr > cl and cb > ct:
                    rects.append((cl, ct, cr, cb, title))
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(_enum, None)
        except Exception:
            return []
        return rects

    def capture_screen(self) -> tuple[bytes, ScreenRegion, bool, list[str]]:
        with mss.mss() as sct:
            mon = self._select_monitor(sct)
            sct_img = sct.grab(mon)
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

        region = ScreenRegion(int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"]))
        self._last_region = region

        redacted_titles: list[str] = []
        rects = self._find_sensitive_rects(region)
        if rects:
            draw = ImageDraw.Draw(img)
            for cl, ct, cr, cb, title in rects:
                draw.rectangle([cl, ct, cr, cb], fill=(12, 16, 24))
                redacted_titles.append(title)

        w, h = img.size
        longest = max(w, h)
        if longest > self.capture_max_edge:
            scale = self.capture_max_edge / float(longest)
            img = img.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.BILINEAR)

        thumb = img.resize((32, 18), Image.Resampling.NEAREST).tobytes()
        frame_hash = hashlib.blake2b(thumb, digest_size=8).hexdigest()
        changed = frame_hash != self._last_frame_hash
        self._last_frame_hash = frame_hash

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=self.capture_quality)
        return buf.getvalue(), region, changed, redacted_titles

    def save_screenshot(self, output_dir: Path) -> str:
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = output_dir / f"aaro_{stamp}.png"
        with mss.mss() as sct:
            mon = self._select_monitor(sct)
            sct_img = sct.grab(mon)
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        img.save(out_path, format="PNG")
        return f"Saved screenshot: {out_path}"

    def get_active_window_title(self) -> str:
        if not HAS_WIN32:
            return "Unknown"
        try:
            hwnd = win32gui.GetForegroundWindow()
            return (win32gui.GetWindowText(hwnd) or "").strip() or "Untitled"
        except Exception:
            return "Unknown"

    def list_visible_windows(self, limit: int = 16) -> list[str]:
        if not HAS_WIN32:
            return []
        titles: list[str] = []

        def _enum(hwnd, _):
            try:
                if win32gui.IsWindowVisible(hwnd) and not win32gui.IsIconic(hwnd):
                    title = (win32gui.GetWindowText(hwnd) or "").strip()
                    if title and title != "Aaro" and title not in titles:
                        titles.append(title)
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(_enum, None)
        except Exception:
            return []
        return titles[:limit]

    def focus_window(self, title_substring: str) -> str:
        if not HAS_WIN32:
            return "pywin32 not installed."
        needle = (title_substring or "").strip().lower()
        if not needle:
            return "Empty window title."
        matches: list[tuple[int, str]] = []

        def _enum(hwnd, _):
            try:
                if win32gui.IsWindowVisible(hwnd):
                    title = (win32gui.GetWindowText(hwnd) or "").strip()
                    if needle in title.lower():
                        matches.append((hwnd, title))
            except Exception:
                pass
            return True

        win32gui.EnumWindows(_enum, None)
        if not matches:
            return f"No window matching '{title_substring}'."
        hwnd, matched_title = matches[0]
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            time.sleep(0.16)
            return f"Focused: {matched_title}"
        except Exception as exc:
            return f"Focus error: {exc}"

    def _is_aaro_hwnd(self, hwnd: int, title: str, own_pids: set[int]) -> bool:
        tl = (title or "").strip().lower()
        if tl in {"aaro", "aaro overlay"}:
            return True
        try:
            import win32process

            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in own_pids:
                return True
        except Exception:
            pass
        return False

    def _target_external_hwnd(self, title_hint: str = "") -> int:
        """Return target or foreground window HWND, skipping Aaro (Python & Electron parent)."""
        if not HAS_WIN32:
            return 0
        own_pids = {os.getpid(), os.getppid()}
        hint_compact = "".join((title_hint or "").lower().split())

        try:
            if hint_compact:
                matched: list[int] = []

                def _find(hwnd, _):
                    if matched:
                        return False
                    try:
                        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
                            return True
                        title = (win32gui.GetWindowText(hwnd) or "").strip()
                        if not title or self._is_aaro_hwnd(hwnd, title, own_pids):
                            return True
                        if hint_compact in "".join(title.lower().split()):
                            matched.append(hwnd)
                            return False
                    except Exception:
                        pass
                    return True

                win32gui.EnumWindows(_find, None)
                return matched[0] if matched else 0

            fg = win32gui.GetForegroundWindow()
            if fg and win32gui.IsWindowVisible(fg):
                fg_title = (win32gui.GetWindowText(fg) or "").strip()
                if fg_title and not self._is_aaro_hwnd(fg, fg_title, own_pids):
                    return fg

            found: list[int] = []

            def _enum(hwnd, _):
                if found:
                    return False
                try:
                    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
                        return True
                    title = (win32gui.GetWindowText(hwnd) or "").strip()
                    if not title or self._is_aaro_hwnd(hwnd, title, own_pids):
                        return True
                    found.append(hwnd)
                    return False
                except Exception:
                    pass
                return True

            win32gui.EnumWindows(_enum, None)
            return found[0] if found else 0
        except Exception:
            return 0

    def minimize_active_window(self, title_hint: str = "") -> str:
        if HAS_WIN32:
            try:
                hwnd = self._target_external_hwnd(title_hint)
                if hwnd:
                    title = (win32gui.GetWindowText(hwnd) or "").strip()
                    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                    return f"Minimized: {title}"
                if title_hint:
                    return f"No visible window matching '{title_hint}'."
                return "No external window found to minimize."
            except Exception as exc:
                return f"Minimize error: {exc}"
        pyautogui.hotkey("win", "down")
        return "Minimized active window."

    def maximize_active_window(self, title_hint: str = "") -> str:
        if HAS_WIN32:
            try:
                hwnd = self._target_external_hwnd(title_hint)
                if hwnd:
                    title = (win32gui.GetWindowText(hwnd) or "").strip()
                    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
                    return f"Maximized: {title}"
                if title_hint:
                    return f"No visible window matching '{title_hint}'."
                return "No external window found to maximize."
            except Exception as exc:
                return f"Maximize error: {exc}"
        pyautogui.hotkey("win", "up")
        return "Maximized active window."

    def click(
        self,
        x_norm: float,
        y_norm: float,
        region: ScreenRegion | None = None,
        button: str = "left",
        double: bool = False,
        move_duration: float = 0.16,
    ) -> str:
        reg = region or self._last_region
        rx, ry = reg.to_real_xy(x_norm, y_norm)
        btn = button if button in {"left", "right", "middle"} else "left"
        self._notify_ai_move(rx, ry, grace_s=move_duration + 0.45)
        pyautogui.moveTo(rx, ry, duration=max(0.0, float(move_duration)), tween=pyautogui.easeOutQuad)
        if double:
            pyautogui.doubleClick(rx, ry, button=btn)
        else:
            pyautogui.click(rx, ry, button=btn)
        return f"Clicked {btn}{' (double)' if double else ''} at ({rx}, {ry})"

    def move(self, x_norm: float, y_norm: float, region: ScreenRegion | None = None, duration: float = 0.2) -> str:
        reg = region or self._last_region
        rx, ry = reg.to_real_xy(x_norm, y_norm)
        self._notify_ai_move(rx, ry, grace_s=duration + 0.4)
        pyautogui.moveTo(rx, ry, duration=max(0.0, float(duration)), tween=pyautogui.easeOutQuad)
        return f"Moved cursor to ({rx}, {ry})"

    def drag(
        self,
        start_x: float,
        start_y: float,
        end_x: float,
        end_y: float,
        region: ScreenRegion | None = None,
        duration: float = 0.35,
        button: str = "left",
    ) -> str:
        reg = region or self._last_region
        sx, sy = reg.to_real_xy(start_x, start_y)
        ex, ey = reg.to_real_xy(end_x, end_y)
        btn = button if button in {"left", "right", "middle"} else "left"
        self._notify_ai_move(sx, sy, grace_s=0.45)
        pyautogui.moveTo(sx, sy, duration=0.12)
        self._notify_ai_move(ex, ey, grace_s=duration + 0.5)
        pyautogui.dragTo(ex, ey, duration=max(0.1, float(duration)), button=btn)
        return f"Dragged ({sx}, {sy}) -> ({ex}, {ey})"

    def type_text(
        self,
        text: str,
        press_enter: bool = False,
        use_clipboard: bool = True,
        clear_first: bool = False,
    ) -> str:
        if clear_first:
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.04)
            pyautogui.press("backspace")
        if use_clipboard:
            prev = None
            try:
                prev = pyperclip.paste()
            except Exception:
                prev = None
            pyperclip.copy(text)
            time.sleep(0.04)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(0.09)
            if prev is not None:
                try:
                    pyperclip.copy(prev)
                except Exception:
                    pass
        else:
            pyautogui.write(text, interval=0.015)
        if press_enter:
            time.sleep(0.06)
            pyautogui.press("enter")
        return f"Typed: {text.replace(chr(10), ' ')[:60]}"

    def press_key(self, key: str, presses: int = 1) -> str:
        count = max(1, min(20, int(presses)))
        pyautogui.press(str(key).strip().lower(), presses=count, interval=0.04)
        return f"Pressed: {key} (x{count})"

    def hotkey(self, keys: list[str]) -> str:
        cleaned = [str(k).strip().lower() for k in keys if str(k).strip()]
        if not cleaned:
            return "Empty hotkey."
        pyautogui.hotkey(*cleaned)
        return f"Hotkey: {'+'.join(cleaned)}"

    def scroll(
        self,
        amount: int = -500,
        x_norm: float | None = None,
        y_norm: float | None = None,
        region: ScreenRegion | None = None,
    ) -> str:
        if x_norm is not None and y_norm is not None:
            reg = region or self._last_region
            rx, ry = reg.to_real_xy(x_norm, y_norm)
            self._notify_ai_move(rx, ry, grace_s=0.4)
            pyautogui.scroll(int(amount), x=rx, y=ry)
            return f"Scrolled {amount} at ({rx}, {ry})"
        pyautogui.scroll(int(amount))
        return f"Scrolled {amount}"

    def run_shell(self, command: str, timeout: int = 20) -> str:
        wrapped = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + command
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", wrapped],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            stdout = (res.stdout or "").strip()
            stderr = (res.stderr or "").strip()
            parts = [f"Exit code: {res.returncode}"]
            if stdout:
                parts.append(f"STDOUT:\n{stdout}")
            if stderr:
                parts.append(f"STDERR:\n{stderr}")
            return "\n".join(parts)[:MAX_SHELL_OUTPUT_CHARS]
        except subprocess.TimeoutExpired:
            return f"Shell timeout after {timeout}s."
        except Exception as exc:
            return f"Shell error: {exc}"

    def open_app(self, app_name_or_path: str) -> str:
        target = (app_name_or_path or "").strip()
        if not target:
            return "Empty app target."
        try:
            if sys.platform == "win32":
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen([target])
            time.sleep(0.35)
            return f"Opened: {target}"
        except Exception as exc:
            return f"Open app failed: {exc}"

    def read_file(self, path: str) -> str:
        file_path = Path(path).expanduser()
        if not file_path.is_file():
            return f"File not found: {file_path}"
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
            return (text[:MAX_FILE_READ_CHARS] + "\n...[truncated]...") if len(text) > MAX_FILE_READ_CHARS else (text or "(empty)")
        except Exception as exc:
            return f"Read error: {exc}"

    def write_file(self, path: str, content: str, append: bool = False) -> str:
        file_path = Path(path).expanduser()
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with file_path.open("a" if append else "w", encoding="utf-8") as fh:
                fh.write(content)
            return f"{'Appended' if append else 'Wrote'}: {file_path} ({len(content)} chars)"
        except Exception as exc:
            return f"Write error: {exc}"

    def list_running_apps(self, limit: int = 24) -> str:
        names = set()
        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info.get("name")
                if name:
                    names.add(name)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return ", ".join(sorted(names)[:limit])

    def wait(self, seconds: float = 0.6) -> str:
        secs = max(0.05, min(20.0, float(seconds)))
        time.sleep(secs)
        return f"Waited {secs:.2f}s"
