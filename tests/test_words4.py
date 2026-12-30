import unittest

from multstudio import speech, edit


class Alignment(unittest.TestCase):
    def test_exact(self):
        for a, b in [("Добрый", "вечер!"), ("Good", "evening!")]:
            cues = [[0, 1, a], [1, 2, b]]
            raw = {
                "segments": [
                    {
                        "words": [
                            {"word": a.lower(), "start": 0.2, "end": 0.5},
                            {"word": b[:-1], "start": 1.5, "end": 1.9},
                        ]
                    }
                ]
            }
            new, words = speech.align_words(cues, raw, 2)
            self.assertEqual(new, [[0.2, 0.5, a], [1.5, 1.9, b]])
            d = dict(edit.new(), cues=new, words=words, style="karaoke")
            self.assertEqual(speech.serialize(new, "ass", d).count(r"\kf"), 2)
            self.assertEqual(cues[0][0], 0)
            self.assertEqual(
                speech.align_words(cues, {"tokens": words}, 2), (new, words)
            )

    def test_mismatch(self):
        for tokens in [
            None,
            [],
            [[1, 2, "Вечер"]],
            [[0, 2, "День"], [1, 2, "День"]],
            [[0, 9, "День"]],
            [[0, 1.5, 2]],
        ]:
            with self.assertRaises(ValueError):
                speech.align_words([[0, 1, "День"]], {"tokens": tokens}, 2)
