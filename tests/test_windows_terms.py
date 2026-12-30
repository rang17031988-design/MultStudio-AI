"""Exercise the application prompt in temporary test profiles only."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


class WindowsTerms(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication(["terms"])
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.profile = self.root / "profile"
        folder = self.root / "notices"
        folder.mkdir()
        self.text = folder / "MICROSOFT-RIGHTS.txt"
        self.text.write_bytes((Path(__file__).parents[1] / "packaging/licenses" / self.text.name).read_bytes())

    def test_decline(self):
        from multstudio.windows_terms import review
        with patch("PySide6.QtWidgets.QDialog.exec", return_value=0):
            self.assertFalse(review(self.profile, self.root))
        self.assertFalse(self.profile.exists())

    def test_confirm_on_test_profile_then_tamper(self):
        from multstudio.windows_terms import review
        with patch("PySide6.QtWidgets.QDialog.exec", return_value=1) as accept:
            self.assertTrue(review(self.profile, self.root))
            self.assertTrue(review(self.profile, self.root))
            self.assertEqual(accept.call_count, 1)
        self.text.write_bytes(b"edited")
        with patch("PySide6.QtWidgets.QMessageBox.critical") as warn:
            self.assertFalse(review(self.profile, self.root))
            self.assertEqual(warn.call_count, 1)
