"""Independent camera and recorder clocks, blind silence checks and undo."""

from pathlib import Path
import copy
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
import wave

from multstudio import edit, sync_audio, output
from multstudio.project import Problem


@unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy required")
class Align(unittest.TestCase):
    def test_numeric(self):
        import numpy as np

        rng = np.random.default_rng(42)
        samples = rng.normal(size=24000)
        recorded = -samples * 0.6 + rng.normal(size=len(samples)) * 0.2
        for offset in (0, 130, 707, 4218):
            other = np.r_[np.zeros(offset), recorded]
            self.assertEqual(sync_audio.delay(samples, other)[0], offset / 8000)
            self.assertEqual(sync_audio.delay(other, samples)[0], -offset / 8000)
        for a, b in (
            (samples, np.zeros(21000)),
            (samples, rng.normal(size=len(samples))),
            (samples[:100], samples),
            (np.tile(samples[:600], 40), np.tile(samples[:600], 40)),
        ):
            with self.assertRaises(Problem):
                sync_audio.delay(a, b)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed"
    )
    def test_export_and_undo(self):
        import numpy as np
        from multstudio.render import ff

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            rng = np.random.default_rng(19)
            audio = rng.normal(0, 0.08, 3 * 48000)
            # Impulses mark two separate light changes.
            audio[[24000, 96000]] = 0.98
            for name, signal in (
                ("ref", audio),
                ("mic", np.r_[np.zeros(18000), audio]),
            ):
                with wave.open(str(root / (name + ".wav")), "wb") as w:
                    w.setparams((1, 2, 48000, 0, "NONE", ""))
                    w.writeframes((signal * 32767).astype("<i2").tobytes())
            camera = root / "camera.mkv"
            subprocess.run(
                ff()
                + [
                    "-f",
                    "lavfi",
                    "-i",
                    "color=black:s=160x96:r=30:d=3",
                    "-i",
                    str(root / "ref.wav"),
                    "-vf",
                    r"drawbox=color=white:t=fill:enable=eq(n\,15)+eq(n\,60)",
                    "-threads",
                    "1",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "pcm_s16le",
                    str(camera),
                ],
                check=True,
                timeout=30,
            )
            doc = dict(
                edit.new(),
                width=160,
                height=96,
                fps=30,
                clips=[
                    edit.clip(camera.name, duration=3, gain=0),
                    edit.clip("mic.wav", at=0.2, duration=3.375, track=-1),
                ],
            )
            before = copy.deepcopy(doc)
            new, lag, peak, trim = sync_audio.align(root, doc, 0, 1)
            self.assertEqual(before, doc)
            self.assertAlmostEqual(lag, 0.375, places=4)
            self.assertAlmostEqual(trim, 0.375, places=4)
            self.assertGreater(peak, 0.98)
            history = edit.History(doc)
            history.set(new)
            history.undo()
            self.assertEqual(history.doc, before)
            video = root / "result.mp4"
            output.export(root, new, video, threads=2)

            def decode(*params):
                return subprocess.check_output(
                    ff() + ["-i", str(video), *params, "pipe:1"], timeout=30
                )

            frames = np.frombuffer(
                decode("-an", "-vf", "scale=1:1,format=gray", "-f", "rawvideo"),
                np.uint8,
            )
            track = np.frombuffer(
                decode("-vn", "-ac", "1", "-ar", "48000", "-f", "f32le"), "<f4"
            )
            self.assertEqual(list(np.flatnonzero(frames > 180)), [15, 60])
            for index in (15, 60):
                start = index * 1600 - 7000
                end = start + 14000
                corr = np.correlate(
                    track[start - 1200 : end + 1200], audio[start:end], mode="valid"
                )
                err = int(corr.argmax()) - 1200
                print("sync check frame", index, "samples", err)
                self.assertLessEqual(abs(err), 48)
            later = copy.deepcopy(doc)
            later["clips"][0]["at"] = 1.5
            new, _, _, trim = sync_audio.align(root, later, 0, 1)
            self.assertAlmostEqual(new["clips"][1]["at"], 1.125)
            self.assertEqual(trim, 0)
            ctl = output.Control()
            ctl.cancel()
            with self.assertRaises(output.Cancelled):
                sync_audio.align(root, doc, 0, 1, ctl)
