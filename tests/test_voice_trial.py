"""Piper preview contract. Synthetic PCM only, no real speakers or live models."""

import copy
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from multstudio import edit, voice_trial as vt
from multstudio.output import Control, Cancelled
from multstudio.project import Problem


class FakePiper:
    def __init__(self):
        self.returncode = 0
        self.data = b"\x84\x00\x37\xff" * 11025
        self.terminated = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def communicate(self, payload, timeout):
        self.input = payload
        return self.data, None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -1

    kill = terminate


class VoiceTrial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.exe = base / "private-name.exe"
        self.model = base / "voice.onnx"
        self.config = base / "voice.onnx.json"
        self.exe.write_bytes(b"dummy")
        self.model.write_bytes(b"voice")
        self.config.write_text('{"audio":{"sample_rate":22050}}')
        self.record = (
            str(self.exe),
            str(self.model),
            vt.token(self.model),
            vt.token(self.exe),
        )
        self.ctl = Control()
        self.req = vt.Request("Piper", "Please try 14 samples.", 1.25)
        self.proc = FakePiper()
        p = patch("multstudio.voice_trial.subprocess.Popen", return_value=self.proc)
        self.launch = p.start()
        self.addCleanup(p.stop)

    def test_english_pcm_only(self):
        sample = vt.render(self.req, self.record, self.ctl)
        self.assertEqual(self.proc.input, b"Please try 14 samples.\n")
        args, kw = self.launch.call_args
        self.assertNotIn(self.req.text, args[0])
        self.assertIn("--output_raw", args[0])
        self.assertEqual(args[0][args[0].index("--length_scale") + 1], "0.8")
        self.assertEqual(kw["stderr"], subprocess.DEVNULL)
        self.assertFalse(Path(kw["cwd"]).exists())
        self.assertIsNone(self.ctl.child)
        self.assertEqual(sample.duration, 1)
        with wave.open(io.BytesIO(sample.wav)) as f:
            self.assertEqual(
                (f.getnframes(), f.getframerate(), f.getsampwidth(), f.getnchannels()),
                (22050, 22050, 2, 1),
            )
            self.assertEqual(f.readframes(22050), self.proc.data)
        self.assertNotIn(self.req.text, repr(sample))

    def test_cancel_before_and_during(self):
        self.ctl.cancel()
        with self.assertRaises(Cancelled):
            vt.render(self.req, self.record, self.ctl)
        self.launch.assert_not_called()
        ctl = Control()

        def cancel(*args, **kwargs):
            ctl.cancel()
            return self.proc.data, None

        self.proc.communicate = cancel
        with self.assertRaises(Cancelled):
            vt.render(self.req, self.record, ctl)
        self.assertTrue(self.proc.terminated)
        self.assertIsNone(ctl.child)
        self.assertFalse(Path(self.launch.call_args.kwargs["cwd"]).exists())

    def test_timeout_and_private_error(self):
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired([str(self.exe), self.req.text], 45)

        self.proc.returncode = None
        self.proc.communicate = timeout
        with self.assertRaises(Problem) as ex:
            vt.render(self.req, self.record, self.ctl)
        self.assertTrue(self.proc.terminated)
        self.assertNotIn(str(self.exe), str(ex.exception))
        self.assertNotIn(self.req.text, str(ex.exception))
        self.assertFalse(Path(self.launch.call_args.kwargs["cwd"]).exists())

    def test_reject_unsafe_and_changed_inputs(self):
        for req in (
            vt.Request("Piper", "", 1),
            vt.Request("Piper RU", "я" * 141, 1),
            vt.Request("Other", "x", 1),
            vt.Request("Piper", "x", 2.5),
            vt.Request("Piper", "a\nb", 1),
        ):
            with self.assertRaises(Problem):
                vt.render(req, self.record, self.ctl)
        self.config.write_text('{"audio":{"sample_rate":1}}')
        with self.assertRaises(Problem):
            vt.render(self.req, self.record, self.ctl)
        self.config.write_text('{"audio":{"sample_rate":22050}}')
        self.exe.write_bytes(b"changed")
        with self.assertRaises(Problem):
            vt.render(self.req, self.record, self.ctl)
        self.launch.assert_not_called()

    def test_bad_output(self):
        for pcm in (b"", b"0" * 1001, b"\x00" * 12000):
            self.proc.data = pcm
            with self.assertRaises(Problem):
                vt.render(self.req, self.record, self.ctl)


class PreviewUI(unittest.TestCase):
    def test_offscreen(self):
        # This test runs in a child to leave the Qt platform of other tests intact.
        run = subprocess.run(
            [sys.executable, __file__, "ui"],
            capture_output=True,
            timeout=30,
            env=dict(
                os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1"
            ),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.assertEqual(run.returncode, 0, run.stderr.decode("utf8", "replace"))


def ui():
    from PySide6.QtWidgets import QApplication, QWidget, QDialog
    from PySide6.QtMultimedia import QMediaPlayer

    app = QApplication([])
    editor = QWidget()
    editor.conf = {"Piper RU": ("ru",), "Piper": ("en",)}
    editor.tr2 = lambda line: line.split("|")[0]
    editor.hist = edit.History(edit.new())
    original = copy.deepcopy(editor.hist.doc)
    editor.run = lambda work, done, can_cancel: pending.append((work, done, can_cancel))
    pending = []
    dlg = vt.TrialDialog(editor)
    assert dlg.voice.count() == 2 and dlg.voice.currentData() == "Piper RU"
    assert not dlg.play.isEnabled()
    dlg.voice.setCurrentIndex(1)
    assert dlg.request().text == vt.EXAMPLES["Piper"]
    dlg.speed.setValue(1.25)
    req = dlg.request()
    dlg.reject()
    assert not pending

    def accept(q):
        q.voice.setCurrentIndex(1)
        q.speed.setValue(1.25)
        return QDialog.DialogCode.Accepted

    with patch.object(vt.TrialDialog, "exec", accept), patch.object(
        vt, "render"
    ) as rendering:
        vt.audition(editor)
        assert len(pending) == 1 and pending[0][2]
        rendering.assert_not_called()
        editor.ctrl = Control()
        pending[0][0]()
        rendering.assert_called_once_with(req, editor.conf["Piper"], editor.ctrl)
    sample = vt.Sample(req, b"RIFF" + b"\x00" * 64, 1)
    dlg = vt.TrialDialog(editor, sample)
    assert dlg.play.isEnabled() and not dlg.make.isEnabled()
    assert "1.25" in dlg.status.text()
    dlg.text.setText("new")
    assert not dlg.play.isEnabled() and dlg.make.isEnabled()
    dlg.text.setText(req.text)
    with patch.object(vt, "QMediaPlayer") as player, patch.object(vt, "QAudioOutput"):
        player.return_value.playbackState.return_value = QMediaPlayer.StoppedState
        dlg.play.click()
        player.return_value.play.assert_called_once()
        buffer = dlg.device
        assert bytes(buffer.readAll()) == sample.wav
        dlg.reject()
        assert not buffer.isOpen() and not buffer.data()
        assert dlg.sample is None and dlg.player is None
        player.return_value.stop.assert_called_once()
    assert editor.hist.doc == original and not editor.hist.past
    editor.conf = {}
    try:
        vt.TrialDialog(editor)
    except Problem:
        return
    raise AssertionError("An unconfigured voice should require registration")


if __name__ == "__main__":
    if sys.argv[1:] == ["ui"]:
        ui()
    else:
        unittest.main()
