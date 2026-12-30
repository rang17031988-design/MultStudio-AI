import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multstudio import edit, jobs, diagnostics


class Protection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "project.json"
        self.doc = dict(edit.new(), clips=[edit.clip("one.mp4")])
        (self.root / "one.mp4").write_bytes(b"fixture")

    def test_single_writer(self):
        from multstudio.exclusive import writing

        with writing(self.file):
            with self.assertRaisesRegex(ValueError, "another writer"):
                edit.save(self.file, self.doc)
        self.assertFalse(self.file.exists())
        edit.save(self.file, self.doc)

    def test_peaks(self):
        import shutil, wave
        from multstudio.auto import overview

        if not shutil.which("ffmpeg"):
            self.skipTest("FFmpeg required")
        sound = self.root / "peaks.wav"
        with wave.open(str(sound), "wb") as stream:
            stream.setparams((1, 2, 8000, 0, "NONE", ""))
            stream.writeframes(bytes(8000) + b"\x00\x40" * 4000)
        peaks = overview(sound, 1)
        self.assertEqual(len(peaks), 20)
        self.assertEqual(peaks[:10], [0.0] * 10)
        self.assertAlmostEqual(peaks[-1], 0.5, places=3)

    def test_external_change(self):
        stamp = edit.save(self.file, self.doc)
        changed = dict(self.doc, width=848)
        current = edit.save(self.file, changed, True, expected=stamp)
        self.assertEqual(edit.revision(self.file), current)
        with self.assertRaisesRegex(ValueError, "changed on disk") as err:
            edit.save(self.file, self.doc, True, expected=stamp)
        self.assertEqual(diagnostics.explain(err.exception)[0], "CONFLICT")
        self.assertEqual(edit.read_doc(self.file), changed)
        self.file.unlink()
        with self.assertRaises(ValueError):
            edit.save(self.file, self.doc, True, expected=current)
        self.assertFalse(self.file.exists())

    def test_change_during_backup(self):
        stamp = edit.save(self.file, self.doc)
        other = dict(self.doc, width=872)
        real = edit.atomic

        def race(path, *args, **kw):
            if path == self.file:
                real(path, other)
            return real(path, *args, **kw)

        with patch.object(edit, "atomic", race), self.assertRaises(ValueError):
            edit.save(self.file, self.doc, True, expected=stamp)
        self.assertEqual(edit.read_doc(self.file), other)

    def test_distinct_outputs(self):
        def fake(base, doc, path, clean, **options):
            path.write_bytes(bytes([clean]))

        with patch.object(
            edit, "media", return_value=(3, True, False, 32, 32)
        ), patch.object(jobs, "export", side_effect=fake), patch.object(
            jobs, "target_info"
        ):
            args = self.root, [self.doc], self.root, ["mp4"]
            a, b = jobs.render_queue(*args, clean=True)
            log = next(self.root.glob(".multstudio-*.json"))
            rows = json.loads(log.read_text())
            rows["0"], rows["1"] = rows["1"], rows["0"]
            edit.atomic(log, rows)
            swapped = jobs.render_queue(*args, clean=True)
            self.assertFalse(set(swapped) & {a, b})
            rows["1"] = rows["0"] = json.loads(log.read_text())["0"]
            a = swapped[0]
            edit.atomic(log, rows)
            x, y = jobs.render_queue(*args, clean=True)
            self.assertEqual(a, x)
            self.assertNotIn(y, [a, b])
            self.assertEqual(y.read_bytes(), b.read_bytes())
            self.assertEqual([x, y], jobs.render_queue(*args, clean=True))
            edit.atomic(log, [])
            with self.assertRaisesRegex(ValueError, "Invalid job receipt"):
                jobs.render_queue(*args, clean=True)
            self.assertEqual(json.loads(log.read_text()), [])
