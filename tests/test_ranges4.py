from pathlib import Path
import copy
import unittest
from multstudio import edit as ed, jobs, speech


class Ranges(unittest.TestCase):
    def setUp(self):
        self.d = dict(
            ed.new(),
            clips=[ed.clip("cam.mp4", duration=4)],
            cues=[[0, 1, "Hello"], [2, 3, "Привет"]],
        )
        self.pair = next(iter(jobs.PAIRS))

    def test_pair(self):
        original = copy.deepcopy(self.d)
        a, b, c, d = jobs.plan_outputs([self.d], self.pair, "2-3;0-1")
        self.assertEqual(self.d, original)
        self.assertEqual(
            [(x["width"], x["height"]) for x in [a, b, c, d]],
            [(1280, 720), (720, 1280)] * 2,
        )
        self.assertEqual(a["cues"], [[0, 1, "Привет"]])
        self.assertEqual(d["cues"], [[0, 1, "Hello"]])
        self.assertEqual(b["clips"][0]["start"], 2)
        self.assertEqual(jobs.plan_outputs([self.d], "Canvas"), [original])

    def test_validation(self):
        for text in [
            "0-1;0-1",
            "1-1.00001",
            "0-5",
            "nan-2",
            "0-0.1",
            "0-1;",
            "a-1",
            "1-0",
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                jobs.plan_outputs([self.d], self.pair, text)
        self.assertEqual(len(jobs.plan_outputs([self.d] * 11, self.pair)), 22)
        with self.assertRaises(ValueError):
            jobs.plan_outputs([self.d], self.pair, formats=["mp3"])

    def test_srt_comparison(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as temp:
            path = Path(temp) / "captions.srt"
            line = [[0, 1, "2 < 3 and 5 > 4"]]
            path.write_text(speech.serialize(line, "srt"), encoding="utf-8")
            self.assertEqual(speech.parse(path), line)
