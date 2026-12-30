"""Script planning dialog. Project changes occur only after a successful worker."""

from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHeaderView,
    QInputDialog,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QHBoxLayout,
    QAbstractItemView,
)
from . import screenplay
from .project import Problem, STILL, VIDEO


def script_dialog(ui, draft=""):
    t = ui.tr2
    title = t("Видео по сценарию|Script to video")
    text, ok = QInputDialog.getMultiLineText(
        ui,
        title,
        t(
            "Опишите сцены. По одному предложению на строку.|Describe scenes, one sentence per line."
        ),
        draft,
    )
    if not ok:
        return
    lines = screenplay.sentences(text)
    base = ui.base
    if not base:
        folder = QFileDialog.getExistingDirectory(
            ui, t("Папка нового проекта|New project folder")
        )
        if not folder:
            return
        base = Path(folder).resolve()
    selected = t("Выбрать файлы|Choose files")
    generated = t(
        "Создать иллюстрации локально (SD)|Generate illustrations locally (SD)"
    )
    use_sd = False
    if ui.conf.get("SD") and len(lines) <= 12:
        source, ok = QInputDialog.getItem(
            ui, title, t("Изображения|Illustrations"), [selected, generated], 0, False
        )
        if not ok:
            return
        use_sd = source == generated
    if use_sd:
        names = [f"SD {i+1}" for i in range(len(lines))]
        rows = list(zip(lines, names))
    else:
        files = QFileDialog.getOpenFileNames(
            ui,
            t("Материалы из папки проекта|Select project media"),
            str(base),
            t("Кадры|Shots")
            + " ("
            + " ".join("*" + ext for ext in sorted(STILL | VIDEO))
            + ")",
        )[0]
        if not files:
            return
        try:
            names = [
                Path(f).resolve(strict=True).relative_to(base).as_posix() for f in files
            ]
        except ValueError as exc:
            raise Problem(
                t(
                    "Используйте файлы внутри папки проекта|Choose files under the project folder"
                )
            ) from exc
        rows = screenplay.board(text, names)
    dlg = QDialog(ui)
    dlg.setWindowTitle(title)
    dlg.resize(840, 490)
    layout = QVBoxLayout(dlg)
    tip = QLabel(
        t(
            "Проверьте раскадровку. Новый монтаж заменит шкалу. Ctrl+Z вернёт прежнюю.|Review scenes. The new edit replaces the timeline. Ctrl+Z restores it."
        )
    )
    tip.setWordWrap(True)
    layout.addWidget(tip)
    grid = QTableWidget(len(lines), 2)
    grid.setHorizontalHeaderLabels([t("Текст сцены|Scene text"), t("Кадр|Visual")])
    grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    grid.setColumnWidth(1, 270)
    grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
    grid.verticalHeader().setDefaultSectionSize(46)
    layout.addWidget(grid)
    choices = []
    for i, (phrase, name) in enumerate(rows):
        item = QTableWidgetItem(phrase)
        item.setToolTip(phrase)
        grid.setItem(i, 0, item)
        pick = QComboBox()
        pick.addItems(names if not use_sd else [name])
        pick.setCurrentText(name)
        pick.setMaxVisibleItems(12)
        grid.setCellWidget(i, 1, pick)
        choices.append(pick)
    row = QHBoxLayout()
    portrait = QCheckBox(t("Вертикально 9:16|Portrait 9:16"))
    portrait.setChecked(True)
    row.addWidget(portrait)
    voice = QComboBox()
    voice.addItem(t("Без диктора|No narration"), None)
    from .connections import native_choices

    for k in native_choices(ui, "speech", ["Piper RU", "Piper"]):
        if k in ui.conf:
            voice.addItem(k, k)
    row.addWidget(voice)
    encode = QCheckBox(t("Перейти к экспорту|Open export next"))
    row.addWidget(encode)
    layout.addLayout(row)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText(t("Собрать|Build"))
    buttons.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    layout.addWidget(buttons)
    if dlg.exec() != QDialog.Accepted:
        return
    order = [choice.currentText() for choice in choices]
    tall = portrait.isChecked()
    export = encode.isChecked()
    engine = ui.conf.get(voice.currentData())
    sd = ui.conf.get("SD")
    policy = ui.conf.get("policy", {})

    def work():
        picks = order
        if use_sd:
            from .generate import generate

            picks = generate(
                base,
                sd,
                ["editorial illustration, " + line for line in lines],
                size="384x640" if tall else "640x384",
                policy=policy,
                control=ui.ctrl,
                notify=lambda f: ui.bus.tick.emit(title, f * 0.8),
            )
        return screenplay.build(
            base,
            text,
            picks,
            voice=engine,
            order=picks,
            portrait=tall,
            control=ui.ctrl,
            progress=lambda f: ui.bus.tick.emit(title, 0.8 + f * 0.2 if use_sd else f),
        )

    def ready(doc):
        if ui.base is None:
            ui.base = base
        ui.hist.set(doc, [])
        ui.add_cards([c["file"] for c in doc["clips"]])
        ui.changed(0)
        if export:
            ui.render()

    ui.run(work, ready, True)
