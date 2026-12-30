from unittest.mock import patch
import os, unittest, tempfile
from pathlib import Path
from multstudio import diagnostics, styles, output
from multstudio.project import Problem


class ReleaseChecks(unittest.TestCase):
    def test_silent_video(self):
        from multstudio import auto, edit

        with patch.object(auto, "media", return_value=(2, True, False)), patch.object(auto, "levels") as analyze:
            with self.assertRaises(Problem) as issue:
                auto.pause_edit("silent.mp4", edit.clip("silent.mp4", 0, 2))
            analyze.assert_not_called()
            self.assertEqual(diagnostics.explain(issue.exception)[0], "PAUSE_TRACK")
            self.assertIn("audio track", diagnostics.explain(issue.exception, True)[1])

    def test_pauses_only_in_selected_range(self):
        from multstudio import auto, edit

        clip = edit.clip("sample.wav", 0, 3, -1, start=4)
        with patch.object(auto, "media", return_value=(7, False, True)), patch.object(auto, "levels") as analyze:
            analyze.return_value = [0] * 40 + [1] * 100
            self.assertIsNone(auto.pause_edit("sample.wav", clip))
            analyze.return_value = [1] * 100 + [0] * 20 + [1] * 20
            cuts = auto.pause_edit("sample.wav", clip)
            self.assertEqual(len(cuts), 2)
            self.assertAlmostEqual(cuts[1]["start"], 5.92)
            self.assertAlmostEqual(cuts[1]["at"], 1.08)
            self.assertNotIn("fade", clip)

    def test_template_ids(self):
        self.assertEqual(list(styles.BUILTINS), list(styles.MENU_RU))
        labels = list(styles.MENU_RU.values())
        self.assertEqual(len(set(labels)), 18)
        for label in labels:
            self.assertRegex(label, "[А-Яа-я]")
            self.assertNotIn("&", label)

    def test_cut_details(self):
        exc = Problem("Place playhead inside the clip")
        self.assertEqual(diagnostics.explain(exc)[0], "CUT_POSITION")
        self.assertIn("Курсор", diagnostics.details(exc))
        self.assertEqual(diagnostics.details(exc, True), str(exc))
        self.assertEqual(diagnostics.details(ValueError(str(exc))), str(exc))
        self.assertEqual(diagnostics.details(Problem("Unexpected")), "Unexpected")

    def test_dir_access_denied(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError) as mkdir:
            with self.assertRaises(PermissionError):
                with output.export_workspace(Path.cwd()):
                    self.fail("no permission")
            mkdir.assert_called_once()

    def test_conflict_never_removes_previous_directory(self):
        with tempfile.TemporaryDirectory() as root:
            before = Path(root) / ".ms-test"
            before.mkdir()
            existing = before / "test.txt"
            existing.write_bytes(b"keep")
            with patch.object(output.secrets, "token_hex", return_value="test"):
                with self.assertRaises(FileExistsError):
                    with output.export_workspace(Path(root)):
                        self.fail("already exists")
            self.assertEqual(existing.read_bytes(), b"keep")

    def test_failure_removes_own_files(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(Problem):
                with output.export_workspace(Path(root)) as child:
                    (child / "edit.txt").write_bytes(b"test")
                    raise Problem("cancelled")
            self.assertFalse(child.exists())

    def test_replaced_directory_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            with output.export_workspace(Path(root)) as child:
                child.rename(Path(root) / "moved")
                child.mkdir()
                foreign = child / "unrelated"
                foreign.write_bytes(b"keep")
            self.assertEqual(foreign.read_bytes(), b"keep")
