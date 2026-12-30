"""Portable cut lists. A source is an identifier in the open timeline, never a path to open."""

import csv
from fractions import Fraction
import io
from pathlib import Path
import re
import unicodedata
from .edit import Problem, length
from .output import Cancelled


def _seconds(value):
    """Parse literal times exactly. Exponents and digit separators are not timecodes."""
    parts = value.strip().replace(",", ".").split(":")
    if len(parts) not in (1, 2, 3) or any(
        not re.fullmatch(r"[0-9]{1,6}", p) for p in parts[:-1]
    ):
        raise ValueError
    last = parts[-1]
    if len(last) > 40 or not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", last):
        raise ValueError
    s = Fraction(last)
    if len(parts) > 1:
        if s >= 60 or (len(parts) == 3 and int(parts[1]) >= 60):
            raise ValueError
        s += 60 * int(parts[-2])
    if len(parts) == 3:
        s += 3600 * int(parts[0])
    if s > 86400:
        raise ValueError
    return s


def _key(name):
    """Handle Windows separators and case, retaining ambiguity across devices."""
    return unicodedata.normalize("NFC", name.replace("\\", "/")).casefold()


def _match(docs, columns, sources):
    name, v = columns["source"].strip(), columns.get("variant", "").strip()
    if v and (not re.fullmatch("[0-9]+", v) or not 1 <= int(v) <= len(docs)):
        raise ValueError
    ix = [int(v) - 1] if v else range(len(docs))
    if name == "@":
        if len(ix) != 1:
            raise Problem("Укажите вариант / Specify variant")
        return ix[0], None
    matches = sources.get((ix[0] if v else None, _key(name)), [])
    if len(matches) != 1:
        raise Problem("Нет единственного совпадения / Unknown or ambiguous clip")
    return matches[0]


def read_marks(file, docs, control=None):
    """Read bounded UTF-8 data and resolve each interval against the current edit."""
    if control:
        control.check()
    file = Path(file)
    if file.suffix.lower() not in (".csv", ".tsv") or not file.is_file():
        raise Problem("CSV / TSV")
    with file.open("rb") as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000 or b"\0" in raw:
        raise Problem("Ожидается UTF-8 до 4 МБ / Expected UTF-8 up to 4 MB")
    try:
        text = raw.decode("utf-8-sig")
        header = text.partition("\n")[0].partition("\r")[0]
        delim = "\t" if "\t" in header else ";" if ";" in header else ","
        rows = csv.DictReader(
            io.StringIO(text, newline=""), delimiter=delim, strict=True
        )
        names = rows.fieldnames or []
    except (UnicodeDecodeError, csv.Error):
        raise Problem(
            "CSV · 1 · Проверьте заголовок и UTF-8 / Check header and UTF-8"
        ) from None
    required = {"source", "in", "out"}
    if (
        len(names) != len(set(names))
        or not required.issubset(names)
        or set(names) - required - {"variant"}
    ):
        raise Problem("CSV: source,in,out[,variant]")
    sources = {}
    durations = [length(doc) for doc in docs]
    for i, doc in enumerate(docs):
        for clip in doc["clips"]:
            if clip["track"] == 0:
                for key in (None, i):
                    sources.setdefault((key, _key(clip["file"])), []).append((i, clip))
    seen, order = set(), []
    try:
        for record in rows:
            if control:
                control.check()
            if None in record or None in record.values():
                raise ValueError
            idx, clip = _match(docs, record, sources)
            a, b = _seconds(record["in"]), _seconds(record["out"])
            if clip:
                if any(clip.get(k) for k in ("reverse", "freeze", "loop")):
                    raise Problem("Используйте время проекта / Use timeline time")
                start, speed, at, duration = (
                    Fraction(str(clip.get(k, default)))
                    for k, default in (
                        ("start", 0),
                        ("speed", 1),
                        ("at", 0),
                        ("duration", 0),
                    )
                )
                if a < start or b > start + duration * speed + Fraction(1, 1_000_000):
                    raise Problem("За пределами клипа / Outside clip")
                a, b = (at + (t - start) / speed for t in (a, b))
            fps = docs[idx]["fps"]
            key = idx, round(a * fps), round(b * fps)
            end = durations[idx]
            if b > end + 1e-6 or key[1] >= key[2] or key in seen:
                raise Problem(
                    "Повтор или неверные границы / Duplicate or invalid range"
                )
            seen.add(key)
            # Pass frame positions through the decimal export API, never a raw
            # half-frame tie. The final source frame can end before its grid line.
            order.append((idx, key[1] / fps, min(key[2] / fps, end), rows.line_num))
    except Cancelled:
        raise
    except (ValueError, OverflowError, csv.Error) as exc:
        msg = (
            str(exc)
            if isinstance(exc, Problem)
            else "Проверьте значения / Check values"
        )
        raise Problem(f"CSV · {rows.line_num} · {msg}") from None
    if not order:
        raise Problem("Нет отрезков / No ranges")
    return order
