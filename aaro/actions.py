"""Shared action dispatcher for Aaro's Electron bridge and CLI."""

from __future__ import annotations

from typing import Any

from aaro import config
from aaro.models import OverlayHint, ScreenRegion


def dispatch_action(
    controller: Any,
    cmd: dict[str, Any],
    region: ScreenRegion,
    emit_hint,
    badges_cache: list[dict[str, Any]] | None = None,
) -> str:
    action = cmd.get("action")

    if action == "show_numbers":
        from aaro.ui_inspector import inspect_foreground_controls

        items = inspect_foreground_controls(region)
        if badges_cache is not None:
            badges_cache[:] = items
        if not items:
            return "No classic Win32 controls found in the active window."
        emit_hint(OverlayHint(kind="badges", badges=items))
        return f"Showing {len(items)} numbered controls."

    if action == "hide_numbers":
        if badges_cache is not None:
            badges_cache.clear()
        emit_hint(OverlayHint(kind="clear"))
        return "Cleared overlay."

    if action == "click_number":
        num = int(cmd.get("number", 0))
        match = next((b for b in (badges_cache or []) if int(b.get("id", -1)) == num), None)
        if not match:
            return f"Badge #{num} not found. Run 'show numbers' first."
        emit_hint(OverlayHint(kind="clear"))
        if badges_cache is not None:
            badges_cache.clear()
        rx, ry = region.to_real_xy(match["x"], match["y"])
        emit_hint(OverlayHint(kind="click", x=rx, y=ry, label=str(match.get("label", f"#{num}"))))
        return controller.click(match["x"], match["y"], region=region)

    if action == "screenshot":
        return controller.save_screenshot(config.SCREENSHOTS_DIR)

    if action == "minimize_window":
        return controller.minimize_active_window(str(cmd.get("title", "") or ""))

    if action == "maximize_window":
        return controller.maximize_active_window(str(cmd.get("title", "") or ""))

    if action == "click":
        x, y = cmd.get("x", 500), cmd.get("y", 500)
        rx, ry = region.to_real_xy(x, y)
        emit_hint(OverlayHint(kind="click", x=rx, y=ry, label=str(cmd.get("label", "") or "")))
        return controller.click(
            x, y, region=region, button=str(cmd.get("button", "left")), double=bool(cmd.get("double", False))
        )

    if action == "move":
        x, y = cmd.get("x", 500), cmd.get("y", 500)
        rx, ry = region.to_real_xy(x, y)
        emit_hint(OverlayHint(kind="cursor", x=rx, y=ry, label="Pointing"))
        return controller.move(x, y, region=region)

    if action == "drag":
        sx, sy = cmd.get("start_x", 500), cmd.get("start_y", 500)
        ex, ey = cmd.get("end_x", 500), cmd.get("end_y", 500)
        rsx, rsy = region.to_real_xy(sx, sy)
        rex, rey = region.to_real_xy(ex, ey)
        emit_hint(OverlayHint(kind="drag", x=rsx, y=rsy, x2=rex, y2=rey, label="Drag"))
        return controller.drag(sx, sy, ex, ey, region=region, button=str(cmd.get("button", "left")))

    if action == "highlight":
        left, top, w, h = region.to_rect_px(
            cmd.get("x1", 400), cmd.get("y1", 400), cmd.get("x2", 600), cmd.get("y2", 500)
        )
        emit_hint(
            OverlayHint(
                kind="highlight",
                x=left,
                y=top,
                w=w,
                h=h,
                label=str(cmd.get("label", "") or ""),
                duration_ms=int(cmd.get("duration_ms", 2600)),
            )
        )
        return f"Highlighted {cmd.get('label', '')}".strip()

    if action == "type":
        return controller.type_text(
            str(cmd.get("text", "")),
            press_enter=bool(cmd.get("press_enter", False)),
            use_clipboard=bool(cmd.get("use_clipboard", True)),
            clear_first=bool(cmd.get("clear_first", False)),
        )

    if action == "press":
        return controller.press_key(str(cmd.get("key", "enter")), presses=int(cmd.get("presses", 1)))

    if action == "hotkey":
        return controller.hotkey(list(cmd.get("keys", [])))

    if action == "scroll":
        return controller.scroll(
            int(cmd.get("amount", -500)), x_norm=cmd.get("x"), y_norm=cmd.get("y"), region=region
        )

    if action == "open_app":
        return controller.open_app(str(cmd.get("target", "")))

    if action == "focus_window":
        return controller.focus_window(str(cmd.get("title", "")))

    if action == "run_shell":
        return controller.run_shell(str(cmd.get("command", "")))

    if action == "read_file":
        return controller.read_file(str(cmd.get("path", "")))

    if action == "write_file":
        return controller.write_file(
            str(cmd.get("path", "")), str(cmd.get("content", "")), append=bool(cmd.get("append", False))
        )

    if action == "wait":
        return controller.wait(float(cmd.get("seconds", 0.5)))

    return f"Unhandled action: {action}"
