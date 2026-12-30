"""Resume the same interrupted translation in memory; no racy persistence."""

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from multstudio import edit, dub, diagnostics
from multstudio.output import Cancelled


class Resume(unittest.TestCase):
    def setUp(self):
        self.doc = dict(
            edit.new(),
            clips=[edit.clip("talk.mp4", duration=6)],
            cues=[
                [i, i + 1, t]
                for i, t in enumerate(("One", "Two", "…", "Three", "Four", "Five"))
            ],
        )
        self.draft = dub.Draft()
        p = patch(
            "multstudio.copilot.choose_model",
            return_value=("exe", "model", "sha", "trusted"),
        )
        self.choose = p.start()
        self.addCleanup(p.stop)

    def test_only_numbers_and_punctuation_need_no_model(self):
        doc = dict(self.doc, cues=[[1, 2, "…"], [2, 3, "12:45"]])
        self.choose.side_effect = AssertionError("unnecessary model lookup")
        progress = []
        rows = dub.translate(doc, {}, "en", notify=progress.append, draft=self.draft)
        self.assertEqual(rows, doc["cues"])
        self.assertEqual(progress, [1.0])
        rows[0][2] = "!"
        self.assertEqual(doc["cues"][0][2], "…")

    def test_bad_reply_then_edit_one_line(self):
        untouched = copy.deepcopy(self.doc)
        replies = ["Один", "Два", "Три", ""]
        with patch("multstudio.copilot.language_model", side_effect=replies) as model:
            with self.assertRaises(dub.TranslationStop) as err:
                dub.translate(self.doc, {}, "ru", draft=self.draft)
            self.assertEqual(err.exception.line, 5)
            self.assertEqual(model.call_count, 4)
        self.assertEqual(self.doc, untouched)
        with tempfile.TemporaryDirectory() as name:
            for en in (0, 1):
                code, text = diagnostics.log_error(name, err.exception, en)
                self.assertIn("5/6", text)
                self.assertEqual(code, "TRANSLATION")
            self.assertNotIn("Four", (Path(name) / "errors.log").read_text("utf8"))
        self.doc["cues"][4][2] = "Four corrected"
        progress = []
        with patch(
            "multstudio.copilot.language_model", side_effect=["Четыре", "Пять"]
        ) as model:
            result = dub.translate(
                self.doc, {}, "ru", notify=progress.append, draft=self.draft
            )
            self.assertEqual(
                [x.args[2] for x in model.call_args_list],
                ['"Four corrected"', '"Five"'],
            )
            self.assertEqual(
                [s[2] for s in result], ["Один", "Два", "…", "Три", "Четыре", "Пять"]
            )
            self.assertEqual(
                [s[:2] for s in result], [s[:2] for s in untouched["cues"]]
            )
            self.assertEqual(progress, [i / 6 for i in range(1, 7)])

    def test_cancel_save_and_invalidate(self):
        with patch(
            "multstudio.copilot.language_model",
            side_effect=["Один", Cancelled("Stopped")],
        ):
            with self.assertRaises(Cancelled):
                dub.translate(self.doc, {}, "ru", draft=self.draft)
        self.assertEqual(len(self.draft.done), 1)
        with patch("multstudio.copilot.language_model", return_value="новый") as model:
            dub.translate(self.doc, {}, "ru", draft=self.draft)
            self.assertEqual(model.call_count, 4)
            self.choose.return_value = ("exe", "model", "new", "trusted")
            dub.translate(self.doc, {}, "ru", draft=self.draft)
            self.assertEqual(model.call_count, 9)
            dub.translate(self.doc, {}, "en", draft=self.draft)
            self.assertEqual(model.call_count, 14)
            self.doc["cues"][0][0] = 0.25
            dub.translate(self.doc, {}, "en", draft=self.draft)
            self.assertEqual(model.call_count, 15)
            self.draft.clear()
            self.assertEqual(self.draft.done, {})
