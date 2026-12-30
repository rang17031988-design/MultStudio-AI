"""RIFE policy tests plus an opt-in real Windows CLI integration test."""

import os
from fractions import Fraction
from pathlib import Path
import subprocess
import tempfile
import unittest

from multstudio import rife
from multstudio.output import Control, Cancelled
from multstudio.project import Problem, probe
from multstudio.render import ff


class Rife(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_pins_reject_dll_injection_and_corrupt_engine(self):
        work = self.root / "work"
        work.mkdir()
        (self.root / "rife-v4.6").mkdir()
        (self.root / "rife-v4.6" / "flownet.bin").write_bytes(b"not weights")
        engine = self.root / rife.ENGINE
        with engine.open("wb") as stream:
            stream.truncate(rife.PIN[rife.ENGINE][0])
        extra = self.root / "other.DLL"
        extra.write_bytes(b"unknown")
        with self.assertRaisesRegex(Problem, "DLL"):
            rife._stage(engine, work, Control())
        extra.unlink()
        with self.assertRaisesRegex(Problem, "SHA-256"):
            rife._stage(engine, work, Control())
        with self.assertRaisesRegex(Problem, "original"):
            rife._stage(self.root / "untrusted.exe", work, Control())
        self.assertEqual(list(work.iterdir()), [])

    def test_cancel_before_file_access(self):
        ctl = Control()
        ctl.cancel()
        with self.assertRaises(Cancelled):
            rife.interpolate(
                self.root,
                "missing.mp4",
                "missing.exe",
                start=0,
                duration=1,
                control=ctl,
            )
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rate_and_hard_cut(self):
        stream = dict(avg_frame_rate="30000/1001", r_frame_rate="30000/1001")
        self.assertEqual(2 * rife._rate(stream), Fraction(60000, 1001))
        for value in ("0/0", "120", "30", "abc"):
            with self.assertRaises(Problem):
                rife._rate(dict(stream, avg_frame_rate=value))
        self.assertTrue(rife._cut(bytes(300), b"\xff" * 300))
        self.assertFalse(rife._cut(bytes(300), b"\x08" * 300))

    def test_variable_timestamps_rejected(self):
        (self.root / "pts.txt").write_text(
            "frame:0 pts_time:0\nframe:1 pts_time:0.045\n"
        )
        with self.assertRaisesRegex(Problem, "variable"):
            rife._cuts(self.root, 2, Fraction(30))

    @unittest.skipUnless(
        os.name == "nt" and os.environ.get("MULTSTUDIO_TEST_RIFE"),
        "Select the pinned Windows CLI to run a real neural job",
    )
    def test_real_two_shots_and_audio(self):
        # A scrolling bar followed by a hard cut. No personal data, no network.
        src = self.root / "cut.mkv"
        frames = []
        for i in range(15):
            back = 30 if i < 7 else 222
            row = bytearray([back] * (192 * 3))
            pos = (20 + 8 * i) * 3
            row[pos : pos + 36] = bytes([255 - back]) * 36
            frames.append(bytes(row) * 128)

        def run(*args, data=None):
            return subprocess.run(
                list(map(str, ff() + list(args))),
                input=data,
                capture_output=True,
                check=True,
                timeout=25,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout

        run(
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "192x128",
            "-framerate",
            15,
            "-i",
            "pipe:0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=1",
            "-c:v",
            "ffv1",
            "-pix_fmt",
            "bgr0",
            "-ac",
            2,
            "-c:a",
            "pcm_s16le",
            src,
            data=b"".join(frames),
        )
        result = rife.interpolate(
            self.root, src.name, os.environ["MULTSTUDIO_TEST_RIFE"], start=0, duration=1
        )
        self.assertEqual((result.fps, result.cuts, result.duration), (30, 1, 1))
        self.assertEqual(
            Fraction(probe(result.path)["streams"][0]["avg_frame_rate"]), 30
        )
        rgb = run(
            "-i", result.path, "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"
        )
        size = len(frames[0])
        got = [rgb[i : i + size] for i in range(0, len(rgb), size)]
        self.assertEqual(len(got), 30)
        self.assertTrue(all(a == b for a, b in zip(got[::2], frames)))
        self.assertTrue(got[13] == frames[6] and got[-1] == frames[-1])
        self.assertTrue(got[1] not in frames)

        def pcm(file):
            return run("-i", file, "-vn", "-f", "s16le", "pipe:1")

        audio = pcm(result.path)
        self.assertEqual(len(audio), 48000 * 2 * 2)
        self.assertTrue(audio == pcm(src))
