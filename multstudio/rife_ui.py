"""Manual native-engine selection and cancellable trial before a full RIFE job."""

from dataclasses import replace
from pathlib import Path
import tempfile

from PySide6.QtWidgets import QFileDialog, QMessageBox
from .compare import Compare, pair
from .enrollment import local_stamp
from .project import Problem
from .rife import interpolate, ENGINE


def interpolate_selected(editor):
    t = editor.tr2
    src = editor.file()
    c = dict(editor.selected())
    if any(c.get(k) for k in ("loop", "reverse", "freeze")) or c.get("speed", 1) != 1:
        raise Problem(
            t("Выберите прямой фрагмент на скорости 1×|Select forward playback at 1×")
        )
    stamp = local_stamp(src)
    generation, base = editor.gen, editor.base
    exe, _ = QFileDialog.getOpenFileName(
        editor,
        t(
            "Официальный RIFE 20221029 · Windows x64|Official RIFE 20221029 · Windows x64"
        ),
        "",
        f"RIFE ({ENGINE})",
    )
    if not exe:
        return
    confirm = QMessageBox.question
    if (
        confirm(
            editor,
            "RIFE 4.6",
            t(
                "Проверить и запустить локальный модуль RIFE 20221029 для пробы до одной секунды? "
                "Выберите распакованный официальный выпуск с vcomp140.dll и папкой rife-v4.6. "
                "Работает с исходным фрагментом без эффектов. Требуется NVIDIA с Vulkan. "
                "Ничего не скачивается.|Verify SHA-256 and run RIFE 20221029 for a one-second trial? "
                "Use the official extracted release with vcomp140.dll and rife-v4.6. "
                "Processes the source selection without effects. Requires NVIDIA with Vulkan. "
                "Nothing is downloaded."
            )
            + "\n\n"
            + exe,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        != QMessageBox.Yes
    ):
        return

    policy = dict(editor.conf.get("policy", {}))

    def process(trial, destination):
        if local_stamp(src) != stamp:
            raise Problem(t("Исходник изменился|Source changed"))
        return interpolate(
            base,
            c["file"],
            exe,
            start=c.get("start", 0),
            duration=c["duration"],
            control=editor.ctrl,
            policy=policy,
            destination=destination,
            trial=trial,
            notify=lambda p: editor.bus.tick.emit("RIFE", p * (0.88 if trial else 1)),
        )

    def trial():
        # Use the project volume for the trial so an accepted short clip can
        # be moved atomically without repeating inference or copying gigabytes.
        tmp = tempfile.TemporaryDirectory(dir=base, prefix=".rife-trial-")
        try:
            sample = process(True, Path(tmp.name))
            view = Path(editor.temp.name) / (sample.path.stem + ".mp4")
            pair(
                src,
                sample.path,
                view,
                sample.start,
                sample.fps,
                sample.duration,
                editor.ctrl,
            )
            return tmp, view, sample
        except BaseException:
            tmp.cleanup()
            raise

    def current():
        return editor.gen == generation and editor.base == base

    def completed(result):
        if current():
            editor.add_cards([result.path.name])
            editor.status.setText(
                f"{result.path.name}  ·  {result.fps} FPS  ·  "
                + t("Склеек без интерполяции|Cuts held")
                + f" {result.cuts}"
            )

    def reviewed(data):
        tmp, view, sample = data
        with tmp:
            if not current():
                return
            dialog = Compare(editor, view)
            dialog.exec()
            dialog.deleteLater()
            if (
                current()
                and confirm(
                    editor,
                    "RIFE 4.6",
                    t(
                        "Проверьте границы движущихся предметов. Склеек без интерполяции в пробе"
                        "|Inspect moving edges. Cuts held in the trial"
                    )
                    + f" — {sample.cuts}.\n"
                    + t(
                        "Создать новый MKV в медиатеке? До 1800 исходных кадров, до 1080p. "
                        "Частота удвоится, хронометраж сохранится. Будет использована первая звуковая дорожка. "
                        "Файл без потерь может быть большим."
                        "|Create a new MKV in the media library? Up to 1800 input frames, up to 1080p. "
                        "Double frame rate, same frame-aligned duration. Only the first audio track is used. "
                        "Lossless files can be large."
                    ),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                if local_stamp(src) != stamp:
                    raise Problem(t("Исходник изменился|Source changed"))
                if sample.trial_only:
                    editor.run(lambda: process(False, base), completed, True)
                else:
                    completed(
                        replace(
                            sample, path=sample.path.rename(base / sample.path.name)
                        )
                    )

    editor.run(trial, reviewed, True)
