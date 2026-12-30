"""Crash boundaries, resource decisions and real overlapping CPU exports."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from multstudio import edit, jobs, output, render
from multstudio.exclusive import writing


class ControlTests(unittest.TestCase):
    def test_cancel_stalled_encoder_and_detach(self):
        ctrl = output.Control()
        # This child never emits progress and does not read commands.
        with subprocess.Popen(
            [sys.executable, "-B", "-c", "import sys; sys.stdin.buffer.read()"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as p:
            p._multstudio_ffmpeg = True
            try:
                ctrl.child = p
                ctrl.cancel()
                self.assertNotEqual(p.wait(timeout=3), 0)
            finally:
                if p.poll() is None:
                    p.kill()
                ctrl.child = None
            self.assertFalse(ctrl._workers)


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed"
)
class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dest = self.root / "renders"
        self.src = self.root / "fixture.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=160x96:r=30:d=1",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=210:duration=1",
                "-c:v",
                "libx264",
                "-threads",
                "1",
                "-c:a",
                "aac",
                str(self.src),
            ],
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.doc = dict(
            edit.new(),
            fps=30,
            width=160,
            height=96,
            clips=[edit.clip(self.src.name, 0, 1)],
        )
        self.args = self.root, [self.doc], self.dest, ["mp4", "webm"]

    def test_real_concurrent_and_resume_across_modes(self):
        rendezvous = threading.Barrier(2, timeout=12)
        workers = set()
        actual = output.export

        def encode(*a, **kw):
            workers.add(threading.get_ident())
            self.assertEqual(kw["threads"], 2)
            self.assertEqual(kw["policy"]["ram"], (4096 - 384 - 256) // 2)
            rendezvous.wait()
            return actual(*a, **kw)

        changes = []
        with patch.object(jobs, "export", side_effect=encode), patch(
            "multstudio.resources.memory_free", return_value=4096
        ), patch("multstudio.resources.os.cpu_count", return_value=8):
            result = jobs.render_queue(
                *self.args, parallel=True, progress=changes.append
            )
        self.assertEqual(len(workers), 2)
        self.assertEqual([p.suffix for p in result], [".mp4", ".webm"])
        self.assertEqual(changes, sorted(changes))
        self.assertEqual(changes[-1], 1.0)
        with patch.object(jobs, "export", side_effect=AssertionError):
            self.assertEqual(jobs.render_queue(*self.args), result)
        self.assertEqual(len(list(self.dest.glob("*.json"))), 1)

    def test_low_memory_gpu_and_manual_single_cpu(self):
        options = lambda **kw: jobs._pair_options(
            self.root, self.doc, ["mp4", "mov"], kw, self.root
        )
        with patch("multstudio.resources.memory_free", return_value=970):
            self.assertIsNone(options())
        self.assertIsNone(options(device="auto"))
        self.assertIsNone(options(threads=1))
        self.assertIsNone(options(policy=dict(mode="economy")))

    def test_finalization_failure_never_reports_completion(self):
        stages, progress, counts = [], [], []
        args = (*self.args[:3], ["mp4"])

        def fail(tmp, requested):
            streams = output.target_info(tmp, self.doc)["streams"]
            counts.extend(
                v["nb_read_frames"] for v in streams if v["codec_type"] == "video"
            )
            raise PermissionError("fixture")

        with patch.object(render, "publish", side_effect=fail), self.assertRaises(
            PermissionError
        ):
            jobs.render_queue(
                *args,
                progress=progress.append,
                stage=lambda key, i, n: stages.append(key)
            )
        self.assertEqual(stages[-3:], ["probe", "verify", "commit"])
        self.assertEqual(counts, ["30"])
        self.assertLess(max(progress), 1)
        self.assertFalse(list(self.dest.glob("*.mp4")))
        ctrl = output.Control()

        def cancel(key, i, n):
            if key == "commit":
                ctrl.cancel()

        with self.assertRaises(output.Cancelled):
            jobs.render_queue(
                *args, progress=progress.append, stage=cancel, control=ctrl
            )
        self.assertFalse(list(self.dest.glob("*.mp4")))
        self.assertLess(max(progress), 1)
        jobs.render_queue(*args, progress=progress.append)
        self.assertEqual(progress.count(1), 1)
        self.assertEqual(len(list(self.dest.glob("*.mp4"))), 1)

    def test_post_publish_crash_and_external_collision(self):
        publish = render.publish
        attempts = []

        def race(temp, path):
            attempts.append(path)
            if len(attempts) == 1:
                path.write_bytes(b"untouchable")
            publish(temp, path)
            raise RuntimeError("after commit")

        args = (*self.args[:3], ["mp4"])
        with patch.object(render, "publish", side_effect=race), self.assertRaisesRegex(
            RuntimeError, "after commit"
        ):
            jobs.render_queue(*args)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0].read_bytes(), b"untouchable")
        with patch.object(jobs, "export", side_effect=AssertionError):
            self.assertEqual(jobs.render_queue(*args), attempts[1:])

    def test_transient_error_does_not_duplicate(self):
        args = (*self.args[:3], ["mp4"])
        saved = jobs.render_queue(*args)
        with patch.object(
            jobs, "target_info", side_effect=PermissionError
        ), self.assertRaises(PermissionError):
            jobs.render_queue(*args)
        with patch.object(
            jobs, "target_info", side_effect=edit.Problem("probe unavailable")
        ), self.assertRaisesRegex(edit.Problem, "probe unavailable"):
            jobs.render_queue(*args)
        self.assertEqual(list(self.dest.glob("*.mp4")), saved)
        with writing(self.dest / ".multstudio-exports"), self.assertRaisesRegex(
            edit.Problem, "another writer"
        ):
            jobs.render_queue(*args)

    def test_source_replaced_before_delivery(self):
        verify = output.target_info

        def replace(path, *a, **kw):
            r = verify(path, *a, **kw)
            with self.src.open("ab") as f:
                f.write(b"changed")
            return r

        with patch.object(
            output, "target_info", side_effect=replace
        ), self.assertRaisesRegex(edit.Problem, "Source changed"):
            jobs.render_queue(*self.args)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_low_resource_resume_and_changed_during_probe(self):
        result = jobs.render_queue(*self.args)
        with patch("multstudio.resources.memory_free", return_value=435), patch.object(
            jobs, "export", side_effect=AssertionError
        ):
            self.assertEqual(jobs.render_queue(*self.args, parallel=True), result)

        def swap(path, *a, **kw):
            other = path.with_suffix(".replace")
            other.write_bytes(b"x" * path.stat().st_size)
            other.replace(path)

        with patch.object(
            jobs, "target_info", side_effect=swap
        ), self.assertRaisesRegex(edit.Problem, "Output changed"):
            jobs.render_queue(*self.args)

    def test_journal_failure_before_publish(self):
        with patch.object(
            jobs, "atomic", side_effect=OSError("quota")
        ), self.assertRaisesRegex(OSError, "quota"):
            jobs.render_queue(*self.args)
        self.assertEqual(list(self.dest.iterdir()), [])
