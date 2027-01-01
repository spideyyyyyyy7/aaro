"""Unit tests for ScreenRegion coordinate conversion."""

from __future__ import annotations

import unittest

from aaro.models import ScreenRegion


class TestScreenRegion(unittest.TestCase):
    def test_primary_and_secondary_mapping(self) -> None:
        primary = ScreenRegion(0, 0, 1920, 1080)
        self.assertEqual(primary.to_real_xy(0, 0), (0, 0))
        self.assertEqual(primary.to_real_xy(1000, 1000), (1919, 1079))

        secondary = ScreenRegion(1920, -100, 1280, 720)
        self.assertEqual(secondary.to_real_xy(-10, 0), (1920, -100))
        self.assertEqual(secondary.to_real_xy(1200, 1000), (3199, 619))

    def test_rect_px(self) -> None:
        reg = ScreenRegion(0, 0, 1001, 1001)
        self.assertEqual(reg.to_rect_px(400, 500, 100, 200), (100, 200, 300, 300))


if __name__ == "__main__":
    unittest.main()
