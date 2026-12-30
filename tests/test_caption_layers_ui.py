"""Editing the second language must keep the original timestamps on disk."""

import copy
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from multstudio import edit, brand, caption_layers, transcript
from multstudio.project import Problem


def original():
    return dict(
        edit.new(),
        fps=30,
        clips=[edit.clip("intro.png", 0, 3)],
        tones=[[0.5, 0.7]],
        cues=[[0.05, 1, "Ян: Утро."]],
        words=[[0.1, 0.95, "Утро."]],
    )


class Languages(unittest.TestCase):
    def test_intro_and_assignment(self):
        doc = original()
        dual = caption_layers.with_translation(doc, [[0.05, 1, "Morning."]], "RU", "EN")
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "intro.png").write_bytes(b"fixture")
            new = brand.apply(root, dual, brand.Kit(intro="intro.png"))
            self.assertEqual(new["cues"][0][:2], [2.05, 3])
            self.assertEqual(new["tones"], [[2.5, 2.7]])
            self.assertEqual(new["captions_alt"]["words"], [[2.1, 2.95, "Утро."]])
            cut = transcript.splice(new, [(2, 3)])
            self.assertEqual(cut["captions_alt"]["words"], doc["words"])
            self.assertEqual(cut["captions_alt"]["cues"], doc["cues"])
            self.assertEqual(cut["cues"], dual["cues"])
            self.assertEqual(cut["tones"], doc["tones"])
        self.assertEqual(doc, original())
        with self.assertRaises(Problem):
            caption_layers.configure(dual, "en", " En ", True, False)
        with self.assertRaises(Problem):
            caption_layers.configure(dual, "en", "de", 1, True)
        with self.assertRaises(Problem):
            caption_layers.configure(dual, "<img>", "de", True, False)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "Requires PySide6")
    def test_menus_and_translation(self):
        subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "exercise"],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(sys.path),
            ),
            check=True,
            timeout=40,
        )


def exercise():
    from multstudio.studio import Editor, QApplication
    from multstudio.transcript_ui import review_translation
    from PySide6.QtWidgets import QCheckBox, QDialog, QLineEdit, QTableWidget

    app = QApplication([])
    assert app.platformName() == "offscreen"
    with tempfile.TemporaryDirectory() as td:
        os.environ["MS_HOME"] = td
        ui = Editor()
        for en in (0, 1):
            ui.eng = bool(en)
            ui.menuBar().clear()
            ui.menus()
            ui.hist = edit.History(original())
            d = copy.deepcopy(ui.doc)

            def review(q):
                grid = q.findChild(QTableWidget)
                assert q.findChild(QCheckBox).isChecked()
                grid.item(0, 1).setText("Sunrise.")
                return 1

            with patch.object(QDialog, "exec", review):
                review_translation(ui, d["cues"], [[0.05, 1, "Morning."]], "en")
            assert ui.doc["cues"] == [[0.05, 1, "Sunrise."]]
            assert ui.doc["captions_alt"]["words"] == d["words"]
            assert not ui.doc["captions_alt"]["second_visible"]
            old = copy.deepcopy(ui.doc)

            def switch(q):
                boxes = q.findChildren(QCheckBox)
                assert len(boxes) == 3
                boxes[1].setChecked(True)
                boxes[2].setChecked(True)
                return 1

            entries = ui.menuBar().actions()
            menus = [a.menu() for a in entries if a.menu()]
            signals = {act.text(): act for m in menus for act in m.actions()}
            errors = []
            with patch.object(QDialog, "exec", switch), patch.object(
                ui, "warn", side_effect=errors.append
            ):
                signals[ui.tr2("Дорожки субтитров…|Caption tracks…")].trigger()
            assert not errors, errors
            assert ui.doc["captions_alt"]["cues"] == old["cues"]
            assert ui.doc["words"] == d["words"]
            assert ui.doc["captions_alt"]["active_visible"]
            ui.undo()
            assert ui.doc == old

            def occupied(q):
                check = q.findChild(QCheckBox)
                assert not check.isEnabled() and not check.isChecked()
                return 0

            with patch.object(QDialog, "exec", occupied):
                review_translation(ui, old["cues"], [[0.05, 1, "One."]], "en")
            assert ui.doc == old
            ui.undo()
            assert ui.doc == d
        ui.temp.cleanup()


if __name__ == "__main__":
    if "exercise" in sys.argv:
        exercise()
    else:
        unittest.main()
