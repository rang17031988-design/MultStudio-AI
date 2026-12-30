"""Review a chronological interview cut before one undoable edit."""

import html

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)
from . import quotes
from .project import Problem


def _time(frame, fps):
    seconds, fraction = divmod(frame, fps)
    return f"{seconds//60:02}:{seconds%60:02}.{round(fraction*1000/fps):03}"


class InterviewDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.t = t = editor.tr2
        self.source = editor.doc
        self.items = quotes.choices(self.source)
        self.fps = self.source["fps"]
        self.pins = set()
        self.kept = set()
        self.setWindowTitle(t("Короткая версия интервью|Interview cut"))
        area = self.screen().availableGeometry()
        self.resize(min(900, area.width()), min(670, area.height()))
        layout = QVBoxLayout(self)
        note = QLabel(
            t(
                "Задайте лимит, отметьте обязательные реплики и нажмите «Автоподбор». Проверьте вопросы и ответы внизу. Выбор можно изменить вручную.|Set the limit, pin essential quotes, then click Suggest. Review the sequence below and adjust the selection manually."
            )
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        top = QHBoxLayout()
        label = QLabel(t("Лимит, с|Limit, s"))
        self.limit = QSpinBox()
        self.limit.setAccessibleName(label.text())
        label.setBuddy(self.limit)
        self.limit.setRange(1, 14400)
        self.limit.setValue(300)
        self.limit.setKeyboardTracking(False)
        auto = QPushButton(t("Автоподбор|Suggest"))
        auto.setAutoDefault(False)
        auto.setToolTip(
            t(
                "Сохранить обязательные реплики и заново выбрать остальные|Keep pinned quotes and reselect the rest"
            )
        )
        self.find = QLineEdit()
        self.find.setPlaceholderText(t("Найти реплику…|Find a quote…"))
        self.find.setAccessibleName(self.find.placeholderText())
        for widget in (label, self.limit, auto, self.find):
            top.addWidget(widget)
        layout.addLayout(top)
        split = QSplitter(Qt.Vertical)
        self.grid = QTreeWidget()
        self.grid.setRootIsDecorated(False)
        self.grid.setUniformRowHeights(True)
        self.grid.setAlternatingRowColors(True)
        self.grid.setSelectionMode(QAbstractItemView.SingleSelection)
        self.grid.setHeaderLabels(
            [
                t("Включить|Keep"),
                t("Обязательно|Pin"),
                t("Исходник|Source"),
                t("Реплика|Quote"),
            ]
        )
        self.grid.setAccessibleName(t("Выбор реплик|Select quotes"))
        for q in self.items:
            row = QTreeWidgetItem(
                self.grid,
                [
                    "",
                    "",
                    _time(q.start, self.fps) + " – " + _time(q.stop, self.fps),
                    q.text,
                ],
            )
            row.setToolTip(3, "<p>" + html.escape(q.text) + "</p>")
            row.setFlags(row.flags() | Qt.ItemIsUserCheckable)
            for column in (0, 1):
                row.setCheckState(column, Qt.Unchecked)
        for column in range(3):
            self.grid.resizeColumnToContents(column)
        split.addWidget(self.grid)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName(t("Итоговая последовательность|Edited sequence"))
        split.addWidget(self.preview)
        split.setSizes([320, 160])
        layout.addWidget(split)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.apply_btn = self.buttons.button(QDialogButtonBox.Ok)
        self.apply_btn.setText(t("Применить к шкале|Apply to timeline"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
        for b in self.buttons.buttons():
            b.setAutoDefault(False)
            b.setDefault(False)
        layout.addWidget(self.buttons)
        self.buttons.accepted.connect(self.apply)
        self.buttons.rejected.connect(self.reject)
        self.find.textChanged.connect(self.filter)
        self.grid.itemChanged.connect(self.toggle)
        self.limit.valueChanged.connect(self.refresh)
        auto.clicked.connect(self.suggest)
        self.suggest()

    def filter(self, text):
        for i, q in enumerate(self.items):
            self.grid.topLevelItem(i).setHidden(
                text.casefold() not in q.text.casefold()
            )

    def suggest(self):
        try:
            self.kept = set(
                quotes.suggest(self.items, self.fps, self.limit.value(), self.pins)
            )
        except Problem:
            self.kept = self.pins.copy()
        with QSignalBlocker(self.grid):
            for i in range(len(self.items)):
                self.grid.topLevelItem(i).setCheckState(
                    0, Qt.Checked if i in self.kept else Qt.Unchecked
                )
        self.refresh()

    def toggle(self, row, column):
        i = self.grid.indexOfTopLevelItem(row)
        checked = row.checkState(column) == Qt.Checked
        if column == 1:
            if checked:
                self.pins.add(i)
                self.kept.add(i)
            else:
                self.pins.discard(i)
        elif checked:
            self.kept.add(i)
        elif i not in self.pins:
            self.kept.discard(i)
        if i in self.pins:
            with QSignalBlocker(self.grid):
                row.setCheckState(0, Qt.Checked)
        self.refresh()

    def refresh(self):
        time = 0
        lines = []
        for i in sorted(self.kept):
            q = self.items[i]
            mark = self.t("[Обязательно] |[Pinned] ") if i in self.pins else ""
            lines.append(f"{_time(time,self.fps)}  {mark}{q.text}")
            time += q.frames
        self.preview.setPlainText("\n\n".join(lines))
        budget = self.limit.value() * self.fps
        message = (
            self.t("Итог|Result")
            + f"  {_time(time,self.fps)} / {_time(budget,self.fps)}   ·   {len(lines)} / {len(self.items)}   ·   "
            + self.t("Обязательно|Pinned")
            + f" {len(self.pins)}"
        )
        if not time:
            message += self.t(
                "   Выберите реплики или увеличьте лимит и нажмите «Автоподбор».|   Select quotes or raise the limit and click Suggest."
            )
        elif time > budget:
            message += self.t(
                "   Снимите отметки или увеличьте лимит.|   Deselect quotes or increase the limit."
            )
        self.status.setText(message)
        self.apply_btn.setEnabled(0 < time <= budget)

    def apply(self):
        if not self.apply_btn.isEnabled():
            return
        try:
            if self.editor.doc != self.source:
                raise Problem(
                    self.t(
                        "Проект изменился. Откройте подбор заново.|Project changed. Reopen this dialog."
                    )
                )
            result = quotes.assemble(
                self.editor.doc, self.items, self.kept, self.limit.value(), self.pins
            )
            self.editor.hist.set(result)
        except Problem as ex:
            self.status.setText(str(ex))
            return
        # History is already committed. Close before refreshing the view so an
        # autosave failure cannot leave a misleading Cancel action on screen.
        self.accept()
        try:
            self.editor.changed()
        except Exception as ex:
            self.editor.warn(ex)


def choose_interview(editor):
    dialog = InterviewDialog(editor)
    try:
        return dialog.exec()
    finally:
        dialog.deleteLater()
