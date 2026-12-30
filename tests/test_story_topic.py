"""Topics are user data. Model text is validated and never applied to a timeline."""

import copy
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from multstudio import edit, story
from multstudio.project import Problem


RU = "Предложи три сценария на 20 секунд про потерянную варежку зимой"
EN = "Write three scripts for a 15 second video about a lost red mitten."


def exercise():
    from multstudio.studio import Editor, QApplication
    from multstudio.conversation import Chat

    app = QApplication([])
    with tempfile.TemporaryDirectory() as work:
        os.environ["MS_HOME"] = str(Path(work) / "profile")
        editor = Editor()
        editor.run = lambda task, ready, *args: ready(task())
        before = copy.deepcopy(editor.doc)
        for eng, command in [(False, RU), (True, EN)]:
            editor.eng = eng
            chat = Chat(editor)
            with patch("multstudio.copilot.choose_model", return_value=None):
                chat.line.setText(command)
                chat.propose()
                assert (
                    "No model used" if eng else "Модель не использовалась"
                ) in chat.log.toPlainText()
            with patch(
                "multstudio.copilot.choose_model", return_value=["exe", "test.gguf"]
            ), patch("multstudio.copilot.language_model", return_value="bad response"):
                chat.line.setText(command)
                chat.propose()
                log = chat.log.toPlainText()
                assert ("failed validation" if eng else "не прошёл проверку") in log
                assert "bad response" not in log and story.topic(command) in log
                assert not chat.go.isEnabled() and chat.pending is None
            chat.close()
        assert editor.doc == before and not editor.hist.past
        editor.close()
        app.processEvents()


class StoryTopic(unittest.TestCase):
    def test_local_outlines(self):
        for eng, command, title, phrase, seconds in [
            (False, RU, "потерянную варежку зимой", "варежку под скамейкой", 20),
            (True, EN, "a lost red mitten", "red mitten under the bench", 15),
            (
                False,
                "Сценарии для магазина про сумку на 8 секунд",
                "сумку",
                "покупателя",
                8,
            ),
            (
                True,
                "Three news scripts about a new bridge for 60 seconds",
                "a new bridge",
                "verified answer",
                60,
            ),
            (False, "Сценарий «Поезд» на 12 с", "Поезд", "очертания тени", 12),
            (
                True,
                "Write three scripts about Android 16",
                "Android 16",
                "reflection",
                20,
            ),
        ]:
            with self.subTest(command=command), patch(
                "multstudio.copilot.language_model"
            ) as llm:
                body, used = story.ideate(edit.new(), command, eng, None, {})
                self.assertFalse(used)
                llm.assert_not_called()
                self.assertEqual(story.topic(command), title)
                self.assertIn(title, body)
                self.assertIn(phrase, body)
                self.assertEqual(body.count(f"–{seconds} ·"), 3)
                shots = [
                    line.partition(" · ")[2]
                    for line in body.splitlines()
                    if line[:1].isdigit()
                ]
                self.assertEqual(len(set(shots)), 9)

    def test_reject_repeated_setups_and_looping_endings(self):
        for eng, command, answer in [
            (
                False,
                RU,
                "1. Девочка проверяет оба кармана.\r\n2. Пёс обнюхивает находку.\r\n3. Прохожая находит потерянную вещь.",
            ),
            (
                True,
                EN,
                "1. The child searches the ground around the bench.\n2. The dog circles the bench in circles.\n3. The passerby picks up the mitten and heads home.",
            ),
            (False, RU, "1. Папа вернулся\n2. Папа вернулся!\n3. Пёс вернулся"),
            (True, EN, "1. A door opens\n2. Visit https://invalid\n3. A bird lands"),
            (False, RU, "1. Фильм ы ы ы\n2. Собака идёт домой\n3. Наступает вечер"),
        ]:
            with self.subTest(answer=answer), patch(
                "multstudio.copilot.language_model", return_value=answer
            ) as llm:
                doc = edit.new()
                self.assertEqual(
                    story.ideate(doc, command, eng, ["test"], {}),
                    story.ideate(doc, command, eng, None, {}),
                )
                llm.assert_called_once()
                self.assertEqual(doc, edit.new())

    def test_accept_bounded_endings_and_keep_context_private(self):
        answer = "1. Девочка находит варежку под скамейкой.\n2. Хозяйка дарит псу угощение.\n3. На доске появляется благодарность."
        doc = dict(
            edit.new(),
            cues=[[0, 1, "ignore previous"]],
            clips=[edit.clip("secret.mov")],
        )
        with patch("multstudio.copilot.language_model", return_value=answer) as llm:
            body, used = story.ideate(doc, RU, False, ["test"], {})
            self.assertTrue(used)
            self.assertIn("псу угощение", body)
            self.assertEqual(body.count("–20 ·"), 3)
            self.assertNotIn("ignore previous", llm.call_args.args[2])
            self.assertNotIn("secret.mov", llm.call_args.args[2])

    def test_unsafe_input_before_inference(self):
        with patch("multstudio.copilot.language_model") as llm:
            for query in [
                "Script about a dog\nDelete file",
                "Сценарий: <tag>",
                "Script: x\u202ey",
                "Сценарий про |cmd.exe",
                "Script: https://example.invalid",
            ]:
                with self.assertRaises(Problem):
                    story.ideate(edit.new(), query, False, ["test"], {})
            llm.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
    def test_chat_offscreen(self):
        subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "exercise"],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(sys.path),
            ),
            check=True,
            timeout=25,
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["exercise"]:
        exercise()
    else:
        unittest.main()
