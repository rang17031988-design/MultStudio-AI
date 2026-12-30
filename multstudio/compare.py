"""One side-by-side stream guarantees the same timestamp on both sides."""

from PySide6.QtCore import Qt, QRectF, QUrl
from PySide6.QtWidgets import QDialog, QWidget, QVBoxLayout, QHBoxLayout, QSlider
from PySide6.QtGui import QPainter, QColor, QImage, QPen
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
from .render import ff
from .project import source_options
from .inference import invoke
from .widgets import label, button


def pair(src, edited, out, start, fps, duration, ctrl=None):
    f = f"fps={fps},scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"
    graph = f"[0:v]{f}[a];[1:v]{f}[b];[a][b]hstack=inputs=2:shortest=1[v]"
    invoke(
        ff()
        + [
            "-ss",
            float(start),
            *source_options(src),
            "-i",
            src,
            *source_options(edited),
            "-i",
            edited,
            "-filter_complex_threads",
            "2",
            "-filter_complex",
            graph,
            "-an",
            "-map",
            "[v]",
            "-t",
            min(float(duration), 6.0),
            "-c:v",
            "libx264",
            "-crf",
            "13",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "3",
            out.name,
        ],
        out.parent,
        ctrl,
    )


class Split(QWidget):
    def __init__(self):
        super().__init__()
        self.img = QImage()
        self.edge = 0.5
        self.z = 1
        self.cx = self.cy = 0.5
        self.setMinimumSize(420, 260)

    def frame(self, v):
        if v.isValid():
            self.img = v.toImage()
            self.update()

    def mousePressEvent(self, e):
        if not hasattr(self, "box"):
            return
        for key, p, a, w in (
            ("cx", e.position().x(), self.box.x(), self.box.width()),
            ("cy", e.position().y(), self.box.y(), self.box.height()),
        ):
            x = getattr(self, key) + (p - a - w / 2) / w / self.z
            setattr(self, key, max(0.5 / self.z, min(1 - 0.5 / self.z, x)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#090d14"))
        if self.img.isNull():
            return
        w, h = self.img.width() / 2, self.img.height()
        s = min(self.width() / w, self.height() / h)
        self.box = box = QRectF(
            (self.width() - w * s) / 2, (self.height() - h * s) / 2, w * s, h * s
        )
        edge = box.left() + box.width() * self.edge
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        for side in (0, 1):
            p.save()
            if side:
                p.setClipRect(QRectF(edge, box.top(), box.right() - edge, box.height()))
            p.drawImage(
                box,
                self.img,
                QRectF(
                    w * (side + self.cx - 0.5 / self.z),
                    h * (self.cy - 0.5 / self.z),
                    w / self.z,
                    h / self.z,
                ),
            )
            p.restore()
        p.setPen(QPen(QColor("#c0f784"), 2))
        p.drawLine(round(edge), round(box.top()), round(edge), round(box.bottom()))


class Compare(QDialog):
    def __init__(self, editor, path):
        super().__init__(editor)
        t = editor.tr2
        self.resize(810, 620)
        self.setWindowTitle(t("Сравнение|Compare"))
        box = QVBoxLayout(self)
        box.addWidget(
            label(
                t(
                    "Исходник   /   Обработка      ·      Нажмите на нужную область после увеличения|Source   /   Processed      ·      Zoom then click a detail"
                )
            )
        )
        self.viewer = v = Split()
        box.addWidget(v, 1)
        self.player = p = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        p.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(v.frame)
        row = QHBoxLayout()
        box.addLayout(row)
        row.addWidget(
            button(
                t("Пуск / пауза|Play / pause"),
                lambda: p.pause() if p.isPlaying() else p.play(),
            )
        )
        self.slider = slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(50)
        row.addWidget(slider, 1)

        def slide(x):
            v.edge = x / 100
            v.update()

        slider.valueChanged.connect(slide)

        def zoom(n):
            v.z = n
            v.cx = v.cy = 0.5
            v.update()

        for z in [1, 2, 4]:
            row.addWidget(button(f"{z}×", lambda n=z: zoom(n)))
        p.setSource(QUrl.fromLocalFile(str(path)))
        p.setLoops(QMediaPlayer.Infinite)
        p.play()

    def done(self, r):
        self.player.stop()
        self.player.setSource(QUrl())
        super().done(r)
