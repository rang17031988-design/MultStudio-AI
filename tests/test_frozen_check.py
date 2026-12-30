import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from multstudio.bootstrap import run_check


class CheckExit(unittest.TestCase):
    def test_return_and_preserve_result(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(run_check(lambda: 0, td), 0)
            self.assertEqual(run_check(lambda: 7, td), 7)
            self.assertFalse(list(Path(td).iterdir()))

    def test_bounded_report_on_failed_check(self):
        def low():
            raise ValueError("Low RAM · sensitive file name")

        with tempfile.TemporaryDirectory() as td, patch("sys.stderr", None):
            self.assertEqual(run_check(low, td), 42)
            report = next(Path(td).glob("failed-check-*.json")).read_text("utf8")
            self.assertNotIn("sensitive", report)
            self.assertEqual(json.loads(report)["reason"], "insufficient memory")
            self.assertEqual(run_check(low, Path(td) / "missing"), 43)
