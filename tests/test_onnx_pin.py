import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import replace
from multstudio.model_sizes import MODELS
from multstudio.vision import pinned_onnx, Problem


class NativeModels(unittest.TestCase):
    def test_exact_input(self):
        data = b"unit test input"
        h = hashlib.sha256(data).hexdigest()
        model = MODELS["YuNet"]
        item = replace(model.files[0], size=len(data), sha=h)
        with tempfile.TemporaryDirectory() as root, patch.dict(
            MODELS, {"YuNet": replace(model, files=(item,))}
        ):
            f = Path(root) / "модель.onnx"
            f.write_bytes(data)
            verified = pinned_onnx("YuNet", f, h)
            f.write_bytes(b"x" * len(data))
            self.assertEqual(verified, data)
            self.assertIsInstance(verified, bytes)
            with self.assertRaises(Problem):
                pinned_onnx("YuNet", f, h)

    def test_bounded_and_pinned(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("PP-HumanSeg", "YuNet"):
                item = MODELS[name].files[0]
                f = Path(root) / item.name
                with f.open("wb") as stream:
                    stream.truncate(item.size + 1)
                with patch.object(Path, "open", side_effect=AssertionError):
                    with self.assertRaises(Problem):
                        pinned_onnx(name, f, item.sha)
                    with self.assertRaises(Problem):
                        pinned_onnx(name, f, "changed")
