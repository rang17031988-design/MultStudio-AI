"""Qt editors for measured words, transcript cuts and local dubbing."""

from __future__ import annotations

import copy
import html
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QMessageBox,
    QHeaderView,
    QSpinBox,
)

from . import edit, transcript, dub
from .project import Problem


def choose_shorts(editor):
    t = editor.tr2
    dialog = QDialog(editor)
    dialog.setWindowTitle("Shorts")
    dialog.resize(780, 400)
    layout = QVBoxLayout(dialog)
    controls = QHBoxLayout()
    controls.addWidget(QLabel(t("Максимум, с|Maximum, s")))
    limit = QSpinBox()
    limit.setRange(1, 180)
    limit.setValue(30)
    controls.addWidget(limit)
    run = QPushButton(t("Подобрать|Suggest"))
    controls.addWidget(run)
    controls.addStretch()
    layout.addLayout(controls)
    note = QLabel(
        t(
            "Законченные фразы до заданной длины. Первый столбец — число фраз и длительность. Выберите строки, исправьте заголовки. Отмеченные варианты заменят пакет редактора.|Complete phrases within the limit. The first column lists count and duration. Select rows and edit titles. The new selection replaces current variants."
        )
    )
    note.setWordWrap(True)
    layout.addWidget(note)
    grid = QTableWidget(0, 3)
    grid.setHorizontalHeaderLabels(
        [t("Фразы · с|Phrases · s"), t("Заголовок|Title"), t("Текст|Text")]
    )
    grid.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    grid.setColumnWidth(1, 235)
    grid.setSelectionBehavior(QAbstractItemView.SelectRows)
    layout.addWidget(grid)
    choices = []

    def populate():
        choices.clear()
        grid.setRowCount(0)
        choices.extend(transcript.suggest(editor.doc, limit.value()))
        grid.setRowCount(len(choices))
        for i, row in enumerate(choices):
            for j, key in enumerate(("reason", "title", "text")):
                item = QTableWidgetItem(row[key])
                if j != 1:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                item.setToolTip("<p>" + html.escape(row["text"]) + "</p>")
                grid.setItem(i, j, item)
        grid.selectAll()

    run.clicked.connect(lambda: editor.safe(populate))
    populate()
    layout.addWidget(
        QLabel(
            t(
                "Далее — «Экспорт» → «Все варианты». Рамку можно уточнить на шкале.|Next use Export → All variants. Adjust the frame on the timeline."
            )
        )
    )
    cover = QCheckBox(
        t("Выбрать обложку первого ролика|Choose a cover for the first short")
    )
    layout.addWidget(cover)
    fit = QCheckBox(
        t("Весь кадр на размытой подложке|Keep full picture over blurred background")
    )
    layout.addWidget(fit)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec():
        indexes = sorted(i.row() for i in grid.selectionModel().selectedRows())
        if not indexes:
            raise Problem(
                t(
                    "Выберите фразы или увеличьте лимит|Select phrases or increase the limit"
                )
            )
        docs = [
            transcript.vertical(editor.doc, choices[i], grid.item(i, 1).text())
            for i in indexes
        ]
        if fit.isChecked():
            from .free_tools import safe_portrait

            docs = [safe_portrait(d) for d in docs]
        editor.hist.set(docs[0], docs[1:])
        selected = next(
            (i for i, c in enumerate(docs[0]["clips"]) if c["track"] >= 0), 0
        )
        editor.changed(selected)
        if cover.isChecked():
            from .catalog_ui import cover_dialog

            cover_dialog(editor)


def review_translation(editor, source, translated, target=None):
    if editor.doc.get("cues") != source or len(source) != len(translated):
        raise Problem(editor.tr2("Расшифровка изменилась|Transcript changed"))
    saved = editor.doc
    t = editor.tr2
    dialog = QDialog(editor)
    dialog.setWindowTitle(t("Проверка перевода|Translation review"))
    dialog.finished.connect(dialog.deleteLater)
    dialog.resize(760, 480)
    box = QVBoxLayout(dialog)
    note = QLabel(
        t(
            "Проверьте смысл, названия, числа и отрицания. Исправьте текст справа. Изменятся только титры. Затем выберите озвучку по времени реплик.|Check names, numbers, meaning and negations. Edit the right column. Only captions will change. Then use timed voiceover."
        )
    )
    note.setWordWrap(True)
    box.addWidget(note)
    grid = QTableWidget(len(source), 2)
    grid.setHorizontalHeaderLabels([t("Исходник|Source"), t("Черновик|Draft")])
    grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    for i, (_, _, text) in enumerate(source):
        item = QTableWidgetItem(text)
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        grid.setItem(i, 0, item)
        grid.setItem(i, 1, QTableWidgetItem(translated[i][2]))
    grid.resizeRowsToContents()
    box.addWidget(grid)
    alt = editor.doc.get("captions_alt", {})
    keep = QCheckBox(
        t(
            "Сохранить оригинал на второй дорожке и показать перевод|Preserve original on second track and show translation"
        )
    )
    can_keep = not (alt.get("cues") or alt.get("words"))
    keep.setChecked(can_keep)
    if not can_keep:
        keep.setText(
            t(
                "Вторая дорожка занята. Изменится только активная.|Second track occupied. Only the active one will change."
            )
        )
        keep.setEnabled(False)
    box.addWidget(keep)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    box.addWidget(buttons)
    if dialog.exec():
        cues = [
            [a, b, grid.item(i, 1).text().strip()]
            for i, (a, b, _) in enumerate(translated)
        ]
        if any(not text for _, _, text in cues):
            raise Problem("Empty translation")
        if saved is not editor.doc:
            raise Problem(t("Монтаж изменён|Timeline changed"))
        if keep.isChecked():
            from .caption_layers import with_translation
            from .free_tools import apply

            source_name = alt.get("active_name", t("Оригинал|Original"))
            label = (target or "").upper() or t("Перевод|Translation")
            if source_name.casefold() == label.casefold():
                label = t("Перевод|Translation") + " 2"
            apply(editor, with_translation(saved, cues, source_name, label))
        else:
            editor.update_doc(cues=cues, words=[])


class TranscriptDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        t = editor.tr2
        self.setWindowTitle(t("Монтаж по тексту|Transcript editing"))
        self.resize(820, 525)
        layout = QVBoxLayout(self)
        self.find = QLineEdit()
        self.find.setPlaceholderText(t("Поиск по тексту|Search transcript"))
        layout.addWidget(self.find)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(
            [t("Реплика или слово|Line or word"), t("С, с|In, s"), t("До, с|Out, s")]
        )
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.tree)
        self.alignments = list(transcript.rows(editor.doc))

        def add(parent, cue, i, j):
            a, b, text = cue
            item = QTreeWidgetItem(parent, [text, f"{a:.3f}", f"{b:.3f}"])
            item.setData(0, Qt.UserRole, (i, j))
            item.setToolTip(0, "<p>" + html.escape(text) + "</p>")

        for i, (cue, words) in enumerate(self.alignments):
            add(self.tree, cue, i, -1)
            for j, word in enumerate(words):
                add(self.tree.topLevelItem(i), word, i, j)
        self.find.textChanged.connect(self.filter)
        self.tree.itemActivated.connect(lambda item, col: editor.safe(self.jump, item))
        self.tree.itemClicked.connect(lambda item, col: editor.safe(self.jump, item))
        note = QLabel(
            t(
                "Раскройте строки с метками слов. Нажмите слово для перехода. Ctrl выделяет несколько строк. Для монтажа разрежутся все дорожки. Отмена — Ctrl+Z в редакторе.|Expand aligned phrases and click a word to seek. Ctrl selects multiple rows. Cuts affect all tracks. Use Ctrl+Z in the editor to undo."
            )
        )
        if not self.alignments:
            note.setText(
                t(
                    "Используйте распознавание речи или добавьте титры. Аудиоинструменты доступны для выбранного клипа.|Use speech recognition or add captions. Audio tools work on the selected clip."
                )
            )
        note.setWordWrap(True)
        layout.addWidget(note)
        tools = QGridLayout()
        layout.addLayout(tools)
        actions = [
            ("Время и текст|Edit timing", self.edit_mark),
            ("Исключить|Exclude", lambda: self.cut(True)),
            ("Оставить|Keep", lambda: self.cut(False)),
            (
                "Сократить паузы|Shorten gaps",
                lambda: self.apply(transcript.tighten(editor.doc)),
            ),
            ("Shorts", lambda: self.leave(choose_shorts, editor)),
            ("Перевод → RU|Translate → RU", lambda: self.translate("ru")),
            ("Перевод → EN|Translate → EN", lambda: self.translate("en")),
            ("Стерео → центр и фон|Stereo → centre / bed", self.separate),
            ("Очистить речь|Clean speech", self.clean),
            ("Заменить сигналом|Bleep selection", self.tone),
            ("Переименовать спикера|Rename speaker", self.speaker),
            ("Убрать сигналы|Clear tones", self.clear_tones),
        ]
        for i, (text, action) in enumerate(actions):
            button = QPushButton(t(text))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, action=action: editor.safe(action))
            button.setEnabled(
                bool(editor.doc.get("tones"))
                if i == 11
                else (bool(self.alignments) or i in (7, 8))
            )
            tools.addWidget(button, i // 3, i % 3)
        self.preview = QPushButton(t("Применить с просмотром|Preview after edit"))
        self.preview.setCheckable(True)
        self.preview.setAutoDefault(False)
        self.preview.setToolTip(
            t(
                "Сначала применить правку, затем показать монтаж. Отмена через Ctrl+Z.|Apply and preview the edit. Undo with Ctrl+Z."
            )
        )
        layout.addWidget(self.preview)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.button(QDialogButtonBox.Close).setText(t("Закрыть|Close"))
        close.rejected.connect(self.reject)
        layout.addWidget(close)

    def filter(self, text):
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            item.setHidden(text.casefold() not in item.text(0).casefold())

    def lookup(self, item):
        i, j = item.data(0, Qt.UserRole)
        line, words = self.alignments[i]
        return line if j < 0 else words[j]

    def jump(self, item):
        self.editor.seek(self.lookup(item)[0])

    def leave(self, fn, *args):
        self.accept()
        fn(*args)

    def apply(self, doc):
        self.editor.hist.set(doc)
        self.editor.changed()
        self.accept()
        if self.preview.isChecked():
            self.editor.proxy()

    def cut(self, remove):
        intervals = [self.lookup(item)[:2] for item in self.tree.selectedItems()]
        result = transcript.splice(self.editor.doc, intervals, remove=remove)
        self.apply(result)

    def clear_tones(self):
        doc = dict(self.editor.doc)
        doc.pop("tones", None)
        self.apply(doc)

    def tone(self):
        intervals = [self.lookup(item)[:2] for item in self.tree.selectedItems()]
        if not intervals:
            raise Problem(
                self.editor.tr2("Выберите строки или слова|Select phrases or words")
            )
        result = transcript.signal(self.editor.doc, intervals)
        t = self.editor.tr2
        if (
            QMessageBox.question(
                self,
                t("Звуковой сигнал|Replace audio"),
                t(
                    "Заменить общий звук сигналом по выбранным меткам? Субтитры и исходник сохранятся. После сдвига клипов проверьте границы.|Replace the entire mix at selected times with a tone? Captions and originals stay unchanged. Review timings after moving clips."
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.apply(result)

    def speaker(self):
        from PySide6.QtWidgets import QInputDialog

        t = self.editor.tr2
        names = sorted(
            {
                match[0].partition(":")[0].lstrip("—–- ").strip()
                for _, _, text in self.editor.doc["cues"]
                if (match := transcript._LABEL.match(text))
            }
        )
        title = t("Подпись говорящего|Speaker label")
        if not names:
            raise Problem(
                t("Нужны строки вида «Анна: текст»|Expected lines such as 'Anna: text'")
            )
        before, ok = QInputDialog.getItem(self, title, t("Имя|Name"), names, 0, False)
        if not ok:
            return
        after, ok = QInputDialog.getText(
            self, title, t("Новое имя|New name"), text=before
        )
        if not ok:
            return
        result, count = transcript.correct_speaker(self.editor.doc, before, after)
        if (
            QMessageBox.question(
                self,
                title,
                f"{before} → {after.strip()}\n"
                + t("Заменить подписей|Labels to replace")
                + f": {count}?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.apply(result)

    def edit_mark(self):
        item = self.tree.currentItem()
        t = self.editor.tr2
        if item is None:
            raise Problem(t("Выберите слово или фразу|Select a word or phrase"))
        i, j = item.data(0, Qt.UserRole)
        a, b, text = self.lookup(item)
        box = QDialog(self)
        box.setWindowTitle(t("Метка|Time mark"))
        form = QFormLayout(box)
        start, end = QDoubleSpinBox(), QDoubleSpinBox()
        for spin, value in ((start, a), (end, b)):
            spin.setDecimals(3)
            spin.setRange(0, edit.length(self.editor.doc))
            spin.setSingleStep(0.01)
            spin.setValue(value)
        field = QLineEdit(text)
        form.addRow(t("С|In"), start)
        form.addRow(t("До|Out"), end)
        form.addRow(t("Текст|Text"), field)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(box.accept)
        buttons.rejected.connect(box.reject)
        form.addRow(buttons)
        if box.exec():
            new = [start.value(), end.value(), field.text().strip()]
            if not new[2] or new[0] >= new[1]:
                raise Problem("Text and valid time range required")
            data = copy.deepcopy(self.alignments)
            master, words = data[i]
            if j < 0:
                if new != master:
                    words.clear()
                master[:] = new
            else:
                if (
                    len(new[2].split()) != 1
                    or new[0] < (words[j - 1][1] if j else master[0])
                    or new[1] > (words[j + 1][0] if j + 1 < len(words) else master[1])
                ):
                    raise Problem(t("Проверьте границы слова|Check word boundaries"))
                words[j][:] = new
                master[2] = " ".join(w[2] for w in words)
            if (i and data[i - 1][0][1] > master[0]) or (
                i + 1 < len(data) and data[i + 1][0][0] < master[1]
            ):
                raise Problem("Caption overlap")
            doc = self.editor.doc
            # Keep unrelated raw partial ASR tokens even when their sentence is not yet aligned.
            old = self.alignments[i][0]
            kept = [w for w in doc.get("words", []) if not old[0] <= w[0] < old[1]]
            self.apply(dict(doc, cues=[v[0] for v in data], words=sorted(kept + words)))

    def clean(self):
        editor = self.editor
        editor.selected()
        if not edit.media(editor.file())[2]:
            raise Problem(editor.tr2("В клипе нет звука|Clip has no audio"))
        doc = copy.deepcopy(editor.doc)
        doc["clips"][editor.tracks.selection]["voice"] = True
        self.apply(doc)

    def separate(self):
        editor = self.editor
        selected = editor.selected()
        if not edit.media(editor.file())[2]:
            raise Problem(editor.tr2("В клипе нет звука|Clip has no audio"))
        if len({c["track"] for c in editor.doc["clips"] if c["track"] < 0}) > 6:
            raise Problem(
                editor.tr2("Освободите две аудиодорожки|Free two audio tracks")
            )
        i = editor.tracks.selection
        doc = editor.doc
        base = editor.base
        if (
            QMessageBox.question(
                self,
                "Stereo",
                editor.tr2(
                    "Для стерео с голосом по центру. В обе дорожки могут попасть лишние звуки. Создать две новые WAV-дорожки?|For stereo with a centred voice. Both tracks may contain leakage. Create two new WAV tracks?"
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        self.accept()

        def ready(names):
            result = dub.place(doc, i, names)
            editor.add_cards(names)
            editor.hist.set(result, [])
            editor.changed(len(result["clips"]) - 2)
            if self.preview.isChecked():
                editor.proxy()

        editor.run(
            lambda: dub.extract(
                base, selected, editor.ctrl, lambda n: editor.bus.tick.emit("Stereo", n)
            ),
            ready,
            True,
        )

    def translate(self, target):
        editor = self.editor
        saved = editor.doc
        from . import connections as net
        from .routing import translate_request

        state = net.load(editor.prefs.parent)
        connection = net.selected(state, "translate")
        remote = (
            translate_request(editor, self, state, connection, saved["cues"], target)
            if connection
            else None
        )
        if connection and not remote:
            return
        local = net.native_config(editor.conf, state, "translate")
        self.accept()

        def review(rows):
            try:
                review_translation(editor, saved["cues"], rows, target)
            finally:
                editor.translation_draft.clear()

        editor.run(
            remote
            or (
                lambda: dub.translate(
                    saved,
                    local,
                    target,
                    editor.ctrl,
                    lambda n: editor.bus.tick.emit("GGUF", n),
                    draft=editor.translation_draft,
                )
            ),
            review,
            True,
        )


def workspace(editor):
    if not editor.base or not editor.doc["clips"]:
        raise Problem(editor.tr2("Сначала добавьте материал|Add media first"))
    if editor.ctrl:
        raise Problem("Job in progress")
    TranscriptDialog(editor).exec()
