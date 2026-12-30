from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from multstudio import bootstrap, project


class Distribution(TestCase):
    def test_widget_mismatch_before_gui_import(self):
        versions = dict.fromkeys(bootstrap.QT_PARTS, (6, 12, 1))
        versions["Widgets"] = (6, 12, 0)
        with self.assertRaisesRegex(bootstrap.StartupError, "Qt6Widgets.dll"):
            bootstrap.coherent(versions)

    def test_consistent_local_replacement(self):
        for version in [(6, 12, 1), (6, 12, 2)]:
            self.assertEqual(bootstrap.coherent(dict.fromkeys(bootstrap.QT_PARTS, version)), version)

    def test_missing_external_tools(self):
        with patch("os.get_exec_path", return_value=[]):
            for name in ("ffmpeg", "ffprobe"):
                with self.assertRaisesRegex(project.Problem, name):
                    project.binary(name)

    def test_metadata_reuse_is_bounded_and_invalidated(self):
        with tempfile.TemporaryDirectory() as td, patch.object(project, "binary", return_value="ffprobe"), patch.object(
            project, "run", return_value='{"streams":[{"codec_type":"video"}]}'
        ) as call:
            p = Path(td) / "Фильм один.mp4"
            p.write_bytes(b"fixture")
            project.probe(p)["streams"].clear()
            self.assertTrue(project.probe(p)["streams"])
            self.assertEqual(call.call_count, 1)
            p.write_bytes(b"second fixture")
            project.probe(p)
            self.assertEqual(call.call_count, 2)
            with self.assertRaises(FileNotFoundError):
                project.probe(Path(td) / "gone.mp4")

    def test_verification_bypasses_cache(self):
        with tempfile.TemporaryDirectory() as td, patch.object(project, "binary", return_value="ffprobe"), patch.object(
            project, "run", return_value='{"streams":[]}'
        ) as call:
            p = Path(td) / "video.mp4"
            p.write_bytes(b"fixture")
            project.probe(p)
            project.probe(p, refresh=True)
            self.assertEqual(call.call_count, 2)

    def test_changed_during_analysis(self):
        with tempfile.TemporaryDirectory() as td, patch.object(project, "binary", return_value="ffprobe"):
            src = Path(td) / "case.mp4"
            src.write_bytes(b"first")

            def switch(*a, **k):
                src.write_bytes(b"different")
                return '{"streams":[]}'

            with patch.object(project, "run", side_effect=switch):
                with self.assertRaisesRegex(project.Problem, "changed"):
                    project.probe(src)
