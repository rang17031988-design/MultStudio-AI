"""ASS display layout in logical text order. No GUI or model dependencies."""

import re
import textwrap
import unicodedata as ud


# Never let pasted directional overrides reach the rendered price or another line.
BIDI_CONTROLS = re.compile(r"[\u061c\u200e\u200f\u202a-\u202e\u2066-\u206f]")
_OPEN = "（［｛〈《「『【〔〖〘〚‘“([{"
_CLOSE = "、。，．：；！？）］｝〉》」』】〕〗〙〛’”!?,.:;)]}ーっゃゅょぁぃぅぇぉッャュョァィゥェォ"


def has_rtl(text):
    return any(ud.bidirectional(ch) in ("R", "AL") for ch in text)


def _rtl_paragraph(line):
    for ch in line:
        kind = ud.bidirectional(ch)
        if kind in ("L", "R", "AL"):
            return kind != "L"
    return False


def _clusters(line):
    """Keep East Asian marks, decomposed syllables and emoji sequences together."""
    start = 0
    for i in range(1, len(line)):
        ch, prev = line[i], line[i - 1]
        if (
            ud.category(ch).startswith("M")
            or ch in "\u200c\u200d\uff9e\uff9f"
            or prev == "\u200d"
            or "\U0001f3fb" <= ch <= "\U0001f3ff"
            or "\U000e0020" <= ch <= "\U000e007f"
            or (
                i == start + 1
                and all("\U0001f1e6" <= c <= "\U0001f1ff" for c in (prev, ch))
            )
            or ("\u1100" <= prev <= "\u115f" and "\u1160" <= ch <= "\u11a7")
            or ("\u1160" <= prev <= "\u11a7" and "\u11a8" <= ch <= "\u11ff")
            or (
                "\uac00" <= prev <= "\ud7a3"
                and (ord(prev) - 0xAC00) % 28 == 0
                and "\u11a8" <= ch <= "\u11ff"
            )
        ):
            continue
        yield start, line[start:i]
        start = i
    if line:
        yield start, line[start:]


def _wide(unit):
    return ud.east_asian_width(unit[0]) in ("W", "F") or "\ufe0f" in unit


def _spans(line, width):
    """Conservative em budget. Prefer spaces and legal CJK punctuation boundaries."""
    units = list(_clusters(line))
    at = 0
    while at < len(units):
        used, cut = 0.0, at
        end = at
        while end < len(units):
            unit = units[end][1]
            wide = _wide(unit)
            if end > at:
                prev = units[end - 1][1]
                if (prev == " " or wide or _wide(prev)) and (
                    unit[0] not in _CLOSE and prev[0] not in _OPEN
                ):
                    cut = end
            used += 1.0 if wide else 0.62
            if end > at and used > width:
                break
            end += 1
        if end < len(units) and cut > at:
            end = cut
        start = units[at][0]
        stop = units[end][0] if end < len(units) else len(line)
        yield start, line[start:stop].rstrip()
        at = end
        while at < len(units) and units[at][1] == " ":
            at += 1


def _rows(line, width, tags):
    chars = max(9, int(width * 1.72))
    spans = list(re.finditer(r"\S+", line)) if tags is not None else []
    if line and any(
        ud.east_asian_width(c) in ("W", "F")
        or ud.category(c).startswith("M")
        or c == "\u200d"
        or "\U0001f1e6" <= c <= "\U0001f1ff"
        for c in line
    ):
        markers = {m.start(): next(tags) for m in spans}
        for start, row in _spans(line, width):
            if markers:
                row = "".join(markers.get(start + j, "") + c for j, c in enumerate(row))
            yield row
    elif spans:
        # Keep the existing word boundaries for Latin and Cyrillic karaoke.
        row, used = [], 0
        for match in spans:
            word = match.group()
            if used and used + 1 + len(word) > chars:
                yield " ".join(row)
                row, used = [], 0
            row.append(next(tags) + word)
            used += len(word) + 1
        yield " ".join(row)
    else:
        yield from textwrap.wrap(line, chars) or [""]


def ass_layout(clean, width, tags=()):
    """Wrap visible graphemes first, then insert only the supplied timing tags."""
    remaining = iter(tags) if tags else None
    result = []
    for line in clean.split("\n"):
        rtl = _rtl_paragraph(line)
        for row in _rows(line, width, remaining):
            # libass defaults to an LTR paragraph. Isolate each logical RTL row.
            result.append("\u2067" + row + "\u2069" if rtl else row)
    return r"\N".join(result)
