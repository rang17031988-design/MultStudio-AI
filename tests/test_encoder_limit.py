"""The guard is opt-in. Exercise a dedicated test child, never a user's application."""

import tempfile, unittest, os, shutil, subprocess, sys
from pathlib import Path
from unittest.mock import patch
from multstudio import edit, output, jobs, encoder_limit


@unittest.skipUnless(os.name == "nt", "Windows memory guard")
class EncoderLimitTests(unittest.TestCase):
    def test_limit_is_enforced_by_windows(self):
        # The child starts the one allocation only after Windows has accepted the cap.
        code = "import sys\nsys.stdin.buffer.read(1)\ntry:\n a=bytearray(96<<20)\nexcept MemoryError:\n print('bounded')\nelse:\n print('unbounded')"
        p, guard = encoder_limit.start_encoder(
            [sys.executable, "-B", "-c", code],
            64,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            with p:
                out, err = p.communicate(b"x", timeout=10)
                self.assertEqual(p.returncode, 0, err)
                self.assertEqual(out.strip(), b"bounded")
            stats = guard.stats()
            self.assertEqual(stats.process, 64 << 20)
            self.assertGreater(stats.peak_process, 0)
        finally:
            guard.close()
        self.assertIsNone(guard.handle)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg"
    )
    def test_actual_export_and_failure(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=s=160x96:r=30:d=1",
                    "-threads",
                    "1",
                    str(folder / "input.mp4"),
                ],
                check=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            doc = dict(
                edit.new(),
                fps=30,
                width=160,
                height=96,
                clips=[edit.clip("input.mp4", 0, 1)],
            )
            cfg = dict(mode="manual", threads=2, ram=768, limit_encoder=True)
            out = folder / "guarded.mp4"
            trace = {}
            output.export(folder, doc, out, policy=cfg, trace=trace)
            self.assertGreater(trace["peak_commit_bytes"], 0)
            self.assertLessEqual(trace["peak_commit_bytes"], trace["guard_mib"] << 20)
            self.assertLessEqual(trace["guard_mib"], 768)
            print(
                "encoder limit MiB / peak committed bytes",
                trace["guard_mib"],
                trace["peak_commit_bytes"],
            )
            with patch.object(
                encoder_limit.EncoderLimit,
                "attach",
                side_effect=edit.Problem("not attached"),
            ), self.assertRaisesRegex(edit.Problem, "not attached"):
                output.export(folder, doc, folder / "rejected.mp4", policy=cfg)
            self.assertFalse((folder / "rejected.mp4").exists())
            self.assertEqual(list(folder.glob(".ms-*")), [])
            paths = jobs.render_queue(folder, [doc], folder, ["mp4"], policy=cfg)
            with patch.object(jobs, "export", side_effect=AssertionError):
                self.assertEqual(
                    paths,
                    jobs.render_queue(
                        folder,
                        [doc],
                        folder,
                        ["mp4"],
                        policy=dict(cfg, limit_encoder=False),
                    ),
                )
