from pathlib import Path
import tempfile
import shutil
import unittest
import subprocess
import wave
from multstudio import cutlist, edit, jobs, output, transcript
from multstudio.project import Problem


class CutSheets(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.csv = self.root / "Отрезки.csv"
        self.docs = [
            dict(edit.new(), clips=[edit.clip(name, 0, seconds)], width=160, height=96)
            for name, seconds in [("a.mp4", 6), ("б.mp4", 4)]
        ]

    def test_fractional_speed_half_frame_boundary(self):
        # (0.25 - 0.1) / 3 = 0.05, exactly halfway between frames 1 and 2.
        doc = dict(
            self.docs[0], clips=[edit.clip("a.mp4", start=0.1, speed=3, duration=2)]
        )
        self.csv.write_text("source,in,out\na.mp4,0.25,1.15\n", encoding="utf-8")
        rows = cutlist.read_marks(self.csv, [doc])
        self.assertEqual(rows[0][1:3], (2 / 30, 10 / 30))
        result = jobs.plan_outputs([doc], "Canvas", self.csv)[0]
        self.assertEqual(round(edit.length(result) * 30), 8)
        self.assertAlmostEqual(result["clips"][0]["start"], 0.3)
        self.csv.write_text(
            "source,in,out\na.mp4,0.25,1.15\n@,0.0666667,0.333333\n", encoding="utf-8"
        )
        with self.assertRaisesRegex(Problem, "Duplicate"):
            cutlist.read_marks(self.csv, [doc])

    def test_last_frame_and_unicode_tsv(self):
        tsv = self.csv.with_suffix(".tsv")
        doc = dict(self.docs[0], clips=[edit.clip("Сцены/é.mp4", duration=1.99)])
        tsv.write_text(
            "source\tin\tout\rсцены\\e\u0301.MP4\t00:00:00,5\t1,99\r",
            encoding="utf-8-sig",
        )
        result = jobs.plan_outputs([doc], "Canvas", tsv)[0]
        self.assertEqual(round(edit.length(result) * 30), 45)
        self.assertEqual(result["clips"][0]["file"], "Сцены/é.mp4")
        other = dict(self.docs[0], clips=[edit.clip("Сцены/E\u0301.mp4", duration=2)])
        with self.assertRaisesRegex(Problem, "ambiguous"):
            cutlist.read_marks(tsv, [doc, other])

    def test_timecode_validation_and_cancel(self):
        for row in (
            "@,0,1e0",
            "@,0,+1",
            "@,0,0_1",
            "@,0,1:-5",
            "@,1:60:00,2",
            "@,0,NaN",
        ):
            self.csv.write_text("source,in,out\n" + row, encoding="utf-8")
            with self.subTest(row=row), self.assertRaisesRegex(Problem, "CSV · 2"):
                cutlist.read_marks(self.csv, self.docs[:1])
        self.csv.write_bytes(b"source,in,out\n\xff,0,1\n")
        with self.assertRaisesRegex(Problem, "UTF-8"):
            cutlist.read_marks(self.csv, self.docs[:1])
        ctrl = output.Control()
        ctrl.cancel()
        with self.assertRaises(output.Cancelled):
            cutlist.read_marks(self.csv, self.docs[:1], ctrl)

    def test_paged_ranges(self):
        rows = ["source,in,out,variant"] + [f"@,{i},{i+1},1" for i in range(32)]
        self.csv.write_text("\n".join(rows), encoding="utf8")
        doc = dict(self.docs[0], clips=[edit.clip("a.mp4", duration=33)])
        ctl = output.Control()
        plan = jobs.ExportPlan([doc], "Canvas", self.csv, ["mp4"], ctl, self.root)
        try:
            self.assertEqual(len(plan), 32)
            self.assertEqual(plan[20:][3]["clips"][0]["start"], 23)
            self.assertEqual(plan[1]["clips"][0]["start"], 1)
        finally:
            plan.close()
        ctl.cancel()
        with self.assertRaises(output.Cancelled):
            jobs.ExportPlan([doc], "Canvas", self.csv, ["mp4"], ctl, self.root)

    def test_tiny_tone_and_label_alignment(self):
        d = dict(
            self.docs[0],
            cues=[[0, 1, "Anna: hi."]],
            words=[[0.1, 0.4, "Anna:"], [0.5, 0.9, "hi."]],
        )
        updated, _ = transcript.correct_speaker(d, "Anna", "Anne")
        self.assertEqual(updated["words"][0][2], "Anne:")
        self.assertEqual(transcript.splice(updated, [(0, 0.45)])["cues"][0][2], "Anne:")
        self.assertEqual(d["words"][0][2], "Anna:")
        d = transcript.signal(d, [(1.2, 2.0005)])
        self.assertEqual(transcript.splice(d, [(2, 3)])["tones"], [[0, 0.0005]])

    def test_move_and_repeat(self):
        self.csv.write_text(
            "source;in;out\nб.mp4;00:01,25;00:03,25\na.mp4;2;3\n", encoding="utf-8-sig"
        )
        a, b = jobs.plan_outputs(self.docs, "Canvas", self.csv)
        self.assertEqual(
            [a["clips"][0]["file"], b["clips"][0]["file"]], ["б.mp4", "a.mp4"]
        )
        self.assertEqual(edit.length(a), 2)
        self.docs[1]["clips"][0].update(at=3, start=0.25, speed=1.5)
        self.docs[1]["fps"] = 60
        c, d = jobs.plan_outputs(self.docs[::-1], "Canvas", self.csv)
        self.assertAlmostEqual(c["clips"][0]["start"], 1.25, places=5)
        self.assertEqual(round(edit.length(c) * 60), 80)
        self.assertEqual(b, d)

    def test_reject_ambiguous_and_invalid(self):
        with self.assertRaisesRegex(Problem, "#2"):
            jobs.plan_outputs(self.docs, "Canvas", "2-5")
        for t in [
            "missing,1,2",
            "б.mp4,2,5",
            "a.mp4,nan,3",
            "a.mp4,0:72,4",
            "@,2,3",
            "a.mp4,1,2\na.mp4,1,2",
            "a.mp4,0.2,0.201",
        ]:
            self.csv.write_text("source,in,out\n" + t, encoding="utf-8")
            with self.subTest(t=t), self.assertRaisesRegex(Problem, "CSV · [23]"):
                jobs.plan_outputs(self.docs, "Canvas", self.csv)

    def test_speakers_and_tones(self):
        doc = dict(
            self.docs[0],
            cues=[
                [0, 1, "— Анна: Я Анна."],
                [1, 2, "Анна-Мария: Анна!"],
                [2, 3, "Anna: hi."],
            ],
        )
        d, n = transcript.correct_speaker(doc, "Анна", "Аня")
        self.assertEqual((n, d["cues"][0][2]), (1, "— Аня: Я Анна."))
        self.assertEqual(doc["cues"][1:], d["cues"][1:])
        self.assertEqual(
            transcript.correct_speaker(d, "Anna", "Anne")[0]["cues"][2][2], "Anne: hi."
        )
        with self.assertRaises(Problem):
            transcript.correct_speaker(d, "Anna", "Other:\nscript")
        c = transcript.signal(doc, [(0.5, 1.2), (1, 1.3), (2.25, 2.5)])
        self.assertEqual(c["tones"], [[0.5, 1.3], [2.25, 2.5]])
        edit.save(self.root / "edit.json", c)
        self.assertEqual(edit.read_doc(self.root / "edit.json"), c)
        self.assertEqual(transcript.splice(c, [(2, 3)])["tones"], [[0.25, 0.5]])
        with self.assertRaises(Problem):
            edit.validate(dict(c, tones=[[0, float("nan")]]))

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "Needs FFmpeg"
    )
    def test_signal_samples(self):
        import numpy as np

        t = np.arange(96000) / 48000
        origin = (
            8000 * np.stack([np.sin(2 * np.pi * f * t) for f in [440, 620]], axis=1)
        ).astype("<i2")
        with wave.open(str(self.root / "mix.wav"), "wb") as file:
            file.setparams((2, 2, 48000, 0, "NONE", ""))
            file.writeframes(origin.tobytes())
        doc = dict(self.docs[0], clips=[edit.clip("mix.wav", 0, 2, -1)])
        lines = [(0.2, 0.4), (0.7, 0.9), (1.2, 1.4)]
        blocks = []
        for i, d in enumerate((doc, transcript.signal(doc, lines))):
            dest = self.root / f"tone-{i}.wav"
            output.export(self.root, d, dest, threads=1)
            raw = subprocess.check_output(
                ["ffmpeg", "-v", "error", "-i", str(dest), "-f", "f32le", "pipe:1"],
                timeout=20,
            )
            blocks.append(np.frombuffer(raw, "<f4").reshape(-1, 2))
        ref, new = blocks
        self.assertEqual(new.shape, (96000, 2))
        keep = np.ones(len(new), dtype=bool)
        for a, b in lines:
            lo, hi = round(a * 48000), round(b * 48000)
            keep[lo:hi] = False
            band = np.abs(np.fft.rfft(new[lo:hi], axis=0))
            for ch in range(2):
                self.assertEqual(np.argmax(band[:, ch]), 180)
                self.assertLess(band[[88, 124], ch].max(), band[180, ch] / 150)
        self.assertLess(np.abs(new[keep] - ref[keep]).max(), 0.0001)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "Needs FFmpeg"
    )
    def test_render_two_sources(self):
        for d, color in zip(self.docs, ("red", "blue")):
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color={color}:s=160x96:r=30:d=6",
                    "-threads",
                    "1",
                    str(self.root / d["clips"][0]["file"]),
                ],
                check=True,
                timeout=20,
            )
        self.csv.write_text(
            "source,in,out,variant\n@,1,2,2\na.mp4,2,3.5,1\n", encoding="utf8"
        )
        parts = jobs.ExportPlan(
            self.docs, "Canvas", self.csv, ["mp4"], output.Control(), self.root
        )
        self.addCleanup(parts.close)
        files = jobs.render_queue(
            self.root, parts, self.root / "out", ["mp4"], threads=1
        )
        self.assertEqual(len(files), 2)
        for p, count, ch in zip(files, [30, 45], [2, 0]):
            data = subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    str(p),
                    "-vf",
                    "scale=1:1",
                    "-pix_fmt",
                    "rgb24",
                    "-f",
                    "rawvideo",
                    "pipe:1",
                ],
                timeout=20,
            )
            self.assertEqual(len(data), count * 3)
            self.assertGreater(min(data[ch::3]), 220)
