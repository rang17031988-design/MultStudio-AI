"""Source-only setup never needs a pre-existing Windows installer."""
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr
import io
import runpy
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


class Checkout(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        mod = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tooling/source_setup.py"))
        self.main = mod["main"]
        self.main.__globals__["__file__"] = str(self.root / "tooling/source_setup.py")

    def invoke(self, *args, consent="n"):
        with patch.object(sys, "argv", ["setup", *args]), patch.object(sys, "platform", "win32"), \
                patch.object(sys, "version_info", (3, 14, 11)), patch("shutil.which", return_value="tool"), \
                patch("shutil.disk_usage", return_value=SimpleNamespace(free=2**34)), \
                patch("subprocess.run") as run, patch("builtins.input", return_value=consent), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            try:
                status = self.main()
            except SystemExit as exc:
                status = str(exc)
            return status, [tuple(map(str, row.args[0])) for row in run.call_args_list]

    def test_explicit_download_only(self):
        self.assertEqual(self.invoke(), (1, []))
        status, calls = self.invoke(consent="y")
        self.assertEqual(status, 0)
        self.assertIn("--require-hashes", calls[1])
        self.assertIn("https://pypi.org/simple", calls[1])
        self.assertNotIn("install_binding.py", str(calls))

    def test_offline_and_existing(self):
        status, calls = self.invoke("--offline", str(self.root))
        self.assertEqual(status, 0)
        self.assertIn("--no-index", calls[1])
        self.assertNotIn("https:", str(calls))
        (self.root / ".venv").mkdir()
        status, calls = self.invoke("--offline", str(self.root))
        self.assertIn("preserved", status)
        self.assertFalse(calls)

    def test_missing_inputs(self):
        self.assertFalse(self.invoke("--offline", "absent-wheel-folder")[1])
        self.assertFalse(self.invoke("absent-rc4-package")[1])
