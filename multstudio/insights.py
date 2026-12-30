"""Measured clip diagnostics and editable candidates. No inference about popularity."""

from .auto import analyze, beat_grid, raw, signature, delta
from .edit import Problem, media, STILL, clip, length, local, MEDIA
from .vision import cv_tools
from pathlib import Path
import math, statistics, copy


def inspect(path):
    cv, np = cv_tools()
    report = analyze(path)
    duration, video, has_audio, _, _ = media(path)
    span = min(90, duration)
    report["detail_span"] = span
    if not video or path.suffix.lower() in STILL:
        raise Problem("Выберите видео / Select video")
    buf = raw(
        path, ["-an", "-vf", "fps=8,scale=160:96,format=gray", "-f", "rawvideo"], span
    )
    frames = np.frombuffer(buf, np.uint8).reshape((-1, 96, 160))
    if not len(frames):
        raise Problem("No frames")
    info = []
    impulses = []
    old = None
    last = None
    for i, frame in enumerate(frames):
        mean = float(frame.mean())
        sharp = float(cv.Laplacian(frame, cv.CV_32F).var())
        move = 0 if old is None else float(cv.absdiff(frame, old).mean())
        shake = False
        if old is not None and 1 < move < 68 and sharp > 24:
            shift, confidence = cv.phaseCorrelate(np.float32(old), np.float32(frame))
            if confidence > 0.28 and math.hypot(*shift) < 38:
                if last and math.dist(shift, last) > 8 and np.dot(last, shift) < -5:
                    impulses.append(i / 8)
                    shake = True
                last = shift
            else:
                last = None
        else:
            last = None
        info.append((mean, sharp, move, shake))
        old = frame
    blurred = [i / 8 for i, (l, s, m, z) in enumerate(info) if s < 24 and 20 < l < 235]
    freeze = [i / 8 for i, (_, _, m, z) in enumerate(info) if i and m < 0.35]
    light = [i / 8 for i, (l, *_) in enumerate(info) if l < 16 or l > 239]
    report.update(shake=impulses, soft=blurred, freeze=freeze, exposure=light)
    levels = []
    if has_audio:
        pcm = (
            np.frombuffer(
                raw(path, ["-vn", "-ar", "16000", "-ac", "1", "-f", "s16le"], span),
                "<i2",
            ).astype("float32")
            / 32768
        )
        if len(pcm):
            peak = np.abs(pcm)
            levels = [float(peak[i : i + 800].max()) for i in range(0, len(pcm), 800)]
            period, phase = beat_grid(levels)
            report.update(
                rms_db=round(
                    20 * math.log10(max(0.000001, math.sqrt(float((pcm**2).mean())))), 1
                ),
                clipping_samples=int((peak >= 0.998).sum()),
                bpm=round(60 / period, 2) if period else None,
                phase=phase,
            )
    unique = []
    for item in sorted(report["segments"], key=lambda x: -x["score"]):
        if any(delta(item["signature"], x["signature"]) < 3.2 for x in unique):
            continue
        region = info[
            int(item["start"] * 8) : int((item["start"] + item["duration"]) * 8)
        ]
        if region:
            avg = lambda k: statistics.mean(row[k] for row in region)
            item.update(
                light=round(avg(0)),
                sharp=round(avg(1)),
                move=round(avg(2), 1),
                shakes=sum(int(row[3]) for row in region),
            )
        unique.append(item)
        if len(unique) == 40:
            break
    report["picks"] = unique
    return report


def suggest(ui):
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QListWidget, QDialogButtonBox
    from .widgets import label, ask

    t = ui.tr2
    source = ui.file()
    name = ui.selected()["file"]

    def show(stats):
        q = QDialog(ui)
        q.setWindowTitle(t("Лучшие моменты|Highlights"))
        box = QVBoxLayout(q)
        box.addWidget(label(source.name, "heading"))
        line = (
            t("Выборка 8 кадров/с · первые|Sample 8 fps · first")
            + f" {stats['detail_span']:.1f} s"
        )
        for k, title in [
            ("shake", "Тряска|Shake"),
            ("soft", "Нечётко|Soft"),
            ("freeze", "Стоп|Still"),
            ("exposure", "Свет|Exposure"),
        ]:
            data = stats[k]
            line += (
                "\n"
                + t(title)
                + f"   {len(data)}"
                + (
                    "   ·   " + ", ".join(f"{v:.2f}" for v in data[:4]) + " s"
                    if data
                    else ""
                )
            )
        if "rms_db" in stats:
            line += (
                f"\nRMS {stats['rms_db']} dBFS   ·   BPM {stats['bpm'] or '—'}"
                + t("   ·   Клиппинг|   ·   Clipped samples")
                + f" {stats['clipping_samples']}"
                + t("   ·   Пауз|   ·   Pauses")
                + f" {len(stats['silent'])}"
            )
        box.addWidget(label(line))
        box.addWidget(
            label(
                t(
                    "Выберите фрагмент для добавления. Границы можно изменить.|Select a clip to append. You can adjust the range."
                ),
                "dim",
            )
        )
        ls = QListWidget()
        box.addWidget(ls)
        for pick in stats["picks"]:
            detail = (
                (
                    t("резкость|sharpness")
                    + f" {pick['sharp']}   ·   "
                    + t("свет|light")
                    + f" {pick['light']}   ·   "
                    + t("движение|motion")
                    + f" {pick['move']}"
                )
                if "sharp" in pick
                else f"score {pick['score']:.1f}"
            )
            ls.addItem(
                f"{pick['start']:.2f} – {pick['start']+pick['duration']:.2f} s     {detail}"
            )
        if not ls.count():
            ls.addItem(t("Задайте интервал вручную|Choose a range manually"))
        ls.setCurrentRow(0)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.addWidget(buttons)
        buttons.accepted.connect(q.accept)
        buttons.rejected.connect(q.reject)
        ls.itemDoubleClicked.connect(q.accept)
        q.resize(590, 410)
        if q.exec() != QDialog.Accepted:
            return
        pick = (
            stats["picks"][max(0, ls.currentRow())]
            if stats["picks"]
            else dict(start=0, duration=min(stats["seconds"], 4))
        )
        v = ask(
            ui,
            t("Добавить в конец|Append segment"),
            [
                (
                    "start",
                    t("Начало|Start"),
                    float(pick["start"]),
                    (0, stats["seconds"]),
                ),
                (
                    "duration",
                    t("Длительность|Duration"),
                    float(pick["duration"]),
                    (0.033, stats["seconds"]),
                ),
            ],
        )
        if not v:
            return
        if v["start"] + v["duration"] > stats["seconds"] + 0.001:
            raise Problem(t("Граница за концом видео|Range exceeds video"))
        d = copy.deepcopy(ui.doc)
        d["clips"].append(clip(name, length(d), **v))
        ui.hist.set(d)
        ui.changed(len(d["clips"]) - 1)

    ui.run(lambda: inspect(source), show)
