import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from multstudio.__main__ import batch, doctor
from multstudio.project import album, binary, project, Problem, run, probe
from multstudio.render import captions, encoder, ff, render, stamp


def quiet(_):
    pass


class TimelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for filename in ["10.png", "2.png", "1.png"]:
            (self.root/filename).touch()
        self.doc = album(self.root)
        fake = patch("multstudio.project.probe", return_value={
            "streams": [{"codec_type": "video", "width": 100}], "format": {}})
        fake.start()
        self.addCleanup(fake.stop)

    def test_order_and_frames(self):
        p = project(self.root, self.doc)
        self.assertEqual([x.file.stem for x in p.shots], ["1", "2", "10"])
        self.assertEqual(p.frames, 270)
        self.assertEqual(p.dimensions(), {"portrait": (1080, 1920)})

    def test_midpoint(self):
        for row in self.doc["scenes"]:
            row["caption"] = "One <test>"
        p = project(self.root, dict(self.doc, transition="fade", overlap=.5))
        self.assertEqual(p.frames, 240)
        text = captions(p)
        self.assertEqual(text.count(stamp(82)), 2)
        self.assertIn("00:00:08,000", text)
        self.assertNotIn("<", text)

    def test_invalid_options(self):
        for data in [{"overlap": 1}, {"version": True}, {"mode": "horizontal"},
                     {"size": 361}, {"music_gain": float("nan")}, {"flags": "-y"},
                     {"transition": "fade", "overlap": 1.5},
                     {"scenes": []}, {"scenes": self.doc["scenes"]*9}]:
            with self.subTest(data=data), self.assertRaises(Problem):
                project(self.root, dict(self.doc, **data))

    def test_outside_and_protocols(self):
        for name in ["../tmp.png", "C:\\1.png", "\\\\x\\a.png", "file:1.png",
                     "https://example.invalid/x.png", "1.png:other", "/tmp.png", "NUL.png"]:
            with self.subTest(name=name), self.assertRaises(Problem):
                project(self.root, {"version": 1, "scenes": [{"file": name}]})

    def test_link_escape(self):
        inside = self.root/"inside"
        inside.mkdir()
        try:
            (inside/"test.png").symlink_to(self.root/"1.png")
        except OSError:
            self.skipTest("No permission to create symbolic links")
        with self.assertRaises(Problem):
            project(inside, album(inside))

    def test_devices(self):
        with patch("multstudio.render.run", side_effect=Problem("no device")):
            self.assertEqual(encoder("auto"), "cpu")
            with self.assertRaises(Problem):
                encoder("nvenc")


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)/"Сцены & music"
        cls.root.mkdir()
        run(ff()+["-f", "lavfi", "-i", "color=blue:s=360x200:d=1:r=25",
                  "-f", "lavfi", "-i", "anoisesrc=d=1:seed=9:amplitude=0.1",
                  "-c:v", "libx264", "-threads", "1", "-c:a", "aac", str(cls.root/"1.mp4")])
        run(ff()+["-f", "lavfi", "-i", "color=orange:s=200x360",
                  "-frames:v", "1", "-threads", "1", str(cls.root/"2.png")])
        run(ff()+["-f", "lavfi", "-i", "anoisesrc=d=0.3:seed=7", str(cls.root/"bed.wav")])
        cls.doc = {"version": 1, "size": 360,
                   "scenes": [{"file": "1.mp4", "start": .1, "duration": .8},
                              {"file": "2.png", "duration": .8}]}

    def test_doctor(self):
        doctor(quiet)

    def test_both_and_music(self):
        doc = dict(self.doc, mode="both", fit="cover", transition="wipeleft",
                   overlap=.2, music="bed.wav", srt="words.srt")
        (self.root/"words.srt").write_text("1\n00:00:00,000 --> 00:00:01,300\nПривет sky\n",
                                           encoding="utf-8")
        out = self.root/"two"
        files = render(project(self.root, doc), out, clean=True, log=quiet)
        self.assertEqual(len(files), 5)
        for tag in ["portrait", "landscape"]:
            path = out/(tag+".mp4")
            raw = out/(tag+"-clean.mp4")
            self.assertNotEqual(path.read_bytes(), raw.read_bytes())
            stats = run([binary("ffprobe"), "-v", "error", "-show_entries",
                         "stream=codec_name,avg_frame_rate,nb_frames", "-of", "json", str(path)])
            v, a = json.loads(stats)["streams"]
            self.assertEqual((v["codec_name"], a["codec_name"], v["avg_frame_rate"], v["nb_frames"]),
                             ("h264", "aac", "30/1", "42"))
            samples = subprocess.check_output(ff()+["-ss", "1.03", "-i", str(path),
                                                    "-vn", "-f", "s16le", "-"])
            self.assertTrue(any(samples))
        with self.assertRaises(Problem):
            render(project(self.root, doc), out, log=quiet)

    def test_no_overwrite(self):
        out = self.root/"export"
        out.mkdir()
        f = out/"portrait.mp4"
        f.write_bytes(b"keep")
        with self.assertRaises(Problem):
            render(project(self.root, self.doc), out, log=quiet)
        self.assertEqual(f.read_bytes(), b"keep")

    def test_batch_survives_invalid_job(self):
        (self.root/"bad.json").write_text("{}")
        (self.root/"good.json").write_text(json.dumps(self.doc))
        out = self.root/"batch"
        with self.assertRaisesRegex(Problem, "bad.json"):
            batch(self.root, out, "cpu", False, quiet)
        self.assertEqual(probe(out/"good"/"portrait.mp4")["streams"][0]["nb_frames"], "48")

    def test_bad_trim(self):
        with self.assertRaises(Problem):
            project(self.root, dict(self.doc, scenes=[{"file": "1.mp4", "duration": 3}]))

    def test_silent_image(self):
        plan = project(self.root, dict(self.doc, scenes=[{"file": "2.png", "duration": .5}]))
        out = render(plan, self.root/"silent", log=quiet)[0]
        self.assertEqual(probe(out)["streams"][1]["codec_type"], "audio")


if __name__ == "__main__":
    unittest.main()
