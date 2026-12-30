"""Non-destructive control points for the cover crop, in clip-local seconds."""

from bisect import bisect_right
from copy import deepcopy
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from .edit import Problem


def point_at(points, t):
    i = max(1, min(len(points) - 1, bisect_right([p[0] for p in points], t)))
    a, b = points[i - 1 : i + 1]
    return [t, *[a[k] + (b[k] - a[k]) * (t - a[0]) / (b[0] - a[0]) for k in (1, 2)]]


class Chart(QWidget):
    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.setMinimumSize(420, 156)
        self.drag = None

    def xy(self, p, axis):
        return QPointF(
            16 + p[0] * (self.width() - 32), 12 + (1 - p[axis]) * (self.height() - 24)
        )

    def paintEvent(self, event):
        q = QPainter(self)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(self.rect(), QColor("#111723"))
        for i in range(5):
            q.setPen(QColor("#283647"))
            q.drawLine(self.xy([0, i / 4], 1), self.xy([1, i / 4], 1))
            q.drawLine(self.xy([i / 4, 0], 1), self.xy([i / 4, 1], 1))
        for axis, color in ((2, "#ac9afa"), (1, "#93ecb9")):
            q.setPen(QPen(QColor(color), 2))
            pts = [self.xy(p, axis) for p in self.box.points]
            for a, b in zip(pts, pts[1:]):
                q.drawLine(a, b)
            for i, p in enumerate(pts):
                q.setBrush(QColor("#fff") if i == self.box.index else QColor("#111723"))
                q.drawEllipse(p, 5, 5)
        q.end()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        dst, i, axis = min(
            ((self.xy(p, a) - e.position()).manhattanLength(), i, a)
            for i, p in enumerate(self.box.points)
            for a in (1, 2)
        )
        if dst < 15:
            self.box.choose(i)
            self.drag = axis
        else:
            self.box.insert((e.position().x() - 16) / (self.width() - 32))

    def mouseMoveEvent(self, e):
        if self.drag and e.buttons() & Qt.LeftButton:
            self.box.fields[0].setValue(
                (e.position().x() - 16) / (self.width() - 32) * self.box.duration
            )
            self.box.fields[self.drag].setValue(
                1 - (e.position().y() - 12) / (self.height() - 24)
            )

    def mouseReleaseEvent(self, e):
        self.drag = None


class Keys(QDialog):
    def __init__(self, parent, clip, t):
        super().__init__(parent)
        self.duration = clip["duration"]
        self.points = deepcopy(clip.get("focus")) or [
            [0, *[clip.get(k, 0.5) for k in "xy"]],
            [1, *[clip.get("end_" + k, clip.get(k, 0.5)) for k in "xy"]],
        ]
        self.index = 0
        self.clear = False
        self.setWindowTitle(t("Ключевые кадры · кадрирование|Keyframes · crop"))
        col = QVBoxLayout(self)
        col.addWidget(
            QLabel(
                t(
                    "Добавьте точку щелчком. Перетаскивайте X и Y. Действует при обрезке до холста.|Click to insert. Drag X or Y. Applies to a fill crop."
                )
            )
        )
        self.plot = Chart(self)
        col.addWidget(self.plot)
        row = QHBoxLayout()
        col.addLayout(row)
        self.fields = []
        for i, title in enumerate([t("Время, с|Time, s"), "X", "Y"]):
            lab = QLabel(title)
            if i:
                lab.setStyleSheet(
                    "font-weight:700;color:" + ("#1b986a" if i == 1 else "#9672ef")
                )
            row.addWidget(lab)
            f = QDoubleSpinBox()
            f.setDecimals(8 if i == 0 else 4)
            f.setRange(0, 1)
            f.setSingleStep(0.01)
            f.setAccessibleName(title)
            f.valueChanged.connect(lambda value, i=i: self.move_key(i, value))
            row.addWidget(f)
            self.fields.append(f)
        row = QHBoxLayout()
        col.addLayout(row)
        self.info = QLabel()
        row.addWidget(self.info)

        def button(title, fn):
            b = QPushButton(t(title))
            b.setAutoDefault(False)
            b.clicked.connect(lambda _: fn())
            row.addWidget(b)
            return b

        button("←", lambda: self.choose(max(0, self.index - 1)))
        button("→", lambda: self.choose(min(len(self.points) - 1, self.index + 1)))
        self.plus = button("+", self.middle)
        self.minus = button("Удалить|Remove", self.remove)
        button("Сбросить|Clear", self.reset)
        actions = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        actions.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        col.addWidget(actions)
        self.choose(0)

    def reset(self):
        self.clear = True
        self.accept()

    def move_key(self, index, value):
        self.points[self.index][index] = value / self.duration if index == 0 else value
        self.plot.update()

    def choose(self, i):
        self.index = i
        p = self.points[i]
        inner = 0 < i < len(self.points) - 1
        self.minus.setEnabled(inner)
        self.plus.setEnabled(len(self.points) < 48)
        self.info.setText(f"{i+1} / {len(self.points)}")
        for k, f in enumerate(self.fields):
            f.blockSignals(True)
            if k == 0:
                f.setEnabled(inner)
                lo = (self.points[i - 1][0] + 2e-6 if inner else 0) * self.duration
                hi = (self.points[i + 1][0] - 2e-6 if inner else 1) * self.duration
                f.setRange(lo, hi)
                f.setValue(p[0] * self.duration)
            else:
                f.setValue(p[k])
            f.blockSignals(False)
        self.plot.update()

    def middle(self):
        i = min(self.index, len(self.points) - 2)
        self.insert((self.points[i][0] + self.points[i + 1][0]) / 2)

    def insert(self, t):
        if (
            len(self.points) >= 48
            or not 0 < t < 1
            or min(abs(t - p[0]) for p in self.points) < 3e-6
        ):
            return
        p = point_at(self.points, t)
        self.points.append(p)
        self.points.sort()
        self.choose(self.points.index(p))

    def remove(self):
        if 0 < self.index < len(self.points) - 1:
            self.points.pop(self.index)
            self.choose(self.index - 1)

    def apply_to(self, c):
        if self.clear:
            c.pop("focus", None)
        else:
            c.update(focus=deepcopy(self.points), fit="cover")
