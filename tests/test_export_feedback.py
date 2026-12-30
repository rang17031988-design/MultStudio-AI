"""Error paths must not mutate the timeline or leak private filenames into logs."""

import copy, json, tempfile, unittest, subprocess, sys, os, importlib.util
from pathlib import Path
from unittest.mock import patch
from multstudio import edit, diagnostics, output


def timeline():
    return dict(
        edit.new(),
        fps=30,
        width=160,
        height=96,
        clips=[
            edit.clip("private.mov", 0, 2),
            edit.clip(
                "private.mov",
                1,
                2,
                track=1,
                transition="wipeleft",
                fade=0.5,
                sharpen=True,
            ),
        ],
    )


class Feedback(unittest.TestCase):
    def test_failure_after_reported_timestamp(self):
        class Probe:
            def __init__(self):
                from io import BytesIO

                self.stdout = BytesIO(b"out_time_us=1250000\nencoder overloaded\n")
                self.stdin = BytesIO()
                self.returncode = 1

            def wait(self):
                return self.returncode

            poll = wait

        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / "private.mov").write_bytes(b"fixture")
            with patch.object(
                output,
                "inspect_source",
                return_value=(
                    (3, True, False, 160, 96),
                    {"streams": [{"codec_type": "video", "pix_fmt": "yuv420p"}]},
                ),
            ), patch.object(output.subprocess, "Popen", return_value=Probe()), patch(
                "multstudio.resources.memory_free", return_value=2048
            ), patch.object(
                output, "binary", return_value="ffmpeg"
            ), patch.object(
                output, "ff", return_value=["ffmpeg", "-nostdin"]
            ), self.assertRaises(
                output.RenderFailure
            ) as r:
                output.export(folder, timeline(), folder / "never.mp4", device="cpu")
            ex = r.exception
            self.assertEqual(ex.position, 1.25)
            self.assertEqual(ex.effects, ["#2 sharpen, wipeleft"])
            self.assertTrue(ex.matches(timeline()))
            self.assertFalse(ex.matches(dict(timeline(), fps=25)))
            self.assertFalse(
                output.RenderFailure("no progress", timeline(), None).matches(
                    timeline()
                )
            )
            self.assertFalse((folder / "never.mp4").exists())
            diagnostics.log_error(folder, ex)
            logged = (folder / "errors.log").read_text("utf8")
            for field in ("private.mov", "wipeleft", "encoder overloaded", "1.25"):
                self.assertNotIn(field, logged)

    def test_new_recovery_advice(self):
        for text, code in (
            ("Source changed", "CHANGED"),
            ("Invalid job receipt", "RECEIPT"),
            ("Checksum mismatch: Media/video.mp4", "COLLECTED"),
            ("Split after the brush reveal", "BRUSH"),
        ):
            for en in (0, 1):
                self.assertEqual(diagnostics.explain(ValueError(text), en)[0], code)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "Requires PySide6")
    def test_editor_action(self):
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


def exercise():
    from multstudio.studio import Editor, QApplication, QMessageBox

    app = QApplication([])
    assert app.platformName() == "offscreen"
    with tempfile.TemporaryDirectory() as name:
        os.environ["MS_HOME"] = str(Path(name) / "profile")
        ui = Editor()
        ui.hist = edit.History(timeline())
        ui.put(0.2)
        original = copy.deepcopy(ui.doc)
        for en in (False, True):
            ui.eng = en
            clicked = []

            def choose(box):
                assert "wipeleft" in box.text() and "1.250" in box.text()
                jump = next(
                    (
                        b
                        for b in box.buttons()
                        if b.text() == ui.tr2("К отметке|Go to timestamp")
                    ),
                    None,
                )
                if jump:
                    clicked.append(jump)
                    jump.click()
                return 0

            with patch.object(QMessageBox, "exec", choose):
                ui.warn(output.RenderFailure("encoder overloaded", timeline(), 1.25))
                assert len(clicked) == 1 and ui.tracks.playhead == 1.25
                ui.put(0.2)
                ui.warn(
                    output.RenderFailure(
                        "encoder overloaded", dict(timeline(), fps=25), 1.25
                    )
                )
                assert len(clicked) == 1 and ui.tracks.playhead == 0.2
            assert not ui.hist.past and ui.doc == original
            ui.ctrl = output.Control()
            ui.export_stage = "file"
            ui.last_fraction = -2
            ui.started = 0
            ui.tick("file", 0.4)
            ui.no_progress.stop()
            ui.report_stall()
            note = ui.status.text()
            assert "30" in note
            ui.tick("file", 0.4)
            assert note == ui.status.text()
            ui.ctrl.cancel()
            err = RuntimeError("test")
            with patch.object(ui, "warn") as show:
                ui.completed(err, lambda *_: None)
                show.assert_called_once_with(err)
        ui.deleteLater()


if __name__ == "__main__":
    if sys.argv[1:] == ["exercise"]:
        exercise()
    else:
        unittest.main()
