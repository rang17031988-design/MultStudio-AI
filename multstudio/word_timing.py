"""Manual word timing for a single cue. Project times are absolute seconds."""

from __future__ import annotations

import math

from . import edit
from .project import Problem
from .speech import word_times


def _cue(doc, index):
    cues = doc.get("cues", [])
    if type(index) is not int or not 0 <= index < len(cues):
        raise Problem("Выберите фразу|Select a caption")
    return cues[index]


def marks(doc, index):
    """Offer measured timings only. Never invent evenly spaced words."""
    a, b, text = _cue(doc, index)
    labels = text.split()
    tokens = sorted(w for w in doc.get("words", []) if a <= w[0] < b)
    intervals = word_times(labels, tokens)
    if not intervals or intervals[-1][1] > b:
        intervals = [(None, None)] * len(labels)
    return [(x, y, label) for label, (x, y) in zip(labels, intervals)]


def correct(doc, index, spans, *, fit=True, karaoke=False):
    """Replace one cue's complete set of timings, preserving text and other tracks."""
    a, b, text = _cue(doc, index)
    labels = text.split()
    if not labels or len(spans) != len(labels):
        raise Problem("Укажите обе границы каждого слова|Mark both ends of each word")
    stop = edit.length(doc)
    words = []
    for row, (label, span) in enumerate(zip(labels, spans), 1):
        if (
            not isinstance(span, (list, tuple))
            or len(span) != 2
            or not all(
                type(v) in (float, int) and 0 <= v <= stop and math.isfinite(v)
                for v in span
            )
        ):
            raise Problem(
                f"Строка {row}. Укажите время в пределах монтажа|Row {row}. Enter times within the timeline"
            )
        x, y = span
        if y - x < 0.01 - 1e-9:
            raise Problem(
                f"Строка {row}. Минимум 0,01 с для караоке|Row {row}. Karaoke requires at least 0.01 s"
            )
        if words and words[-1][1] > x:
            raise Problem(f"Строка {row}. Слова пересекаются|Row {row}. Words overlap")
        words.append([x, y, label])
    if not word_times(labels, words):
        raise Problem(
            "Присоедините отдельные знаки препинания к словам в субтитрах|Attach standalone punctuation to words in the caption"
        )
    left, right = words[0][0], words[-1][1]
    if not fit:
        if left < a or right > b or b > stop:
            raise Problem(
                "Слова вне фразы. Включите подгонку границ|Words outside caption. Enable fit to words"
            )
        left, right = a, b
    for i, (start, end, _) in enumerate(doc["cues"]):
        if i != index and ((a < end and b > start) or (left < end and right > start)):
            raise Problem(
                "Фразы пересекаются. Проверьте соседние субтитры|Captions overlap. Check adjoining captions"
            )
    # Keep unmatched ASR fragments outside this cue, even in silent gaps.
    kept = []
    for w in doc.get("words", []):
        if a <= w[0] < b:
            continue
        if w[0] < right and (w[1] > left or w[0] >= left):
            raise Problem(
                "За границей фразы есть другая метка слова|Another word mark lies across the caption boundary"
            )
        kept.append(w)
    cues = doc["cues"].copy()
    cues[index] = [left, right, text]
    # Applying without a timing change must not collapse original Whisper
    # subword tokens, remove punctuation tokens or reorder an imported file.
    unchanged = (
        left == a and right == b and marks(doc, index) == [tuple(w) for w in words]
    )
    result = (
        doc.copy() if unchanged else dict(doc, cues=cues, words=sorted(kept + words))
    )
    if karaoke:
        result["style"] = "karaoke"
    return edit.validate(result)
