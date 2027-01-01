"""Unit tests for YouTube URL detection and video_reader validation."""

from __future__ import annotations

import unittest

from aaro.video_reader import analyze_video, is_youtube_url


class TestVideoReader(unittest.TestCase):
    def test_youtube_detection(self) -> None:
        self.assertTrue(is_youtube_url("https://www.youtube.com/watch?v=9hE5-98ZeCg"))
        self.assertTrue(is_youtube_url("https://youtu.be/abc123XYZ"))
        self.assertFalse(is_youtube_url("open notepad"))

    def test_missing_key_and_file(self) -> None:
        self.assertIn("GEMINI_API_KEY", analyze_video("", "gemini-3.5-flash-lite", "https://youtu.be/abc")[2])
        self.assertIn("not found", analyze_video("k", "gemini-3.5-flash-lite", "C:\\missing_file_xyz.mp4")[2].lower())


if __name__ == "__main__":
    unittest.main()
