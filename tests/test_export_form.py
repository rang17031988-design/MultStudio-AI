"""Check both halves of a paired layout without opening a desktop window."""

import importlib.util
import os
import subprocess
import sys
import unittest


def exercise():
    from unittest.mock import patch
    from PySide6.QtWidgets import (
        QApplication, QComboBox, QDialog, QDialogButtonBox, QScrollArea,
        QStyle, QStyleOptionComboBox, QWidget,
    )
    from multstudio import jobs, widgets

    app = QApplication([])
    parent = QWidget()
    pairs = list(jobs.PAIRS)
    for lang in (0, 1):
        parent.tr2 = lambda label: label.split("|")[lang]

        def accept(dialog):
            dialog.show()
            app.processEvents()
            choices = dialog.findChild(QComboBox)
            area = dialog.findChild(QScrollArea)
            assert area.widgetResizable()
            assert dialog.width() <= parent.screen().availableGeometry().width()
            for item in pairs:
                choices.setCurrentText(item)
                opt = QStyleOptionComboBox()
                choices.initStyleOption(opt)
                rect = choices.style().subControlRect(
                    QStyle.CC_ComboBox, opt, QStyle.SC_ComboBoxEditField, choices
                )
                assert rect.width() >= choices.fontMetrics().horizontalAdvance(item) + 4
            dialog.resize(420, 290)
            app.processEvents()
            assert area.verticalScrollBar().maximum() > 0
            area.ensureWidgetVisible(choices)
            footer = dialog.findChild(QDialogButtonBox)
            assert footer.button(QDialogButtonBox.Cancel).text() == parent.tr2("Отмена|Cancel")
            assert dialog.rect().contains(footer.geometry())
            dialog.accept()
            return 1

        text = parent.tr2(
            "Кэш сцен с отдельным звуком · до 1 ГиБ|Session cache for separate audio · 1 GiB"
        )
        rows = [(str(i), text, False, None) for i in range(10)]
        rows.append(("size", parent.tr2("Размер|Size"), pairs[0], pairs))
        with patch.object(QDialog, "exec", accept):
            result = widgets.ask(parent, "Export", rows, "MP4", fit_choices=True)
            assert result["size"] == pairs[-1]
        with patch.object(QDialog, "exec", return_value=0):
            assert widgets.ask(parent, "Export", rows, fit_choices=True) is None


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
class ExportForm(unittest.TestCase):
    def test_sizes(self):
        subprocess.run(
            [sys.executable, "-B", __file__],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(map(str, sys.path)),
            ),
            check=True,
            timeout=30,
        )


if __name__ == "__main__":
    exercise()
