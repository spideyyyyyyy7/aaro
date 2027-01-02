"""Configuration and lightweight .env loader/saver for Aaro (PyInstaller-safe)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


APP_DIR = get_app_dir()
DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Aaro"
DATA_DIR.mkdir(parents=True, exist_ok=True)
ENV_PATH = DATA_DIR / ".env"
if not ENV_PATH.exists() and (APP_DIR / ".env").is_file():
    import shutil
    shutil.copyfile(APP_DIR / ".env", ENV_PATH)
LOGS_DIR = DATA_DIR / "logs"
AUDIT_LOG_PATH = LOGS_DIR / "audit.jsonl"
SCREENSHOTS_DIR = LOGS_DIR / "screenshots"
VIDEO_NOTES_DIR = LOGS_DIR / "video_notes"
WORKFLOWS_PATH = LOGS_DIR / "workflows.json"

PROVIDERS = [
    "gemini",
    "openai",
    "openrouter",
    "anthropic",
    "deepseek",
    "ollama",
    "custom",
]

PROVIDER_DEFAULT_URLS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "ollama": "http://localhost:11434/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "custom": "http://localhost:1234/v1",
}

PROVIDER_DEFAULT_MODELS = {
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-4-hydrogen",
        "gemini-4-neon",
    ],
    "openai": ["gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini", "gpt-4o"],
    "openrouter": [
        "google/gemini-2.5-flash",
        "openai/gpt-4.1-mini",
        "anthropic/claude-sonnet-4",
        "qwen/qwen2.5-vl-72b-instruct",
    ],
    "anthropic": ["claude-sonnet-4-20250514", "claude-3-5-haiku-20241022"],
    "deepseek": ["deepseek-chat"],
    "ollama": ["qwen2.5vl:3b", "qwen2.5vl:7b", "llava:7b", "gemma3:4b"],
    "custom": ["default"],
}

MODEL_LABELS = {
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite · Fast & Free",
    "gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite · Fast",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen · Flagship",
    "gemini-4-neon": "Gemini 4 Neon · Paid / Billing",
    "gemini-3.6-flash": "Gemini 3.6 Flash · Balanced",
    "gemini-3.8-flash": "Gemini 3.8 Flash · Latest",
    "gpt-4.1-mini": "GPT-4.1 Mini · Recommended",
    "gpt-4.1": "GPT-4.1 · Accurate",
    "gpt-4o-mini": "GPT-4o Mini · Fast",
    "gpt-4o": "GPT-4o · Flagship",
    "google/gemini-2.5-flash": "Gemini 2.5 Flash · Fast",
    "google/gemini-3.6-flash": "Gemini 3.6 Flash · Fast",
    "openai/gpt-4.1-mini": "GPT-4.1 Mini · Fast",
    "openai/gpt-4o-mini": "GPT-4o Mini · Fast",
    "anthropic/claude-sonnet-4": "Claude Sonnet 4 · Smart",
    "qwen/qwen2.5-vl-72b-instruct": "Qwen2.5-VL 72B · Vision",
    "claude-sonnet-4-20250514": "Claude Sonnet 4 · Recommended",
    "claude-3-5-haiku-20241022": "Claude 3.5 Haiku · Fast",
    "deepseek-chat": "DeepSeek Chat · Text-only",
    "qwen2.5vl:3b": "Qwen2.5-VL 3B · Fast Local",
    "qwen2.5vl:7b": "Qwen2.5-VL 7B · Best Local",
    "llava:7b": "LLaVA 7B · Local Vision",
    "gemma3:4b": "Gemma 3 4B · Local Vision",
}

DEFAULT_MODELS = PROVIDER_DEFAULT_MODELS["gemini"]

DEFAULT_LIVE_MODEL = "gemini-4-live"
SAFETY_MODES = ["never", "balanced", "strict", "ask_all"]
VOICE_LANGUAGES = ["ta-IN", "en-IN", "en-US"]


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, minimum: int = 0) -> int:
    if value is None:
        return default
    try:
        return max(minimum, int(value.strip()))
    except ValueError:
        return default


def _parse_float(value: str | None, default: float, minimum: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return max(minimum, float(value.strip()))
    except ValueError:
        return default


def load_env_file(path: Path = ENV_PATH) -> dict[str, str]:
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                loaded[key] = val
                # Let saved .env values override stale OS env vars when non-empty
                if val:
                    os.environ[key] = val
                else:
                    os.environ.setdefault(key, val)
    except OSError:
        pass
    return loaded


def save_env_values(updates: dict[str, str], path: Path = ENV_PATH) -> None:
    existing_lines: list[str] = []
    if path.is_file():
        existing_lines = path.read_text(encoding="utf-8").splitlines()

    remaining = {k: str(v) for k, v in updates.items()}
    new_lines: list[str] = []

    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                val = remaining.pop(key)
                new_lines.append(f"{key}={val}")
                os.environ[key] = val
                continue
        new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")
        os.environ[key] = val

    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


@dataclass
class Settings:
    ai_provider: str = "gemini"
    api_base_url: str = ""
    api_key: str = ""
    model_name: str = DEFAULT_MODELS[0]
    live_model_name: str = DEFAULT_LIVE_MODEL
    monitor_index: int = 1
    capture_max_edge: int = 1280
    capture_quality: int = 72
    max_steps: int = 35
    step_delay_seconds: float = 0.15
    action_pause: float = 0.06
    failsafe: bool = True
    mouse_yield_enabled: bool = True
    redact_sensitive_windows: bool = True
    show_ai_cursor: bool = True
    show_border_glow: bool = True
    safety_mode: str = "balanced"
    voice_language: str = "ta-IN"
    tts_enabled: bool = False
    use_live_voice: bool = False
    hide_overlay_from_capture: bool = True
    ui_theme: str = "frosted"  # "frosted" | "clear"
    show_in_mode: str = "both"  # "top" | "tray" | "both"
    voice_pause_seconds: float = 1.6
    bar_pos_x: int = -1
    bar_pos_y: int = -1

    @classmethod
    def load(cls) -> "Settings":
        load_env_file()
        safety_mode = os.environ.get("SAFETY_MODE", "balanced").strip().lower()
        if safety_mode not in SAFETY_MODES:
            safety_mode = "balanced"
        provider = os.environ.get("AI_PROVIDER", "gemini").strip().lower()
        if provider not in PROVIDERS:
            provider = "gemini"
        return cls(
            ai_provider=provider,
            api_base_url=os.environ.get("AI_BASE_URL", "").strip(),
            api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            model_name=os.environ.get("GEMINI_MODEL", DEFAULT_MODELS[0]).strip()
            or DEFAULT_MODELS[0],
            live_model_name=os.environ.get("GEMINI_LIVE_MODEL", DEFAULT_LIVE_MODEL).strip()
            or DEFAULT_LIVE_MODEL,
            monitor_index=_parse_int(os.environ.get("MONITOR_INDEX"), 1, minimum=0),
            capture_max_edge=_parse_int(
                os.environ.get("CAPTURE_MAX_EDGE"), 1280, minimum=640
            ),
            capture_quality=min(
                95, _parse_int(os.environ.get("CAPTURE_QUALITY"), 72, minimum=30)
            ),
            max_steps=_parse_int(os.environ.get("MAX_STEPS"), 35, minimum=1),
            step_delay_seconds=_parse_float(
                os.environ.get("STEP_DELAY_SECONDS"), 0.15, minimum=0.0
            ),
            action_pause=_parse_float(
                os.environ.get("ACTION_PAUSE"), 0.06, minimum=0.0
            ),
            failsafe=_parse_bool(os.environ.get("FAILSAFE"), True),
            mouse_yield_enabled=_parse_bool(
                os.environ.get("MOUSE_YIELD_ENABLED"), True
            ),
            redact_sensitive_windows=_parse_bool(
                os.environ.get("REDACT_SENSITIVE_WINDOWS"), True
            ),
            show_ai_cursor=_parse_bool(os.environ.get("SHOW_AI_CURSOR"), True),
            show_border_glow=_parse_bool(os.environ.get("SHOW_BORDER_GLOW"), True),
            safety_mode=safety_mode,
            voice_language=os.environ.get("VOICE_LANGUAGE", "ta-IN").strip()
            or "ta-IN",
            tts_enabled=_parse_bool(os.environ.get("TTS_ENABLED"), False),
            use_live_voice=_parse_bool(os.environ.get("USE_LIVE_VOICE"), False),
            hide_overlay_from_capture=_parse_bool(
                os.environ.get("HIDE_OVERLAY_FROM_CAPTURE"), True
            ),
            ui_theme=(
                "clear"
                if os.environ.get("UI_THEME", "frosted").strip().lower() == "clear"
                else "frosted"
            ),
            show_in_mode=(
                os.environ.get("SHOW_IN_MODE", "both").strip().lower()
                if os.environ.get("SHOW_IN_MODE", "both").strip().lower() in {"top", "tray", "both"}
                else "both"
            ),
            voice_pause_seconds=_parse_float(
                os.environ.get("VOICE_PAUSE_SECONDS"), 1.6, minimum=0.6
            ),
            bar_pos_x=_parse_int(os.environ.get("BAR_POS_X"), -1, minimum=-1),
            bar_pos_y=_parse_int(os.environ.get("BAR_POS_Y"), -1, minimum=-1),
        )

    def persist(self) -> None:
        save_env_values(
            {
                "AI_PROVIDER": self.ai_provider,
                "AI_BASE_URL": self.api_base_url,
                "GEMINI_API_KEY": self.api_key,
                "GEMINI_MODEL": self.model_name,
                "GEMINI_LIVE_MODEL": self.live_model_name,
                "MONITOR_INDEX": str(self.monitor_index),
                "CAPTURE_MAX_EDGE": str(self.capture_max_edge),
                "CAPTURE_QUALITY": str(self.capture_quality),
                "MAX_STEPS": str(self.max_steps),
                "STEP_DELAY_SECONDS": str(self.step_delay_seconds),
                "ACTION_PAUSE": str(self.action_pause),
                "MOUSE_YIELD_ENABLED": "true" if self.mouse_yield_enabled else "false",
                "REDACT_SENSITIVE_WINDOWS": (
                    "true" if self.redact_sensitive_windows else "false"
                ),
                "SHOW_AI_CURSOR": "true" if self.show_ai_cursor else "false",
                "SHOW_BORDER_GLOW": "true" if self.show_border_glow else "false",
                "SAFETY_MODE": self.safety_mode,
                "VOICE_LANGUAGE": self.voice_language,
                "TTS_ENABLED": "true" if self.tts_enabled else "false",
                "USE_LIVE_VOICE": "true" if self.use_live_voice else "false",
                "HIDE_OVERLAY_FROM_CAPTURE": (
                    "true" if self.hide_overlay_from_capture else "false"
                ),
                "UI_THEME": self.ui_theme,
                "SHOW_IN_MODE": self.show_in_mode,
                "VOICE_PAUSE_SECONDS": str(self.voice_pause_seconds),
                "BAR_POS_X": str(self.bar_pos_x),
                "BAR_POS_Y": str(self.bar_pos_y),
            }
        )
