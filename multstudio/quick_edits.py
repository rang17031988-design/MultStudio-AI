"""Atomic clip selection edits and frame-accurate caption placement, without Qt."""

from . import edit
from .project import Problem

# Inspector defaults and ranges. Timing, file paths and track numbers are never
# copied by a group edit. A user must explicitly opt in to each field.
FIELDS = {
    "brightness": (0.0, (-0.7, 0.7)),
    "contrast": (1.0, (0.2, 3)),
    "saturation": (1.0, (0, 3)),
    "warmth": (0.0, (-1, 1)),
    "look": ("neutral", list(edit.LOOKS)),
    "opacity": (1.0, (0, 1)),
    "rotate": (0, [0, 90, 180, 270]),
    "flip": (False, None),
    "crop": (0.0, (0, 0.42)),
    "fit": ("contain", ["contain", "cover"]),
    "sharpen": (False, None),
    "denoise": (False, None),
    "gain": (1.0, (0, 4)),
    "voice": (False, None),
}


def attributes(doc, indices, values):
    """Build a single history entry only if *all* selected clips are eligible."""
    clips = doc["clips"].copy()
    indices = tuple(indices)
    if not values or values.keys() - FIELDS.keys():
        raise Problem("Отметьте нужные свойства|Check the properties to change")
    if not indices or any(
        type(i) is not int or not 0 <= i < len(clips) for i in indices
    ):
        raise Problem("Выберите клипы|Select clips")
    for key, value in values.items():
        default, spec = FIELDS[key]
        if (
            type(value) is not type(default)
            and not (type(default) is float and type(value) is int)
        ) or (isinstance(spec, list) and value not in spec):
            raise Problem("Недопустимое значение|Invalid property value")
    for i in sorted(set(indices)):
        c = clips[i]
        if c["track"] < 0 and values.keys() - {"gain", "voice"}:
            raise Problem(
                f"Клип {i+1} на звуковой дорожке. Выберите только звук|Clip {i+1} is on an audio track. Select audio properties only"
            )
        changes = {k: v for k, v in values.items() if c.get(k, FIELDS[k][0]) != v}
        if (c.get("focus") or c.get("matte")) and changes.keys() & {
            "rotate",
            "flip",
            "crop",
            "fit",
        }:
            raise Problem(
                f"Клип {i+1} со слежением или маской. Исключите его или снимите преобразования|Clip {i+1} has tracking or a mask. Exclude it or uncheck transforms"
            )
        if changes:
            clips[i] = dict(c, **changes)
    return edit.validate(dict(doc, clips=clips))


def visible_frame(seconds, fps):
    """First zero-based video frame reached by the project's ASS timestamp."""
    return (round(seconds * 100) * fps + 99) // 100


def _boundary(frame, fps):
    # ASS quantizes to centiseconds. E.g. 2/30 s rounds to .07 s, which would
    # only appear on frame 3. Use an earlier representable boundary if needed.
    seconds = round(frame / fps, 8)
    if visible_frame(seconds, fps) != frame:
        seconds = (frame * 100 // fps) / 100
    if visible_frame(seconds, fps) != frame:
        raise Problem(
            "Формат ASS не различает этот кадр. Сдвиньте границу на кадр|ASS cannot address this frame. Move the boundary one frame"
        )
    return seconds


def caption(doc, first, frames, *, text="", index=None):
    """Insert a cue or move one cue with all its measured tokens as a unit."""
    fps = doc["fps"]
    stop = round(edit.length(doc) * fps)
    if (
        type(first) is not int
        or type(frames) is not int
        or not 0 <= first < first + frames <= stop
    ):
        raise Problem("Фраза выходит за границы ролика|Caption outside the timeline")
    a, b = _boundary(first, fps), _boundary(first + frames, fps)
    cues = doc.get("cues", [])
    old = None
    if index is None:
        text = text.strip()
        if not text or len(text) > 1500:
            raise Problem("Введите от 1 до 1500 символов|Enter 1 to 1500 characters")
    else:
        if type(index) is not int or not 0 <= index < len(cues):
            raise Problem("Выберите фразу|Choose a caption")
        start, end, text = cues[index]
        old = (start, end)
        # Opening and confirming an imported cue should leave its exact
        # millisecond offsets and original measured word boundaries untouched.
        if (first, first + frames) == (
            visible_frame(start, fps),
            visible_frame(end, fps),
        ):
            return doc
    others = []
    for i, c in enumerate(cues):
        if i == index:
            continue
        # A neighbouring imported SRT cue may end a few milliseconds past
        # our rounded stamp while leaving the exact same video frame free.
        if visible_frame(c[1], fps) == first:
            a = max(a, c[1])
        if visible_frame(c[0], fps) == first + frames:
            b = min(b, c[0])
        if (c[0] < b and a < c[1]) or (old and c[0] < end and start < c[1]):
            raise Problem(f"Пересечение с фразой {i+1}|Overlaps caption {i+1}")
        others.append(c)
    words = []
    moved = False
    for x, y, token in doc.get("words", []):
        if old and start <= x < end:
            if y > end:
                raise Problem(
                    "Метка слова пересекает границу фразы|A word crosses the caption boundary"
                )

            # Preserve the measured pauses proportionally if duration changes.
            def retime(t):
                if t == start:
                    return a
                if t == end:
                    return b
                return round(a + (t - start) * (b - a) / (end - start), 8)

            x1, y1 = retime(x), retime(y)
            if x1 >= b or (y > x and y1 <= x1):
                raise Problem("Увеличьте длительность фразы|Increase caption duration")
            words.append([x1, y1, token])
            moved = True
        elif (x < b and (y > a or x >= a)) or (old and x < start < y):
            raise Problem("Пересечение с чужой меткой слова|Overlaps another word mark")
        else:
            words.append([x, y, token])
    result = dict(doc, cues=sorted(others + [[a, b, text]], key=lambda c: c[0]))
    if moved:
        result["words"] = sorted(words, key=lambda w: w[0])
    return edit.validate(result)
