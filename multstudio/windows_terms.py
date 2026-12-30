"""Windows-only notice for the embedded CPython redistribution terms."""
import hashlib
from pathlib import Path


def review(profile, application):
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QDialogButtonBox, QPlainTextEdit, QMessageBox
    from PySide6.QtCore import QSaveFile, QIODevice

    try:
        text = (application / "notices/MICROSOFT-RIGHTS.txt").read_bytes()
        if hashlib.sha256(text).hexdigest() != "02299dfb68a7fefd06cc64a1024be2ec1064208f25f61eac5450a58088d35ed2":
            raise ValueError("Check notices/MICROSOFT-RIGHTS.txt")
        marker = profile / "windows-notice-rc4.sha256"
        receipt = hashlib.sha256(text).hexdigest().encode("ascii")
        if marker.is_file() and marker.stat().st_size == len(receipt) and marker.read_bytes() == receipt:
            return True
        dialog = QDialog()
        dialog.setWindowTitle("Windows · Условия Microsoft / Microsoft terms")
        layout = QVBoxLayout(dialog)
        area = QPlainTextEdit()
        area.setReadOnly(True)
        area.setPlainText(text.decode("utf-8-sig"))
        layout.addWidget(area)
        buttons = QDialogButtonBox()
        buttons.addButton("Принимаю / I agree", QDialogButtonBox.AcceptRole)
        stop = buttons.addButton("Выход / Exit", QDialogButtonBox.RejectRole)
        stop.setDefault(True)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.resize(720, 490)
        if dialog.exec() != QDialog.Accepted:
            return False
        profile.mkdir(exist_ok=True, parents=True)
        save = QSaveFile(str(marker))
        if not save.open(QIODevice.WriteOnly) or save.write(receipt) != len(receipt) or not save.commit():
            raise OSError(save.errorString())
        return True
    except (OSError, ValueError) as error:
        QMessageBox.critical(None, "Windows · MultStudio AI", str(error))
        return False
