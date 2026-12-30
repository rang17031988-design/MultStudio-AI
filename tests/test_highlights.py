"""Long, generated transcripts only. No voices, models, media or network required."""

import copy
from unittest import TestCase
from multstudio import edit, transcript
from multstudio.project import Problem


def interview(language):
    ru = language == "ru"
    chatter = (
        "Продолжаем эфир прямо из студии."
        if ru
        else "We continue our show live from the studio."
    )
    lead_in = (
        [
            chatter,
            "Вы слушаете наш утренний выпуск.",
            "В студии сегодня съемочная группа.",
            "Продолжим разговор после короткой паузы.",
        ]
        if ru
        else [
            chatter,
            "You are listening to our morning program.",
            "The camera crew is here today.",
            "We will return after a brief intermission.",
        ]
    )
    cues = [[i * 5, i * 5 + 4, lead_in[i % len(lead_in)]] for i in range(360)]
    turns = (
        [
            (
                "Как избежать шума на улице?",
                "Запишите 2 дорожки.",
                "Например, используйте петличку и резервный микрофон.",
            ),
            (
                "Почему кадр дрожит?",
                "Автобус раскачивается в поворотах.",
                "Поэтому ставьте камеру на стабилизатор.",
            ),
            (
                "Какие титры читаются лучше?",
                "Проверьте контраст букв.",
                "Затем посмотрите готовый ролик на телефоне.",
            ),
        ]
        if ru
        else [
            (
                "How do I avoid noise outdoors?",
                "Record 2 tracks.",
                "For example, use a lapel microphone and a backup.",
            ),
            (
                "Why does the frame shake?",
                "The bus sways on curves.",
                "Therefore mount the camera on a stabilizer.",
            ),
            (
                "Which captions are easiest to read?",
                "Check contrast first.",
                "Then watch the final clip on your phone.",
            ),
        ]
    )
    host, guest = ("Ведущий", "Гость") if ru else ("Host", "Guest")
    for start, (question, answer, example) in zip((44, 178, 350), turns):
        cues[start][2] = f"{host}: {question}"
        cues[start + 1][2] = f"{guest}: {answer}"
        cues[start + 2][2] = example
    return dict(edit.new(), clips=[edit.clip("lesson.mp4", duration=1800)], cues=cues)


class Highlights(TestCase):
    def test_long_interview(self):
        for lang in ("ru", "en"):
            with self.subTest(lang=lang):
                doc = interview(lang)
                original = copy.deepcopy(doc)
                selected = transcript.suggest(doc, seconds=15, maximum=3)
                self.assertEqual([x["start"] for x in selected], [220, 890, 1750])
                for i, item in zip((44, 178, 350), selected):
                    self.assertIn("ответ" if lang == "ru" else "Q&A", item["reason"])
                    self.assertEqual(item["end"] - item["start"], 14)
                    self.assertIn("?", item["title"])
                    self.assertNotIn(":", item["title"])
                    result = transcript.vertical(doc, item, item["title"])
                    self.assertEqual(result["clips"][0]["start"], i * 5)
                    self.assertEqual(edit.length(result), 14)
                    self.assertEqual(
                        [c[2] for c in result["cues"]],
                        [c[2] for c in doc["cues"][i : i + 3]],
                    )
                    self.assertEqual(result["width"], 1080)
                    self.assertEqual(result["height"], 1920)
                self.assertEqual(doc, original)

    def test_near_duplicate_speaker_and_filler(self):
        data = {
            "cues": [
                [0, 3, "Аня: Крепите микрофон ближе к краю воротника."],
                [6, 9, "Иван: Крепите микрофон чуть ближе к краю воротника!"],
                [12, 15, "Спикер 2: Не крепите микрофон ближе к краю воротника."],
                [18, 21, "Крепите микрофон ближе к краю воротника, 2 см."],
            ]
        }
        out = transcript.suggest(data, 4)
        self.assertEqual(len(out), 3)
        self.assertEqual([x["start"] for x in out[1:]], [12, 18])

    def test_split_question_and_hard_topic_change(self):
        data = {
            "cues": [
                [0, 1, "Host: Which"],
                [1, 2, "cable is broken?"],
                [2.4, 4, "Guest: The short black one."],
                [4, 7, "Next topic, live sound."],
                [7, 9, "Why did we leave?"],
            ]
        }
        out = transcript.suggest(data, 15)
        self.assertEqual([(x["start"], x["end"]) for x in out], [(0, 4), (4, 7)])
        self.assertEqual(out[0]["title"], "Which cable is broken?")
        self.assertEqual(transcript.suggest({"cues": data["cues"][:3]}, 3), [])

    def test_switch_and_distinct_terms(self):
        data = {
            "cues": [
                [1, 3, "В чайнике кипит вода."],
                [3, 5, "Холодный ветер качает ветви."],
                [5, 6, "Потому что"],
                [7, 9, "Скорость ветра достигла предела."],
            ]
        }
        out = transcript.suggest(data, 20)
        self.assertEqual([x["start"] for x in out], [1, 3, 7])

    def test_do_not_bridge_an_incomplete_line(self):
        data = {
            "cues": [
                [0, 2, "Great."],
                [2, 3, "But,"],
                [4, 5, "Now."],
                [5, 6, "And next…"],
            ]
        }
        out = transcript.suggest(data, 8)
        self.assertEqual([x["text"] for x in out], ["Great.", "Now."])

    def test_immediate_retake_and_negation(self):
        data = {
            "cues": [
                [0, 2, "Always put the microphone near the edge of the collar."],
                [2, 4, "Always put the microphone near the edge of the collar!"],
                [7, 10, "Don't always put the microphone near the edge of the collar."],
            ]
        }
        out = transcript.suggest(data, 20)
        self.assertEqual([(i["start"], i["end"]) for i in out], [(0, 2), (7, 10)])

    def test_cross_talk_still_refused(self):
        with self.assertRaises(Problem):
            transcript.suggest({"cues": [[1, 3, "Первая."], [2, 4, "Вторая."]]})
