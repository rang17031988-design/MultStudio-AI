"""Small desktop controls shared between the inspector and the export sheet."""

from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QFormLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QDoubleSpinBox,
    QSpinBox,
    QComboBox,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QScrollArea,
    QSizePolicy,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QPainter, QIcon
from .player import mark


def emblem(s=128):
    pm = QPixmap(s, s)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    mark(p, 0, 0, s)
    p.end()
    return pm


def bar(vertical=False, margin=0, space=6, role=""):
    w = QWidget()
    w.setObjectName(role)
    b = (QVBoxLayout if vertical else QHBoxLayout)(w)
    b.setContentsMargins(margin, margin, margin, margin)
    b.setSpacing(space)
    return w, b


def label(name, role=""):
    v = QLabel(name)
    v.setTextFormat(Qt.PlainText)
    v.setObjectName(role)
    return v


def button(name, fn, role=""):
    w = QPushButton(name)
    w.setCursor(Qt.PointingHandCursor)
    w.setObjectName(role)
    w.clicked.connect(lambda _: fn())
    return w


class _Steps:
    """Stylesheet spin buttons can lose their glyphs on the Windows Fusion style."""

    def paintEvent(self, event):
        super().paintEvent(event)
        from PySide6.QtWidgets import QStyleOptionSpinBox, QStyle
        from PySide6.QtGui import QPen

        opt = QStyleOptionSpinBox()
        self.initStyleOption(opt)
        paint = QPainter(self)
        paint.setPen(QPen(self.palette().text().color(), 1.25))
        for sub, inc in [(QStyle.SC_SpinBoxUp, True), (QStyle.SC_SpinBoxDown, False)]:
            area = self.style().subControlRect(QStyle.CC_SpinBox, opt, sub, self)
            if not area.isValid():
                continue
            c = area.center()
            paint.drawLine(c.x() - 3, c.y(), c.x() + 3, c.y())
            if inc:
                paint.drawLine(c.x(), c.y() - 3, c.x(), c.y() + 3)


class StepInt(_Steps, QSpinBox):
    pass


class StepFloat(_Steps, QDoubleSpinBox):
    pass


class Choice(QComboBox):
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        from PySide6.QtGui import QPen

        p.setPen(QPen(self.palette().text().color(), 1.5))
        x, y = self.width() - 15, self.height() // 2
        p.drawLine(x - 4, y - 2, x, y + 2)
        p.drawLine(x, y + 2, x + 4, y - 2)


def combo(items):
    w = Choice()
    w.addItems(list(map(str, items)))
    return w


def field(value, spec=None):
    if type(value) == bool:
        w = QCheckBox()
        w.setChecked(value)
    elif isinstance(spec, list):
        w = combo(spec)
        w.setCurrentText(str(value))
    elif isinstance(value, (int, float)):
        w = StepInt() if type(value) == int else StepFloat()
        if type(value) == float:
            w.setDecimals(3)
            w.setSingleStep(0.05)
        w.setRange(*spec)
        w.setValue(value)
        w.setKeyboardTracking(False)
        w.setButtonSymbols(QSpinBox.PlusMinus)
    else:
        w = QLineEdit(value)
    w.setMinimumWidth(75)
    return w


def read(w, typ):
    if isinstance(w, QCheckBox):
        return w.isChecked()
    if isinstance(w, QComboBox):
        return typ(w.currentText())
    if isinstance(w, QLineEdit):
        return w.text()
    return w.value()


def form(rows):
    body = QWidget()
    layout = QFormLayout(body)
    layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    layout.setVerticalSpacing(7)
    widgets = {}
    for key, name, default, spec in rows:
        w = field(default, spec)
        widgets[key] = (w, type(default))
        layout.addRow(label(name), w)
    return body, widgets


def read_all(mapping):
    return {key: read(*data) for key, data in mapping.items()}


def ask(parent, title, rows, tip="", width=450, *, fit_choices=False):
    q = QDialog(parent)
    q.setWindowTitle(title)
    box = QVBoxLayout(q)
    if tip:
        desc = label(tip, "dim")
        desc.setWordWrap(True)
        box.addWidget(desc)
    panel, mapping = form(rows)
    if fit_choices:
        # Keep paired frame sizes visible even with long translated labels.
        panel.layout().setRowWrapPolicy(QFormLayout.WrapLongRows)
        for control, _ in mapping.values():
            if isinstance(control, QComboBox):
                control.setMinimumWidth(max(75, control.sizeHint().width() + 8))
        screen = parent.screen().availableGeometry()
        width = min(max(width, panel.sizeHint().width() + 32), max(320, screen.width() - 48))
        viewport = QScrollArea()
        viewport.setWidgetResizable(True)
        viewport.setWidget(panel)
        viewport.setFrameShape(QScrollArea.NoFrame)
        box.addWidget(viewport)
    else:
        box.addWidget(panel)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    if hasattr(parent, "tr2"):
        buttons.button(QDialogButtonBox.Cancel).setText(parent.tr2("Отмена|Cancel"))
    buttons.accepted.connect(q.accept)
    buttons.rejected.connect(q.reject)
    box.addWidget(buttons)
    if fit_choices:
        # Reserve the footer and keep the fields scrollable on small displays.
        inner = max(1, width - 48)
        height = panel.heightForWidth(inner)
        if height < 0:
            height = panel.sizeHint().height()
        if tip:
            height += desc.heightForWidth(inner)
        height += buttons.sizeHint().height() + 62
        q.resize(width, min(height, max(260, screen.height() - 76)))
    else:
        q.resize(width, q.sizeHint().height())
    if q.exec():
        return read_all(mapping)


def sheet(light=False):
    c = (
        [
            "#eef1f6",
            "#ffffff",
            "#152034",
            "#55627a",
            "#e4e9f2",
            "#d8e1ee",
            "#bccada",
            "#356715",
            "#415178",
        ]
        if light
        else [
            "#101218",
            "#191d25",
            "#edf1fa",
            "#a0acc0",
            "#252b36",
            "#333d50",
            "#3b4558",
            "#c0f784",
            "#a7b6ff",
        ]
    )
    bg, card, fg, dim, sub, hover, line, accent, purple = c
    return f"""
 QWidget {{ color:{fg};font:10pt 'Segoe UI'; }}
 QMainWindow,QDialog,QMenu,QMenuBar,QToolTip,QComboBox QAbstractItemView,QMessageBox {{background:{bg};color:{fg};}}
 QWidget#card,QWidget#header {{background:{card}; border-radius:10px;}}
 QTabWidget::pane {{background:{card}; border:1px solid {line}; border-radius:8px; top:-1px;}}
 QTabBar::tab {{background:{sub};color:{fg};padding:8px 14px;border:1px solid {bg};margin-right:2px;border-top-left-radius:7px;border-top-right-radius:7px;}}
 QTabBar::tab:hover {{background:{hover};}}
 QTabBar::tab:selected {{color:{accent};background:{card};border-bottom:2px solid {accent};}}
 QMenuBar::item {{padding:5px 10px;}} QMenu::item {{padding:7px 25px;}}
 QMenuBar::item:selected,QMenu::item:selected {{background:{hover};}}
 QSplitter::handle {{background:{bg};}}
 QPushButton,QComboBox,QLineEdit,QDoubleSpinBox,QSpinBox {{background:{sub};border:1px solid transparent;border-radius:6px;padding:5px 8px;min-height:18px;}}
 QPlainTextEdit,QTextEdit {{background:{card};color:{fg};selection-background-color:{hover};selection-color:{fg};border:1px solid {line};border-radius:8px;padding:12px;font-size:11pt;}}
 QSpinBox,QDoubleSpinBox {{padding-right:21px;}}
 QComboBox {{padding-right:22px;}}
 QComboBox::drop-down {{border:0px;width:0px;}} QComboBox::down-arrow {{image:none;}}
 QSpinBox::up-button,QDoubleSpinBox::up-button,QSpinBox::down-button,QDoubleSpinBox::down-button {{border:0px; width:17px; background:{hover};}}
 QPushButton:hover,QComboBox:hover {{background:{hover};}}
 QPushButton:disabled {{color:{dim};}} QPushButton:pressed {{border-color:{accent};}}
 QPushButton#cta {{color:#101c1b;background:#b8f58a;font-weight:650;padding:7px 19px;}}
 QPushButton#cta:hover {{background:#d6ffb7;}} QPushButton#cta:disabled,QPushButton#ai:disabled {{background:{sub};color:{dim};}} QPushButton#ai {{background:#41406f;color:#eeeaff;font-weight:600;}}
 QLineEdit:focus,QDoubleSpinBox:focus,QSpinBox:focus {{border-color:{accent};}}
 QLabel#heading {{font-weight:650;font-size:12pt;}}
 QLabel#dim {{color:{dim};font-size:9pt;}} QLabel#time {{color:{accent};font: bold 10pt 'Consolas';}}
 QLabel#violet {{color:{purple};font-weight:600;}}
 QListWidget,QScrollArea,QScrollArea > QWidget > QWidget,QTableWidget,QTreeView,QTreeWidget {{border:0px;background:{card};outline:none;}}
 QListWidget::item {{padding:7px 4px;border:1px solid transparent;border-radius:6px;}}
 QListWidget::item:selected {{background:{sub};border:1px solid {line};color:{accent};}}
 QTableWidget,QTreeView,QTreeWidget {{gridline-color:{line};selection-background-color:{hover};selection-color:{fg};alternate-background-color:{sub};}}
 QTreeView::item:focus,QTableWidget::item:focus {{border:1px solid {accent};}}
 QHeaderView::section {{background:{sub};padding:5px;border:none;}}
 QSlider::groove:horizontal {{height:4px;background:{hover};border-radius:2px;}}
 QSlider::sub-page:horizontal {{background:{accent};}} QSlider::handle:horizontal {{background:{accent};width:11px;margin:-4px 0;border-radius:5px;}}
 QProgressBar {{background:{sub};border:none;border-radius:3px;text-align:center;}} QProgressBar::chunk {{background:#4f9c77;}}
 QScrollBar {{background:{card};width:9px;height:9px;}} QScrollBar::handle {{background:{line};border-radius:4px;min-height:24px;min-width:24px;}}
 QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0;}}
 """
