import tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch
from multstudio import edit as ed


class Recovery(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.b = Path(t.name)
        self.f = self.b / "ed.json"
        self.d = dict(ed.new(), clips=[ed.clip("shot.mp4", duration=1)])

    def test_variants(self):
        other = dict(self.d, width=720, height=1280)
        ed.save(self.f, self.d, variants=[other])
        self.assertEqual(ed.read_bundle(self.f), (self.d, [other], False))
        ed.save(self.f, other, True)
        self.assertEqual(
            ed.read_bundle(self.b / "ed.json.backup"), (self.d, [other], False)
        )
        batch = [dict(self.d, width=640 + 2*i) for i in range(24)]
        ed.save(self.f, other, True, variants=batch)
        self.assertEqual(ed.read_bundle(self.f), (other, batch, False))
        with self.assertRaises(ValueError):
            ed.save(self.f, other, True, variants=batch + [dict(self.d, width=-1)])
        self.assertEqual(ed.read_bundle(self.f), (other, batch, False))

    def test_legacy_both(self):
        self.f.write_text(json.dumps(dict(version=1, mode="both")))
        with patch.object(
            ed,
            "from_v1",
            side_effect=lambda p, d: dict(
                ed.new(), height=720 if d["mode"] == "landscape" else 1280
            ),
        ):
            a, b, v = ed.read_bundle(self.f)
        self.assertTrue(v)
        self.assertEqual((a["height"], b[0]["height"]), (1280, 720))

    def test_previous_survives(self):
        d = dict(self.d, width=720)
        ed.checkpoint(self.f, self.b, self.d, [d])
        ed.checkpoint(self.f, self.b, d, [])
        self.f.write_text("{")
        self.assertEqual(
            ed.restore(self.b / "recovery.previous.json"), (self.b, self.d, [d])
        )

    def test_switch_and_limit(self):
        other = self.b / "second"
        other.mkdir()
        ed.checkpoint(self.f, self.b, self.d, [])
        ed.checkpoint(self.f, other, self.d, [])
        backup = self.b / "recovery.previous.json"
        across = [ed.restore(p) for p in (self.f, backup)]
        self.assertEqual(across, [(other, self.d, [])] * 2)
        huge = dict(
            self.d, cues=[[i * 0.1, (i + 1) * 0.1, "Я" * 319] for i in range(9000)]
        )
        ed.validate(huge)
        with self.assertRaisesRegex(ValueError, "16 MB"):
            ed.checkpoint(self.f, other, huge, [huge] * 4)
        self.assertEqual(across, [ed.restore(p) for p in (self.f, backup)])

    def test_atomic_cleanup(self):
        ed.atomic(self.f, self.d)
        with self.assertRaises(ValueError):
            ed.atomic(self.f, {"x": float("nan")})
        self.assertEqual(list(self.b.iterdir()), [self.f])
        self.assertEqual(ed.read_doc(self.f), self.d)

    def test_bundle_relink(self):
        h = ed.History(self.d)
        h.variants = [dict(self.d, width=640)]
        h.relink({"shot.mp4": "media/shot.mp4"})
        for d in (h.doc, *h.variants):
            self.assertEqual(d["clips"][0]["file"], "media/shot.mp4")
        h.undo()
        self.assertEqual(h.variants[0]["clips"][0]["file"], "shot.mp4")

    def test_unique(self):
        for name in ("a", "b"):
            (self.b / name).mkdir()
            (self.b / name / "shot.mp4").touch()
        self.assertFalse(ed.locate(self.b, self.d))
        (self.b / "b" / "shot.mp4").unlink()
        self.assertEqual(ed.locate(self.b, self.d), {"shot.mp4": "a/shot.mp4"})
