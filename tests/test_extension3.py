from multstudio import extensions, edit
from pathlib import Path
import tempfile, unittest


class NeuralPreset(unittest.TestCase):
    def test_local_presets(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "neural.json"
            for scale in [True, 1, "2", 2, 4, 8]:
                record = dict(
                    api=1,
                    name="Trial",
                    permissions=["neural"],
                    settings=dict(neural=dict(scale=scale)),
                )
                edit.atomic(p, record)
                if scale not in (2, 4):
                    with self.assertRaises(ValueError):
                        extensions.read(p)
                    continue
                r = extensions.read(p)
                with self.assertRaises(ValueError):
                    extensions.neural_model(r, [])
                with self.assertRaises(ValueError):
                    extensions.apply(edit.new(), 0, r, ["neural"])
                self.assertEqual(
                    extensions.neural_model(r, ["neural"]),
                    "RealESRGAN" if scale == 2 else "RealESRGAN 4x",
                )
                record["settings"]["neural"]["model"] = "path.exe"
                edit.atomic(p, record)
                with self.assertRaises(ValueError):
                    extensions.read(p)
