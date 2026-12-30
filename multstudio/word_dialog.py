"""Edit an entire caption's word timings in a single undo step."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from . import edit, word_timing
from .project import Problem


class WordDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.source = editor.doc
        self.t = t = editor.tr2
        self.setWindowTitle(t("Тайминг слов|Word timing"))
        self.resize(670, 495)
        box = QVBoxLayout(self)
        self.cue = QComboBox()
        self.cue.setAccessibleName(t("Фраза|Caption"))
        self.cue.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        point = editor.tracks.playhead
        cues = self.source["cues"]
        for i in sorted(range(len(cues)), key=lambda k: cues[k][0]):
            a, b, text = cues[i]
            self.cue.addItem(f"{a:.3f} – {b:.3f}   {' '.join(text.split())[:100]}", i)
        self.cue.setCurrentIndex(
            min(range(self.cue.count()), key=lambda row: self.distance(point, row))
        )
        box.addWidget(self.cue)
        note = QLabel(
            t(
                "Введите секунды от начала монтажа. Пустые ячейки требуют ручной разметки. Правка заменяет метки одной фразы. Отмена в редакторе — Ctrl+Z.|Enter seconds from the start of the sequence. Fill empty cells manually. This replaces one caption’s marks. Undo in the editor with Ctrl+Z."
            )
        )
        note.setWordWrap(True)
        box.addWidget(note)
        self.grid = QTableWidget(0, 3)
        self.grid.setHorizontalHeaderLabels(
            [t("Слово|Word"), t("С, с|In, s"), t("До, с|Out, s")]
        )
        self.grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.grid.setAccessibleName(self.windowTitle())
        box.addWidget(self.grid)
        row = QHBoxLayout()
        box.addLayout(row)

        def button(title, fn, shortcut=""):
            b = QPushButton(t(title))
            b.setAutoDefault(False)
            if shortcut:
                # Read the playhead on keydown, without a button's click animation.
                key = QShortcut(QKeySequence(shortcut), self)
                key.setAutoRepeat(False)
                key.activated.connect(fn)
            b.clicked.connect(fn)
            row.addWidget(b)
            return b

        if editor.view == "@":
            button("К фразе|Seek caption", self.seek)
            button("Старт / пауза · F8|Play / pause · F8", editor.deck.toggle, "F8")
            self.position = QLabel()
            editor.deck.changed.connect(self.clock)
            self.clock(round(point * 1000))
            row.addWidget(self.position)
            button("Начало · F6|Mark in · F6", lambda: self.mark(1), "F6")
            button("Конец · F7|Mark out · F7", lambda: self.mark(2), "F7")
        else:
            hint = QLabel(
                t(
                    "Для разметки на слух сначала откройте предпросмотр монтажа.|Open the sequence preview first to mark words by ear."
                )
            )
            hint.setWordWrap(True)
            row.addWidget(hint)
        row.addStretch()
        button("Сбросить|Reset", self.reset)
        self.fit = QCheckBox(
            t(
                "Подогнать фразу по первому и последнему слову|Fit caption to first and last word"
            )
        )
        self.karaoke = QCheckBox(
            t(
                "Включить стиль караоке для всех субтитров|Apply karaoke style to all captions"
            )
        )
        self.karaoke.setVisible(self.source.get("style") != "karaoke")
        box.addWidget(self.fit)
        box.addWidget(self.karaoke)
        self.note = QLabel()
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(t("Применить|Apply"))
        buttons.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.cue.currentIndexChanged.connect(self.reset)
        self.grid.cellChanged.connect(self.dirty)
        self.reset()

    def distance(self, point, row):
        a, b, _ = self.source["cues"][self.cue.itemData(row)]
        return (not a <= point < b, max(a - point, point - b, 0))

    def clock(self, ms):
        self.position.setText(f"{ms/1000:.3f}")

    def seek(self):
        self.editor.seek(self.source["cues"][self.cue.currentData()][0])

    def mark(self, col):
        row = self.grid.currentRow()
        if row >= 0:
            self.grid.item(row, col).setText(f"{self.editor.tracks.playhead:.3f}")
            if col == 2 and row + 1 < self.grid.rowCount():
                self.grid.setCurrentCell(row + 1, 1)
            else:
                self.grid.setCurrentCell(row, 2)

    def dirty(self):
        self.cue.setEnabled(False)
        self.note.setText(
            self.t(
                "Сохраните или сбросьте правку перед сменой фразы.|Apply or reset edits before changing captions."
            )
        )

    def reset(self):
        index = self.cue.currentData()
        marks = word_timing.marks(self.source, index)
        a, b, _ = self.source["cues"][index]
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(marks))
        for i, (x, y, text) in enumerate(marks):
            word = QTableWidgetItem(text)
            word.setFlags(word.flags() & ~Qt.ItemIsEditable)
            self.grid.setItem(i, 0, word)
            for col, value in ((1, x), (2, y)):
                self.grid.setItem(
                    i, col, QTableWidgetItem("" if value is None else str(value))
                )
        self.grid.blockSignals(False)
        self.grid.setCurrentCell(0, 1)
        self.fit.setChecked(
            bool(marks)
            and (marks[0][0] is None or (marks[0][0] == a and marks[-1][1] == b))
        )
        self.karaoke.setChecked(False)
        self.cue.setEnabled(True)
        self.note.clear()

    def accept(self):
        if self.editor.doc is not self.source:
            self.note.setText(
                self.t(
                    "Монтаж изменён. Откройте окно заново.|Timeline changed. Reopen this window."
                )
            )
            return
        spans = []
        for i in range(self.grid.rowCount()):
            for col in (1, 2):
                try:
                    value = float(
                        self.grid.item(i, col).text().strip().replace(",", ".")
                    )
                except ValueError:
                    self.grid.setCurrentCell(i, col)
                    self.note.setText(
                        self.t(
                            "Введите число секунд в выбранную ячейку.|Enter seconds in the selected cell."
                        )
                    )
                    return
                if col == 1:
                    spans.append([])
                spans[-1].append(value)
        try:
            self.result_doc = word_timing.correct(
                self.source,
                self.cue.currentData(),
                spans,
                fit=self.fit.isChecked(),
                karaoke=self.karaoke.isChecked(),
            )
        except Problem as ex:
            self.note.setText(self.t(str(ex)))
            return
        super().accept()


def edit_word_times(editor):
    t = editor.tr2
    if not editor.doc.get("cues") or not edit.length(editor.doc):
        raise Problem(
            t(
                "Добавьте материал и субтитры на шкалу|Add media and captions to the timeline"
            )
        )
    dialog = WordDialog(editor)
    try:
        if dialog.exec() and dialog.result_doc != editor.doc:
            editor.hist.set(dialog.result_doc)
            editor.changed()
    finally:
        dialog.deleteLater()
