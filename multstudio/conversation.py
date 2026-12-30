"""Non-destructive edit proposals on an explicit project snapshot."""

import copy
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPlainTextEdit,
    QLineEdit,
    QFileDialog,
    QLabel,
    QMessageBox,
)
from PySide6.QtCore import Qt
from . import edit as ed, copilot as ai
from .widgets import button, label


class Chat(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.e = editor
        self.t = t = editor.tr2
        self.setWindowTitle(t("Монтажный помощник|Editing assistant"))
        self.resize(665, 530)
        self.pending = None
        self.before = []
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        title = label(t("Помощник монтажа|Edit assistant"))
        title.setStyleSheet("font-size:21px;font-weight:650")
        box.addWidget(title)
        self.info = label("", "dim")
        box.addWidget(self.info)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(200)
        self.log.setMaximumBlockCount(400)
        box.addWidget(self.log, 1)
        self.say(
            t(
                "Опишите изменение. Я покажу план и дождусь команды «Применить». Для сборки использую медиа из папки проекта.|Describe the change. Review the plan before applying. Assembly uses media from your project folder."
            )
        )
        chips = QHBoxLayout()
        box.addLayout(chips)
        for text in (
            "Версия для Shorts|Reframe for Shorts",
            "Субтитры крупнее|Bigger captions",
            "Три сценария|Three scripts",
        ):
            v = t(text)
            chips.addWidget(button(v, lambda msg=v: self.line.setText(msg)))
        self.line = QLineEdit()
        self.line.setMaxLength(500)
        self.line.setPlaceholderText(
            t("Например, сделай монтаж динамичнее|Try a faster cut")
        )
        box.addWidget(self.line)
        row = QHBoxLayout()
        box.addLayout(row)
        self.undo_b = button(t("Отменить правку|Undo edit"), self.undo)
        self.stop = button(t("Стоп|Stop"), lambda: editor.ctrl and editor.ctrl.cancel())
        self.send = button(
            t("Предложить|Propose"), lambda: editor.safe(self.propose), "ai"
        )
        self.go = button(t("Применить|Apply"), lambda: editor.safe(self.apply), "cta")
        for w in [self.undo_b, self.stop, self.send, self.go]:
            row.addWidget(w)
        from PySide6.QtWidgets import QPushButton

        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.line.returnPressed.connect(self.send.click)
        self.line.textChanged.connect(lambda _: self.invalidate())
        editor.bus.done.connect(self.refresh, Qt.QueuedConnection)
        self.refresh()

    def say(self, s):
        self.log.appendPlainText(s + "\n")

    def invalidate(self):
        self.pending = None
        self.go.setEnabled(False)

    def refresh(self, *_):
        busy = bool(self.e.ctrl)
        for w in (self.line, self.send):
            w.setEnabled(not busy)
        self.stop.setVisible(busy)
        self.go.setEnabled(not busy and bool(self.pending))
        self.undo_b.setEnabled(not busy and bool(self.before))
        d = self.e.doc
        self.info.setText(
            (
                "GGUF  •  llama.cpp"
                if self.e.conf.get("LLM") or self.e.conf.get("LLM Lite")
                else self.t("Локальные правила|Local commands")
            )
            + f'    /    {len(d["clips"])}   •   {ed.length(d):.1f} s   •   {d["width"]} × {d["height"]}'
        )

    def reject(self):
        if not self.e.ctrl:
            super().reject()

    def propose(self):
        self.invalidate()
        e = self.e
        text = self.line.text().strip()
        from .routing import chat_request, external_proposal

        known = ai.intent(text)
        config, connection, runner = chat_request(e, self, text, known)
        if connection and runner is None:
            return
        self.line.clear()
        self.say("› " + text)
        d = copy.deepcopy(e.doc)
        models = {k: config.get(k) for k in ("LLM", "LLM Lite")}
        policy = e.conf.get("policy", {})

        def task():
            if runner:
                return external_proposal(text, d, connection, runner(), known)
            model = ai.choose_model(models, policy, d)
            # A script prompt needs one generation, not a second model pass for routing.
            route = model if ai.intent(text) == "unknown" else None
            p = ai.prepare(text, d, route, policy, e.ctrl)
            p["backend"] = (
                Path(model[1]).name
                if route or (model and p["action"] == "scripts")
                else self.t("Локальная команда|Local command")
            )
            if p["action"] == "scripts":
                from .story import ideate, topic

                p["model_used"] = bool(model)
                p["guided"] = bool(topic(text))
                p["ideas"], p["generated"] = ideate(
                    d, text, e.eng, model, policy, e.ctrl
                )
            return p

        def ready(p):
            self.say(p["backend"])
            k = p["action"]
            s = p["settings"]
            if k == "scripts":
                if p.get("external"):
                    note = "Текст выбранной модели. Проверьте результат.|Selected model output. Review before use."
                elif p["generated"] and p["guided"]:
                    note = "Завязки и действия редактора, финалы GGUF. Проверьте связность.|Editor setups and actions, GGUF endings. Check continuity."
                elif p["generated"]:
                    note = "Сценарии GGUF · Проверьте смысл и наличие кадров|GGUF ideas · Check continuity and available shots"
                elif p["model_used"]:
                    note = "Ответ GGUF не прошёл проверку. Показаны схемы редактора без текста модели.|The GGUF draft failed validation. Showing editor outlines without model text."
                else:
                    note = "Схемы редактора · Модель не использовалась|Editor outlines · No model used"
                self.say(self.t(note))
                self.say(p["ideas"])
                return
            msg = ai.INTENTS[k][int(e.eng)]
            if k in ("assemble", "music", "shop", "variants", "highlights"):
                msg += f'  ·  ×{s["count"]}  ·  ≤ {s["seconds"]} s'
                msg += self.t(
                    "\nНовая сборка заменит шкалу. История сохранится.|\nA new assembly replaces this timeline. You can undo it."
                )
            if k == "prune":
                msg += self.t(
                    "\nУдалю один план с наименьшей оценкой. Оригинал сохранится.|\nRemove the lowest-ranked shot, keeping its source."
                )
            if p["model_vote"] and k != p["model_vote"]:
                msg += self.t(
                    "\nДля явной команды выбрано точное правило.|\nAn explicit local rule took precedence."
                )
            if k == "captions":
                msg += f'   ·   {d.get("size",54)} → {min(145,round(d.get("size",54)*1.25))}'
            if k == "portrait":
                msg += f'   ·   {d["width"]} × {d["height"]} → 1080 × 1920'
            if k == "uhd":
                msg += self.t(
                    "\nШумоподавление, резкость и масштабирование. Исходные детали не восстанавливаются.|\nDenoise, sharpen and scale. Lost detail is not recovered."
                )
            if k == "transcribe_ru":
                msg += self.t(
                    "\nПроверьте выбранный клип и модель Whisper.|\nCheck the selected clip and Whisper model."
                )
            self.say(msg)
            self.pending = p
            self.refresh()

        e.run(task, ready, True)
        self.refresh()

    def apply(self):
        e = self.e
        if not self.pending or e.ctrl:
            return
        plan = self.pending
        if not e.base:
            path = QFileDialog.getExistingDirectory(
                self, self.t("Папка материалов|Media folder")
            )
            if not path:
                return
            e.base = Path(path).resolve()
        music = None
        if plan["action"] == "transcribe_ru":
            self.invalidate()
            previous = (copy.deepcopy(e.doc), e.more)

            def remember():
                self.before.append(previous)
                self.before = self.before[-20:]
                self.say(self.t("Субтитры добавлены|Captions added"))
                self.refresh()

            e.transcribe(language="ru", on_applied=remember)
            return
        if plan["action"] in ("music", "replace_music"):
            path = QFileDialog.getOpenFileName(
                self,
                "Music",
                str(e.base),
                "Audio (" + " ".join("*" + s for s in ed.SOUND) + ")",
            )[0]
            if not path:
                return
            try:
                music = Path(path).resolve().relative_to(e.base).as_posix()
            except ValueError:
                raise ai.Problem(
                    self.t(
                        "Выберите звук внутри проекта|Choose audio within the project"
                    )
                )
        old = copy.deepcopy(e.doc)
        self.invalidate()

        def ready(docs):
            self.before.append((old, e.more))
            self.before = self.before[-20:]
            replaces = plan["action"] in (
                "assemble",
                "music",
                "shop",
                "variants",
                "highlights",
            )
            e.hist.set(docs[0], docs[1:] if replaces else None)
            e.add_cards([c["file"] for c in e.doc["clips"]])
            e.changed(0)
            self.say(
                self.t("Готово|Done")
                + f' · ×{len(docs)}   /   {len(old["clips"])} → {len(e.doc["clips"])}   /   {ed.length(e.doc):.2f} s'
            )
            self.refresh()

        e.run(lambda: ai.change(e.base, old, plan, music, e.ctrl), ready, True)
        self.refresh()

    def undo(self):
        if not self.before:
            return
        d, more = self.before.pop()
        self.e.hist.set(d, more)
        self.e.changed(0)
        self.invalidate()
        self.say(self.t("Правка отменена|Edit undone"))
        self.refresh()
