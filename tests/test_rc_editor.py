from pathlib import Path
import tempfile, unittest, copy, wave
from unittest.mock import patch
from multstudio import edit as ed, screenplay, copilot
from multstudio.project import Problem


class Scenes(unittest.TestCase):
    def test_board(self):
        s = "Цена 3.14 за кофе. Вечер!\nSecond room?"
        rows = screenplay.board(s, ["room.jpg", "Вечер.mp4", "кофе.png"])
        self.assertEqual([x[1] for x in rows], ["кофе.png", "Вечер.mp4", "room.jpg"])
        self.assertEqual(rows[0][0], "Цена 3.14 за кофе.")

    def test_invalid(self):
        for s in ["", "a\x00b", "a" * 200, "Hello!\n" * 126]:
            with self.assertRaises(Problem):
                screenplay.sentences(s)
        with self.assertRaises(Problem):
            screenplay.board("ok", [])
        with tempfile.TemporaryDirectory() as slot:
            with self.assertRaises(Problem):
                screenplay.build(Path(slot), "a", ["../other.jpg"])
            with self.assertRaises(Problem):
                screenplay.build(Path(slot), "a", ["a.png"], order=["b.png"])

    @patch("multstudio.edit.media", return_value=(0.5, True, False, 1280, 720))
    def test_assembly(self, _):
        with tempfile.TemporaryDirectory() as slot:
            p = Path(slot)
            (p / "a.png").touch()
            (p / "b.mp4").touch()
            d = screenplay.build(
                p, "Привет!\nNext.", ["a.png", "b.mp4"], portrait=False
            )
            self.assertEqual([d["width"], d["height"]], [1920, 1080])
            self.assertTrue(d["clips"][1]["loop"])
            self.assertEqual(ed.length(d), d["cues"][-1][1])
            self.assertEqual(d["clips"][1]["at"], d["cues"][0][1])
            self.assertEqual(ed.validate(d), d)

    @patch("multstudio.edit.media", return_value=(3, True, False, 1280, 720))
    @patch("multstudio.inference.resolve", return_value=("piper", "denis"))
    def test_failed_voice_never_overwrites(self, *_):
        def fake(line, dest, *args):
            if line == "B!":
                raise Problem("stopped")
            with wave.open(str(dest), "wb") as stream:
                stream.setparams((1, 2, 16000, 0, "NONE", ""))
                stream.writeframes(bytes(32000))

        with tempfile.TemporaryDirectory() as slot, patch(
            "multstudio.speech.speak", fake
        ):
            p = Path(slot)
            (p / "a.jpg").touch()
            with self.assertRaises(Problem):
                screenplay.build(p, "A!\nB!", ["a.jpg"], voice=["x", "y", "sha"])
            self.assertEqual(len(list(p.iterdir())), 1)
            doc = screenplay.build(p, "A!\nC!", ["a.jpg"], voice=["x", "y", "sha"])
            self.assertEqual(len(doc["clips"]), 4)
            self.assertEqual(len(list(p.glob("Speech-*/*.wav"))), 2)
            self.assertEqual(doc["clips"][2]["at"], doc["clips"][3]["at"])


class Chat(unittest.TestCase):
    def setUp(self):
        self.doc = ed.new()
        self.doc["clips"] = [ed.clip("intro.png", 0, 3)]

    def test_eight_requests(self):
        examples = [
            ("Сделай рекламный ролик на 15 секунд", "assemble"),
            ("Вырежи все длинные паузы", "silence"),
            ("Создай пять вертикальных роликов", "variants"),
            ("Добавь русские субтитры", "transcribe_ru"),
            ("Улучши качество до 4K", "uhd"),
            ("Собери красивое видео из этих фотографий", "assemble"),
            ("Сделай ролик динамичнее", "faster"),
            ("Замени фоновую музыку", "replace_music"),
            ("Make five vertical clips", "variants"),
            ("Add Russian subtitles", "transcribe_ru"),
            ("Enhance to 4K", "uhd"),
            ("Replace background music", "replace_music"),
        ]
        for line, action in examples:
            plan = copilot.prepare(line, self.doc)
            self.assertEqual(plan["action"], action, line)
            if action == "variants":
                self.assertEqual(plan["settings"]["count"], 5)
                self.assertTrue(plan["settings"]["portrait"])
        self.assertTrue(copilot.prepare(examples[5][0], self.doc)["settings"]["photos"])
        self.assertEqual(
            copilot.prepare(examples[0][0], self.doc)["settings"]["seconds"], 15
        )

    def test_4k(self):
        for tall in [False, True]:
            d = copy.deepcopy(self.doc)
            if tall:
                d.update(width=720, height=1280)
            x = copilot.change(None, d, copilot.prepare("4к", d))[0]
            self.assertEqual(
                [x["width"], x["height"]], [2160, 3840] if tall else [3840, 2160]
            )
            self.assertTrue(x["clips"][0]["sharpen"])
            self.assertNotEqual(d, x)

    def test_cannot_retime_hidden_cues(self):
        self.doc["captions_alt"] = {"cues": [[0, 1, "hold"]]}
        with self.assertRaises(Problem):
            copilot.change(None, self.doc, copilot.prepare("faster", self.doc))

    @patch("multstudio.edit.media", return_value=(1, False, True, None, None))
    def test_music(self, _):
        before = self.doc
        before["clips"] += [
            ed.clip("voice.wav", 0, 2, -2, voice=True),
            ed.clip("bed.wav", 0, 3, -1, loop=True, gain=0.2),
        ]
        with tempfile.TemporaryDirectory() as slot:
            base = Path(slot)
            (base / "new.wav").touch()
            plan = copilot.prepare("Replace the music", before)
            result = copilot.change(base, before, plan, "new.wav")[0]
            self.assertEqual(result["clips"][:2], before["clips"][:2])
            self.assertEqual(result["clips"][2]["file"], "new.wav")
            self.assertEqual(result["clips"][2]["gain"], 0.2)
            self.assertEqual(before["clips"][2]["file"], "bed.wav")
            before["clips"].append(ed.clip("ambience.wav", 0, 3, -3, loop=True))
            with self.assertRaises(Problem):
                copilot.change(base, before, plan, "new.wav")


if __name__ == "__main__":
    unittest.main()
