from PySide6.QtCore import Qt, Signal, QRect, QSize, QPoint
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QFont, QPen
from pathlib import Path
from .edit import length


class Tracks(QWidget):
    chosen = Signal(int)
    moved = Signal(int, float, float, int)
    scrub = Signal(float)

    def __init__(self):
        super().__init__()
        self.selection = -1
        self.drag = None
        self.playhead = 0
        self.pps = 69
        self.snap = True
        self.waves = {}
        self.thumbs = {}
        self.load({"clips": []})

    def load(self, doc):
        self.doc = doc
        self.lanes = sorted(
            {c["track"] for c in doc["clips"]} | {1, 0, -1, -2}, reverse=True
        )
        self.setMinimumSize(
            max(810, round((length(doc) + 5) * self.pps) + 110),
            36 + len(self.lanes) * 52,
        )
        self.update()

    def rect_for(self, i):
        c = self.doc["clips"][i]
        return QRect(
            77 + round(self.pps * c["at"]),
            35 + self.lanes.index(c["track"]) * 52,
            max(6, round(self.pps * c["duration"]) - 1),
            46,
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont("Segoe UI", 9))
        p.fillRect(self.rect(), QColor("#11141b"))
        p.setPen(QColor("#8691a3"))
        for s in range(0, int(self.width() / self.pps) + 1, 1 if self.pps >= 54 else 5):
            x = 77 + int(s * self.pps)
            p.drawText(x + 3, 19, f"{s//60:02}:{s%60:02}")
            p.drawLine(x, 23, x, 29)
        for j, l in enumerate(self.lanes):
            y = 32 + 52 * j
            p.fillRect(0, y, self.width(), 51, QColor("#1a1f2a"))
            p.setPen(QColor("#b6c1d5"))
            p.drawText(21, y + 30, ("V" + str(l + 1)) if l >= 0 else "A" + str(-l))
        for i, c in enumerate(self.doc["clips"]):
            box = self.rect_for(i)
            if self.drag and i == self.selection:
                box = self.drag[-1]
            if not event.rect().intersects(box):
                continue
            p.save()
            p.setClipRect(box.adjusted(-2, -2, 2, 2))
            p.setPen(QPen(QColor("#d2ff90"), 2) if i == self.selection else Qt.NoPen)
            p.setBrush(
                QColor(
                    ["#405994", "#7052a5", "#377395"][c["track"] % 3]
                    if c["track"] >= 0
                    else "#17655f"
                )
            )
            p.drawRoundedRect(box, 5, 5)
            p.setClipRect(box.adjusted(4, 3, -4, -3))
            x = box.x() + 8
            y = box.y()
            if c["file"] in self.thumbs and box.width() > 125:
                p.drawPixmap(QRect(x, y + 5, 48, 36), self.thumbs[c["file"]])
                x += 55
            p.setPen(QColor("#f1f5ff"))
            p.drawText(x, y + 17, Path(c["file"]).name)
            wave = self.waves.get(c["file"])
            if wave:
                p.setPen(QColor("#7de2c2"))
                n = max(1, (box.right() - x) // 3)
                for k in range(n):
                    a = int(10 * wave[int(k * len(wave) / n)])
                    p.drawLine(x + k * 3, y + 31 - a, x + k * 3, y + 32 + a)
            else:
                p.drawText(x, y + 35, f"{c['duration']:.2f} s")
            p.restore()
        x = 77 + int(self.playhead * self.pps)
        p.setPen(QPen(QColor("#ff7859"), 2))
        p.drawLine(x, 21, x, self.height())
        p.setBrush(QColor("#ff7859"))
        p.drawEllipse(QPoint(x, 26), 4, 4)

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        for i in reversed(range(len(self.doc["clips"]))):
            r = self.rect_for(i)
            if r.contains(pos):
                self.selection = i
                self.chosen.emit(i)
                self.drag = (pos, r.right() - pos.x() < 10, r)
                self.update()
                return
        self.scrub.emit(max(0, (pos.x() - 77) / self.pps))

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        pos, edge, _ = self.drag
        r = self.rect_for(self.selection)
        delta = e.position().toPoint() - pos
        if edge:
            r.setWidth(max(7, r.width() + delta.x()))
        else:
            r.moveLeft(max(77, r.left() + delta.x()))
            lane = max(
                0, min(len(self.lanes) - 1, (e.position().toPoint().y() - 32) // 52)
            )
            if (self.lanes[lane] >= 0) == (
                self.doc["clips"][self.selection]["track"] >= 0
            ):
                r.moveTop(35 + 52 * lane)
            if self.snap:
                for j in range(len(self.doc["clips"])):
                    if (
                        j != self.selection
                        and abs(r.left() - self.rect_for(j).right() - 2) < 9
                    ):
                        r.moveLeft(self.rect_for(j).right() + 2)
        self.drag = (pos, edge, r)
        self.update()

    def mouseReleaseEvent(self, e):
        if not self.drag:
            return
        pos, edge, r = self.drag
        self.drag = None
        self.update()
        if (e.position().toPoint() - pos).manhattanLength() < 3:
            return
        c = self.doc["clips"][self.selection]
        self.moved.emit(
            self.selection,
            c["at"] if edge else (r.left() - 77) / self.pps,
            (r.width() + 1) / self.pps if edge else c["duration"],
            self.lanes[(r.top() - 35) // 52],
        )
