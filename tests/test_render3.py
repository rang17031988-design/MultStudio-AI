import hashlib, tempfile, shutil, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
from multstudio import edit as ed, output, filters, segments, jobs


class Segments(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.base = Path(self.dir.name)
        self.d = dict(
            ed.new(),
            width=320,
            height=180,
            clips=[ed.clip("cut.mp4", at=i, duration=1) for i in range(3)],
        )

    def test_budget_and_alignment(self):
        d = self.d

        def select(limit=512, voice=False):
            return filters.repeat_unit(
                d, ["yuv420p"] * 3, [(1, True, voice, 128, 64)] * 3, limit
            )

        self.assertEqual(select(), (1, 30, 3))
        self.assertIsNone(select(1))
        self.assertIsNone(select(voice=True))
        d["clips"][1]["at"] += 0.01
        self.assertIsNone(select())
        for fmt in ("gif", "mp4", "wav", "mp3"):
            self.assertGreater(output.estimate(d, 8, fmt), 0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg")
    def test_lossless(self):
        for audio in [False, True]:
            p = self.base / ("voice" if audio else "silent")
            p.mkdir()
            extra = (
                ["-f", "lavfi", "-i", "sine=frequency=330:duration=1"] if audio else []
            )
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=s=320x180:r=30:d=1",
                    *extra,
                    "-threads",
                    "2",
                    str(p / "cut.mp4"),
                ],
                check=True,
            )
            for c in self.d["clips"]:
                c.update(look="cinema", sharpen=True)
            with patch.object(filters, "repeat_unit", return_value=None):
                output.export(p, self.d, p / "original.mp4", threads=2)
            trace = {}
            cache = segments.Segments(p) if audio else None
            with patch("multstudio.resources.memory_free", return_value=4096):
                output.export(
                    p, self.d, p / "reuse.mp4", trace=trace, threads=2, cache=cache
                )
            self.assertEqual(
                (p / "original.mp4").read_bytes(), (p / "reuse.mp4").read_bytes()
            )
            if audio:
                self.assertEqual(cache.hits, 2)
            else:
                self.assertEqual(trace["loop_frames"], 30)
