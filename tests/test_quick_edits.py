"""Caption placement and arbitrary clip subsets on rendered, decoded frames."""

import copy
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from multstudio import edit, output, quick_edits as qe
from multstudio.project import Problem


TARGETS = [1, 4, 8]
VALUES = {"brightness": 0.18, "contrast": 1.1}


def ten():
    return dict(
        edit.new(),
        width=320,
        height=180,
        size=82,
        clips=[edit.clip(f"f{i}.png", i / 5, 0.2) for i in range(10)],
    )


def exercise():
    from unittest.mock import patch
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton
    from multstudio.studio import Editor, QApplication
    from multstudio import quick_edits_ui as ui

    app = QApplication([])
    with tempfile.TemporaryDirectory() as work:
        os.environ["MS_HOME"] = str(Path(work) / "profile")
        editor = Editor()
        editor.hist = edit.History(ten())
        editor.eng = False
        editor.put(2 / 30)

        def new(dialog):
            assert dialog.start.value() == 2 and dialog.pick.currentData() is None
            dialog.accept()
            assert "символов" in dialog.note.text()
            dialog.length.setValue(6)
            dialog.text.setPlainText("Тест")
            dialog.accept()
            return dialog.result()

        with patch.object(ui.Caption, "exec", new):
            ui.caption_at_playhead(editor)
        before = editor.doc
        assert before == qe.caption(ten(), 2, 6, text="Тест")
        editor.eng = True
        editor.put(19 / 30)

        def move(dialog):
            dialog.pick.setCurrentIndex(1)
            assert dialog.text.isReadOnly() and dialog.text.toPlainText() == "Тест"
            for button in ("To playhead", "+1"):
                next(
                    b for b in dialog.findChildren(QPushButton) if b.text() == button
                ).click()
            assert dialog.start.value() == 20
            dialog.accept()
            return dialog.result()

        with patch.object(ui.Caption, "exec", move):
            ui.caption_at_playhead(editor)
        assert editor.doc == qe.caption(before, 20, 6, index=0)
        editor.undo()
        assert editor.doc == before
        editor.undo()
        assert editor.doc == ten()

        def subset(dialog):
            dialog.check_all(Qt.Checked)
            assert dialog.count.text() == "10 / 10"
            dialog.check_all(Qt.Unchecked)
            dialog.accept()
            assert "properties" in dialog.note.text()
            for index in TARGETS:
                dialog.list.item(index).setCheckState(Qt.Checked)
            for name, value in VALUES.items():
                check, field, _ = dialog.fields[name]
                assert not field.isEnabled()
                check.click()
                assert field.isEnabled()
                field.setValue(value)
            assert dialog.count.text() == "3 / 10"
            dialog.accept()
            return dialog.result()

        with patch.object(ui.Batch, "exec", subset):
            ui.batch_attributes(editor)
        assert editor.doc == qe.attributes(ten(), TARGETS, VALUES)
        assert len(editor.hist.past) == 1
        editor.undo()
        assert editor.doc == ten()
        editor.dirty = False
        editor.close()
        app.processEvents()


def render_proof(base):
    ctl = [shutil.which("ffmpeg"), "-nostdin", "-loglevel", "error"]
    subprocess.run(
        ctl
        + [
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "320x180",
            "-i",
            "pipe:0",
            "-threads",
            "1",
            "-start_number",
            "0",
            str(base / "f%d.png"),
        ],
        input=b"".join(bytes([24 + i * 4]) * (320 * 180 * 3) for i in range(10)),
        check=True,
        timeout=12,
    )

    def decode(doc, name):
        path = base / (name + ".mp4")
        output.export(base, doc, path, threads=2, device="cpu")
        raw = subprocess.check_output(
            ctl
            + [
                "-threads",
                "2",
                "-i",
                str(path),
                "-an",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            timeout=20,
        )
        n = 320 * 180
        if len(raw) != 60 * n:
            raise AssertionError((name, len(raw)))
        return [raw[i : i + n] for i in range(0, len(raw), n)]

    src = ten()
    orig = decode(src, "base")
    edited = decode(qe.attributes(src, TARGETS, VALUES), "group")
    delta = [round((sum(y) - sum(x)) / len(x), 2) for x, y in zip(orig, edited)]
    added = qe.caption(src, 2, 6, text="Тест")
    moved = qe.caption(added, 20, 6, index=0)

    def bright(doc, name):
        return [i for i, frame in enumerate(decode(doc, name)) if max(frame) > 175]

    return {
        "group_luma_delta": delta,
        "caption_frames": bright(added, "insert"),
        "moved_frames": bright(moved, "move"),
    }


class QuickEdits(unittest.TestCase):
    def test_move_with_measured_words(self):
        src = dict(
            ten(),
            cues=[[0, 0.3, "Hi!"], [1.2, 1.8, "Да"]],
            words=[[0.02, 0.25, "Hi"], [1.4, 1.6, "да"]],
        )
        original = copy.deepcopy(src)
        history = edit.History(src)
        history.set(qe.caption(src, 15, 9, index=0))
        self.assertEqual(history.doc["cues"], [[0.5, 0.8, "Hi!"], [1.2, 1.8, "Да"]])
        self.assertEqual(history.doc["words"], [[0.52, 0.75, "Hi"], [1.4, 1.6, "да"]])
        history.undo()
        self.assertEqual(history.doc, original)
        with self.assertRaises(Problem):
            qe.caption(src, 30, 9, index=0)
        self.assertEqual(src, original)

    def test_boundaries_and_partial_tokens(self):
        adjacent = dict(ten(), cues=[[0, 0.064, "A"], [0.127, 0.3, "B"]])
        moved = qe.caption(adjacent, 2, 2, text="Между")
        self.assertEqual(moved["cues"][1], [0.064, 0.127, "Между"])
        src = dict(ten(), words=[[0.5, 0.65, "unmatched"]])
        for start, count in [(-1, 4), (30, 31), (0, 0), (13, 6)]:
            with self.subTest(start=start), self.assertRaises(Problem):
                qe.caption(src, start, count, text="A")
        for fps in (24, 25, 30, 50, 59, 60):
            for i in range(fps):
                result = qe.caption(dict(ten(), fps=fps), i, 1, text="A")
                a, b, _ = result["cues"][0]
                self.assertEqual(
                    (qe.visible_frame(a, fps), qe.visible_frame(b, fps)), (i, i + 1)
                )
        with self.assertRaises(Problem):
            qe.caption(dict(ten(), fps=120), 0, 1, text="A")

    def test_selection_and_rollback(self):
        src = ten()
        history = edit.History(src)
        history.set(qe.attributes(src, TARGETS, VALUES))
        for i, c in enumerate(history.doc["clips"]):
            self.assertEqual(
                c, dict(src["clips"][i], **(VALUES if i in TARGETS else {}))
            )
        history.undo()
        self.assertEqual(history.doc, ten())
        src["clips"][8]["focus"] = [[0, 0.3, 0.5], [1, 0.7, 0.5]]
        original = copy.deepcopy(src)
        for kw in [
            {"flip": True, **VALUES},
            {"file": "new.mp4"},
            {"brightness": 1.1},
            {"rotate": False},
            {},
        ]:
            with self.subTest(kw=kw), self.assertRaises(Problem):
                qe.attributes(src, TARGETS, kw)
            self.assertEqual(src, original)
        src["clips"][4]["track"] = -1
        with self.assertRaises(Problem):
            qe.attributes(src, TARGETS, VALUES)
        self.assertEqual(
            qe.attributes(src, TARGETS, {"gain": 0.5})["clips"][4]["gain"], 0.5
        )

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
    def test_offscreen(self):
        subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "exercise"],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(sys.path),
            ),
            check=True,
            timeout=30,
        )

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg"
    )
    def test_export_pixels(self):
        with tempfile.TemporaryDirectory() as work:
            result = render_proof(Path(work))
        self.assertEqual(result["caption_frames"], list(range(2, 8)))
        self.assertEqual(result["moved_frames"], list(range(20, 26)))
        for frame, value in enumerate(result["group_luma_delta"]):
            if frame // 6 in TARGETS:
                self.assertGreater(value, 24)
            else:
                self.assertLessEqual(abs(value), 2)


if __name__ == "__main__":
    if sys.argv[1:] == ["exercise"]:
        exercise()
    else:
        unittest.main()
