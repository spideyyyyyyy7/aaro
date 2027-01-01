"""Unit tests for Aaro AgentBrain."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from unittest.mock import patch

from aaro.brain import (
    AgentBrain,
    _supports_image_input,
    filter_usable_models,
    is_desktop_action_model,
    list_available_models_with_meta,
)


class FakeModels:
    def __init__(self, responses: list[object]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def generate_content(self, **_kwargs):
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)


class FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self.models = FakeModels(responses)


class TestAgentBrain(unittest.TestCase):
    def test_silent_action_batch(self) -> None:
        raw = (
            '```json\n'
            '{"mode":"action","status":"Opening Notepad",'
            '"actions":[{"action":"open_app","target":"notepad"},{"action":"type","text":"hi"}],'
            '"answer":"","done":false}\n```'
        )
        brain = AgentBrain("k", "gemini-3.5-flash-lite", client=FakeClient([raw]))
        batch = brain.plan_batch("open notepad", b"jpg", 1920, 1080)
        self.assertEqual(batch.mode, "action")
        self.assertEqual(batch.answer, "")
        self.assertEqual(len(batch.actions), 2)

    def test_problem_notice_preserved_in_action_mode(self) -> None:
        raw = '{"mode":"action","actions":[],"answer":"Login required.","done":true}'
        brain = AgentBrain("k", "gemini-3.5-flash-lite", client=FakeClient([raw]))
        batch = brain.plan_batch("download", b"jpg", 1920, 1080)
        self.assertEqual(batch.answer, "Login required.")

    def test_answer_mode_for_doubts(self) -> None:
        raw = '{"mode":"answer","answer":"This button saves your file.","actions":[],"done":true}'
        brain = AgentBrain("k", "gemini-3.5-flash-lite", client=FakeClient([raw]))
        batch = brain.plan_batch("what is this?", b"jpg", 1920, 1080)
        self.assertEqual(batch.mode, "answer")
        self.assertTrue(batch.done)

    def test_404_fails_fast(self) -> None:
        client = FakeClient([RuntimeError("404 model not found")])
        brain = AgentBrain("k", "bad-model", max_retries=2, client=client)
        batch = brain.plan_batch("test", b"jpg", 1920, 1080)
        self.assertEqual(client.models.calls, 1)
        self.assertIn("Test & Fetch Models", batch.error)

    def test_filter_gemini_curated_removes_media_and_legacy(self) -> None:
        raw = [
            "gemini-2.5-pro",
            "gemini-2.5-flash",
            "gemini-2.5-flash-image",
            "gemini-3-pro-image",
            "gemini-3.1-flash-image",
            "gemini-3.1-flash-lite-image",
            "gemini-nano-banana-2.1",
            "gemini-nano-banana-3",
            "gemini-omni-flash-preview",
            "gemini-omni-1.2-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.7-flash",
            "gemini-3.8-flash",
            "gemini-4-argon",
            "gemini-4-carbon",
            "gemini-4-hydrogen",
            "gemini-4-neon",
            "gemini-4-live",
            "gemini-embedding-2",
            "lyria-4",
            "deep-research-preview-04-2026",
            "antigravity-preview-latest",
        ]
        kept, hidden = filter_usable_models(raw, provider="gemini", curate=True)
        self.assertEqual(
            kept,
            ["gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-4-neon"],
        )
        self.assertEqual(hidden, len(raw) - 3)

    def test_filter_gemini_fallback_when_only_older_key(self) -> None:
        kept, hidden = filter_usable_models(["gemini-2.0-flash", "gemini-2.0-flash-image"], "gemini")
        self.assertEqual(kept, ["gemini-2.0-flash"])
        self.assertEqual(hidden, 1)

    def test_filter_openai_and_ollama_models(self) -> None:
        oa_kept, _ = filter_usable_models(
            ["gpt-4.1-mini", "gpt-4o", "gpt-image-1", "dall-e-3", "whisper-1", "tts-1", "text-embedding-3-small", "sora"],
            provider="openai",
        )
        self.assertEqual(oa_kept, ["gpt-4.1-mini", "gpt-4o"])
        self.assertTrue(is_desktop_action_model("gpt-4.1-nano", "openai"))

        ol_kept, _ = filter_usable_models(
            ["qwen2.5vl:7b", "gemma3:4b", "nomic-embed-text:latest", "whisper:base"],
            provider="ollama",
        )
        self.assertEqual(ol_kept, ["qwen2.5vl:7b", "gemma3:4b"])

    def test_openrouter_image_input_check(self) -> None:
        self.assertTrue(_supports_image_input({"architecture": {"input_modalities": ["text", "image"]}}))
        self.assertFalse(_supports_image_input({"architecture": {"input_modalities": ["text"]}}))
        self.assertTrue(_supports_image_input({"architecture": {"modality": "text+image->text"}}))
        self.assertFalse(_supports_image_input({"architecture": {"modality": "text->text"}}))
        self.assertTrue(_supports_image_input({}))

    def test_list_available_models_excludes_non_generatecontent(self) -> None:
        fake_models = [
            SimpleNamespace(name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"]),
            SimpleNamespace(name="models/gemini-3-pro-image", supported_actions=["generateContent"]),
            SimpleNamespace(name="models/gemini-4-live", supported_actions=["bidiGenerateContent"]),
            SimpleNamespace(name="models/gemini-embedding-2", supported_actions=["embedContent"]),
            SimpleNamespace(name="models/gemini-4-neon", supported_actions=["generateContent"]),
        ]
        fake_client = SimpleNamespace(models=SimpleNamespace(list=lambda: fake_models))
        with patch("aaro.brain.genai.Client", return_value=fake_client):
            models, hidden, err = list_available_models_with_meta("fake-key", provider="gemini")
        self.assertEqual(err, "")
        self.assertEqual(models, ["gemini-3.5-flash-lite", "gemini-4-neon"])
        self.assertEqual(hidden, 3)


if __name__ == "__main__":
    unittest.main()
