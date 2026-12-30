"""Local, reversible timeline operations shared by the GUI and the assistant."""

import copy
from pathlib import Path
from . import edit
from .project import Problem

EFFECTS = {
    "look": "Цветовой профиль|Look",
    "brightness": "Яркость|Brightness",
    "contrast": "Контраст|Contrast",
    "saturation": "Насыщенность|Saturation",
    "warmth": "Теплота|Warmth",
    "denoise": "Шумоподавление|Denoise",
    "sharpen": "Резкость|Sharpen",
    "flicker": "Убрать мерцание|Deflicker",
    "stabilize": "Стабилизация|Stabilize",
    "opacity": "Непрозрачность|Opacity",
    "gain": "Громкость|Volume",
    "voice": "Обработка речи|Voice processing",
}


def take_effect(clip, key):
    if key not in EFFECTS or key not in clip:
        raise Problem("Выберите применённый эффект / Select an applied effect")
    return key, clip[key]


def paste_effect(doc, index, effect):
    key, value = effect
    if key not in EFFECTS or not 0 <= index < len(doc["clips"]):
        raise Problem("Invalid effect or clip")
    result = copy.deepcopy(doc)
    target = result["clips"][index]
    if target["track"] < 0 and key not in ("gain", "voice"):
        raise Problem("Выберите видеоклип / Select a video clip")
    target[key] = value
    return edit.validate(result)


def safe_portrait(doc):
    """Fit the primary picture over a blurred background, keeping overlays."""
    result = copy.deepcopy(doc)
    result.update(width=1080, height=1920)
    for c in result["clips"]:
        if c["track"] == 0:
            c.update(
                fit="contain",
                background="blur",
                scale=1,
                end_scale=1,
                x=0.5,
                y=0.5,
                end_x=0.5,
                end_y=0.5,
                crop=0,
            )
            c.pop("focus", None)
    return edit.validate(result)


def smooth(doc):
    """Apply short audio-only ramps on adjacent, audible clips on one track."""
    result = copy.deepcopy(doc)
    tracks = {}
    for c in result["clips"]:
        if c.get("gain", 1) and Path(c["file"]).suffix.lower() not in edit.STILL:
            tracks.setdefault(c["track"], []).append(c)
    for group in tracks.values():
        group.sort(key=lambda c: c["at"])
        for left, right in zip(group, group[1:]):
            if abs(left["at"] + left["duration"] - right["at"]) > 0.001:
                continue
            if not left.get("fade_out"):
                left["soft_end"] = True
            if not right.get("fade"):
                right["soft_start"] = True
    return edit.validate(result)


def shift(doc, milliseconds):
    if type(milliseconds) is not int or abs(milliseconds) > 14400000:
        raise Problem("Offset exceeds maximum timeline duration")
    if not doc.get("cues"):
        raise Problem("Нет субтитров / No captions")
    result = copy.deepcopy(doc)
    for key in ("cues", "words"):
        if key in doc:
            rows = []
            limit = edit.length(doc)
            for a, b, text in doc[key]:
                start, end = a + milliseconds / 1000, b + milliseconds / 1000
                if start < -1e-7 or end > limit + 1e-6:
                    raise Problem("Метки выйдут за границы ролика / Outside timeline")
                rows.append([round(max(0, start), 8), round(end, 8), text])
            result[key] = rows
    return edit.validate(result)


def preflight(base, docs, formats, codec, control):
    """Check all clips and formats before encoding the first file."""
    from .output import FORMATS, COMPAT
    from .project import binary

    for name in ("ffmpeg", "ffprobe"):
        binary(name)
    if not docs or not formats or any(f not in FORMATS for f in formats):
        raise Problem("Проверьте форматы / Check output formats")
    for f in formats:
        if f in COMPAT and codec != "auto" and codec not in COMPAT[f]:
            raise Problem(f"{codec} / {f} — выберите auto / choose auto")
    seen = {}
    for di, doc in enumerate(docs, 1):
        edit.validate(doc)
        if not doc["clips"]:
            raise Problem("Добавьте клип / Add a clip")
        if "gif" in formats and doc["fps"] > 50:
            raise Problem("GIF ≤ 50 FPS")
        sound = False
        for ci, c in enumerate(doc["clips"], 1):
            control.check()
            try:
                if c.get("lut"):
                    edit.local(base, c["lut"], {".cube"})
                src = edit.local(base, c["file"], edit.MEDIA)
                if src not in seen:
                    seen[src] = edit.media(src)
                duration, video, audio = seen[src][:3]
                if c["track"] >= 0 and not video:
                    raise Problem("Нужна аудиодорожка / Use an audio track")
                sound |= audio and not c.get("freeze") and c.get("gain", 1) > 0
                end = c.get("start", 0) + (
                    0.01 if c.get("freeze") else c["duration"] * c.get("speed", 1)
                )
                if (
                    src.suffix.lower() not in edit.STILL
                    and not c.get("loop")
                    and end > duration + 0.06
                ):
                    raise Problem("Укоротите клип / Trim exceeds source")
            except (OSError, ValueError, KeyError) as exc:
                raise Problem(
                    f"#{di} · Клип / Clip {ci} · {Path(c['file']).name} — {exc}"
                ) from exc
        if not sound and set(formats) & {"mp3", "wav"}:
            raise Problem(f"#{di} · Нет активного звука / No active audio")
    return len(seen)


def effect_track(doc, selected, effect):
    if not 0 <= selected < len(doc["clips"]) or effect[0] not in EFFECTS:
        raise Problem("Invalid effect or clip")
    track = doc["clips"][selected]["track"]
    if track < 0 and effect[0] not in ("gain", "voice"):
        raise Problem("Select a video clip")
    new = copy.deepcopy(doc)
    for clip in new["clips"]:
        if clip["track"] == track:
            clip[effect[0]] = effect[1]
    return edit.validate(new)


def apply_to_track(ui):
    from PySide6.QtWidgets import QMessageBox

    current = ui.selected()
    if not getattr(ui, "effect_buffer", None):
        raise Problem(ui.tr2("Сначала скопируйте эффект|Copy an effect first"))
    updated = effect_track(ui.doc, ui.tracks.selection, ui.effect_buffer)
    changed = sum(a != b for a, b in zip(ui.doc["clips"], updated["clips"]))
    if not changed:
        return apply(ui, updated)
    t = ui.tr2
    title = t(EFFECTS[ui.effect_buffer[0]])
    prompt = t(
        "Дорожка {track}. Изменится клипов — {count}. Применить?"
        "|Track {track}. Update {count} clips?"
    ).format(track=current["track"], count=changed)
    if (
        QMessageBox.question(
            ui, title, prompt, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        == QMessageBox.Yes
    ):
        apply(ui, updated)


def choose_effect(ui):
    from PySide6.QtWidgets import QInputDialog

    t = ui.tr2
    clip = ui.selected()
    keys = [
        key
        for key in EFFECTS
        if key in clip and (clip["track"] >= 0 or key in ("gain", "voice"))
    ]
    if not keys:
        raise Problem(t("Сначала примените эффект|Apply an effect first"))
    labels = [t(EFFECTS[k]) for k in keys]
    label, ok = QInputDialog.getItem(
        ui,
        t("Один эффект|Single effect"),
        t("Какой параметр скопировать?|Copy which setting?"),
        labels,
        0,
        False,
    )
    if ok:
        ui.effect_buffer = take_effect(clip, keys[labels.index(label)])
        ui.status.setText(t("Скопировано · |Copied · ") + label)


def apply_effect(ui):
    if not getattr(ui, "effect_buffer", None):
        raise Problem(ui.tr2("Сначала скопируйте эффект|Copy an effect first"))
    ui.selected()
    apply(ui, paste_effect(ui.doc, ui.tracks.selection, ui.effect_buffer))


def offset(ui):
    from PySide6.QtWidgets import QInputDialog

    t = ui.tr2
    ms, ok = QInputDialog.getInt(
        ui,
        t("Сдвиг субтитров|Caption offset"),
        t("Миллисекунды (+ позже, − раньше)|Milliseconds (+ later, − earlier)"),
        0,
        -14400000,
        14400000,
        1,
    )
    if ok and ms:
        apply(ui, shift(ui.doc, ms))


def apply(ui, doc):
    if doc == ui.doc:
        ui.status.setText(ui.tr2("Нет изменений|No changes"))
        return
    ui.hist.set(doc)
    ui.changed()


def check_project(ui):
    from PySide6.QtWidgets import QMessageBox

    t = ui.tr2
    fixed = caption_repair(ui.doc)
    if fixed != ui.doc:
        if (
            QMessageBox.question(
                ui,
                "MultStudio",
                t(
                    "Упорядочить титры и слова по времени? Можно отменить."
                    "|Sort captions and words by time? The change is reversible."
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        apply(ui, fixed)
    docs = copy.deepcopy([ui.doc, *ui.more])
    ui.run(
        lambda: preflight(ui.base, docs, ["mp4"], "auto", ui.ctrl),
        lambda n: QMessageBox.information(
            ui,
            "MultStudio",
            t(
                "Проверены источники и границы клипов для MP4. Файлов · |Checked MP4 sources and clip boundaries. Files · "
            )
            + str(n),
        ),
        True,
    )


def suggested_codec(codec, formats):
    from .output import COMPAT

    if codec != "auto" and any(f in COMPAT and codec not in COMPAT[f] for f in formats):
        return "auto"
    return codec


def caption_repair(doc):
    """Offer only reversible, lossless normalization. Do not truncate cues."""
    result = copy.deepcopy(doc)
    for key in ("cues", "words"):
        if key in doc:
            result[key] = sorted(doc[key], key=lambda line: (line[0], line[1]))
    for a, b in zip(result.get("cues", []), result.get("cues", [])[1:]):
        if a[1] > b[0]:
            raise Problem("Caption overlap")
    if any(line[1] > edit.length(doc) + 1e-5 for line in result.get("cues", [])):
        raise Problem("Outside timeline")
    return edit.validate(result)
