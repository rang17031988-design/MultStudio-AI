"""Qt entry points for the catalog, reusable profiles and cover export."""

from dataclasses import asdict, replace
from html import escape
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QColor
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QVBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QLabel,
    QPushButton,
    QComboBox,
    QSpinBox,
    QFileDialog,
    QScrollArea,
    QWidget,
    QMessageBox,
    QCheckBox,
    QHeaderView,
)
from . import brand, catalog, cover
from .project import Problem


def choices(widget, keys, t):
    labels = {
        "portrait": "Вертикальный|Portrait",
        "landscape": "Широкий|Landscape",
        "square": "Квадрат|Square",
        "header": "Сверху|Header",
        "footer": "Снизу|Footer",
        "clean": "Обычные|Clean",
        "pop": "Появление|Pop",
        "karaoke": "Подсветка|Karaoke",
    }
    for key in keys:
        widget.addItem(t(labels[key]), key)


def note(text):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    return label


def kit_editor(owner, folder, kit, parent):
    t = owner.tr2
    box = QDialog(parent)
    box.setWindowTitle("Brand Kit")
    box.resize(565, 540)
    layout = QVBoxLayout(box)
    row = QHBoxLayout()
    layout.addLayout(row)
    opened = QPushButton(t("Открыть профиль|Load kit"))
    saved = QPushButton(t("Сохранить как…|Save as…"))
    row.addWidget(opened)
    row.addWidget(saved)
    layout.addWidget(
        note(
            t(
                "Медиа задаются относительно папки проекта. Сохраняйте профиль под новым именем.|Keep assets inside the project folder. Use a new name to save a kit."
            )
        )
    )
    form_widget = QWidget()
    form = QFormLayout(form_widget)
    form.setRowWrapPolicy(QFormLayout.WrapLongRows)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(form_widget)
    layout.addWidget(area)
    inputs = {}

    def browse(entry):
        p = QFileDialog.getOpenFileName(
            box, t("Выбрать файл|Select media"), str(folder)
        )[0]
        if p:
            entry.setText(Path(p).resolve().relative_to(folder).as_posix())

    labels = {
        "font": "Шрифт|Font",
        "color": "Текст · RRGGBB|Text · RRGGBB",
        "accent": "Акцент · RRGGBB|Accent · RRGGBB",
        "size": "Размер|Size",
        "style": "Титры|Captions",
        "layout": "Заголовок обложки|Cover title",
        "cta": "Призыв к действию|Closing line",
        "logo": "Логотип|Logo",
        "intro": "Заставка|Intro",
        "outro": "Финал|Outro",
        "watermark": "Водяной знак|Watermark",
        "music": "Музыка|Music",
    }
    for k, label in labels.items():
        if k in ("style", "layout"):
            field = QComboBox()
            choices(
                field,
                ["clean", "pop", "karaoke"] if k == "style" else ["footer", "header"],
                t,
            )
        elif k == "size":
            field = QSpinBox()
            field.setRange(12, 145)
        else:
            field = QLineEdit()
            field.setMaxLength(180)
        field.setAccessibleName(t(label))
        inputs[k] = field
        if k in ("intro", "outro", "logo", "watermark", "music"):
            line = QHBoxLayout()
            line.addWidget(field)
            button = QPushButton("…")
            button.setAccessibleName(t(label))
            button.clicked.connect(lambda _, f=field: owner.safe(browse, f))
            line.addWidget(button)
            form.addRow(t(label), line)
        else:
            form.addRow(t(label), field)

    def fill(preset):
        for k, value in asdict(preset).items():
            f = inputs[k]
            if isinstance(f, QComboBox):
                f.setCurrentIndex(f.findData(value))
            elif isinstance(f, QSpinBox):
                f.setValue(value)
            else:
                f.setText(value)

    def current():
        values = {
            k: (
                f.currentData()
                if isinstance(f, QComboBox)
                else f.value() if isinstance(f, QSpinBox) else f.text().strip()
            )
            for k, f in inputs.items()
        }
        result = brand.Kit(**values)
        result.paths(folder)
        return result

    def load():
        p = QFileDialog.getOpenFileName(box, "Brand Kit", str(folder), "*.json")[0]
        if p:
            fill(brand.Kit.load(p))

    def save():
        value = current()
        p = QFileDialog.getSaveFileName(
            box,
            "Brand Kit",
            str(folder / "brand.json"),
            "*.json",
            options=QFileDialog.DontConfirmOverwrite,
        )[0]
        if p:
            value.save(p)
            box.setWindowTitle("Brand Kit · " + Path(p).name)

    opened.clicked.connect(lambda: owner.safe(load))
    saved.clicked.connect(lambda: owner.safe(save))
    actions = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    actions.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
    layout.addWidget(actions)

    def ok():
        box.chosen = current()
        box.accept()

    actions.accepted.connect(lambda: owner.safe(ok))
    actions.rejected.connect(box.reject)
    fill(kit)
    return box.chosen if box.exec() else None


def brand_dialog(editor):
    t = editor.tr2
    if not editor.base or not editor.doc["clips"]:
        raise Problem(t("Добавьте материалы на дорожку|Add media to the timeline"))
    kit = kit_editor(editor, editor.base, brand.Kit(), editor)
    if kit:
        result = brand.apply(editor.base, editor.doc, kit)
        editor.hist.set(result)
        editor.changed()
        editor.add_cards([c["file"] for c in result["clips"]])


def catalog_dialog(editor):
    t = editor.tr2
    box = QDialog(editor)
    box.setWindowTitle(t("Каталог роликов|Product videos"))
    box.resize(975, 510)
    layout = QVBoxLayout(box)
    top = QHBoxLayout()
    layout.addLayout(top)
    file = QPushButton("CSV / XLSX")
    folder = QPushButton(t("Папка|Folder"))
    brand_button = QPushButton("Brand Kit")
    options = QComboBox()
    choices(options, catalog.TEMPLATES, t)
    options.addItem(t("Оба для всех · 9∶16 + 16∶9|Both for all · 9∶16 + 16∶9"), "both")
    count = QSpinBox()
    count.setRange(1, 3)
    for widget in [
        file,
        folder,
        brand_button,
        options,
        QLabel(t("Варианты|Versions")),
        count,
    ]:
        top.addWidget(widget)
    options.setAccessibleName(t("Формат по умолчанию|Default canvas"))
    count.setAccessibleName(t("Варианты|Versions"))
    layout.addWidget(
        note(
            t(
                "Одна строка — один ID. Пример файлов A1.mp4, A1~01.jpg, A1~voice.wav. Заполните цену в рублях. Ссылка только текстом. Музыка и логотип задаются в Brand Kit.|One row per ID. Example A1.mp4, A1~01.jpg, A1~voice.wav. Use RUB. Links are plain text. Choose music and logo in Brand Kit."
            )
        )
    )
    table = QTableWidget(0, len(catalog.FIELDS) + 2)
    cols = [
        t(s)
        for s in [
            "ID",
            "Название|Name",
            "Цена ₽|Price ₽",
            "Описание|Description",
            "Преимущество|Benefit",
            "Ссылка|Link",
            "Шаблон|Template",
            "Файлы|Files",
            "Проверка|Status",
        ]
    ]
    table.setHorizontalHeaderLabels(cols)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    for index, width in enumerate([58, 120, 72, 100, 115, 93, 76, 151, 108]):
        table.setColumnWidth(index, width)
    table.setAccessibleName(t("Проверка соответствий|Mapping preview"))
    layout.addWidget(table)
    status = note(
        t("Выберите таблицу или папку с исходниками.|Choose a table or media folder.")
    )
    layout.addWidget(status)
    bottom = QHBoxLayout()
    refresh = QPushButton(t("Проверить|Validate"))
    open_button = QPushButton(t("Строку на Timeline|Open row on timeline"))
    go = QPushButton(t("Экспорт всех|Export batch"))
    close = QPushButton(t("Закрыть|Close"))
    for widget in [refresh, open_button, go, close]:
        bottom.addWidget(widget)
    layout.addLayout(bottom)
    state = {"kit": brand.Kit(), "items": [], "folder": None}

    def invalidate():
        go.setEnabled(False)
        open_button.setEnabled(False)
        status.setText(
            t(
                "Для продолжения проверьте сопоставления.|Validate edited data to continue."
            )
        )

    def check():
        invalidate()
        if not state["folder"]:
            return
        values = [
            {f: table.item(i, j).text() for j, f in enumerate(catalog.FIELDS)}
            for i in range(table.rowCount())
        ]
        items = catalog.match(state["folder"], values)
        state["items"] = items
        bad = sum(bool(r.errors) for r in items)
        table.blockSignals(True)
        try:
            for i, r in enumerate(items):
                for col in range(len(catalog.FIELDS)):
                    datum = table.item(i, col)
                    datum.setToolTip("<p>" + escape(datum.text()) + "</p>")
                for j, s in [
                    (7, ", ".join(r.media + ((r.voice,) if r.voice else ()))),
                    (8, " · ".join(r.errors) or "OK"),
                ]:
                    cell = QTableWidgetItem(s)
                    cell.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                    cell.setToolTip("<p>" + escape(s) + "</p>")
                    if r.errors:
                        cell.setBackground(QColor("#AC4131"))
                        cell.setForeground(QColor("white"))
                    table.setItem(i, j, cell)
        finally:
            table.blockSignals(False)
        go.setEnabled(bool(items) and not bad)
        open_button.setEnabled(bool(items) and bad < len(items))
        status.setText(
            t("Всего / с ошибками|Rows / issues")
            + f"    {len(items)} / {bad}    ·    "
            + state["folder"].name
        )

    def choose(is_folder):
        raw = (
            QFileDialog.getExistingDirectory(box)
            if is_folder
            else QFileDialog.getOpenFileName(box, "CSV / XLSX", "", "*.csv *.xlsx")[0]
        )
        if not raw:
            return
        src = Path(raw).resolve()
        values = catalog.read_table(src)
        state["folder"] = src if is_folder else src.parent
        state["kit"] = brand.Kit()
        table.blockSignals(True)
        try:
            table.setRowCount(len(values))
            for i, r in enumerate(values):
                for j, k in enumerate(catalog.FIELDS):
                    table.setItem(i, j, QTableWidgetItem(r.get(k, "")))
        finally:
            table.blockSignals(False)
        table.setCurrentCell(0, 1)
        check()

    def configure():
        if not state["folder"]:
            raise Problem(t("Сначала выберите исходники|Choose media first"))
        current = kit_editor(editor, state["folder"], state["kit"], box)
        if current:
            state["kit"] = current

    def put():
        k = table.currentRow()
        if k < 0 or state["items"][k].errors:
            raise Problem(t("Выберите строку без ошибок|Choose a valid item"))
        projects = catalog.projects(
            state["folder"],
            state["items"][k],
            state["kit"],
            count.value(),
            options.currentData(),
        )
        if not editor.confirm():
            return
        editor.reset(state["folder"], projects[0], dirty=True)
        editor.more = projects[1:]
        editor.changed(0)
        box.accept()

    def queue():
        dest = QFileDialog.getExistingDirectory(box, t("Папка экспорта|Destination"))
        if not dest:
            return
        mode = options.currentData()
        n = count.value()
        policy = editor.conf.get("policy", {})

        def job():
            return catalog.render(
                state["folder"],
                state["items"],
                state["kit"],
                dest,
                n,
                mode,
                editor.ctrl,
                lambda p: editor.bus.tick.emit("Catalog", p),
                policy,
            )

        editor.run(
            job,
            lambda paths: QMessageBox.information(
                editor,
                "MultStudio",
                t("Файлы в папке|Files in output folder") + " · " + str(len(paths)),
            ),
            True,
        )
        box.accept()

    file.clicked.connect(lambda: editor.safe(choose, False))
    folder.clicked.connect(lambda: editor.safe(choose, True))
    refresh.clicked.connect(lambda: editor.safe(check))
    brand_button.clicked.connect(lambda: editor.safe(configure))
    table.cellChanged.connect(lambda *_: invalidate())
    open_button.clicked.connect(lambda: editor.safe(put))
    go.clicked.connect(lambda: editor.safe(queue))
    close.clicked.connect(box.reject)
    invalidate()
    box.exec()


def cover_dialog(editor):
    clip = editor.selected()
    path = editor.file()
    if clip["track"] < 0:
        raise Problem(editor.tr2("Выберите видеоклип|Choose a video clip"))
    span = clip["duration"] * clip.get("speed", 1)
    editor.run(
        lambda: cover.shortlist(
            path,
            clip.get("start", 0),
            span,
            editor.ctrl,
            lambda p: editor.bus.tick.emit("Cover", p),
        ),
        lambda frames: designer(editor, frames, path),
        True,
    )


def designer(editor, frames, path):
    t = editor.tr2
    box = QDialog(editor)
    box.setWindowTitle(t("Обложка|Cover designer"))
    box.resize(740, 478)
    layout = QHBoxLayout(box)
    panel = QWidget()
    form = QFormLayout(panel)
    form.setRowWrapPolicy(QFormLayout.WrapLongRows)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(panel)
    layout.addWidget(area, 5)
    frame = QComboBox()
    for f in frames:
        frame.addItem(
            f"{f.timestamp:.2f} s   ·   "
            + t("лиц|faces")
            + f" {f.faces}   ·   {f.quality:.1f}"
        )
    heading = QLineEdit(path.stem)
    heading.setMaxLength(120)
    mode = QComboBox()
    choices(mode, catalog.TEMPLATES, t)
    layout_option = QComboBox()
    choices(layout_option, ["footer", "header"], t)
    crop = QCheckBox(t("Кадрировать по центру цели|Crop around subject"))
    form.addRow(crop)
    x = QSpinBox()
    y = QSpinBox()
    for value in [x, y]:
        value.setRange(0, 100)
        value.setSuffix("%")
    for title, field in [
        ("Кадр по оценке|Ranked frame", frame),
        ("Заголовок|Title", heading),
        ("Формат|Format", mode),
        ("Положение|Placement", layout_option),
        ("Центр X|Centre X", x),
        ("Центр Y|Centre Y", y),
    ]:
        form.addRow(t(title), field)
        field.setAccessibleName(t(title))
    button = QPushButton("Brand Kit")
    save = QPushButton(t("Сохранить обложку…|Export cover…"))
    close = QPushButton(t("Закрыть|Close"))
    tip = note("")
    for field in [button, save, tip, close]:
        form.addRow(field)
    preview = QLabel()
    preview.setAlignment(Qt.AlignCenter)
    layout.addWidget(preview, 4)
    kit = brand.Kit()

    def artwork():
        return cover.compose(
            frames[frame.currentIndex()],
            heading.text(),
            replace(kit, layout=layout_option.currentData()),
            mode.currentData(),
            x.value() / 100,
            y.value() / 100,
            crop.isChecked(),
        )

    def refresh():
        x.setEnabled(crop.isChecked())
        y.setEnabled(crop.isChecked())
        try:
            picture = artwork()
            preview.setPixmap(
                QPixmap.fromImage(picture).scaled(
                    282, 398, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
            tip.setText(f"{picture.width()} × {picture.height()}")
            save.setEnabled(True)
        except Problem as ex:
            tip.setText(str(ex))
            save.setEnabled(False)

    def subject():
        f = frames[frame.currentIndex()]
        x.setValue(round(f.cx * 100))
        y.setValue(round(f.cy * 100))
        refresh()

    def configure():
        nonlocal kit
        updated = kit_editor(editor, editor.base, kit, box)
        if updated:
            kit = updated
            layout_option.setCurrentIndex(layout_option.findData(kit.layout))
            refresh()

    def store():
        name, fmt = QFileDialog.getSaveFileName(
            box,
            t("Обложка|Cover"),
            str(editor.base / (path.stem + "-cover")),
            "PNG (*.png);;JPG (*.jpg);;WebP (*.webp)",
            options=QFileDialog.DontConfirmOverwrite,
        )
        if name:
            if not Path(name).suffix:
                name += fmt.split("*")[-1].strip(")")
            cover.write(artwork(), name)
            tip.setText(Path(name).name)

    for widget in [mode, layout_option]:
        widget.currentIndexChanged.connect(refresh)
    for widget in [x, y]:
        widget.valueChanged.connect(refresh)
    heading.textChanged.connect(refresh)
    crop.toggled.connect(refresh)
    frame.currentIndexChanged.connect(subject)
    button.clicked.connect(lambda: editor.safe(configure))
    save.clicked.connect(lambda: editor.safe(store))
    close.clicked.connect(box.reject)
    subject()
    box.exec()
