from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout, QDialogButtonBox
from .widgets import label, button
from .auto import raw
from .edit import Problem


class Marks(QLabel):
    def __init__(self, img):
        super().__init__()
        self.img = img
        self.setPixmap(img)
        self.setFixedSize(img.size())
        self.points = []

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.points = self.points[:-1]
        elif len(self.points) < 5:
            self.points.append(
                (e.position().x() / self.width(), e.position().y() / self.height())
            )
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setPen(QPen(QColor("#c0f784"), 2))
        for i, (x, y) in enumerate(self.points):
            a = round(x * self.width())
            b = round(y * self.height())
            p.drawEllipse(a - 16, b - 16, 32, 32)
            p.drawText(a + 20, b, str(i + 1))


def pick(editor):
    t = editor.tr2
    data = raw(
        editor.file(),
        [
            "-ss",
            str(editor.selected().get("start", 0)),
            "-an",
            "-frames:v",
            "1",
            "-vf",
            "scale=800:490:force_original_aspect_ratio=decrease",
            "-c:v",
            "png",
            "-f",
            "image2pipe",
        ],
        2,
    )
    pix = QPixmap()
    if not pix.loadFromData(data):
        raise Problem("Cannot preview this frame")
    q = QDialog(editor)
    q.setWindowTitle(t("Объекты|Subjects"))
    layout = QVBoxLayout(q)
    layout.addWidget(
        label(
            t(
                "До 5 точек. Правая кнопка отменяет последнюю.|Select up to 5 points. Right click to undo."
            )
        )
    )
    view = Marks(pix)
    layout.addWidget(view, 0, Qt.AlignCenter)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(q.accept)
    buttons.rejected.connect(q.reject)
    layout.addWidget(buttons)
    return view.points if q.exec() else []
