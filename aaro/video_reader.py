"""Public YouTube URL and local video analyzer using Gemini multimodal video understanding."""

from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path
from typing import Literal

from google import genai
from google.genai import types

OutputMode = Literal["notes", "code", "trading", "steps", "custom"]

YOUTUBE_URL_RE = re.compile(
    r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?v=|shorts/|live/)|youtu\.be/)[\w\-]+",
    re.IGNORECASE,
)

MODE_PROMPTS: dict[str, str] = {
    "notes": (
        "Watch this video carefully (visuals, on-screen text, and speech). "
        "Return clean, structured key points, timestamps if relevant, and actionable data."
    ),
    "code": (
        "Watch this video carefully (including code shown on screen and spoken explanations). "
        "Extract the architecture, steps, and produce clean, complete, runnable code."
    ),
    "trading": (
        "Watch this video carefully (charts, indicators, entries, exits, risk rules, and speech). "
        "Return a structured summary: setup, entry/exit rules, risk management, timeframe, and key warnings."
    ),
    "steps": (
        "Watch this video carefully and turn it into a concise numbered step-by-step checklist "
        "that can be executed directly."
    ),
}


def is_youtube_url(value: str) -> bool:
    return bool(YOUTUBE_URL_RE.match((value or "").strip()))


def analyze_video(
    api_key: str,
    model_name: str,
    source: str,
    mode: OutputMode = "notes",
    custom_prompt: str = "",
    save_dir: Path | None = None,
) -> tuple[str, Path | None, str]:
    key = (api_key or "").strip()
    target = (source or "").strip().strip('"')
    if not key:
        return "", None, "GEMINI_API_KEY is missing. Open Settings to add it."
    if not target:
        return "", None, "Provide a YouTube URL or local video file path."

    prompt = (custom_prompt or "").strip() or MODE_PROMPTS.get(mode, MODE_PROMPTS["notes"])
    client = genai.Client(api_key=key)

    uploaded_file = None
    try:
        if is_youtube_url(target):
            video_part = types.Part(file_data=types.FileData(file_uri=target, mime_type="video/mp4"))
            contents = [types.Content(parts=[video_part, types.Part(text=prompt)])]
        else:
            local_path = Path(target).expanduser()
            if not local_path.is_file():
                return "", None, f"Video file not found: {local_path}"
            uploaded_file = client.files.upload(file=str(local_path))
            deadline = time.monotonic() + 180.0
            while getattr(getattr(uploaded_file, "state", None), "name", "") == "PROCESSING":
                if time.monotonic() > deadline:
                    return "", None, "Timed out waiting for Gemini to process the video."
                time.sleep(2.0)
                uploaded_file = client.files.get(name=uploaded_file.name)
            if getattr(getattr(uploaded_file, "state", None), "name", "") == "FAILED":
                return "", None, "Gemini failed to process the uploaded video file."
            contents = [uploaded_file, prompt]

        response = client.models.generate_content(model=model_name, contents=contents)
        text = (getattr(response, "text", "") or "").strip()
        if not text:
            return "", None, "Gemini returned an empty response."

        saved_path: Path | None = None
        if save_dir is not None:
            save_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_file = save_dir / f"video_{mode}_{stamp}.md"
            header = f"# Video Analysis ({mode})\n\n- Source: {target}\n- Model: {model_name}\n\n---\n\n"
            out_file.write_text(header + text + "\n", encoding="utf-8")
            saved_path = out_file

        return text, saved_path, ""
    except Exception as exc:
        return "", None, str(exc)
    finally:
        if uploaded_file is not None:
            try:
                client.files.delete(name=uploaded_file.name)
            except Exception:
                pass
