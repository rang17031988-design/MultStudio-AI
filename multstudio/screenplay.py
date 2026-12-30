"""Turn the author's script into an editable, frame-aligned local timeline."""

import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import textwrap
import uuid
import wave

from . import edit as ed
from .project import Problem, STILL, VIDEO


def sentences(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 16000:
        raise Problem(
            "Введите сценарий до 16 000 знаков / Enter up to 16,000 characters"
        )
    if any(ord(x) < 32 and x not in "\t\r\n" for x in text):
        raise Problem("Недопустимый символ / Invalid character")
    rows = []
    for line in text.splitlines():
        # Keep decimals, initials and short abbreviations together.
        for sentence in re.split(
            r"(?<=[!?…])\s+|(?<!\b\w\.)(?<=\.)(?=\s+[A-ZА-ЯЁ])\s+",
            " ".join(line.split()),
        ):
            if sentence:
                rows.extend(
                    textwrap.wrap(
                        sentence, 110, break_long_words=False, break_on_hyphens=False
                    )
                )
    if not rows or len(rows) > 125 or any(len(row) > 160 for row in rows):
        raise Problem(
            "Разбейте текст на короткие фразы, до 125 сцен / Use shorter phrases, up to 125 scenes"
        )
    return rows


def terms(text):
    return {w for w in re.findall(r"[^\W_]+", text.casefold()) if len(w) > 2}


def board(text, images):
    """Match filenames to terms, then prefer unused takes in selection order."""
    rows = sentences(text)
    names = list(dict.fromkeys(images))
    if not names or len(names) > 1000:
        raise Problem("Выберите от 1 до 1000 кадров / Select 1–1,000 media files")
    tags = [terms(Path(name).stem) for name in names]
    used = [0] * len(names)
    result = []
    for phrase in rows:
        words = terms(phrase)
        i = min(range(len(names)), key=lambda j: (-len(words & tags[j]), used[j], j))
        used[i] += 1
        result.append((phrase, names[i]))
    return result


def build(
    base,
    text,
    images,
    *,
    voice=None,
    portrait=True,
    control=None,
    progress=lambda f: None,
    order=None,
):
    """All inputs local. Only completed narration files are added to the project."""
    root = Path(base).resolve(strict=True)
    names = list(images)
    rows = board(text, names)
    if order is not None:
        if len(order) != len(rows) or any(x not in names for x in order):
            raise Problem("Проверьте раскадровку / Check storyboard")
        rows = [(row[0], x) for row, x in zip(rows, order)]

    def check():
        if control is not None:
            control.check()

    meta = {}
    for _, name in rows:
        check()
        if name not in meta:
            media = ed.local(root, name, VIDEO | STILL)
            meta[name] = (media.suffix.lower() in STILL, ed.media(media)[0])
    if voice:
        from .inference import resolve
        from .speech import speak, token
        from .model_sizes import MODELS

        exe, model = resolve(voice)
        for k in ("Piper RU", "Piper"):
            pair = MODELS[k].files
            if voice[2] == pair[0].sha and token(str(model) + ".json") != pair[1].sha:
                raise Problem("Voice config differs")
        if shutil.disk_usage(root).free < (32 * 2**20 + len(text) * 15000):
            raise Problem("Недостаточно места для озвучки / Low disk space for speech")
    doc = ed.new()
    doc.update(
        width=1080 if portrait else 1920,
        height=1920 if portrait else 1080,
        fps=30,
        normalize=bool(voice),
    )
    # A same-volume staging directory is renamed once, never over existing assets.
    take = "Speech-" + uuid.uuid4().hex
    stage = None
    made = []
    frame = 0
    try:
        if voice:
            stage = Path(tempfile.mkdtemp(prefix=".ms-voice-", dir=root))
        for i, (phrase, name) in enumerate(rows):
            check()
            if voice:
                wav = stage / f"line-{i+1:03d}.wav"
                speak(phrase, wav, exe, model, voice[2])
                made.append((wav, wav.stat()))
                with wave.open(str(wav), "rb") as src:
                    span = src.getnframes() / src.getframerate()
                if not 0.1 <= span <= 120:
                    raise Problem("Проверьте длину озвучки / Check narration duration")
                seconds = span + 0.16
            else:
                seconds = max(1.8, len(phrase) / 13)
            ticks = math.ceil(seconds * 30)
            start = round(frame / 30, 6)
            frame += ticks
            end = round(frame / 30, 6)
            still, available = meta[name]
            doc["clips"].append(
                ed.clip(
                    name,
                    start,
                    end - start,
                    fit="contain",
                    gain=0 if voice else 1,
                    loop=not still and available + 1e-5 < end - start,
                )
            )
            if voice:
                doc["clips"].append(
                    ed.clip(f"{take}/{wav.name}", start, span, track=-2, voice=True)
                )
            doc["cues"].append([start, end, phrase])
            progress((i + 1) / len(rows))
        check()
        ed.validate(doc)
        if voice:
            if (root / take).exists():
                raise FileExistsError(take)
            stage.rename(root / take)
            stage = None
        return doc
    finally:
        if stage and stage.exists() and not stage.is_symlink():
            for f, ident in made:
                if (
                    f.is_file()
                    and not f.is_symlink()
                    and os.path.samestat(ident, f.stat())
                ):
                    f.unlink()
            try:
                stage.rmdir()
            except OSError:
                pass
