from pathlib import Path
import tempfile, unittest, json
from multstudio import edit, speech, extensions
from multstudio.output import export
from multstudio.project import binary, run, Problem


class Extensions(unittest.TestCase):
    def setUp(self):
        self.doc = dict(
            edit.new(), width=320, height=180, clips=[edit.clip("shot.mp4", 0, 0.5)]
        )
        self.recipe = extensions.read(
            Path(__file__).resolve().parents[1] / "examples/amber.recipe.json"
        )
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)

    def test_permissions(self):
        self.assertRaises(
            Problem, extensions.apply, self.doc, 0, self.recipe, ["video"]
        )
        d, settings = extensions.apply(
            self.doc, 0, self.recipe, self.recipe["permissions"]
        )
        self.assertEqual(settings["mbps"], 6)
        self.assertEqual(d["clips"][0]["look"], "cinema")
        self.assertNotIn("look", self.doc["clips"][0])

    def test_reject_arbitrary_code(self):
        self.recipe["settings"]["video"]["run"] = "test"
        path = self.p / "bad.recipe.json"
        edit.atomic(path, self.recipe)
        self.assertRaises(Problem, extensions.read, path)

    def test_word_timing(self):
        d = dict(
            self.doc,
            style="karaoke",
            words=[[0.05, 0.17, " Fun"], [0.18, 0.21, "ny"], [0.3, 0.4, " cat"]],
        )
        text = speech.serialize([[0, 0.5, "Funny cat!"]], "ass", d)
        self.assertIn(r"\kt5\kf16", text)
        self.assertIn(r"\kt30\kf10", text)
        self.assertNotIn(r"\kt", speech.serialize([[0, 0.5, "Funny dog"]], "ass", d))

    def test_lut(self):
        run(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=320x180:r=30:d=1",
                "-c:v",
                "libx264",
                str(self.p / "shot.mp4"),
            ]
        )
        (self.p / "look.cube").write_text(
            "LUT_3D_SIZE 2\n"
            + "\n".join(f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1))
        )
        self.doc["clips"][0].update(lut="look.cube")
        export(self.p, self.doc, self.p / "out.mp4")
        (self.p / "look.cube").write_text("LUT_3D_SIZE 2\nnan 0 1\n")
        self.assertRaises(Problem, export, self.p, self.doc, self.p / "reject.mp4")

    def test_large_template(self):
        j = self.p / "x.json"
        j.write_bytes(b" " * 65000)
        self.assertRaises(Problem, extensions.read, j)
