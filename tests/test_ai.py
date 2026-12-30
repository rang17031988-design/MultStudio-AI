"""Deterministic local acceptance. All footage and sound are synthetic."""

import unittest as u
import tempfile, hashlib, copy, json, shutil, os, subprocess
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from multstudio import edit as e, auto, styles, speech, filters, vision
from multstudio.project import run, binary, Problem
from multstudio.output import export, FORMATS, Control, Cancelled, estimate
from multstudio.jobs import render_queue, digest


class Rules(u.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.doc = dict(e.new(), clips=[e.clip("x.mp4", 0, 4, x=0, end_x=1)])

    def test_history(self):
        h = e.History(self.doc)
        h.split(0, 2)
        a, b = h.doc["clips"]
        self.assertEqual((a["end_x"], b["x"], b["start"]), (0.5, 0.5, 2))
        h.undo()
        self.assertEqual(h.doc, self.doc)
        h.undo(True)
        self.assertEqual(len(h.doc["clips"]), 2)

    def test_animated_split_rejected(self):
        h = e.History(self.doc)
        h.change(0, end_scale=2)
        with self.assertRaises(Problem):
            h.split(0, 2)

    def test_save(self):
        p = self.root / "Проект 1.json"
        e.save(p, self.doc)
        e.save(p, e.new(), True)
        self.assertEqual(e.read_doc(p), e.new())
        self.assertEqual(e.read_doc(str(p) + ".backup"), self.doc)

    def test_reject_large_before_save(self):
        p = self.root / "save.json"
        e.save(p, self.doc)
        with self.assertRaises(Problem):
            e.save(p, dict(self.doc, cues=[[0, 1, "ы" * 501]] * 4000), True)
        self.assertEqual(e.read_doc(p), self.doc)

    def test_reject_script(self):
        for cmd in [
            "& echo",
            "видео; curl",
            "cmd.exe",
            "0 videos",
            "99 videos; curl",
            "video http://sample.com",
            "movie???",
        ]:
            with self.subTest(cmd=cmd), self.assertRaises(Problem):
                auto.instruction(cmd)

    def test_plan(self):
        self.assertEqual(auto.instruction("99 videos")["count"], 99)
        a = auto.instruction(
            "Сделай 10 вертикальных видео на 30 секунд с музыкой, убери паузы"
        )
        self.assertEqual(
            (a["seconds"], a["count"], a["music"], a["portrait"], a["pauses"]),
            (30, 10, True, True, True),
        )
        self.assertEqual(auto.instruction("2 vertical videos 18s 60 fps")["fps"], 60)

    def test_subtitles(self):
        cues = [[0.25, 1.5, "Первая реплика"], [2.0, 3.0, "Two"]]
        for k in ["vtt", "srt", "ass"]:
            p = self.root / ("Caption." + k)
            p.write_text(speech.serialize(cues, k), encoding="utf8")
            self.assertEqual(speech.parse(p), cues)

    def test_pause(self):
        p = auto.pauses([0.3] * 20 + [0.0] * 40 + [0.5] * 20)
        rows = auto.remove_ranges(self.doc["clips"][0], p)
        self.assertEqual(len(rows), 2)
        self.assertLess(sum(c["duration"] for c in rows), 2.3)
        self.assertEqual(
            speech.fillers({"tokens": [[0, 0.2, " um"]]}), [[0, 0.2, " um"]]
        )

    def test_preset_roundtrip(self):
        self.assertEqual(len(styles.BUILTINS), 18)
        for n, p in styles.BUILTINS.items():
            out = styles.apply(self.doc, p)
            e.validate(out)
            self.assertEqual(out["style"], p["style"])
        j = self.root / "a.json"
        e.atomic(j, styles.preset(self.doc))
        self.assertEqual(styles.load(j)["look"], "neutral")
        e.atomic(j, {"script": "eval"})
        self.assertRaises(Problem, styles.load, j)

    def test_effect_injection(self):
        for key, val in [
            ("x", "0,drawtext"),
            ("title", 123),
            ("track", 1.2),
            ("speed", 0),
            ("background", "foo"),
            ("look", "bad"),
            ("fade", float("nan")),
        ]:
            with self.subTest(key=key), self.assertRaises(Problem):
                e.History(self.doc).change(0, **{key: val})

    def test_allowed_sizes(self):
        for w, h in [
            (1920, 1080),
            (3840, 2160),
            (1080, 1920),
            (1024, 1024),
            (1080, 1350),
            (1080, 1440),
            (2520, 1080),
            (1024, 780),
        ]:
            e.validate(dict(self.doc, width=w, height=h))
        with self.assertRaises(Problem):
            e.validate(dict(self.doc, width=4096, height=4096))

    def test_hash_reject(self):
        m = self.root / "model"
        m.write_bytes(b"changed")
        self.assertRaises(Problem, speech.checked, m, m, "deadbeef")

    def test_no_outside(self):
        for n in (
            "C:/test.mp4",
            "//server/share/test.mp4",
            "..\\test.mp4",
            "file:stream.mp4",
            "../test.mp4",
            "absent.mp4",
        ):
            self.assertRaises(Problem, e.local, self.root, n, e.MEDIA)


@u.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class Integration(u.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name).resolve() / "Тест студия"
        cls.root.mkdir()
        cls.src = cls.root / "Шар 1.mp4"
        cls.src2 = cls.root / "Шар 2.mp4"
        for i, p in enumerate([cls.src, cls.src2]):
            run(
                [
                    binary("ffmpeg"),
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=s=320x180:r=30:d=2",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=300:duration=2",
                    "-vf",
                    "negate" if i else "null",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    str(p),
                ]
            )
        cls.check = digest(cls.src)
        cls.d = dict(
            e.new(),
            width=320,
            height=180,
            clips=[e.clip(cls.src.name, 0, 0.7)],
            cues=[[0, 0.5, "Альфа"]],
        )

    @classmethod
    def tearDownClass(cls):
        if digest(cls.src) != cls.check:
            raise RuntimeError("Source changed")

    def make(self, name, d=None, **opts):
        return export(self.root, d or self.d, self.root / name, **opts)

    def test_v1(self):
        p = self.root / "old.json"
        e.atomic(
            p,
            {
                "version": 1,
                "scenes": [{"file": self.src.name, "duration": 1, "caption": "Сцена"}],
            },
        )
        doc = e.read_doc(p)
        self.assertEqual(doc["clips"][0]["title"], "Сцена")
        self.assertEqual(doc["version"], 2)

    def test_space(self):
        with patch(
            "multstudio.output.shutil.disk_usage", return_value=SimpleNamespace(free=1)
        ):
            with self.assertRaisesRegex(Problem, "disk space"):
                self.make("low.mp4")

    def test_bad_input(self):
        p = self.root / "Broken.mp4"
        p.write_bytes(b"NOT MEDIA")
        self.assertRaises(Problem, e.media, p)

    def test_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):
            self.make(self.src.name)

    def test_no_network(self):
        with patch("socket.socket.connect", side_effect=AssertionError("Network")):
            self.make("offline.mp4")

    def test_fractional_tail(self):
        d = dict(
            self.d,
            clips=[e.clip(self.src.name, 0, 0.5), e.clip(self.src2.name, 0.25, 0.75)],
        )
        self.make("tail.mp4", d)
        raw = auto.raw(
            self.root / "tail.mp4",
            ["-an", "-vf", "scale=12:8,format=gray", "-f", "rawvideo"],
            1,
        )
        self.assertGreater(max(raw[-96:]) - min(raw[-96:]), 35)

    def test_cancel(self):
        c = Control()
        d = dict(self.d, clips=[e.clip(self.src.name, 0, 2)])
        with self.assertRaises(Cancelled):
            self.make("stop.mp4", d, control=c, progress=lambda _: c.cancel())
        self.assertIsNone(c.child)
        self.assertFalse(list(self.root.glob(".ms-*")))
        self.assertFalse((self.root / "stop.mp4").exists())

    def test_queue_resume(self):
        a = self.root / "batch"
        ctrl = Control()

        def cancel(f):
            if f >= 0.5:
                ctrl.cancel()

        with self.assertRaises(Cancelled):
            render_queue(
                self.root,
                [self.d],
                a,
                ["mp4"],
                clean=True,
                progress=cancel,
                control=ctrl,
            )
        first = next(a.glob("*.mp4"))
        stamp = first.stat().st_mtime_ns
        result = render_queue(self.root, [self.d], a, ["mp4"], clean=True)
        self.assertEqual(len(list(a.glob("*.mp4"))), 2)
        self.assertEqual(first.stat().st_mtime_ns, stamp)
        self.assertNotEqual(digest(first), digest(result[1]))

    def test_mix(self):
        d = dict(
            self.d,
            duck=True,
            clips=[
                e.clip(self.src.name, 0, 1, gain=0),
                e.clip(self.src2.name, 0, 0.75, -2, voice=True, fade=0.1),
                e.clip(self.src.name, 0, 0.9, -1, fade_out=0.2),
            ],
        )
        self.make("mix.mp4", d)

    def test_auto(self):
        with tempfile.TemporaryDirectory() as td:
            for p in (self.src, self.src2):
                shutil.copyfile(p, Path(td) / p.name)
            shutil.copyfile(self.src, Path(td) / "copy.mp4")
            docs = auto.assemble(Path(td), auto.instruction("2 videos 3s"))
            self.assertEqual(len(docs), 2)
            self.assertNotEqual(docs[0], docs[1])
            self.assertEqual(len(docs[0]["clips"]), 2)

    def test_detect(self):
        p = self.root / "black.mp4"
        run(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=black:s=320x180:d=2",
                "-c:v",
                "libx264",
                str(p),
            ]
        )
        self.assertIn("black", str(auto.analyze(p)["warnings"]))
        self.assertEqual(vision.follow(self.src)["fit"], "cover")

    def test_audio_level(self):
        self.assertGreater(len(auto.levels(self.src)), 35)

    def test_pip(self):
        d = dict(
            self.d,
            clips=[
                e.clip(self.src.name, 0, 1),
                e.clip(
                    self.src2.name,
                    0.1,
                    0.7,
                    1,
                    x=0,
                    end_x=1,
                    scale=0.35,
                    opacity=0.7,
                    rotate=90,
                    flip=True,
                    crop=0.1,
                ),
            ],
        )
        self.make("pip.mp4", d)


def render_case(name, clip_kw=None, project_kw=None, fmt="mp4", **opts):
    def case(self):
        doc = copy.deepcopy(self.d)
        doc.update(project_kw or {})
        doc["clips"][0].update(clip_kw or {})
        self.make(name + "." + fmt, doc, **opts)

    setattr(Integration, "test_" + name, case)


for f in FORMATS:
    render_case("export_" + f, fmt=f)
for c in ["h265", "av1"]:
    render_case(c, codec=c)
for fx in e.TRANSITIONS:
    render_case("transition_" + fx, dict(transition=fx, fade=0.22))
for fps in [30, 60, 120]:
    render_case("interpolate_" + str(fps), dict(interpolate=True), dict(fps=fps))
for i, (w, h) in enumerate(
    [(1920, 1080), (3840, 2160), (256, 256), (256, 320), (240, 320), (420, 180)]
):
    render_case("size_" + str(i), dict(duration=0.2), dict(width=w, height=h))
for name, opts in filters.PRESETS.items():
    render_case("preset_" + name, opts)
for n, kw in [
    ("reverse", dict(reverse=True)),
    ("freeze", dict(freeze=True)),
    ("fast", dict(speed=2)),
    ("slow", dict(speed=0.5)),
    (
        "colour",
        dict(
            look="restore",
            saturation=0.9,
            warmth=0.5,
            brightness=0.15,
            contrast=1.1,
            flicker=True,
            denoise=True,
            sharpen=True,
        ),
    ),
    ("stabilize", dict(stabilize=True)),
    ("key", dict(background="green")),
    ("blur", dict(background="blur")),
]:
    render_case(n, kw)
if __name__ == "__main__":
    u.main()
