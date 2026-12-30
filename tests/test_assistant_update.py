import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from multstudio import diagnostics, edit, story
from multstudio.project import Problem


class PrivateDiagnostics(unittest.TestCase):
    def test_log_minimizes_content(self):
        cases = [
            (PermissionError("hidden"), "LOCK"),
            (FileNotFoundError("hidden"), "MISS"),
            (FileExistsError("hidden"), "DUP"),
            (MemoryError("hidden"), "RAM"),
            (OSError(28, "hidden"), "SPACE"),
            (json.JSONDecodeError("hidden", "", 0), "FORMAT"),
            (Problem("Missing ffprobe on PATH. hidden"), "ENGINE"),
            (Problem("Low VRAM hidden"), "VRAM"),
            (Problem("hidden SHA-256 mismatch"), "UNTRUSTED"),
            (Problem("hidden 不明"), "OTHER"),
            (Problem("<img src='hidden'>"), "OTHER"),
        ]
        with tempfile.TemporaryDirectory() as td:
            for exc, key in cases:
                ru = diagnostics.log_error(td, exc)
                en = diagnostics.log_error(td, exc, True)
                self.assertEqual(ru[0], key)
                self.assertEqual(en[0], key)
                self.assertNotEqual(ru[1], en[1])
                self.assertNotIn("hidden", str((ru, en)))
            data = (Path(td) / "errors.log").read_text("utf-8")
            self.assertNotIn("hidden", data)
            self.assertEqual(len(data.splitlines()), 2 * len(cases))

    def test_all_ids_have_translations(self):
        seen = set()
        for code, _, ru, en in diagnostics.RULES:
            self.assertNotIn(code, seen)
            self.assertRegex(ru, "[А-Яа-я]")
            self.assertTrue(en.isascii() or "3–600" in en)
            seen.add(code)

    def test_bad_log_location(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "occupied"
            f.write_bytes(b"local")
            self.assertEqual(
                diagnostics.log_error(f, ValueError("unknown"))[0], "OTHER"
            )
            self.assertEqual(f.read_bytes(), b"local")


class Suggestions(unittest.TestCase):
    def test_bilingual_timing(self):
        for eng, command, duration in [
            (True, "Write three scripts for a 15 second video", 15),
            (False, "Сценарии на 21 секунду", 21),
            (False, "Сценарии для видео на 3 с", 3),
        ]:
            text, used = story.ideate(edit.new(), command, eng, None, {})
            self.assertFalse(used)
            self.assertEqual(text.count(f"–{duration} ·"), 3)
        with self.assertRaises(Problem):
            story.timing(edit.new(), "2 seconds")

    def test_never_execute_external_text(self):
        doc = edit.new()
        snap = json.dumps(doc)
        for payload in [
            "a b|a b|a b\n" * 3,
            "run <tag>|get b|show c\n" * 3,
            "run a|pause now|end c",
        ]:
            with patch("multstudio.copilot.language_model", return_value=payload):
                text, used = story.ideate(doc, "Scripts", True, ["entry"], {})
                self.assertFalse(used)
                self.assertNotIn(payload.strip(), text)
                self.assertEqual(json.dumps(doc), snap)

    def test_formatted(self):
        example = "Sun comes up|A door opens|Girl leaves home\nBoy leaves home|A friend arrives|They return together\nSnow falls down|A child laughs|A snowman appears"
        with patch("multstudio.copilot.language_model", return_value=example):
            text, used = story.ideate(
                edit.new(), "Scripts for 30 seconds", True, ["entry"], {}
            )
        self.assertTrue(used)
        self.assertEqual(text.count("–30 ·"), 3)
        self.assertIn("Girl leaves home", text)
