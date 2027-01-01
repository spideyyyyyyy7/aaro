"""Fast multi-action Gemini Vision planner with screen-diff reflection (Agent-S / UI-TARS inspired)."""

from __future__ import annotations

import base64
import json
import re
import sys
import time
import urllib.error
import urllib.request
from typing import Any

from google import genai
from google.genai import types

from aaro.config import PROVIDER_DEFAULT_MODELS, PROVIDER_DEFAULT_URLS
from aaro.models import PlanBatch

# Non-desktop-action model families that cannot perform screenshot -> JSON UI control
# (image/video/music/TTS generation, live bidi audio, embeddings, moderation, research previews).
_INCOMPATIBLE_MODEL_RE = re.compile(
    r"(?:"
    r"nano[-_]?banana|banana|imagen|dall[-_]?e|gpt[-_]?image|flux|sdxl|stable[-_]?diffusion|"
    r"midjourney|ideogram|recraft|seedream|kontext|inpaint|upscale|"
    r"omni|veo|sora|kling|runway|luma|pika|genie|hailuo|minimax[-_]?video|"
    r"lyria|whisper|chirp|native[-_]?audio|deep[-_]?research|antigravity[-_]?preview|"
    r"computer[-_]?use|nomic[-_]?embed|text[-_]?embedding|bge[-_]"
    r")|"
    r"(?:^|[-_/.:])(?:"
    r"image|video|tts|audio|music|speech|transcribe|transcription|"
    r"live|realtime|duplex|voice|vox|dialog|"
    r"embed|embedding|rerank|moderation|aqa|robotics|learnlm|"
    r"davinci|babbage|curie|ada|instruct|wan"
    r")(?:$|[-_/.:\d])",
    re.IGNORECASE,
)

# Curated, concise per-provider shortlists (like OpenSky) intersected with what the API key supports.
CURATED_ACTION_MODELS: dict[str, list[str]] = {
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-4-hydrogen",
        "gemini-4-neon",
    ],
    "openai": [
        "gpt-4.1-mini",
        "gpt-4.1",
        "gpt-4o-mini",
        "gpt-4o",
    ],
    "openrouter": [
        "google/gemini-2.5-flash",
        "google/gemini-3.6-flash",
        "openai/gpt-4.1-mini",
        "openai/gpt-4o-mini",
        "anthropic/claude-sonnet-4",
        "qwen/qwen2.5-vl-72b-instruct",
    ],
    "anthropic": [
        "claude-sonnet-4-20250514",
        "claude-3-5-haiku-20241022",
    ],
    "deepseek": [
        "deepseek-chat",
    ],
    "ollama": [
        "qwen2.5vl:3b",
        "qwen2.5vl:7b",
        "llava:7b",
        "gemma3:4b",
    ],
}

_LEGACY_GEMINI_RE = re.compile(r"^gemini-(?:1\.0|1\.5|2\.0|2\.5)-", re.IGNORECASE)
_VISION_HINT_RE = re.compile(r"(?:vl|llava|gemma3|gemma-3|gemma-4|pixtral|minicpm|vision|gpt-4o|gpt-4\.1|claude|gemini)", re.IGNORECASE)

SYSTEM_INSTRUCTION = """
You are Aaro, a fast, silent Windows desktop AI agent. Understand English, Tamil, and Tanglish fluently.
Each turn you receive a screenshot (normalized coords 0..1000: 0,0 top-left, 1000,1000 bottom-right), active window title, open windows, optional Win32 UI control bounds (`ui_elements`), recent history, optional steering note, and the user's input.

BEHAVIOR RULES (NO TOKEN WASTE):
1. For an ACTION/TASK ("open notepad", "click save", "minimize window", "notepad open pannu", etc.):
   - Set `"mode": "action"`.
   - Leave `"answer": ""`. Do NOT chat, narrate, or say "Done!".
   - ONLY put a concise 1-sentence note in `"answer"` if there is a PROBLEM, missing item, permission/login blocker, or important notice the user must know.
   - Return 1 to 5 deterministic sequential actions in `actions`.
   - When finished cleanly, set `"done": true` with `"answer": ""`.
2. ONLY for a QUESTION or DOUBT ("what is this error?", "how to fix?", "ithu enna button?"):
   - Set `"mode": "answer"`.
   - Put a concise direct text reply in `"answer"`.
   - Optionally include a `highlight` action to point at the element on screen, then set `"done": true`.
3. Batch predictable steps (`open_app` -> `wait` -> `type`), but stop right after opening/navigating to an unknown screen.
4. Use `use_clipboard: true` for Tamil, Unicode, emojis, or multi-word text.
5. Prefer deterministic tools (`open_app`, `focus_window`, `minimize_window`, `maximize_window`, `hotkey`, `run_shell`, `read_file`, `write_file`) over slow menu clicking.
6. If blocked by login/2FA/CAPTCHA/payment or ambiguity, emit `ask_user`.
7. If `screen_changed_since_last_turn` is false after clicking, reflect and try a different approach rather than repeating blindly.

Respond with ONLY a raw JSON object:
{
  "mode": "action",
  "status": "2-4 words",
  "actions": [ ... ],
  "answer": "",
  "done": false
}

Allowed action objects:
- {"action": "click", "x": 500, "y": 500, "button": "left", "double": false, "label": "optional"}
- {"action": "move", "x": 500, "y": 500}
- {"action": "drag", "start_x": 200, "start_y": 200, "end_x": 600, "end_y": 600, "button": "left"}
- {"action": "type", "text": "...", "press_enter": false, "use_clipboard": true, "clear_first": false}
- {"action": "press", "key": "enter", "presses": 1}
- {"action": "hotkey", "keys": ["ctrl", "l"]}
- {"action": "scroll", "amount": -500, "x": 500, "y": 500}
- {"action": "open_app", "target": "notepad"}
- {"action": "focus_window", "title": "Notepad"}
- {"action": "minimize_window"}
- {"action": "maximize_window"}
- {"action": "screenshot"}
- {"action": "run_shell", "command": "Get-Process | Select-Object -First 5"}
- {"action": "read_file", "path": "C:\\path\\file.txt"}
- {"action": "write_file", "path": "C:\\path\\file.txt", "content": "...", "append": false}
- {"action": "highlight", "x1": 100, "y1": 100, "x2": 300, "y2": 180, "label": "Here", "duration_ms": 2800}
- {"action": "wait", "seconds": 0.5}
- {"action": "ask_user", "question": "Short question?"}
"""

VALID_ACTIONS = {
    "click",
    "move",
    "drag",
    "type",
    "press",
    "hotkey",
    "scroll",
    "open_app",
    "focus_window",
    "minimize_window",
    "maximize_window",
    "screenshot",
    "run_shell",
    "read_file",
    "write_file",
    "highlight",
    "wait",
    "ask_user",
}


def is_desktop_action_model(model_id: str, provider: str = "gemini") -> bool:
    """Return True if model_id is suitable for screenshot -> JSON desktop control."""
    mid = (model_id or "").strip().lower()
    if not mid:
        return False
    prov = (provider or "gemini").strip().lower()
    if prov == "gemini" and not mid.startswith("gemini"):
        return False
    if _INCOMPATIBLE_MODEL_RE.search(mid):
        return False
    return True


def filter_usable_models(
    raw_models: list[str],
    provider: str = "gemini",
    curate: bool = True,
    max_fallback: int = 8,
) -> tuple[list[str], int]:
    """Filter raw API model IDs to usable desktop-action models, returning (kept, hidden_count)."""
    prov = (provider or "gemini").strip().lower()
    seen: list[str] = []
    for m in raw_models:
        clean = str(m or "").replace("models/", "").strip()
        if clean and clean not in seen:
            seen.append(clean)

    usable = [m for m in seen if is_desktop_action_model(m, prov)]

    # Prefer newer Gemini generations when available so the list stays uncluttered.
    if prov == "gemini":
        newer = [m for m in usable if not _LEGACY_GEMINI_RE.match(m)]
        if newer:
            usable = newer

    if curate:
        curated = CURATED_ACTION_MODELS.get(prov, [])
        if curated:
            usable_map = {m.lower(): m for m in usable}
            picked = [usable_map[c.lower()] for c in curated if c.lower() in usable_map]
            if picked:
                return picked, max(0, len(seen) - len(picked))

    if prov == "ollama":
        usable.sort(key=lambda m: (0 if _VISION_HINT_RE.search(m) else 1, m.lower()))
    elif prov == "gemini":
        def _rank(m: str) -> tuple[int, str]:
            ml = m.lower()
            if "3.6-flash" in ml:
                return (0, m)
            if "flash-lite" in ml:
                return (1, m)
            if "flash" in ml:
                return (2, m)
            if "neon" in ml or "hydrogen" in ml:
                return (3, m)
            return (4, m)
        usable.sort(key=_rank)
    else:
        usable.sort(key=lambda m: (0 if _VISION_HINT_RE.search(m) else 1, m.lower()))

    result = usable[:max_fallback] if curate and len(usable) > max_fallback else usable
    return result, max(0, len(seen) - len(result))


def _supports_image_input(model_obj: dict[str, Any]) -> bool:
    """For OpenRouter / rich /models payloads, skip models explicitly marked text-only."""
    arch = model_obj.get("architecture")
    if not isinstance(arch, dict):
        return True
    inputs = arch.get("input_modalities")
    if isinstance(inputs, list) and inputs:
        return "image" in [str(x).lower() for x in inputs]
    modality = str(arch.get("modality") or "").lower()
    if "->" in modality:
        inp = modality.split("->", 1)[0]
        return "image" in inp
    return True


def list_available_models_with_meta(
    api_key: str,
    provider: str = "gemini",
    base_url: str = "",
) -> tuple[list[str], int, str]:
    prov = (provider or "gemini").strip().lower()
    key = (api_key or "").strip()

    if prov == "anthropic":
        if not key:
            return [], 0, "API key is empty."
        try:
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                },
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            raw_ids = [str(m.get("id", "")) for m in (data.get("data") or []) if m.get("id")]
            kept, hidden = filter_usable_models(raw_ids, "anthropic", curate=True)
            return (kept or list(PROVIDER_DEFAULT_MODELS["anthropic"])), hidden, ""
        except Exception as exc:
            return [], 0, str(exc)

    if prov != "gemini":
        url_root = (base_url or PROVIDER_DEFAULT_URLS.get(prov, "")).rstrip("/")
        if not url_root:
            return [], 0, "Base URL is required."
        if prov != "ollama" and not key:
            return [], 0, "API key is empty."
        try:
            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            req = urllib.request.Request(f"{url_root}/models", headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            items = data.get("data") or []
            raw_all = [str(m.get("id", "")) for m in items if isinstance(m, dict) and m.get("id")]
            vision_ok = [
                str(m.get("id", ""))
                for m in items
                if isinstance(m, dict) and m.get("id") and _supports_image_input(m)
            ]
            kept, _ = filter_usable_models(vision_ok, prov, curate=True)
            hidden = max(0, len(raw_all) - len(kept))
            if not kept:
                return list(PROVIDER_DEFAULT_MODELS.get(prov, [])), hidden, ""
            return kept, hidden, ""
        except Exception as exc:
            return [], 0, str(exc)

    if not key:
        return [], 0, "API key is empty."
    try:
        client = genai.Client(api_key=key)
        all_names: list[str] = []
        gen_names: list[str] = []
        for model in client.models.list():
            name = getattr(model, "name", "") or ""
            short = name.replace("models/", "").strip()
            if not short:
                continue
            if short not in all_names:
                all_names.append(short)
            supported = getattr(model, "supported_actions", None) or getattr(
                model, "supported_generation_methods", None
            )
            if supported:
                joined = " ".join(str(x).lower() for x in supported)
                if "generatecontent" not in joined:
                    continue
            if short not in gen_names:
                gen_names.append(short)

        kept, _ = filter_usable_models(gen_names, "gemini", curate=True)
        hidden = max(0, len(all_names) - len(kept))
        return kept, hidden, ""
    except Exception as exc:
        return [], 0, str(exc)


def list_available_models(
    api_key: str,
    provider: str = "gemini",
    base_url: str = "",
) -> tuple[list[str], str]:
    models, _hidden, err = list_available_models_with_meta(api_key, provider=provider, base_url=base_url)
    return models, err


class AgentBrain:
    def __init__(
        self,
        api_key: str,
        model_name: str,
        provider: str = "gemini",
        base_url: str = "",
        max_retries: int = 1,
        client: Any | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model_name = (model_name or "").strip()
        self.provider = (provider or "gemini").strip().lower()
        self.base_url = (base_url or "").strip()
        self.max_retries = max(0, int(max_retries))
        self.client = client
        self.history: list[dict[str, Any]] = []
        self._recent_sigs: list[str] = []

    def configure(
        self,
        api_key: str,
        model_name: str,
        provider: str = "gemini",
        base_url: str = "",
    ) -> None:
        new_key = (api_key or "").strip()
        new_model = (model_name or "").strip()
        new_prov = (provider or "gemini").strip().lower()
        new_url = (base_url or "").strip()
        if new_key != self.api_key or new_prov != self.provider:
            self.api_key = new_key
            self.provider = new_prov
            self.client = None
        self.base_url = new_url
        if new_model:
            self.model_name = new_model

    def _call_openai_compat(self, screenshot_jpeg_bytes: bytes, payload_text: str) -> str:
        url_root = (self.base_url or PROVIDER_DEFAULT_URLS.get(self.provider, "")).rstrip("/")
        if not url_root:
            raise ValueError(f"Base URL missing for provider '{self.provider}'.")
        if self.provider != "ollama" and not self.api_key:
            raise ValueError(f"API key missing for provider '{self.provider}'.")
        b64 = base64.b64encode(screenshot_jpeg_bytes).decode("ascii")
        body = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTION},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": payload_text},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                },
            ],
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(
            f"{url_root}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return str((((data.get("choices") or [{}])[0]).get("message") or {}).get("content", ""))

    def _call_anthropic(self, screenshot_jpeg_bytes: bytes, payload_text: str) -> str:
        if not self.api_key:
            raise ValueError("API key missing for Anthropic.")
        b64 = base64.b64encode(screenshot_jpeg_bytes).decode("ascii")
        body = {
            "model": self.model_name,
            "max_tokens": 1024,
            "system": SYSTEM_INSTRUCTION,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                        {"type": "text", "text": payload_text},
                    ],
                }
            ],
        }
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        parts = data.get("content") or []
        return "".join(str(p.get("text", "")) for p in parts if p.get("type") == "text")

    def _ensure_client(self) -> Any:
        if self.client is not None:
            return self.client
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is missing. Open Settings to add it.")
        try:
            self.client = genai.Client(
                api_key=self.api_key,
                http_options={"timeout": 20000},
            )
        except TypeError:
            self.client = genai.Client(api_key=self.api_key)
        return self.client

    def reset(self) -> None:
        self.history = []
        self._recent_sigs = []

    @staticmethod
    def _parse_json(raw_text: str | None) -> dict[str, Any]:
        text = (raw_text or "").strip()
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                return obj
            raise ValueError("Response JSON is not an object.")
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if not match:
                raise
            obj = json.loads(match.group(0))
            if not isinstance(obj, dict):
                raise ValueError("Extracted JSON is not an object.")
            return obj

    @staticmethod
    def _normalize_batch(data: dict[str, Any], latency_ms: int, model_used: str) -> PlanBatch:
        mode = str(data.get("mode", "action") or "action").strip().lower()
        if mode not in {"action", "answer"}:
            mode = "action"
        answer = str(data.get("answer", "") or "").strip()
        done = bool(data.get("done", False))
        actions: list[dict[str, Any]] = []

        raw_actions = data.get("actions")
        if isinstance(raw_actions, list):
            for item in raw_actions[:5]:
                if not isinstance(item, dict):
                    continue
                act = str(item.get("action", "")).strip().lower()
                if act == "done":
                    done = True
                    continue
                if act in VALID_ACTIONS:
                    clean = dict(item)
                    clean["action"] = act
                    actions.append(clean)
        elif "action" in data:
            act = str(data.get("action", "")).strip().lower()
            if act == "done":
                done = True
            elif act in VALID_ACTIONS:
                clean = dict(data)
                clean["action"] = act
                actions.append(clean)

        if mode == "answer" and answer:
            done = True

        if not actions and not done and not answer:
            raise ValueError("Model returned no valid actions, no answer, and did not mark done.")

        return PlanBatch(
            mode=mode,
            status=str(data.get("status", "") or ""),
            actions=actions,
            done=done,
            answer=answer,
            latency_ms=latency_ms,
            model_used=model_used,
        )

    @staticmethod
    def _sig(action: dict[str, Any]) -> str:
        fields = {
            k: action.get(k)
            for k in ("action", "x", "y", "text", "key", "keys", "command", "target", "title", "path")
            if k in action
        }
        return json.dumps(fields, sort_keys=True, ensure_ascii=False)

    def _stuck_warning(self) -> str:
        if len(self._recent_sigs) >= 2 and self._recent_sigs[-1] == self._recent_sigs[-2]:
            return (
                "STUCK WARNING: The last two actions were identical. "
                "Switch strategy (hotkey, focus_window, run_shell, scroll, or ask_user)."
            )
        return ""

    def plan_batch(
        self,
        goal: str,
        screenshot_jpeg_bytes: bytes,
        screen_w: int,
        screen_h: int,
        active_window: str = "",
        visible_windows: list[str] | None = None,
        ui_elements: list[dict[str, Any]] | None = None,
        running_apps: str = "",
        last_observation: str = "",
        steering_note: str = "",
        screen_changed: bool = True,
    ) -> PlanBatch:
        compact_ui = [
            {k: el[k] for k in ("id", "type", "label", "x", "y") if k in el}
            for el in (ui_elements or [])[:20]
        ]

        payload = {
            "goal": goal,
            "resolution": {"w": screen_w, "h": screen_h},
            "active_window": active_window,
            "visible_windows": visible_windows or [],
            "ui_elements": compact_ui,
            "running_apps": running_apps,
            "screen_changed_since_last_turn": screen_changed,
            "last_observation": last_observation,
            "user_steering_note": steering_note,
            "stuck_warning": self._stuck_warning(),
            "recent_history": self.history[-8:],
        }

        payload_text = json.dumps(payload, ensure_ascii=False)
        client = None
        if self.provider == "gemini":
            try:
                client = self._ensure_client()
            except Exception as exc:
                return PlanBatch(error=str(exc), model_used=self.model_name)

        contents = [
            types.Part.from_bytes(data=screenshot_jpeg_bytes, mime_type="image/jpeg"),
            payload_text,
        ]

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            print(f"[Aaro API] calling {self.provider}/{self.model_name} (attempt {attempt + 1})…", file=sys.stderr, flush=True)
            try:
                if self.provider == "gemini":
                    response = client.models.generate_content(
                        model=self.model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_INSTRUCTION,
                            response_mime_type="application/json",
                            temperature=0.1,
                        ),
                    )
                    raw_txt = getattr(response, "text", "") or ""
                elif self.provider == "anthropic":
                    raw_txt = self._call_anthropic(screenshot_jpeg_bytes, payload_text)
                else:
                    raw_txt = self._call_openai_compat(screenshot_jpeg_bytes, payload_text)
                latency_ms = int((time.perf_counter() - t0) * 1000)
                print(f"[Aaro API] reply in {latency_ms}ms ({len(raw_txt)} chars)", file=sys.stderr, flush=True)
                parsed = self._parse_json(raw_txt)
                return self._normalize_batch(parsed, latency_ms, self.model_name)
            except Exception as exc:
                last_err = exc
                print(f"[Aaro API ERROR] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
                err_low = str(exc).lower()
                if "404" in err_low or "not found" in err_low or "api key" in err_low or "401" in err_low:
                    break
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2**attempt))

        msg = str(last_err)
        if "404" in msg.lower() or "not found" in msg.lower():
            msg = (
                f"Model '{self.model_name}' was not found for your API key. "
                "Open Settings and click 'Test & Fetch Models'."
            )
        return PlanBatch(error=msg, model_used=self.model_name)

    def record_step(self, step: int, action: dict[str, Any], result: str) -> None:
        self._recent_sigs.append(self._sig(action))
        self.history.append({"step": step, "action": action.get("action"), "result": str(result)[:300]})
