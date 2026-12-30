"""Two independent subtitle tracks. Existing editing tools target the active one."""

import copy
import unicodedata

from .project import Problem, check_keys


def validate(layer):
    keys = "active_name second_name active_visible second_visible cues words"
    check_keys(layer, keys)
    if set(layer) != set(keys.split()):
        raise Problem("Caption track fields")
    for key in ("active_visible", "second_visible"):
        if type(layer[key]) is not bool:
            raise Problem("Caption track visibility")
    for key in ("active_name", "second_name"):
        name = layer[key]
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name) > 32
            or "<" in name
            or ">" in name
            or any(unicodedata.category(c).startswith("C") for c in name)
        ):
            raise Problem(
                "Введите название дорожки до 32 знаков / Enter a track name up to 32 characters"
            )
    if (
        layer["active_name"].strip().casefold()
        == layer["second_name"].strip().casefold()
    ):
        raise Problem("Названия должны различаться / Choose distinct track names")


def configure(
    doc, active_name, second_name, active_visible, second_visible, *, swap=False
):
    """Changing tracks is one undoable edit, including timed words and visibility."""
    from . import edit

    edit.validate(doc)
    result = copy.deepcopy(doc)
    second = result.setdefault("captions_alt", dict(cues=[], words=[]))
    second.update(
        active_name=active_name,
        second_name=second_name,
        active_visible=active_visible,
        second_visible=second_visible,
    )
    validate(second)
    if swap:
        for key in ("cues", "words"):
            result[key], second[key] = second[key], result.get(key, [])
        for prop in ("name", "visible"):
            a, b = "active_" + prop, "second_" + prop
            second[a], second[b] = second[b], second[a]
    return edit.validate(result)


def with_translation(doc, cues, source_name, target_name):
    from . import edit

    if doc.get("captions_alt", {}).get("cues") or doc.get("captions_alt", {}).get(
        "words"
    ):
        raise Problem("Вторая дорожка занята / Second track is occupied")
    new = configure(doc, source_name, target_name, False, True, swap=True)
    new["cues"] = copy.deepcopy(cues)
    new["words"] = []
    return edit.validate(new)


def settings(editor):
    from PySide6.QtWidgets import (
        QDialog,
        QFormLayout,
        QVBoxLayout,
        QLabel,
        QLineEdit,
        QCheckBox,
        QDialogButtonBox,
    )
    from .free_tools import apply

    t = editor.tr2
    doc = editor.doc
    other = doc.get("captions_alt", {})
    dialog = QDialog(editor)
    try:
        dialog.setWindowTitle(t("Дорожки субтитров|Caption tracks"))
        dialog.resize(510, 290)
        box = QVBoxLayout(dialog)
        note = QLabel(
            t(
                "Первая дорожка активна. Правка, импорт, экспорт текста и озвучка работают с ней. При показе обеих дорожек вторая будет у противоположного края кадра.|The first track is active. Edit, import, subtitle file export and voiceover use it. When both tracks are visible, the second is shown at the opposite edge."
            )
        )
        note.setWordWrap(True)
        box.addWidget(note)
        form = QFormLayout()
        box.addLayout(form)
        names = []
        toggles = []
        for key, name, layer in (
            ("active", t("Оригинал|Original"), doc),
            ("second", t("Перевод|Translation"), other),
        ):
            field = QLineEdit(other.get(key + "_name", name))
            field.setMaxLength(32)
            names.append(field)
            toggle = QCheckBox(t("Видна в видео|Visible in video"))
            toggle.setChecked(other.get(key + "_visible", True))
            toggles.append(toggle)
            form.addRow(
                t("Активная|Active") if key == "active" else t("Вторая|Second"), field
            )
            form.addRow(t("Фраз|Cues") + f" · {len(layer.get('cues',[]))}", toggle)
        swap = QCheckBox(
            t(
                "Сделать вторую активной и поменять дорожки местами|Activate second track and swap positions"
            )
        )
        box.addWidget(swap)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(t("Применить|Apply"))
        buttons.button(QDialogButtonBox.Cancel).setText(t("Отмена|Cancel"))
        box.addWidget(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec():
            if doc is not editor.doc:
                raise Problem(
                    t(
                        "Монтаж изменён. Откройте настройки заново.|Timeline changed. Reopen settings."
                    )
                )
            apply(
                editor,
                configure(
                    doc,
                    *(f.text().strip() for f in names),
                    *(v.isChecked() for v in toggles),
                    swap=swap.isChecked(),
                ),
            )
    finally:
        dialog.deleteLater()
