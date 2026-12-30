import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile

from multstudio import edit, output, resources
from multstudio.project import Problem


class MemoryAdmission(unittest.TestCase):
    def setUp(self):
        self.doc = dict(
            edit.new(),
            width=1280,
            height=720,
            clips=[edit.clip("unit.mp4", at=i * 2, duration=2) for i in range(8)],
        )
        self.info = [(3, True, True, 1280, 720)] * 8
        self.fmt = ["yuv420p"] * 8

    def test_multiple_decoders_and_filter_queues(self):
        small = resources.render_mib(self.doc, 2, self.info, self.fmt)
        fast = resources.render_mib(self.doc, 5, self.info, self.fmt)
        self.assertGreater(small, 462)
        self.assertGreater(fast, max(487, small))
        self.assertLess(fast, 1024)
        self.assertGreater(
            resources.render_mib(self.doc, 2, self.info, ["yuv420p10le"] * 8), small
        )
        self.doc["clips"][0]["reverse"] = True
        self.assertGreater(
            resources.render_mib(self.doc, 2, self.info, self.fmt), small
        )

    def test_metadata_admission(self):
        policy = resources.allocate({"ram": 760}, self.doc, snapshot=(12, 5000, 3500))
        result = resources.admit_render(policy, self.doc, self.info, self.fmt)
        self.assertGreater(result["estimated_mib"], policy["estimated_mib"])
        with self.assertRaises(Problem):
            resources.admit_render(
                policy, self.doc, [(3, True, True, 3840, 2160)] * 8, self.fmt
            )

    def test_reject_before_starting_encoder_or_creating_media(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            src = p / "unit.mp4"
            src.write_bytes(b"local unit fixture")
            info = (
                self.info[0],
                {"streams": [{"codec_type": "video", "pix_fmt": "yuv420p"}]},
            )
            with patch.object(
                output, "inspect_source", return_value=info
            ), patch.object(output, "encoder") as encoder, patch.object(
                resources, "memory_free", return_value=4096
            ), patch.object(
                resources, "video_free", return_value=None
            ):
                with self.assertRaisesRegex(Problem, "Low RAM"):
                    output.export(
                        p,
                        self.doc,
                        p / "movie.mp4",
                        policy={"ram": 320, "mode": "economy"},
                    )
                encoder.assert_not_called()
            self.assertEqual(list(p.iterdir()), [src])
