"""Windows UI control inspector for exact clicking & numbered control badges (UFO / OpenSky inspired)."""

from __future__ import annotations

from typing import Any

from aaro.models import ScreenRegion

try:
    import win32gui

    HAS_WIN32 = True
except ImportError:
    win32gui = None
    HAS_WIN32 = False


CONTROL_CLASSES = (
    "button",
    "edit",
    "combobox",
    "listbox",
    "tab",
    "toolbar",
    "menu",
    "richedit",
    "syslink",
    "static",
)


def inspect_foreground_controls(
    region: ScreenRegion, max_items: int = 28
) -> list[dict[str, Any]]:
    """Return compact clickable control list with normalized 0..1000 center coords."""
    if not HAS_WIN32 or win32gui is None:
        return []
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return []
    except Exception:
        return []

    items: list[dict[str, Any]] = []
    rw = max(1, region.width - 1)
    rh = max(1, region.height - 1)

    def _enum_child(child_hwnd, _):
        if len(items) >= max_items:
            return False
        try:
            if not win32gui.IsWindowVisible(child_hwnd):
                return True
            cls = (win32gui.GetClassName(child_hwnd) or "").strip()
            cls_low = cls.lower()
            if not any(tag in cls_low for tag in CONTROL_CLASSES):
                return True
            text = (win32gui.GetWindowText(child_hwnd) or "").strip()
            if not text and "edit" not in cls_low:
                return True
            left, top, right, bottom = win32gui.GetWindowRect(child_hwnd)
            if right - left < 8 or bottom - top < 8:
                return True
            cx_px = (left + right) / 2.0
            cy_px = (top + bottom) / 2.0
            cx = int(round((cx_px - region.left) / rw * 1000))
            cy = int(round((cy_px - region.top) / rh * 1000))
            if not (0 <= cx <= 1000 and 0 <= cy <= 1000):
                return True
            items.append(
                {
                    "id": len(items) + 1,
                    "type": cls[:24],
                    "label": text[:40],
                    "x": cx,
                    "y": cy,
                    "px": int(round(cx_px)),
                    "py": int(round(cy_px)),
                }
            )
        except Exception:
            pass
        return True

    try:
        win32gui.EnumChildWindows(hwnd, _enum_child, None)
    except Exception:
        return []
    return items
