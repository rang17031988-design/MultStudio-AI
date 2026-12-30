"""High frame rate edits, voice placement, and both recovery languages."""

import copy
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from multstudio import diagnostics, edit, jobs, transcript
from multstudio.project import Problem


class ShortParts(unittest.TestCase):
    def test_tail_with_longer_bed(self):
        for fps in (50, 60, 120):
            for count in (1, 2, 3):
                at = (fps - count) / fps
                doc = dict(
                    edit.new(),
                    fps=fps,
                    clips=[
                        edit.clip("cam.mp4", duration=1),
                        edit.clip("bed.wav", duration=3, track=-1),
                    ],
                )
                (cut,) = jobs.plan_outputs([doc], "Canvas", f"{at}-1.25")
                self.assertEqual(len(cut["clips"]), 2)
                self.assertAlmostEqual(cut["clips"][0]["duration"], count / fps)
                self.assertAlmostEqual(cut["clips"][0]["start"], at)
                h = edit.History(doc)
                h.split(0, at)
                self.assertTrue(
                    any(
                        c["file"] == "cam.mp4"
                        and abs(c["duration"] - count / fps) < 1e-6
                        for c in h.doc["clips"]
                    )
                )
                h.undo()
                self.assertEqual(doc, h.doc)

    def test_legacy_and_invalid(self):
        d = dict(edit.new(), fps=24, clips=[edit.clip("x.mp4", duration=0.033)])
        edit.validate(d)
        with self.assertRaises(Problem):
            edit.validate(dict(d, fps=120, clips=[edit.clip("x.mp4", duration=0.007)]))

    def test_recovery(self):
        for message, code in (
            ("Empty translation", "SUB_TEXT"),
            ("Caption overlap", "SUB_OVERLAP"),
            ("Text and valid time range required", "SUB_TEXT"),
            ("No speech in range", "NO_SPEECH"),
            ("Select a forward clip", "ASR_CLIP"),
            ("Split clips longer than 60 minutes before transcription", "ASR_CLIP"),
        ):
            ru, en = [diagnostics.explain(Problem(message), x) for x in (False, True)]
            self.assertEqual(ru[0], code)
            self.assertEqual(en[0], code)
            self.assertNotEqual(ru[1], en[1])


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
class Voice(unittest.TestCase):
    def test_dub_single_edit(self):
        from multstudio import studio

        with tempfile.TemporaryDirectory() as root:

            class Fixture:
                base = Path(root)
                tr2 = staticmethod(lambda label: label.split("|")[0])
                conf = {"Piper": True}
                model = staticmethod(lambda name: ("exe", "model", "digest"))
                voice_receiver = studio.Editor.voice_receiver
                gen = 1
                add_cards = Mock()
                changed = Mock()
                next_card = Mock()
                required = {}

                @property
                def doc(self):
                    return self.hist.doc

                def run(self, work, done):
                    self.action = work
                    self.callback = done

            for clips in ([], [edit.clip("x.mp4", duration=3)]):
                old = dict(edit.new(), clips=copy.deepcopy(clips))
                ui = Fixture()
                ui.tracks = SimpleNamespace(selection=len(clips) - 1, playhead=1.5)
                ui.hist = edit.History(copy.deepcopy(old))
                answers = dict(text="Test", voice="Piper", speed=1)
                with patch.object(studio, "ask", return_value=answers), patch.object(
                    studio.speech, "speak"
                ), patch.object(edit, "media", return_value=(0.85, False, True)):
                    studio.Editor.dub(ui)
                    result = ui.action()
                ui.callback(result)
                part = ui.doc["clips"][-1]
                self.assertEqual(ui.doc["clips"][:-1], clips)
                self.assertEqual(
                    (part["track"], part["at"], part["duration"], part["voice"]),
                    (-2, 1.5 if clips else 0, 0.85, True),
                )
                ui.hist.undo()
                self.assertEqual(ui.doc, old)
                ui.gen += 1
                with self.assertRaises(Problem):
                    ui.callback(result)
                self.assertEqual(ui.doc, old)
