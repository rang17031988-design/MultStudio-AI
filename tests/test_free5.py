"""Free editing and end-to-end media regressions, without network, credentials or GPUs."""

from pathlib import Path
import tempfile
import shutil
import subprocess
import unittest
import wave
import copy
from unittest.mock import patch
from multstudio import free_tools as tools, speech, edit, output, jobs, brand, catalog
from multstudio import copilot, dub
from multstudio.project import Problem


class Workflows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.doc = dict(
            edit.new(),
            width=160,
            height=96,
            fps=30,
            clips=[edit.clip("a.mp4", duration=2), edit.clip("b.mp4", 2, 1)],
        )

    def test_batch_effects(self):
        d = self.doc
        d["clips"][0].update(contrast=1.3, brightness=0.1)
        d["clips"].append(edit.clip("x.wav", track=-1))
        src = copy.deepcopy(d)
        effect = tools.take_effect(d["clips"][0], "contrast")
        a = tools.paste_effect(d, 1, effect)
        self.assertNotIn("brightness", a["clips"][1])
        b = tools.effect_track(d, 0, effect)
        self.assertEqual(a, b)
        self.assertNotIn("contrast", b["clips"][2])
        with self.assertRaises(Problem):
            tools.effect_track(d, 2, effect)
        self.assertEqual(d, src)
        history = edit.History(d)
        history.set(b)
        history.undo()
        self.assertEqual(history.doc, src)

    def test_shift_and_captions(self):
        d = dict(
            self.doc,
            cues=[[1, 2, "Жизнь\nLife"]],
            words=[[1, 1.3, "Жизнь"], [1.4, 1.8, "Life"]],
        )
        shifted = tools.shift(d, -225)
        self.assertEqual(shifted["words"][1][0], 1.175)
        self.assertEqual(shifted["cues"][0][0], 0.775)
        with self.assertRaises(Problem):
            tools.shift(d, -1100)
        for style in ["clean", "karaoke"]:
            f = self.root / "line.ass"
            f.write_text(
                speech.serialize(d["cues"], "ass", dict(d, style=style)),
                encoding="utf-8",
            )
            self.assertEqual(speech.parse(f), d["cues"])
        bad = dict(d, cues=[[1, 2, "A"], [0, 0.25, "B"]])
        self.assertEqual(tools.caption_repair(bad)["cues"][0][2], "B")
        self.assertEqual(bad["cues"][0][2], "A")
        with self.assertRaises(Problem):
            tools.caption_repair(dict(d, cues=[[0, 1.5, "A"], [1, 2, "B"]]))
        self.assertEqual(tools.suggested_codec("h264", ["mp4", "webm"]), "auto")

    def test_intents(self):
        for text, action in [
            ("Сделай вертикальный ролик без обрезки", "fit_vertical"),
            ("Portrait without cropping", "fit_vertical"),
            ("Убери щелчки", "smooth_cuts"),
            ("smooth audio cuts", "smooth_cuts"),
        ]:
            plan = copilot.prepare(text, self.doc)
            self.assertEqual(plan["action"], action)
            new = copilot.change(self.root, self.doc, plan)[0]
            if action == "fit_vertical":
                self.assertEqual((new["width"], new["height"]), (1080, 1920))
                self.assertEqual(new["clips"][0]["background"], "blur")
            else:
                self.assertTrue(new["clips"][0]["soft_end"])
        with patch.object(copilot, "choose_model", return_value=True), patch.object(
            copilot, "language_model"
        ) as model:
            d = dict(self.doc, cues=[[0, 1, "…"], [1, 2, "123"]])
            self.assertEqual(dub.translate(d, {}, "ru"), d["cues"])
            model.assert_not_called()

    def test_large_table_and_ranges(self):
        tab = self.root / "goods.csv"
        tab.write_text(
            "id,name,price\n" + "".join(f"a{i},Item,80\n" for i in range(520)),
            encoding="utf8",
        )
        self.assertEqual(len(catalog.read_table(tab)), 520)
        ranges = ";".join(f"{i/10}-{(i+1)/10}" for i in range(23))
        docs = jobs.plan_outputs([self.doc], "Canvas", ranges)
        self.assertEqual(len(docs), 23)
        self.assertTrue(all(round(edit.length(d) * 30) == 3 for d in docs))
        (self.root / "a.mp4").touch()
        items = catalog.match(
            self.root, [dict(id="a", name="A", price="45", template="square")]
        )
        p = catalog.projects(self.root, items[0], brand.Kit(), 3, "both")
        self.assertEqual(
            [(i["width"], i["height"]) for i in p], [(720, 1280), (1280, 720)] * 3
        )


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed"
)
class Media(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=160x96:r=30:d=3",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=424:duration=3",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-c:a",
                "aac",
                str(self.root / "x.mp4"),
            ],
            check=True,
            timeout=20,
        )
        self.doc = dict(
            edit.new(),
            width=160,
            height=96,
            fps=30,
            clips=[edit.clip("x.mp4", duration=0.2)],
        )

    def test_reject_broken_before_first(self):
        (self.root / "broken.mp4").write_bytes(b"bad")
        bad = dict(self.doc, clips=[edit.clip("broken.mp4", duration=0.2)])
        dest = self.root / "out"
        with self.assertRaises(ValueError):
            jobs.render_queue(self.root, [self.doc, bad], dest, ["mp4"])
        self.assertFalse(list(dest.glob("*.mp4")))

    def test_multiformat_resume(self):
        stages = []
        folder = self.root / "multi"
        args = (self.root, [self.doc], folder, ["mp4", "webm", "wav"])
        first = jobs.render_queue(
            *args, stage=lambda *r: stages.append(r[0]), threads=1
        )
        self.assertEqual([p.suffix for p in first], [".mp4", ".webm", ".wav"])
        self.assertTrue({"check", "hash", "file", "verify"} <= set(stages))
        stamps = [p.stat().st_mtime_ns for p in first]
        self.assertEqual(jobs.render_queue(*args, threads=1), first)
        self.assertEqual([p.stat().st_mtime_ns for p in first], stamps)

    def test_audio_boundary(self):
        import numpy as np

        for sign in (-1, 1):
            with wave.open(str(self.root / f"{sign}.wav"), "wb") as w:
                w.setparams((1, 2, 48000, 0, "NONE", ""))
                w.writeframes(np.full(24000, sign * 12000, dtype="<i2").tobytes())
        doc = dict(
            self.doc,
            normalize=False,
            duck=False,
            clips=[edit.clip("1.wav", 0, 0.5, -1), edit.clip("-1.wav", 0.5, 0.5, -1)],
        )
        changes = []
        for i, d in enumerate((doc, tools.smooth(doc))):
            dest = self.root / f"result-{i}.wav"
            output.export(self.root, d, dest, threads=1)
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    str(dest),
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    "-f",
                    "f32le",
                    "pipe:1",
                ],
                timeout=20,
            )
            data = np.frombuffer(raw, "<f4")
            changes.append(float(np.max(np.abs(np.diff(data[23700:24300])))))
            self.assertEqual(len(data), 48000)
        print("boundary", changes)
        self.assertGreater(changes[0], 0.1)
        self.assertLess(changes[1], changes[0] / 10)
