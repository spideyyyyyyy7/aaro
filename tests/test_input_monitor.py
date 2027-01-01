"""Unit tests for 'Your Mouse Wins' and duplicate-instruction carryover."""

from __future__ import annotations

import unittest

from aaro.input_monitor import has_user_taken_mouse, is_same_instruction


class TestInputMonitor(unittest.TestCase):
    def test_mouse_yield(self) -> None:
        self.assertFalse(has_user_taken_mouse((500, 500), (100, 100), 10.0, 9.0))
        self.assertFalse(has_user_taken_mouse((120, 110), (100, 100), 5.0, 6.0))
        self.assertTrue(has_user_taken_mouse((260, 100), (100, 100), 5.0, 6.0))

    def test_same_instruction_carryover(self) -> None:
        self.assertTrue(is_same_instruction("open notepad and type hello", "open notepad type hello"))
        self.assertFalse(is_same_instruction("close chrome tab", "open notepad type hello"))


if __name__ == "__main__":
    unittest.main()
