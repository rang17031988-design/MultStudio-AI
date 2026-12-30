import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from multstudio.enrollment import inspect_files
from multstudio.output import Control, Cancelled
from multstudio.project import Problem


class LocalModels(unittest.TestCase):
    def setUp(self):
        session = tempfile.TemporaryDirectory()
        self.addCleanup(session.cleanup)
        self.model = Path(session.name) / "проба.bin"
        self.engine = self.model.with_suffix(".exe")
        self.config = self.model.with_suffix(".param")
        self.model.write_bytes(b"abc" * 800000)
        self.engine.write_bytes(b"not executable")
        self.config.write_bytes(b"settings")
        self.ctl = Control()

    def scan(self, progress):
        return inspect_files(
            "RealESRGAN 4x", self.model, self.engine, self.ctl, progress
        )

    def test_hash_order_and_progress(self):
        seen = []
        c = self.scan(seen.append)
        self.assertEqual(seen, sorted(set(seen)))
        self.assertGreater(len(seen), 2)
        self.assertEqual(seen[-1], 1)
        self.assertEqual(
            c.record(),
            [str(self.engine), str(self.model)]
            + [
                hashlib.sha256(f.read_bytes()).hexdigest()
                for f in [self.model, self.engine, self.config]
            ],
        )

    def test_cancel_during_hash(self):
        with self.assertRaises(Cancelled):
            self.scan(lambda p: self.ctl.cancel())

    def test_changed_during_confirmation(self):
        c = self.scan(lambda p: None)
        self.config.write_bytes(b"swapped")
        with self.assertRaises(Problem):
            c.record()

    def test_untrusted_or_empty(self):
        with self.assertRaises(Problem):
            inspect_files("YuNet", self.model, None, self.ctl, lambda p: None)
        self.model.write_bytes(b"")
        with self.assertRaises(Problem):
            self.scan(lambda p: None)

    def test_settings_storage_failure(self):
        from multstudio.studio import Editor

        instance = SimpleNamespace(conf={"old": True}, prefs=self.config)
        with patch("multstudio.studio.ed.atomic", side_effect=OSError):
            with self.assertRaises(OSError):
                Editor.store_connection(instance, "Piper", ["x"])
            with self.assertRaises(OSError):
                Editor.store_connection(instance, "old", None)
        self.assertEqual(instance.conf, {"old": True})
