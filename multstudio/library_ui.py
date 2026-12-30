"""Install or remove local, optional weight copies, not third-party executables."""

from pathlib import Path
from PySide6.QtWidgets import QInputDialog, QMessageBox, QFileDialog
from PySide6.QtCore import Qt
from .project import Problem
from .model_sizes import MODELS, describe, quantity, total
from .library import slot, copy_model, remove_copy, checked_path


def manage(ui, profile):
    t = ui.tr2
    title = t("Копии моделей|Model copies")
    keys = list(MODELS)
    labels = [k + " · " + quantity(total(MODELS[k].files)) for k in keys]
    value, go = QInputDialog.getItem(
        ui,
        title,
        t("Выберите комплект весов|Select a set of weights"),
        labels,
        0,
        False,
    )
    if not go:
        return
    key = keys[labels.index(value)]
    dest = checked_path(profile, key)
    opts = ui.conf
    k = slot(key)
    box = QMessageBox(ui)
    box.setTextFormat(Qt.PlainText)
    box.setWindowTitle(title + " · " + key)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    files = MODELS[key].files
    names = "\n".join(f.name for f in files)
    if dest.exists():
        if k in opts and any(Path(v).parent == dest for v in opts[k][:2]):
            if (
                QMessageBox.question(
                    ui,
                    title,
                    t(
                        "Сначала отключить эту копию? Файлы останутся. Откройте диалог повторно для удаления.|Disconnect this copy first? Files stay on disk. Reopen this dialog to remove them."
                    ),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                ui.store_connection(k, None)
            return
        drop = t("Удалить копию|Remove copy")
        link = t("Подключить копию|Connect copy")
        action, go = QInputDialog.getItem(ui, title, key, [link, drop], 0, False)
        if not go:
            return
        if action == drop:
            box.setText(
                t(
                    "Удалить только проверенную копию? Исходники и программа останутся.|Remove only the verified copy? Keep originals and engine."
                )
                + f"\n\n{dest}\n{names}"
            )
            if box.exec() == QMessageBox.Yes:
                ui.run(
                    lambda: remove_copy(profile, key, opts, ui.ctrl),
                    lambda n: ui.status.setText(
                        t("Файлов весов удалено|Removed model files") + f" · {n}"
                    ),
                    True,
                )
            return
        folder = dest
    else:
        box.setText(
            t(
                "Выберите папку с уже скачанными файлами. Программа проверит контрольные суммы и сохранит только копии весов. Прочитайте условия в подробностях. Продолжить?|Choose a local folder with the downloaded files. The editor will verify and copy only weights. Read the details and licence first. Continue?"
            )
            + "\n\n"
            + names
            + "\n"
            + quantity(total(files))
            + "\n"
            + str(dest)
        )
        box.setDetailedText(describe(key, set()))
        if box.exec() != QMessageBox.Yes:
            return
        folder = QFileDialog.getExistingDirectory(
            ui, t("Папка с весами|Weights folder")
        )
        if not folder:
            return
    exe = None
    if MODELS[key].runtime:
        exe = QFileDialog.getOpenFileName(
            ui,
            t(
                "Выберите проверенную программу для модели|Select a trusted model engine"
            ),
            "",
            "*.exe",
        )[0]
        if not exe:
            return
        if not any(
            Path(exe).name.casefold() == part.casefold() for part in engine_names(key)
        ):
            raise Problem(
                t("Проверьте программу|Verify the engine")
                + " · "
                + ", ".join(engine_names(key))
            )

    def ready(candidate):
        if exe:
            box.setText(
                t(
                    "Проверьте происхождение движка. Разрешить использование? Отказ оставит копию отключённой.|Verify the engine source. Allow use? Declining leaves the copy disconnected."
                )
                + "\n"
                + exe
                + "\nSHA-256 "
                + candidate.hashes[1]
            )
            box.setDetailedText(describe(key, set()))
            if box.exec() != QMessageBox.Yes:
                return
        ui.store_connection(k, candidate.record())
        ui.status.setText(t("Подключено|Connected") + " · " + key)

    ui.run(
        lambda: copy_model(
            profile, key, folder, exe, ui.ctrl, lambda p: ui.bus.tick.emit(title, p)
        ),
        ready,
        True,
    )


def engine_names(key):
    for prefix, name in (
        ("Piper", "piper.exe"),
        ("Whisper", "whisper-cli.exe"),
        ("LLM", "llama-completion.exe"),
        ("RealESRGAN", "realesrgan-ncnn-vulkan.exe"),
    ):
        if key.startswith(prefix):
            return [name]
    return ["sd-cli.exe"]
