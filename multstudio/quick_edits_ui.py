"""Quick caption and selective clip-property dialogs for the editor."""

from html import escape
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import edit, free_tools, quick_edits as qe, widgets
from .project import Problem


class _Edit(QDialog):
    def __init__(self, editor, title):
        super().__init__(editor)
        self.editor = editor
        self.doc = editor.doc
        self.t = editor.tr2
        self.setWindowTitle(self.t(title))
        self.box = QVBoxLayout(self)

    def finish(self):
        self.note = QLabel()
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        self.box.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(self.t("Применить|Apply"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.t("Отмена|Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.box.addWidget(buttons)

    def accept(self):
        if self.editor.doc is not self.doc:
            self.note.setText(
                self.t(
                    "Монтаж изменён. Откройте окно заново.|Timeline changed. Reopen this window."
                )
            )
            return
        try:
            self.updated = self.build()
        except Problem as ex:
            self.note.setText(self.t(str(ex)))
            return
        super().accept()


class Caption(_Edit):
    def __init__(self, editor):
        super().__init__(editor, "Фраза у курсора|Caption at playhead")
        t = self.t
        self.resize(490, 320)
        self.fps = self.doc["fps"]
        self.limit = round(edit.length(self.doc) * self.fps)
        self.point = min(
            self.limit - 1, max(0, round(editor.tracks.playhead * self.fps))
        )
        self.pick = QComboBox()
        self.pick.setAccessibleName(t("Фраза|Caption"))
        self.pick.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.pick.addItem(t("Новая фраза|New caption"), None)
        for i, (a, b, txt) in enumerate(self.doc.get("cues", [])):
            self.pick.addItem(f"{a:.3f}   {' '.join(txt.split())[:85]}", i)
            if (
                qe.visible_frame(a, self.fps)
                <= self.point
                < qe.visible_frame(b, self.fps)
            ):
                self.pick.setCurrentIndex(i + 1)
        self.box.addWidget(self.pick)
        self.draft = ""
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(t("Введите надпись|Enter caption"))
        self.text.setAccessibleName(t("Текст фразы|Caption text"))
        self.text.setMaximumHeight(100)
        self.box.addWidget(self.text)
        form = QFormLayout()
        self.box.addLayout(form)
        self.start = widgets.field(0, (0, self.limit - 1))
        self.length = widgets.field(1, (1, self.limit))
        row = QHBoxLayout()
        row.addWidget(self.start)
        for title, fn in [
            ("−1", self.start.stepDown),
            ("+1", self.start.stepUp),
            ("К курсору|To playhead", lambda: self.start.setValue(self.point)),
        ]:
            button = QPushButton(t(title))
            button.setAutoDefault(False)
            button.clicked.connect(fn)
            row.addWidget(button)
        form.addRow(t("Первый кадр (с 0)|First frame (from 0)"), row)
        self.start.setAccessibleName(t("Первый кадр|First frame"))
        form.addRow(t("Длина в кадрах|Length in frames"), self.length)
        self.duration = QLabel()
        self.box.addWidget(self.duration)
        hint = QLabel(
            t(
                "У существующей фразы переносится и разметка слов. При изменении длины интервалы масштабируются.|Moving a caption shifts its word marks. Changing length scales their intervals."
            )
        )
        hint.setWordWrap(True)
        self.box.addWidget(hint)
        self.finish()
        self.pick.currentIndexChanged.connect(self.load)
        self.start.valueChanged.connect(self.refresh)
        self.length.valueChanged.connect(self.refresh)
        self.load()

    def load(self):
        i = self.pick.currentData()
        if not self.text.isReadOnly():
            self.draft = self.text.toPlainText()
        self.text.setReadOnly(i is not None)
        if i is None:
            self.start.setValue(self.point)
            following = [
                qe.visible_frame(c[0], self.fps)
                for c in self.doc.get("cues", [])
                if qe.visible_frame(c[0], self.fps) > self.point
            ]
            self.length.setValue(
                min(2 * self.fps, min(following + [self.limit]) - self.point)
            )
            self.text.setPlainText(self.draft)
            self.text.setFocus()
        else:
            a, b, text = self.doc["cues"][i]
            x = qe.visible_frame(a, self.fps)
            self.start.setValue(x)
            self.length.setValue(qe.visible_frame(b, self.fps) - x)
            self.text.setPlainText(text)
        self.refresh()

    def refresh(self):
        self.note.clear()
        a = self.start.value()
        b = a + self.length.value()
        self.duration.setText(
            f"{a/self.fps:.3f} – {b/self.fps:.3f}   ·   {self.fps} FPS"
        )

    def build(self):
        return qe.caption(
            self.doc,
            self.start.value(),
            self.length.value(),
            text=self.text.toPlainText(),
            index=self.pick.currentData(),
        )


class Batch(_Edit):
    def __init__(self, editor):
        super().__init__(editor, "Свойства выбранных клипов|Selected clip properties")
        self.resize(740, 520)
        t = self.t
        hint = QLabel(
            t(
                "Отметьте клипы слева и нужные свойства справа. Ctrl+Z отменяет всю группу.|Check clips on the left and properties on the right. Ctrl+Z undoes the entire group."
            )
        )
        hint.setWordWrap(True)
        self.box.addWidget(hint)
        row = QHBoxLayout()
        self.box.addLayout(row)
        left = QVBoxLayout()
        row.addLayout(left, 1)
        self.list = QListWidget()
        self.list.setAccessibleName(t("Клипы|Clips"))
        left.addWidget(self.list)
        clips = self.doc["clips"]
        selected = editor.tracks.selection
        current = clips[selected] if 0 <= selected < len(clips) else {}
        for i, c in enumerate(clips):
            item = QListWidgetItem(
                f"{i+1}   ·   {c['at']:.3f}   ·   {c['track']}   ·   {Path(c['file']).name}"
            )
            item.setCheckState(Qt.Checked if i == selected else Qt.Unchecked)
            item.setToolTip("<pre>" + escape(c["file"]) + "</pre>")
            self.list.addItem(item)
        if current:
            self.list.setCurrentRow(selected)
        line = QHBoxLayout()
        left.addLayout(line)
        self.count = QLabel()
        line.addWidget(self.count)
        for title, state in [("Все|All", Qt.Checked), ("Снять|None", Qt.Unchecked)]:
            b = QPushButton(t(title))
            b.setAutoDefault(False)
            b.clicked.connect(lambda _, state=state: self.check_all(state))
            line.addWidget(b)
        self.list.itemChanged.connect(self.refresh)
        self.refresh()
        options = QWidget()
        form = QFormLayout(options)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(options)
        row.addWidget(scroll, 1)
        titles = dict(
            free_tools.EFFECTS,
            rotate="Поворот|Rotation",
            flip="Зеркало|Mirror",
            fit="Рамка|Fit",
            crop="Обрезка|Crop",
        )
        self.fields = {}
        for key, (default, spec) in qe.FIELDS.items():
            name = t(titles[key])
            check = QCheckBox(name)
            field = widgets.field(type(default)(current.get(key, default)), spec)
            field.setAccessibleName(name)
            if type(default) is bool:
                field.setText(t("Вкл.|On"))
            field.setEnabled(False)
            check.toggled.connect(field.setEnabled)
            form.addRow(check, field)
            self.fields[key] = check, field, type(default)
        self.finish()

    def check_all(self, state):
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(state)
        self.list.blockSignals(False)
        self.refresh()

    def selection(self):
        return [
            i
            for i in range(self.list.count())
            if self.list.item(i).checkState() == Qt.Checked
        ]

    def refresh(self):
        self.count.setText(f"{len(self.selection())} / {self.list.count()}")

    def build(self):
        values = {
            key: widgets.read(field, typ)
            for key, (check, field, typ) in self.fields.items()
            if check.isChecked()
        }
        return qe.attributes(self.doc, self.selection(), values)


def _run(editor, cls):
    if not editor.doc["clips"] or not round(
        edit.length(editor.doc) * editor.doc["fps"]
    ):
        raise Problem(
            editor.tr2(
                "Сначала добавьте материал на шкалу|Add media to the timeline first"
            )
        )
    dialog = cls(editor)
    try:
        if dialog.exec():
            free_tools.apply(editor, dialog.updated)
    finally:
        dialog.deleteLater()


def caption_at_playhead(editor):
    _run(editor, Caption)


def batch_attributes(editor):
    _run(editor, Batch)
