import tempfile, unittest, shutil, subprocess
from pathlib import Path
from unittest.mock import patch
from multstudio import auto


class CutTimes(unittest.TestCase):
    def test_strict(self):
        self.assertEqual(
            auto._snap_cuts([0, 1, 2], [0.1, 0.21, 1.1, 2.1], 3), [0, 1.1, 2.1]
        )
        self.assertEqual(auto._snap_cuts([0, 1, 2], [0.4, 1.6], 3), [0, 1, 2])
        with patch.object(auto, "raw", side_effect=[None, b"data"]) as call:
            self.assertEqual(auto._overview_frames("v.mp4", 6, False), (b"data", []))
            self.assertEqual(call.call_count, 2)
        with patch.object(auto, "raw", return_value=b"sparse") as call:
            self.assertEqual(
                auto._overview_frames("v.mp4", 300, False), (b"sparse", [])
            )
            self.assertEqual(call.call_count, 1)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "Needs FFmpeg"
    )
    def test_real_cuts(self):
        import numpy as np

        filters = subprocess.check_output(
            ["ffmpeg", "-v", "error", "-filters"], timeout=20
        )
        if b" scdet " not in filters or b" metadata " not in filters:
            self.skipTest("Requires FFmpeg scdet/metadata")
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "two cuts.mp4"
            frames = np.zeros((120, 96, 160, 3), np.uint8)
            frames[:33] = 32
            frames[33:78] = 243
            frames[78:] = 73
            for i, fr in enumerate(frames):
                fr[7:24, i : i + 14] = [225, 14, 20]
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    "160x96",
                    "-r",
                    "30",
                    "-i",
                    "-",
                    "-threads",
                    "1",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(inp),
                ],
                input=frames.tobytes(),
                check=True,
                timeout=20,
            )
            data = auto.analyze(inp)
            self.assertEqual([round(x * 30) for x in data["cuts"]], [33, 78])
            self.assertFalse(
                any(
                    c["start"] < 1.1 < c["start"] + c["duration"]
                    for c in data["segments"]
                )
            )
