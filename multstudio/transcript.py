"""Non-destructive, frame-aligned edits on a local transcript and all linked tracks."""

from __future__ import annotations

import copy
import re
from bisect import bisect_left
from . import edit
from .project import Problem, number
from .speech import word_times


def rows(doc):
    """Match complete words only. An unaligned caption remains usable as a phrase."""
    tokens = sorted(doc.get("words", []))
    onsets = [t[0] for t in tokens]
    for a, b, text in sorted(doc.get("cues", [])):
        items = tokens[bisect_left(onsets, a) : bisect_left(onsets, b)]
        words = text.split()
        marks = word_times(words, items)
        yield [a, b, text], (
            [[x, y, w] for w, (x, y) in zip(words, marks)]
            if marks and marks[-1][1] <= b + 1e-5
            else []
        )


def spans(doc, intervals, *, remove=False):
    """Quantize once, merge touching intervals, optionally return complement."""
    fps = doc["fps"]
    stop = round(edit.length(doc) * fps)
    selected = []
    for a, b in sorted(intervals):
        number(a, 0, 86400, "Start")
        number(b, a + 0.00001, 86400, "End")
        left, right = round(a * fps), min(stop, round(b * fps))
        if left >= right:
            continue
        if selected and selected[-1][1] >= left:
            selected[-1] = (selected[-1][0], max(right, selected[-1][1]))
        else:
            selected.append((left, right))
    if not selected:
        raise Problem("Нет выделения / Select a spoken interval")
    if remove:
        selected = [
            (a, b)
            for a, b in zip(
                [0] + [v for u, v in selected], [u for u, v in selected] + [stop]
            )
            if a < b
        ]
    if not selected or len(selected) > 250:
        raise Problem("Select 1–250 non-empty ranges")
    return [(a / fps, b / fps) for a, b in selected]


def _part(c, left, right, base, minimum):
    first = max(c["at"], left)
    stop = min(c["at"] + c["duration"], right)
    if stop - first < minimum:
        return
    offset = max(0, first - c["at"])
    cropped = offset > 1e-6 or stop < c["at"] + c["duration"] - 1e-6
    if cropped and (
        any(
            c.get(k) for k in ("focus", "reverse", "freeze", "loop", "fade", "fade_out")
        )
        or c.get("matte", {}).get("reveal")
        or c.get("transition", "cut") != "cut"
    ):
        raise Problem(
            "Разрежьте до наложения эффектов / Cut before tracking, loops and fades"
        )
    out = dict(c, at=round(base + first - left, 8), duration=round(stop - first, 8))
    if cropped:
        out["start"] = round(c.get("start", 0) + offset * c.get("speed", 1), 8)
        for key in ("x", "y", "scale"):
            if "end_" + key in c:
                v = c.get(key, 1 if key == "scale" else 0.5)
                slope = (c["end_" + key] - v) / c["duration"]
                out[key] = v + slope * offset
                out["end_" + key] = v + slope * (stop - c["at"])
    return out


def _cut_captions(result, data, tokens, half, left, right, total):
    # A speaker label, a punctuation change or CJK segmentation can make an
    # exact match impossible. Keep original acoustic marks across whole cues.
    a = bisect_left(tokens, (left,))
    b = bisect_left(tokens, (right,))
    for _, x, y, token in tokens[a:b]:
        result["words"].append(
            [
                round(total + max(0, x - left), 7),
                round(total + min(right, y) - left, 7),
                token,
            ]
        )
    for (a, b, text), words in data:
        if min(b, right) - max(a, left) < half:
            continue
        if words:
            visible = [(x, y, w) for x, y, w in words if left <= (x + y) / 2 < right]
            if not visible:
                continue
            if len(visible) != len(words):
                a, b, text = (
                    visible[0][0],
                    visible[-1][1],
                    " ".join(w for _, _, w in visible),
                )
        elif left > a + half or right < b - half:
            raise Problem(
                "Нет границ слов. Выберите всю фразу / Select the whole unaligned phrase"
            )
        result["cues"].append(
            [
                round(total + max(0, a - left), 7),
                round(total + min(right, b) - left, 7),
                text,
            ]
        )


def splice(doc, intervals, *, remove=False):
    """Keep (or remove) ranges in source order. Never duplicate a split caption."""
    edit.validate(doc)
    kept = spans(doc, intervals, remove=remove)
    result = dict(doc, clips=[], words=[], cues=[])

    def captions(dst, src):
        tokens = sorted(((x + y) / 2, x, y, t) for x, y, t in src.get("words", []))
        return dst, list(rows(src)), tokens

    layers = [captions(result, doc)]
    if "captions_alt" in doc:
        original = doc["captions_alt"]
        result["captions_alt"] = dict(original, words=[], cues=[])
        layers.append(captions(result["captions_alt"], original))
    total = 0.0
    half = 0.5 / doc["fps"] + 1e-7
    if doc.get("tones"):
        result["tones"] = []
    for left, right in kept:
        for a, b in doc.get("tones", []):
            l, r = max(a, left), min(b, right)
            if round((total + r - left) * 48000) > round((total + l - left) * 48000):
                result["tones"].append(
                    [round(total + l - left, 7), round(total + r - left, 7)]
                )
        for clip in doc["clips"]:
            part = _part(clip, left, right, total, edit.min_clip(doc))
            if part:
                result["clips"].append(part)
                if len(result["clips"]) > 250:
                    raise Problem("Split project (250 clips)")
        for dest, data, tokens in layers:
            _cut_captions(dest, data, tokens, half, left, right, total)
        total += right - left
    if not result["clips"]:
        raise Problem("Empty timeline")
    return edit.validate(result)


def signal(doc, intervals):
    """Cover selected times on the mixed soundtrack without changing duration."""
    limit = edit.length(doc)
    pairs = list(doc.get("tones", [])) + list(intervals)
    merged = []
    for a, b in sorted((a, b) for a, b in pairs):
        number(a, 0, limit, "Tone")
        number(b, a + 0.001, limit + 1e-6, "Tone")
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    if not merged:
        raise Problem("Выберите слова / Select words")
    return edit.validate(dict(doc, tones=merged))


def correct_speaker(doc, before, after):
    """Edit a speaker tag, never dialogue or unlabelled text."""
    before, after = before.strip(), after.strip()
    if (
        not before
        or before == after
        or not _LABEL.fullmatch(after + ":")
        or not after[0].isalpha()
        or "\n" in after
        or "\r" in after
    ):
        raise Problem("Проверьте новое имя / Check speaker name")
    result = copy.deepcopy(doc)
    count = 0
    tokens = sorted(result.get("words", []))
    onsets = [token[0] for token in tokens]
    for cue in result["cues"]:
        match = _LABEL.match(cue[2])
        if match:
            name = match[0].partition(":")[0].lstrip("—–- ").strip()
            if name == before:
                # Touch only timed tokens that form a complete leading speaker label.
                # A transcript may time just the spoken words, without any label.
                first, last = bisect_left(onsets, cue[0]), bisect_left(onsets, cue[1])
                labels = tokens[first:last]
                if labels and word_times(cue[2].split(), labels):
                    label_words = before.split()
                    marks = word_times(label_words, labels[: len(label_words)])
                    if (
                        not marks
                        or len(label_words) != len(after.split())
                        or any(a not in tick[2] for a, tick in zip(label_words, labels))
                    ):
                        raise Problem(
                            "Переименуйте размеченные слова по одному / Rename timed words individually"
                        )
                    for tick, a, b in zip(labels, label_words, after.split()):
                        tick[2] = tick[2].replace(a, b, 1)
                cue[2] = cue[2].replace(before, after, 1)
                count += 1
    if not count:
        raise Problem("Имя не найдено / No matching speaker")
    return edit.validate(result), count


def tighten(doc, minimum=0.65, retain=0.28):
    """Remove only uncaptioned gaps between speech segments, leaving handles."""
    number(minimum, 0.2, 30, "Minimum gap")
    number(retain, 0.04, minimum - 0.01, "Gap retained")
    edges = sorted(doc.get("cues", []))
    cuts = []
    end = None
    for a, b, _ in edges:
        if end is not None and a - end >= minimum:
            cuts.append([end + retain / 2, a - retain / 2])
        end = max(b, end or 0)
    if not cuts:
        raise Problem("Нет длинных пауз между репликами / No eligible caption gaps")
    return splice(doc, cuts, remove=True)


_END = re.compile(r'[.!?…][»"”)]*$')
_QUESTION = re.compile(r'\?[!?.…]*[»"”)]*$')
_LABEL = re.compile(
    r"^(?:[—–-]\s*)?(?:(?:[A-ZА-ЯЁ][\w-]{0,20}\s*){1,2}|"
    r"(?i:speaker|host|guest|interviewer|ведущий|гость|спикер)\s*\d*|[А-ЯA-Z])\s*:\s*"
)
_SHIFT = re.compile(
    r"^(?:теперь о|следующ(?:ая тема|ий вопрос)|перейд[её]м к|поговорим о|"
    r"next (?:topic|question)|moving on|let['’]s (?:move|talk)|now about)\b",
    re.I,
)
_LINK = re.compile(
    r"^(?:например|поэтому|потому что|затем|так что|в итоге|во-первых|"
    r"for (?:example|instance)|because|then|that['’]s why|as a result|therefore)\b",
    re.I,
)
_STOP = set(
    "это как что так где почему какие когда если ваш они она его нашей есть для чем "
    "уже еще вот при или тоже чтобы поэтому только можно например очень были было "
    "the and for when how what who why you your not has are was that can this from "
    "with have they their there but then example our about just because also".split()
)


def _body(text):
    return _LABEL.sub("", text.strip()).lstrip("—–- ").strip()


def _normal(text):
    text = re.sub(r"n['’]t\b", " not", text.casefold())
    return " ".join(re.findall(r"\w+", text.replace("ё", "е")))


def _terms(text):
    # Small, deliberately conservative vocabulary. Keep numbers for deduplication.
    words = re.findall(r"\w+", text.casefold().replace("ё", "е"))
    return frozenset(
        w for w in words if (len(w) >= 3 and w not in _STOP) or w.isdecimal()
    )


def sentences(doc, *, boundaries=False):
    """Keep caption boundaries. Reject dangling fragments and cross-talk."""
    cues = sorted(doc.get("cues", []))
    collected = []
    for i, c in enumerate(cues):
        a, b, text = c
        if i and a < cues[i - 1][1] - 0.001:
            raise Problem("Overlapping cues")
        if collected and _LABEL.match(text.strip()):
            # A change of speaker is not a continuation of an unfinished caption.
            if boundaries:
                yield collected[0][0], collected[-1][1], None
            collected.clear()
        collected.append(c)
        gap = cues[i + 1][0] - b if i + 1 < len(cues) else 0
        if _END.search(text.strip()) or gap >= 0.8:
            phrase = " ".join(" ".join(r[2].split()) for r in collected).strip()
            trailing = re.search(
                r"[,;:—-]$|…$|\.\.\.$|\b(?:и|но|или|что|как|если|чтобы|потому|и поэтому|and|but|or|if|because|that|to)$",
                phrase,
                re.I,
            )
            if phrase and not trailing:
                yield collected[0][0], b, phrase
            elif boundaries:
                yield collected[0][0], b, None
            collected.clear()


def _groups(doc, seconds):
    """Group linked statements without appending the next interview question."""
    group = []
    topic, quoted = set(), set()
    for a, b, phrase in sentences(doc, boundaries=True):
        if phrase is None:
            if group and not group[-1][3]:
                yield group
            group, topic, quoted = [], set(), set()
            continue
        body = _body(phrase)
        key = _normal(body)
        terms = _terms(body)
        question = bool(_QUESTION.search(body))
        continuation = bool(_LINK.match(body))
        if group:
            answering = group[-1][3]
            gap = a - group[-1][1]
            change = (
                question
                or key in quoted
                or _SHIFT.match(body)
                or gap > (2.5 if answering else 1.4)
            )
            if not answering and not continuation:
                change = change or bool(_LABEL.match(phrase))
                if not topic.intersection(terms):
                    change = change or gap >= 0.8 or min(len(topic), len(terms)) >= 3
            if change or b - group[0][0] > seconds:
                if not answering:
                    yield group
                group, topic, quoted = [], set(), set()
                if answering and not change:
                    # An answer on its own may depend on the missing question.
                    continue
        if b - a <= seconds and b > a:
            group.append((a, b, phrase, question, terms, continuation))
            topic.update(terms)
            quoted.add(key)
    if group and not group[-1][3]:
        yield group


def _title(text):
    sentence = re.split(r"(?<=[.!?])\s", _body(text), maxsplit=1)[0]
    if len(sentence) <= 80:
        return sentence
    words = sentence[:80].rsplit(" ", 1)[0]
    return (words if len(words) < 80 else sentence[:79]).rstrip(".,:;") + "…"


def suggest(doc, seconds=25, maximum=10):
    """Rank the whole transcript, then return distinct excerpts in timeline order."""
    number(seconds, 1, 180, "Duration")
    number(maximum, 1, 20, "Count")
    candidates = []
    for group in _groups(doc, seconds):
        begin, end = group[0][0], group[-1][1]
        text = " ".join(row[2] for row in group)
        body = " ".join(_body(row[2]) for row in group)
        label = _normal(body)
        if not label or round(begin * doc.get("fps", 30)) == round(
            end * doc.get("fps", 30)
        ):
            continue
        terms = frozenset().union(*(row[4] for row in group))
        russian = bool(re.search("[а-я]", label))
        qa = group[0][3]
        example = any(row[5] for row in group)
        number_detail = any(w.isdecimal() for w in terms)
        if qa:
            reason = "ответ" if russian else "Q&A"
        elif example:
            reason = "связь" if russian else "link"
        elif number_detail:
            reason = "цифры" if russian else "data"
        else:
            reason = "тема" if russian else "topic"
        # A long introduction should not outrank a concise, supported answer.
        score = 3 * qa + 1.5 * example + number_detail
        score += min(12, len(terms)) / 6 + (end - begin) / seconds
        polarity = bool(
            set(label.split()) & {"не", "нет", "без", "not", "no", "never", "without"}
        )
        detail = (polarity, tuple(re.findall(r"\d+", label)))
        item = dict(
            start=begin,
            end=end,
            text=text,
            reason=f"{len(group)} · {end-begin:.1f} · {reason}",
            title=_title(group[0][2]),
        )
        candidates.append((score, item, label, terms, detail))
    chosen = []
    for _, item, label, terms, detail in sorted(candidates, key=lambda x: -x[0]):
        if any(
            old == label
            or (
                detail == prior_detail
                and min(len(terms), len(prior)) >= 4
                and len(terms & prior) >= 0.8 * len(terms | prior)
            )
            for _, old, prior, prior_detail in chosen
        ):
            continue
        chosen.append((item, label, terms, detail))
        if len(chosen) >= maximum:
            break
    return sorted((entry[0] for entry in chosen), key=lambda x: x["start"])


def vertical(doc, item, title=""):
    """Produce a portrait timeline with an optional heading on the first clip."""
    d = splice(doc, [(item["start"], item["end"])])
    d.update(width=1080, height=1920, align=2)
    for c in d["clips"]:
        if c["track"] >= 0:
            c["fit"] = "cover"
    if title.strip() and all(
        _normal(_body(t)) != _normal(_body(title)) for a, b, t in d["cues"]
    ):
        # Keep a reusable title on the first clip. It appears before speech in exports
        # only when an opening gap exists; otherwise libass stacks the two cues.
        target = next((c for c in d["clips"] if c["track"] >= 0), None)
        if target is not None:
            if target.get("title"):
                raise Problem("Clear existing title first")
            target["title"] = title.strip()[:90]
    return edit.validate(d)
