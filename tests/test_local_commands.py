"""Unit tests for zero-token EN + Tamil/Tanglish local commands."""

from __future__ import annotations

import unittest

from aaro.local_commands import parse_local_command


class TestLocalCommands(unittest.TestCase):
    def test_english_open_and_scroll(self) -> None:
        self.assertEqual(parse_local_command("open notepad"), {"action": "open_app", "target": "notepad"})
        self.assertEqual(parse_local_command("scroll down"), {"action": "scroll", "amount": -520})
        self.assertEqual(parse_local_command("scroll up"), {"action": "scroll", "amount": 520})

    def test_tamil_and_tanglish_commands(self) -> None:
        self.assertEqual(parse_local_command("notepad open pannu"), {"action": "open_app", "target": "notepad"})
        self.assertEqual(parse_local_command("நோட்பேட் ஓபன்"), {"action": "open_app", "target": "notepad"})
        self.assertEqual(parse_local_command("keezhe scroll pannu"), {"action": "scroll", "amount": -520})
        self.assertEqual(parse_local_command("மினிமைஸ் பண்ணு"), {"action": "minimize_window"})
        self.assertEqual(
            parse_local_command("இந்த டெர்மினல் அப்ப மினிமிஸ் பண்ணு"),
            {"action": "minimize_window", "title": "terminal"},
        )
        self.assertEqual(
            parse_local_command("anti gravity minimise"),
            {"action": "minimize_window", "title": "anti gravity"},
        )
        self.assertEqual(
            parse_local_command("minimize chrome"),
            {"action": "minimize_window", "title": "chrome"},
        )
        self.assertEqual(parse_local_command("க்ளோஸ்"), {"action": "hotkey", "keys": ["alt", "f4"]})

    def test_numbered_badges_and_click(self) -> None:
        self.assertEqual(parse_local_command("show numbers"), {"action": "show_numbers"})
        self.assertEqual(parse_local_command("click 4"), {"action": "click_number", "number": 4})
        self.assertEqual(parse_local_command("hide numbers"), {"action": "hide_numbers"})

    def test_press_primary_maps_to_ctrl(self) -> None:
        self.assertEqual(parse_local_command("press primary+a"), {"action": "hotkey", "keys": ["ctrl", "a"]})

    def test_unknown_falls_through_to_ai(self) -> None:
        self.assertIsNone(parse_local_command("Summarize this chart and explain entry rules"))


if __name__ == "__main__":
    unittest.main()
