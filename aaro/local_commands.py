"""Zero-token instant local commands in English, Tamil, and Tanglish (inspired by OpenSky)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# Friendly app / folder aliases mapped to Windows start targets
APP_ALIASES: dict[str, str] = {
    "notepad": "notepad",
    "நோட்பேட்": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "கால்குலேட்டர்": "calc",
    "explorer": "explorer",
    "files": "explorer",
    "file explorer": "explorer",
    "paint": "mspaint",
    "cmd": "cmd",
    "terminal": "wt",
    "powershell": "powershell",
    "settings": "ms-settings:",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "youtube": "https://www.youtube.com",
    "யூடியூப்": "https://www.youtube.com",
    "google": "https://www.google.com",
    "browser": "https://www.google.com",
    "vscode": "code",
    "code": "code",
    "vs code": "code",
    "task manager": "taskmgr",
    "downloads": str(Path.home() / "Downloads"),
    "டவுன்லோட்ஸ்": str(Path.home() / "Downloads"),
    "documents": str(Path.home() / "Documents"),
    "desktop": str(Path.home() / "Desktop"),
}


_WIN_FILLER = {
    "this", "window", "app", "it", "the", "active", "current", "please",
    "pannu", "panna", "panu", "idha", "ithu", "intha", "ap", "appa",
    "இந்த", "இதை", "அப்ப", "பண்ணு", "செய்",
}

def _extract_window_target(low: str, pattern: str) -> str:
    cleaned = re.sub(pattern, " ", low)
    cleaned = re.sub(r"[^a-z0-9\s\u0B80-\u0BFF]", " ", cleaned)
    tokens = [t for t in cleaned.split() if t and t not in _WIN_FILLER]
    if not tokens:
        return ""
    if tokens == ["டெர்மினல்"]:
        return "terminal"
    return " ".join(tokens).strip()


def parse_local_command(raw_text: str) -> dict[str, Any] | None:
    """Parse instant offline desktop commands (0 API tokens).

    Returns an action dict if matched, or None to fall through to Gemini Vision.
    """
    text = " ".join((raw_text or "").strip().split())
    if not text:
        return None
    low = text.lower()

    # Numbered UI badges (OpenSky-style)
    if low in {"show numbers", "numbers", "show badges", "நம்பர் காட்டு"}:
        return {"action": "show_numbers"}
    if low in {"hide numbers", "clear numbers", "clear badges", "clear overlay", "clear"}:
        return {"action": "hide_numbers"}
    m_click_num = re.match(r"^(?:click|press|select|tap|கிளிக்)\s+#?(\d{1,3})$", low)
    if m_click_num:
        return {"action": "click_number", "number": int(m_click_num.group(1))}

    # Screenshot
    if low in {"screenshot", "take screenshot", "capture screen", "ஸ்கிரீன்ஷாட்"}:
        return {"action": "screenshot"}

    # Scroll (EN + Tamil/Tanglish)
    if low in {"scroll down", "keezhe scroll", "keezhe scroll pannu", "கீழே ஸ்க்ரோல்", "கீழே"}:
        return {"action": "scroll", "amount": -520}
    if low in {"scroll up", "mele scroll", "mele scroll pannu", "மேலே ஸ்க்ரோல்", "மேலே"}:
        return {"action": "scroll", "amount": 520}

    # Window controls (EN + natural Tamil/Tanglish phrases — extracts optional target app name)
    if re.search(r"\b(?:minimize|minimise)\b", low) or any(
        w in low for w in ("மினிமைஸ்", "மினிமிஸ்", "மினிமஸ்")
    ):
        target = _extract_window_target(low, r"(?:\b(?:minimize|minimise)\b|மினிமைஸ்|மினிமிஸ்|மினிமஸ்)")
        return {"action": "minimize_window", "title": target} if target else {"action": "minimize_window"}
    if re.search(r"\b(?:maximize|maximise)\b", low) or any(
        w in low for w in ("மாக்ஸிமைஸ்", "மாக்சிமைஸ்", "பெரிதாக்கு")
    ):
        target = _extract_window_target(low, r"(?:\b(?:maximize|maximise)\b|மாக்ஸிமைஸ்|மாக்சிமைஸ்|பெரிதாக்கு)")
        return {"action": "maximize_window", "title": target} if target else {"action": "maximize_window"}
    if re.search(r"\b(?:close\s+(?:window|app|this)|close\s+pannu)\b", low) or low == "close" or any(
        w in low for w in ("க்ளோஸ்", "குளோஸ்", "மூடு")
    ):
        return {"action": "hotkey", "keys": ["alt", "f4"]}

    # Type literal text
    m_type = re.match(r"^(?:type|write)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_type:
        return {"action": "type", "text": m_type.group(1), "use_clipboard": True}

    # Press single key or hotkey (e.g. "press enter", "press ctrl+c", "press primary+a")
    m_press = re.match(r"^press\s+([a-z0-9_+ ]+)$", low)
    if m_press:
        combo = m_press.group(1).replace("primary", "ctrl").strip()
        if "+" in combo:
            keys = [k.strip() for k in combo.split("+") if k.strip()]
            return {"action": "hotkey", "keys": keys}
        return {"action": "press", "key": combo, "presses": 1}

    # Screen label quick callout
    m_label = re.match(r"^label\s+(.+)$", text, flags=re.IGNORECASE)
    if m_label:
        return {
            "action": "highlight",
            "x1": 400,
            "y1": 400,
            "x2": 600,
            "y2": 500,
            "label": m_label.group(1)[:48],
            "duration_ms": 3000,
        }

    # Open browser with explicit URL
    m_url = re.match(r"^open\s+(https?://\S+)$", low)
    if m_url:
        return {"action": "open_app", "target": m_url.group(1)}

    # Open known app / folder (EN: "open notepad" | Tanglish: "notepad open pannu" | Tamil: "நோட்பேட் ஓபன்")
    m_open_en = re.match(r"^open\s+(.+)$", low)
    if m_open_en:
        name = m_open_en.group(1).strip()
        if name in APP_ALIASES:
            return {"action": "open_app", "target": APP_ALIASES[name]}

    m_open_ta = re.match(r"^(.+?)\s+(?:open\s+pannu|open\s+panu|open|ஓபன்\s*பண்ணு|ஓபன்|திற)$", low)
    if m_open_ta:
        name = m_open_ta.group(1).strip()
        if name in APP_ALIASES:
            return {"action": "open_app", "target": APP_ALIASES[name]}

    return None
