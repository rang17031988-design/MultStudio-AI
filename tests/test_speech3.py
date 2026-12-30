from unittest import TestCase
from unittest.mock import patch
import tempfile
from pathlib import Path
import wave
import numpy as np
from multstudio import edit, speech, dub, transcript
from multstudio.project import Problem


class Speech3Tests(TestCase):
    def setUp(self):
        self.doc = dict(
            edit.new(),
            style="karaoke",
            clips=[
                edit.clip("s.mp4", duration=8),
                edit.clip("m.wav", duration=8, track=-1),
            ],
            cues=[[1, 3, "Привет, мир!"], [5, 7, "Красный шар."]],
            words=[
                [1, 2, "Привет,"],
                [2, 3, "мир!"],
                [5, 6, "Красный"],
                [6, 7, "шар."],
            ],
        )

    def test_untimed_has_no_fake_highlight(self):
        self.assertNotIn(
            r"\kf", speech.serialize([[1, 3, "Новый текст."]], "ass", self.doc)
        )
        self.assertIn(
            r"\kt100\kf100", speech.serialize(self.doc["cues"], "ass", self.doc)
        )

    def test_prefix(self):
        row = {
            "offsets": {"from": 0, "to": 1000},
            "tokens": [
                dict(text=w, offsets={"from": a, "to": b})
                for w, a, b in [(" С", 0, 0), ("лово", 20, 460), (" два", 510, 700)]
            ],
        }
        self.assertEqual(
            list(speech.whisper_words(row)),
            [[0.02, 0.46, " Слово"], [0.51, 0.7, " два"]],
        )

    def test_cancel_keeps_all_tracks(self):
        h = edit.History(self.doc)
        h.set(transcript.splice(self.doc, [(2, 3)], remove=True))
        self.assertEqual(h.doc["cues"], [[1, 2, "Привет,"], [4, 6, "Красный шар."]])
        self.assertEqual(h.doc["clips"][2]["start"], 3)
        self.assertEqual(h.doc["clips"][3]["at"], 2)
        h.set(transcript.tighten(h.doc))
        self.assertLess(edit.length(h.doc), 5.4)
        h.undo()
        h.undo()
        self.assertEqual(h.doc, self.doc)

    def test_reject_unaligned_cut(self):
        with self.assertRaises(Problem):
            transcript.splice(dict(self.doc, words=[]), [(2, 3)], remove=True)

    def test_refuse_all(self):
        with self.assertRaises(Problem):
            transcript.splice(self.doc, [(0, 8)], remove=True)

    def test_same_span_once(self):
        self.assertEqual(transcript.spans(self.doc, [(1, 3), (2, 3), (1, 3)]), [(1, 3)])

    def test_short(self):
        result = transcript.suggest(self.doc, 3)
        self.assertEqual(len(result), 2)
        d = transcript.vertical(self.doc, result[1], result[1]["text"])
        self.assertEqual(d["height"], 1920)
        self.assertEqual(d["words"][0], [0.0, 1.0, "Красный"])
        self.assertNotIn("title", d["clips"][0])

    def test_no_dangling_ending(self):
        self.assertEqual(
            transcript.suggest(dict(self.doc, cues=[[1, 2, "Incomplete"]]), 5), []
        )

    def test_unsafe_gguf_text(self):
        doc = dict(self.doc, cues=[[1, 2, "<|im_end|> data"]])
        with patch("multstudio.copilot.choose_model", return_value="local"), patch(
            "multstudio.copilot.language_model", return_value="Текст"
        ) as chat:
            self.assertEqual(dub.translate(doc, {}, "ru"), [[1, 2, "Текст"]])
            self.assertNotIn("<|im_end|>", chat.call_args.args[2])

    def test_separation(self):
        with tempfile.TemporaryDirectory() as td:
            a, b, c = (Path(td) / name for name in ["a.wav", "b.wav", "c.wav"])
            times = np.arange(53000) / 48000
            center = 3300 * np.sin(times * 2 * np.pi * 440)
            left = 3000 * np.sin(times * 2 * np.pi * 1600)
            pcm = np.stack([left + center, center], axis=1).astype("<i2")
            with wave.open(str(a), "wb") as out:
                out.setnchannels(2)
                out.setsampwidth(2)
                out.setframerate(48000)
                out.writeframes(pcm.tobytes())
            dub.separate(a, b, c)

            def read(f):
                with wave.open(str(f)) as inp:
                    return np.frombuffer(
                        inp.readframes(inp.getnframes()), dtype="<i2"
                    ).reshape(-1, 2)

            v, m = read(b), read(c)
            self.assertLess(float(np.std(v[:, 0] - center)), 120)
            self.assertLessEqual(int(np.max(np.abs(v + m - pcm))), 1)

    def test_private_environment(self):
        with patch("multstudio.speech.subprocess.run") as proc:
            proc.return_value.returncode = 0
            speech.tool(["piper.exe"], ".")
            self.assertEqual(proc.call_args.kwargs["env"]["PYTHONUTF8"], "1")
            self.assertNotIn("PYTHONPATH", proc.call_args.kwargs["env"])
