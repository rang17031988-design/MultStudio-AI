"""Opt-in only when H.264 hardware fails before any output."""

import io, json, shutil, subprocess, tempfile, unittest
from array import array
from pathlib import Path
from unittest.mock import patch
from multstudio import diagnostics, edit, jobs, output, resources
from multstudio.project import Problem, binary


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed"
)
class HardwareFallback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "out.mp4"
        self.doc = dict(
            edit.new(),
            fps=30,
            width=160,
            height=96,
            clips=[edit.clip("fixture.mp4", 0, 0.6)],
        )
        subprocess.run(
            output.ff()
            + [
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=160x96:r=30:d=0.6",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=600:duration=0.6",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-c:a",
                "aac",
                str(self.root / "fixture.mp4"),
            ],
            check=True,
        )

    def render(self, **kwargs):
        return output.export(self.root, self.doc, self.dest, device="nvenc", **kwargs)

    def test_strict_and_preflight(self):
        with patch.object(output, "encoder", side_effect=Problem("nvenc unavailable")):
            with self.assertRaisesRegex(Problem, "unavailable"):
                self.render()
            self.assertFalse(self.dest.exists())
            trace = {}
            meta = self.render(fallback_cpu=True, trace=trace)
            self.assertEqual(trace["cpu_fallback"], "GPU_PROBE")
            self.assertEqual(
                {s["codec_name"] for s in meta["streams"]}, {"h264", "aac"}
            )

    def test_low_vram(self):
        with patch.object(resources, "video_free", return_value=10), patch.object(
            resources, "memory_free", return_value=3000
        ), patch.object(output, "encoder") as probe:
            with self.assertRaisesRegex(Problem, "VRAM"):
                self.render(policy={})
            log = []
            self.render(policy={}, fallback_cpu=True, on_fallback=log.append)
            self.assertEqual(log, ["GPU_MEMORY"])
            probe.assert_not_called()

    def test_encoder_missing_and_queue_resume(self):
        folder = self.root / "results"
        changes = []

        def queue(enable):
            return jobs.render_queue(
                self.root,
                [self.doc],
                folder,
                ["mp4"],
                device="nvenc",
                fallback_cpu=enable,
                stage=lambda *args: changes.append(args),
            )

        with patch.object(output, "encoder", return_value="nvenc"), patch.dict(
            output.CODECS, {"nvenc": "multstudio_fake_missing_nvenc"}
        ):
            with self.assertRaises(output.RenderFailure):
                self.render()
            self.assertFalse(self.dest.exists())
            files = queue(True)
        self.assertEqual(len(files), 1)
        self.assertIn(("cpu", 1, 1), changes)
        row = json.loads(next(folder.glob(".multstudio-*.json")).read_text("utf8"))
        self.assertEqual(row["0"]["fallback"], "GPU_INIT")
        with patch.object(output, "encoder", side_effect=AssertionError("repeated")):
            self.assertEqual(queue(False), files)
        self.assertEqual(len(list(folder.glob("*.mp4"))), 1)
        streams = output.target_info(files[0], self.doc)["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        self.assertEqual((video["nb_read_frames"], video["codec_name"]), ("18", "h264"))
        pcm = subprocess.check_output(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-i",
                str(files[0]),
                "-vn",
                "-f",
                "s16le",
                "-ac",
                "1",
                "-ar",
                "48000",
                "-",
            ]
        )
        self.assertGreater(max(array("h", pcm)), 800)

    def test_no_retry_after_output_or_on_unrelated_errors(self):
        class Failed:
            returncode = 1

            def __init__(self, data):
                self.stdout = io.BytesIO(data)
                self.stdin = io.BytesIO()

            def wait(self):
                return self.returncode

            poll = wait

        err = b"[vost#0:0/h264_nvenc @ 123] Error while opening encoder\n"
        for data in [
            b"frame=1\n" + err,
            b"out_time_us=60000\n" + err,
            b"out_time_us=-21000\n" + err,
            b"out_time_us=42000\nout_time_us=0\n" + err,
            b"[aost#0:1/aac @ 000] Error while opening encoder - unsupported sample rate\n",
            b"Unknown encoder 'aac'\n",
            b"Permission denied\n",
        ]:
            with self.subTest(data=data), patch.object(
                output, "encoder", return_value="nvenc"
            ), patch(
                "multstudio.encoder_limit.start_encoder",
                return_value=(Failed(data), None),
            ) as proc:
                with self.assertRaises(output.RenderFailure):
                    self.render(fallback_cpu=True)
                self.assertEqual(proc.call_count, 1)
                self.assertFalse(self.dest.exists())


class LocalHints(unittest.TestCase):
    def test_model_and_interpolation_errors(self):
        for en in (0, 1):
            self.assertEqual(
                diagnostics.explain(Problem("Whisper multilingual model required"), en)[
                    0
                ],
                "ASR_LANG",
            )
            self.assertEqual(
                diagnostics.explain(Problem("RIFE executable mismatch"), en)[0], "RIFE"
            )
