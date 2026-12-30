"""Manual cue timing, recovery from missing marks and non-destructive history."""

import copy
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from multstudio import edit, speech, transcript, word_timing
from multstudio.project import Problem


def project():
    return dict(
        edit.new(),
        clips=[edit.clip("source.mp4", 0, 5)],
        cues=[[0, 1, "Yes."], [1, 3, "Привет,\nмир!"], [3.5, 4, "Thanks."]],
        words=[[0.1, 0.7, "Yes"], [1.2, 2.2, "привет"], [3.55, 3.8, "Thanks"]],
    )


def exercise():
    from unittest.mock import patch
    from multstudio.studio import Editor, QApplication
    from multstudio.word_dialog import WordDialog, edit_word_times
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    app = QApplication([])
    with tempfile.TemporaryDirectory() as work:
        os.environ["MS_HOME"] = str(Path(work) / "profile")
        ui = Editor()
        ui.hist = edit.History(project())
        ui.put(1)
        ui.eng = True

        def enter(dialog):
            assert dialog.cue.currentData() == 1
            assert dialog.windowTitle() == "Word timing"
            assert not dialog.grid.item(0, 0).flags() & Qt.ItemIsEditable
            dialog.grid.item(0, 1).setText("1,15")
            assert not dialog.cue.isEnabled()
            dialog.accept()
            assert dialog.note.text() == "Enter seconds in the selected cell."
            dialog.grid.item(0, 2).setText("2.0")
            dialog.grid.item(1, 1).setText("1.8")
            dialog.grid.item(1, 2).setText("3.2")
            dialog.accept()
            assert "overlap" in dialog.note.text()
            assert not ui.hist.past
            dialog.reset()
            assert dialog.cue.isEnabled()
            ui.put(1.15)
            dialog.mark(1)
            ui.put(1.8)
            dialog.mark(2)
            assert dialog.grid.currentRow() == 1
            dialog.grid.item(1, 1).setText("1,85")
            dialog.grid.item(1, 2).setText("3,2")
            dialog.karaoke.setChecked(True)
            dialog.accept()
            return dialog.result()

        with patch.object(WordDialog, "exec", enter):
            edit_word_times(ui)
        assert ui.dirty and len(ui.hist.past) == 1
        assert ui.doc["cues"][1] == [1.15, 3.2, "Привет,\nмир!"]
        assert ui.doc["style"] == "karaoke"
        ui.undo()
        assert ui.doc == project()
        ui.eng = False
        ui.view = "@"

        def cancel(dialog):
            assert dialog.windowTitle() == "Тайминг слов"
            dialog.show()
            app.processEvents()
            dialog.seek()
            assert ui.tracks.playhead == 1
            ui.deck.changed.emit(1333)
            QTest.keyClick(dialog, Qt.Key_F6)
            ui.deck.changed.emit(1699)
            QTest.keyClick(dialog, Qt.Key_F7)
            assert dialog.grid.item(0, 1).text() == "1.333"
            assert dialog.grid.item(0, 2).text() == "1.699"
            dialog.reject()
            return dialog.result()

        with patch.object(WordDialog, "exec", cancel):
            edit_word_times(ui)
        assert not ui.hist.past and ui.doc == project()
        ui.dirty = False
        ui.close()
        app.processEvents()


class WordTimingTests(unittest.TestCase):
    def test_fill_missing_reopen_and_undo(self):
        src = project()
        original = copy.deepcopy(src)
        self.assertEqual(
            word_timing.marks(src, 1), [(None, None, "Привет,"), (None, None, "мир!")]
        )
        history = edit.History(src)
        out = word_timing.correct(src, 1, [(1.2, 1.8), (2, 3.25)], karaoke=True)
        self.assertEqual(src, original)
        self.assertEqual(out["words"][0], src["words"][0])
        self.assertEqual(out["words"][-1], src["words"][-1])
        self.assertEqual(out["cues"][1], [1.2, 3.25, "Привет,\nмир!"])
        self.assertEqual(out["clips"], src["clips"])
        self.assertEqual(list(transcript.rows(out))[1][1], out["words"][1:3])
        self.assertIn(
            "00:00:01,200 --> 00:00:03,250", speech.serialize(out["cues"], "srt")
        )
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "timed.json"
            edit.save(path, out)
            saved = edit.read_doc(path)
        self.assertEqual(saved, out)
        ass = speech.serialize(saved["cues"], "ass", saved)
        self.assertIn(r"{\kt0\kf60}Привет,", ass)
        self.assertIn(r"{\kt80\kf125}мир!", ass)
        history.set(saved)
        history.undo()
        self.assertEqual(history.doc, original)
        history.undo(redo=True)
        self.assertEqual(history.doc, out)

    def test_preserve_padding_raw_tokens_and_unsorted_cues(self):
        src = project()
        src["cues"].reverse()
        src["words"] += [[2.45, 2.55, "ми"], [2.55, 2.8, "р"], [3.2, 3.3, "leftover"]]
        self.assertEqual(
            word_timing.marks(src, 1), [(1.2, 2.2, "Привет,"), (2.45, 2.8, "мир!")]
        )
        out = word_timing.correct(src, 1, [(1.1, 2.5), (2.5, 3)], fit=False)
        self.assertEqual(out["cues"], src["cues"])
        self.assertEqual(out["style"], "clean")
        self.assertIn(src["words"][-1], out["words"])
        self.assertEqual(word_timing.marks(out, 1)[-1], (2.5, 3, "мир!"))

    def test_unchanged_keeps_original_subtokens(self):
        src = project()
        src["words"] += [[2.3, 2.5, "ми"], [2.5, 2.7, "р"], [2.7, 2.8, "!"]]
        marks = [(1.2, 2.2), (2.3, 2.7)]
        history = edit.History(src)
        history.set(word_timing.correct(src, 1, marks, fit=False))
        self.assertEqual(history.past, [])
        self.assertEqual(
            word_timing.correct(src, 1, marks, fit=False, karaoke=True),
            dict(src, style="karaoke"),
        )

    def test_reject_conflicts(self):
        src = project()
        for spans in (
            [],
            [(1, 2)],
            [(1, 2), (2, 2)],
            [(1, 2), (1.99, 2.7)],
            [(0.99, 1.5), (2, 3)],
            [(1, 2), (2, 3.501)],
            [(1, True), (2, 3)],
            [(None, 2), (2, 3)],
            [(1, 2), (float("nan"), 3)],
            [(1, 2), (2, float("inf"))],
        ):
            with self.subTest(spans=spans), self.assertRaises(Problem):
                word_timing.correct(src, 1, spans)
        with self.assertRaises(Problem):
            word_timing.correct(src, 1, [(1, 2), (2, 3.1)], fit=False)
        with self.assertRaises(Problem):
            word_timing.correct(src, 2, [(3.7, 5.1)])
        self.assertEqual(src, project())
        src["words"].append([3.1, 3.15, "unrelated"])
        with self.assertRaises(Problem):
            word_timing.correct(src, 1, [(1, 2), (2, 3.3)])

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
    def test_editor_offscreen(self):
        subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "exercise"],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(sys.path),
            ),
            check=True,
            timeout=35,
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["exercise"]:
        exercise()
    else:
        unittest.main()
