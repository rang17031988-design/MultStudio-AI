from dataclasses import replace
from pathlib import Path
import tempfile, unittest, hashlib
from unittest.mock import patch
from multstudio import library
from multstudio.project import Problem
from multstudio.output import Control, Cancelled
from multstudio.model_sizes import MODELS, File


class Managed(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.profile = self.root / "Профиль"
        self.key = "Whisper"
        self.src = self.root / "sample.bin"
        self.src.write_bytes(b"local sample")
        self.exe = self.root / "whisper-cli.exe"
        self.exe.write_bytes(b"test engine, never executed")
        self.ctrl = Control()
        f = File(
            self.src.name,
            self.src.stat().st_size,
            hashlib.sha256(self.src.read_bytes()).hexdigest(),
            "local test",
        )
        p = patch.dict(MODELS, {self.key: replace(MODELS[self.key], files=(f,))})
        p.start()
        self.addCleanup(p.stop)

    def install(self):
        return library.copy_model(
            self.profile, self.key, self.root, str(self.exe), self.ctrl, lambda p: None
        )

    def test_roundtrip(self):
        row = self.install().record()
        self.assertEqual(self.install().record(), row)
        self.assertEqual(Path(row[1]).read_bytes(), self.src.read_bytes())
        with self.assertRaises(Problem):
            library.remove_copy(self.profile, self.key, {self.key: row}, self.ctrl)
        self.assertEqual(library.remove_copy(self.profile, self.key, {}, self.ctrl), 1)
        self.assertFalse(Path(row[1]).exists())
        self.assertTrue(self.exe.is_file())
        self.assertEqual(self.src.read_bytes(), b"local sample")

    def test_protect_user_changes(self):
        path = Path(self.install().record()[1])
        extra = path.with_name("notes.txt")
        extra.write_text("user")
        with self.assertRaises(Problem):
            library.remove_copy(self.profile, self.key, {}, self.ctrl)
        self.assertTrue(path.is_file())
        self.assertEqual(extra.read_text(), "user")
        extra.unlink()
        path.write_bytes(b"changed")
        with self.assertRaises(Problem):
            library.remove_copy(self.profile, self.key, {}, self.ctrl)
        self.assertEqual(path.read_bytes(), b"changed")

    def test_corrupt_and_cancel(self):
        self.src.write_bytes(b"local Sample")
        with self.assertRaises(Problem):
            self.install()
        self.assertFalse(library.path_for(self.profile, self.key).exists())
        self.ctrl.cancel()
        with self.assertRaises(Cancelled):
            self.install()
        self.assertFalse(library.path_for(self.profile, self.key).exists())

    def test_reject_unknown_and_low_disk(self):
        with self.assertRaises(Problem):
            library.checked_path(self.profile, "../input")
        with patch("multstudio.library.shutil.disk_usage") as disk:
            disk.return_value.free = 0
            with self.assertRaises(Problem):
                self.install()
        self.assertFalse(library.path_for(self.profile, self.key).exists())


if __name__ == "__main__":
    unittest.main()
