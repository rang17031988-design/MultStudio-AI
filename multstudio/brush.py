"""Paint in canvas coordinates over the selected clip, with one timeline undo."""

import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QPixmap, QImage
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from . import edit
from .brush_map import MAX_POINTS, MAX_STROKES
from .project import Problem, source_options


def backdrop(base, doc, clip, control):
    from .inference import invoke
    from .filters import picture
    from .extensions import cube
    from .render import ff
    from .resources import allocate, admit_render

    src = edit.local(base, clip["file"], edit.MEDIA)
    info, meta = edit.inspect_source(src)
    if not info[1]:
        raise Problem("Выберите видеоклип / Select a video clip")
    w, h = doc["width"], doc["height"]
    scale = min(1.0, 640 / w, 400 / h)
    w, h = max(2, round(w * scale / 2) * 2), max(2, round(h * scale / 2) * 2)
    c = dict(clip, at=0, fade=0, fade_out=0, transition="cut", opacity=1)
    small = dict(doc, clips=[c], width=w, height=h)
    pixel = next(
        (v.get("pix_fmt") for v in meta["streams"] if v["codec_type"] == "video"), None
    )
    admit_render(allocate({"mode": "economy"}, small), small, [info], [pixel])
    f = doc["fps"]
    chain, ov = picture(c, w, h, f, 0)
    with TemporaryDirectory() as name:
        tmp = Path(name)
        if c.get("lut"):
            cube(edit.local(base, c["lut"], {".cube"}), tmp / "grade0.cube")
        graph = f"color=c=0x10131c:s={w}x{h}:r={f}:d=1[bg];[0:v:0]{chain}[top];[bg][top]{ov},format=rgb24[preview]"
        invoke(
            ff()
            + [
                "-threads",
                "2",
                *source_options(src),
                "-i",
                src,
                "-filter_complex_threads",
                "2",
                "-filter_complex",
                graph,
                "-map",
                "[preview]",
                "-frames:v",
                "1",
                "-threads",
                "1",
                "frame.png",
            ],
            tmp,
            control,
            timeout=45,
        )
        return (tmp / "frame.png").read_bytes()


class Canvas(QWidget):
    def __init__(self, img, data):
        super().__init__()
        self.img = img
        self.setFixedSize(img.size())
        self.setCursor(Qt.CrossCursor)
        self.paths = copy.deepcopy(data.get("paths", []))
        self.eraser = False
        self.diameter = 0.18
        self.editing = False
        self.count = sum(len(row[2]) for row in self.paths)
        self.note = QLabel()
        self.layer = QImage(img.size(), QImage.Format_ARGB32_Premultiplied)
        self.refresh()

    def mark(self, stroke, tail=False):
        erase, width, points = stroke
        p = QPainter(self.layer)
        p.setRenderHint(QPainter.Antialiasing)
        if erase:
            p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.setPen(
            QPen(
                QColor("#9be975"),
                width * min(self.width(), self.height()),
                Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
        )
        xy = [
            QPointF(x * (self.width() - 1), y * (self.height() - 1))
            for x, y in (points[-2:] if tail else points)
        ]
        if len(xy) == 1:
            p.drawPoint(xy[0])
        else:
            line = QPainterPath(xy[0])
            for point in xy[1:]:
                line.lineTo(point)
            p.drawPath(line)
        p.end()

    def update_status(self):
        self.note.setText(
            f"{len(self.paths)} / {MAX_STROKES}   ·   {self.count} / {MAX_POINTS}"
        )
        self.update()

    def refresh(self):
        self.layer.fill(Qt.transparent)
        for stroke in self.paths:
            self.mark(stroke)
        self.update_status()

    def undo(self):
        self.editing = False
        if self.paths:
            self.count -= len(self.paths.pop()[2])
            self.refresh()

    def reset(self):
        self.editing = False
        self.count = 0
        self.paths.clear()
        self.refresh()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.img)
        p.setOpacity(0.55)
        p.drawImage(0, 0, self.layer)
        p.end()

    def point(self, e):
        return [
            round(max(0, min(1, k / (n - 1))), 5)
            for k, n in (
                (e.position().x(), self.width()),
                (e.position().y(), self.height()),
            )
        ]

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.undo()
        elif (
            e.button() == Qt.LeftButton
            and len(self.paths) < MAX_STROKES
            and self.count < MAX_POINTS
        ):
            self.paths.append([self.eraser, self.diameter, [self.point(e)]])
            self.count += 1
            self.editing = True
            self.mark(self.paths[-1])
            self.update_status()

    def mouseMoveEvent(self, e):
        if self.editing and self.count < MAX_POINTS and e.buttons() & Qt.LeftButton:
            pt = self.point(e)
            if pt != self.paths[-1][2][-1]:
                self.paths[-1][2].append(pt)
                self.count += 1
                self.mark(self.paths[-1], True)
                self.update_status()

    def mouseReleaseEvent(self, e):
        self.editing = False


def apply_mask(editor, index, mask):
    doc = copy.deepcopy(editor.doc)
    c = doc["clips"][index]
    if mask["paths"]:
        if not any(not row[0] for row in mask["paths"]):
            raise Problem(
                editor.tr2("Сначала нарисуйте область кистью|Paint an area first")
            )
        c["matte"] = mask
    else:
        c.pop("matte", None)
    if doc != editor.doc:
        editor.hist.set(doc)
        editor.changed(index)


def dialog(editor, index, raw):
    t = editor.tr2
    pix = QPixmap()
    if not pix.loadFromData(raw):
        raise Problem(t("Кадр недоступен|Preview frame unavailable"))
    q = QDialog(editor)
    q.setWindowTitle(t("Кисть и переход|Brush and reveal"))
    layout = QVBoxLayout(q)
    clip = editor.doc["clips"][index]
    data = clip.get("matte", {})
    layout.addWidget(
        QLabel(
            t(
                "Закрасьте нужную часть первого кадра. Зелёный цвет виден только здесь.|Paint on the first frame. Green is a guide only."
            )
        )
    )
    view = Canvas(pix, data)
    layout.addWidget(view, 0, Qt.AlignCenter)
    tools = QHBoxLayout()
    tools.addWidget(QLabel(t("Кисть, %|Brush, %")))
    slider = QSlider(Qt.Horizontal)
    slider.setRange(1, 100)
    slider.setValue(18)
    slider.valueChanged.connect(lambda v: setattr(view, "diameter", v / 100))
    tools.addWidget(slider)
    eraser = QCheckBox(t("Ластик|Erase"))
    eraser.toggled.connect(lambda v: setattr(view, "eraser", v))
    tools.addWidget(eraser)
    for title, fn in [
        ("Убрать штрих|Undo stroke", view.undo),
        ("Сбросить|Clear", view.reset),
    ]:
        b = QPushButton(t(title))
        b.clicked.connect(fn)
        tools.addWidget(b)
    layout.addLayout(tools)
    settings = QHBoxLayout()
    invert = QCheckBox(t("Инверсия|Invert"))
    invert.setChecked(data.get("invert", False))
    settings.addWidget(invert)

    def spin(title, val, top):
        settings.addWidget(QLabel(t(title)))
        box = QDoubleSpinBox()
        box.setRange(0, top)
        box.setSingleStep(0.1)
        box.setValue(val)
        settings.addWidget(box)
        return box

    feather = spin("Мягкость, %|Feather, %", 100 * data.get("softness", 0.01), 12)
    reveal = spin(
        "Переход, с|Reveal, s", data.get("reveal", 0), min(10, clip["duration"])
    )
    layout.addLayout(settings)
    layout.addWidget(
        QLabel(
            t(
                "0 с — статичная маска. Для перехода укажите время раскрытия по штрихам.|0 s keeps a static matte. Set a duration to reveal the layer in stroke order."
            )
        )
    )
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText(t("Применить|Apply"))
    buttons.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
    buttons.accepted.connect(q.accept)
    buttons.rejected.connect(q.reject)
    line = QHBoxLayout()
    line.addWidget(view.note)
    line.addWidget(buttons)
    layout.addLayout(line)
    try:
        if q.exec():
            apply_mask(
                editor,
                index,
                dict(
                    paths=view.paths,
                    invert=invert.isChecked(),
                    softness=feather.value() / 100,
                    reveal=reveal.value(),
                ),
            )
    finally:
        q.deleteLater()


def paint(editor):
    c = editor.selected()
    if c["track"] < 0:
        raise Problem(editor.tr2("Выберите видеоклип|Select a video clip"))
    index = editor.tracks.selection
    base, doc = editor.base, editor.doc
    editor.run(
        lambda: backdrop(base, doc, c, editor.ctrl),
        lambda raw: dialog(editor, index, raw),
        True,
    )
