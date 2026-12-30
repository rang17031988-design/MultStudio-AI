from multstudio import edit, workflow
from pathlib import Path
import tempfile, unittest


class Import(unittest.TestCase):
    def test_graph(self):
        def node(t, **kv):
            return dict(class_type=t, inputs=kv)

        g = {
            "3": node(
                "KSampler", steps=16, seed=128, positive=["6", 0], latent_image=["5", 0]
            ),
            "4": node("CheckpointLoaderSimple", ckpt_name="outside.safetensors"),
            "5": node("EmptyLatentImage", width=512, height=512),
            "6": node("CLIPTextEncode", text="paper boat"),
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "graph.json"
            edit.atomic(p, g)
            self.assertEqual(
                workflow.parse(p),
                dict(prompt="paper boat", steps=16, seed=128, size="512x512"),
            )
            for x in ("-o new.bin", "note\nignored"):
                g["6"]["inputs"]["text"] = x
                edit.atomic(p, g)
                with self.assertRaises(ValueError):
                    workflow.parse(p)
            g["6"]["inputs"]["text"] = "paper boat"
            g["7"] = node("Custom")
            edit.atomic(p, g)
            with self.assertRaises(ValueError):
                workflow.parse(p)
