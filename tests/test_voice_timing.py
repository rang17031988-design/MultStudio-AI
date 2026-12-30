"""Impulse fixtures include a partial denoiser window and a very short last word."""

from array import array
import os, shutil, subprocess, unittest
from multstudio.filters import audio


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg")
class VoiceTiming(unittest.TestCase):
    def test_leading_and_trailing_impulses(self):
        for size in (48000, 19531, 2050):
            impulses = [100, size // 2, size - 80]
            samples = array("h", [0]) * size
            for index in impulses:
                samples[index] = 22000
            at = 803 / 48000
            for voice in (False, True):
                chain = audio({"duration": size / 48000, "at": at, "voice": voice})
                result = subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-f",
                        "s16le",
                        "-ar",
                        "48000",
                        "-ac",
                        "1",
                        "-i",
                        "pipe:0",
                        "-af",
                        chain,
                        "-f",
                        "s16le",
                        "-ac",
                        "1",
                        "-ar",
                        "48000",
                        "pipe:1",
                    ],
                    input=samples.tobytes(),
                    stdout=subprocess.PIPE,
                    timeout=10,
                    check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                out = array("h", result.stdout)
                self.assertEqual(len(out), size + 803)
                peaks = []
                for pt in impulses:
                    want = pt + 803
                    observed = max(
                        range(want - 50, want + 50), key=lambda n: abs(out[n])
                    )
                    self.assertGreater(abs(out[observed]), 1500)
                    peaks.append(observed - want)
                self.assertEqual(peaks, [0, 0, 0])
