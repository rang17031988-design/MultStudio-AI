"""Synthetic transcripts and offscreen Qt only. No media or external services."""

import copy
import importlib.util
import os
import subprocess
import sys
import unittest

from multstudio import edit, quotes
from multstudio.project import Problem


def interview(lang="ru"):
    cues = []
    words = []
    for i in range(120):
        start = i * 15
        text = (
            [
                f"Ведущий: Что изменилось в выпуске {i+1}?",
                f"Гость: Мы проверили {i+2} микрофона.",
                "Например, записали голос на улице.",
            ]
            if lang == "ru"
            else [
                f"Host: What changed in episode {i+1}?",
                f"Guest: We tested {i+2} microphones.",
                "For example, we recorded voices outside.",
            ]
        )
        for a, b, line in zip((0, 3, 8), (3, 8, 12), text):
            cues.append([start + a, start + b, line])
            tokens = line.split()
            words.extend(
                [
                    start + a + j * (b - a) / len(tokens),
                    start + a + (j + 1) * (b - a) / len(tokens),
                    word,
                ]
                for j, word in enumerate(tokens)
            )
    return dict(
        edit.new(),
        fps=30,
        clips=[
            edit.clip("interview.mp4", duration=1800),
            edit.clip("mic.wav", duration=1800, track=-1),
        ],
        cues=cues,
        words=words,
    )


class Interview(unittest.TestCase):
    def test_30_minutes_to_five(self):
        for lang in ("ru", "en"):
            with self.subTest(lang=lang):
                doc = interview(lang)
                original = copy.deepcopy(doc)
                rows = quotes.choices(doc)
                self.assertEqual(len(rows), 120)
                required = {1, 61, 119}
                ids = quotes.suggest(rows, 30, 300, required, exclude=[0])
                self.assertEqual(len(ids), 25)
                self.assertTrue(required.issubset(ids))
                self.assertNotIn(0, ids)
                result = quotes.assemble(doc, rows, reversed(ids), 300, required)
                self.assertEqual(edit.length(result), 300)
                self.assertEqual(
                    [x[2] for x in result["cues"]],
                    [doc["cues"][i * 3 + j][2] for i in ids for j in range(3)],
                )
                self.assertEqual(
                    [w[2] for w in result["words"]],
                    [w[2] for w in doc["words"] if int(w[0] // 15) in ids],
                )
                for track in (-1, 0):
                    clips = [c for c in result["clips"] if c["track"] == track]
                    self.assertEqual(
                        [c.get("start", 0) for c in clips], [i * 15 for i in ids]
                    )
                    self.assertEqual(
                        [c["at"] for c in clips], [12 * j for j in range(25)]
                    )
                self.assertEqual(doc, original)

    def test_preserve_spoken_tokens_without_timed_speaker_labels(self):
        doc = dict(
            edit.new(),
            fps=30,
            clips=[edit.clip("a.mp4", duration=12)],
            cues=[
                [1, 2, "Host: Why?"],
                [2, 3, "Guest: Testing."],
                [4, 5, "Skip."],
                [10, 11, "Host: Next."],
            ],
            words=[
                [1.1, 1.8, "Why"],
                [2, 2.7, "Testing"],
                [4, 4.2, "Skip"],
                [10, 10.5, "Ne"],
                [10.5, 10.8, "xt"],
            ],
        )
        rows = quotes.choices(doc)
        result = quotes.assemble(doc, rows, [0, 2], 3)
        self.assertEqual(
            result["words"],
            [[0.1, 0.8, "Why"], [1, 1.7, "Testing"], [2, 2.5, "Ne"], [2.5, 2.8, "xt"]],
        )
        self.assertEqual(
            result["cues"][:2], [[0, 1, "Host: Why?"], [1, 2, "Guest: Testing."]]
        )

    def test_reject_submillisecond_overlap_before_and_after_splice(self):
        from unittest.mock import patch

        doc = dict(
            edit.new(),
            fps=30,
            clips=[edit.clip("a.mp4", duration=3)],
            cues=[[0, 1.0054, "One."], [1.0046, 2, "Two."]],
        )
        with self.assertRaisesRegex(Problem, "Overlapping"):
            quotes.choices(doc)
        valid = dict(doc, cues=[[0, 1, "One."], [1, 2, "Two."]])
        rows = quotes.choices(valid)
        with patch("multstudio.transcript.splice", return_value=doc):
            with self.assertRaisesRegex(Problem, "Overlapping"):
                quotes.assemble(valid, rows, [0, 1], 2)

    def test_keep_delayed_reply_together_or_skip_both(self):
        doc = dict(
            edit.new(),
            fps=30,
            clips=[edit.clip("a.mp4", duration=6)],
            cues=[[0, 1, "Why?"], [4, 5, "Because yes."]],
        )
        rows = quotes.choices(doc)
        self.assertEqual([r.text for r in rows], ["Why? Because yes."])
        self.assertEqual(quotes.suggest(rows, 30, 4), ())
        self.assertEqual(quotes.assemble(doc, rows, [0], 5)["cues"], doc["cues"])

    def test_manual_changes_and_undo(self):
        h = edit.History(interview())
        original = copy.deepcopy(h.doc)
        h.variants = [edit.new()]
        rows = quotes.choices(h.doc)
        choice = quotes.assemble(h.doc, rows, [72, 5], 25, [5])
        h.set(choice)
        self.assertEqual(len(h.past), 1)
        self.assertEqual(h.doc["clips"][0]["start"], 75)
        h.undo()
        self.assertEqual(h.doc, original)
        self.assertEqual(h.variants, [edit.new()])
        h.undo(True)
        self.assertEqual(h.doc, choice)

    def test_limits_and_stale_review(self):
        d = interview()
        rows = quotes.choices(d)
        self.assertEqual(quotes.suggest(rows, 30, 11), ())
        for required, excluded in (([0, 1], []), ([1], [1]), ([-1], []), ([True], [])):
            with self.assertRaises(Problem):
                quotes.suggest(rows, 30, 12, required, excluded)
        for chosen, budget, pins in (([], 12, []), ([2], 11, []), ([1], 12, [2])):
            with self.assertRaises(Problem):
                quotes.assemble(d, rows, chosen, budget, pins)
        d["cues"][0][2] = "A new question?"
        with self.assertRaises(Problem):
            quotes.assemble(d, rows, [0], 12)

    def test_no_orphans_or_duplicate_autofill(self):
        d = dict(
            edit.new(),
            clips=[edit.clip("a.mp4", duration=30)],
            cues=[
                [0, 1, "Why did"],
                [1, 3, "it work?"],
                [3, 5, "I used a tripod."],
                [6, 7, "But…"],
                [9, 11, "Nothing changed."],
                [13, 15, "Nothing changed!"],
                [20, 21, "And next?"],
            ],
        )
        rows = quotes.choices(d)
        self.assertEqual(len(rows), 3)
        self.assertEqual(quotes.suggest(rows, d["fps"], 30, required=[2]), (0, 2))
        self.assertEqual(quotes.suggest(rows, d["fps"], 30, required=[1, 2]), (0, 1, 2))
        self.assertEqual(len(quotes.assemble(d, rows, [0], 5)["cues"]), 3)

    def test_frame_budget_and_unsupported_cuts(self):
        d = dict(
            edit.new(),
            fps=24,
            clips=[edit.clip("a.mp4", duration=12)],
            cues=[[0.4, 1.42, "A."], [2.25, 3.291, "B."]],
        )
        rows = quotes.choices(d)
        ids = quotes.suggest(rows, 24, 2)
        self.assertEqual(len(ids), 1)
        d["clips"][0]["reverse"] = True
        with self.assertRaises(Problem):
            quotes.assemble(d, rows, ids, 2)
        d["cues"][1][0] = 1.25
        with self.assertRaises(Problem):
            quotes.choices(d)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "Requires Qt")
    def test_offscreen_review(self):
        run = subprocess.run(
            [sys.executable, __file__, "exercise"],
            env=dict(
                os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1"
            ),
            capture_output=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf8", "replace"))


def exercise():
    from PySide6.QtWidgets import QApplication, QWidget, QDialog
    from PySide6.QtCore import Qt
    from multstudio.quotes_ui import InterviewDialog

    app = QApplication([])
    for language in (0, 1):
        parent = QWidget()
        parent.tr2 = lambda s: s.split("|")[language]
        parent.hist = edit.History(interview("ru" if not language else "en"))
        parent.doc = parent.hist.doc
        changes = []
        parent.changed = lambda: changes.append(1)
        q = InterviewDialog(parent)
        q.show()
        app.processEvents()
        assert len(q.kept) == 25
        assert q.preview.toPlainText().count("\n\n") == 24
        q.grid.topLevelItem(119).setCheckState(1, Qt.Checked)
        q.grid.topLevelItem(119).setCheckState(0, Qt.Unchecked)
        assert 119 in q.kept
        q.limit.setValue(11)
        assert not q.apply_btn.isEnabled()
        q.limit.setValue(12)
        q.suggest()
        assert q.kept == {119}
        assert q.items[119].text in q.preview.toPlainText()
        q.find.setText("120?")
        assert q.grid.topLevelItem(0).isHidden()
        assert not q.grid.topLevelItem(119).isHidden()
        assert ("Обязательно" if not language else "Pinned") in q.status.text()
        q.reject()
        assert not changes and not parent.hist.past
        q = InterviewDialog(parent)
        q.grid.topLevelItem(119).setCheckState(1, Qt.Checked)
        q.suggest()
        q.apply_btn.click()
        assert changes == [1] and edit.length(parent.hist.doc) == 300
        assert parent.hist.doc["cues"][-1][2] == parent.doc["cues"][-1][2]
        parent.hist.undo()
        assert parent.hist.doc == parent.doc

        def checkpoint_error():
            raise OSError("checkpoint unavailable")

        q = InterviewDialog(parent)
        warnings = []
        parent.warn = lambda ex: warnings.append((q.result(), str(ex)))
        parent.changed = checkpoint_error
        q.show()
        q.apply_btn.click()
        assert warnings == [
            (int(QDialog.DialogCode.Accepted), "checkpoint unavailable")
        ]
        assert not q.isVisible() and q.result() == QDialog.DialogCode.Accepted
        assert edit.length(parent.hist.doc) == 300
        parent.hist.undo()
        assert parent.hist.doc == parent.doc


if __name__ == "__main__":
    if sys.argv[1:] == ["exercise"]:
        exercise()
    else:
        unittest.main()
