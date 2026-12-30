"""Chronological, frame-budgeted interview excerpts. No ASR or internet access."""

from dataclasses import dataclass
from math import floor

from . import edit, transcript
from .project import Problem, number


@dataclass(frozen=True)
class Quote:
    start: int  # source frame, inclusive
    stop: int  # exclusive
    text: str
    signature: str
    score: int
    begin: float  # Original bounds before frame rounding
    end: float

    @property
    def frames(self):
        return self.stop - self.start


def _check_boundaries(cues):
    # Even a sub-ms overlap can span a centisecond after ASS quantization.
    end = 0
    for start, stop, _ in cues:
        if start < end:
            raise Problem("Перекрытие реплик / Overlapping cues")
        end = stop


def _turns(doc):
    """Treat a pause as elapsed time, not permission to detach an answer."""
    question = None
    turn = []
    for a, b, phrase in transcript.sentences(doc, boundaries=True):
        if not phrase:
            if turn:
                yield turn
            turn = []
            question = None
            continue
        body = transcript._body(phrase)
        line = (a, b, phrase)
        asking = bool(transcript._QUESTION.search(body))
        linked = bool(transcript._LINK.match(body))
        if turn:
            if linked and not asking and a - turn[-1][1] <= 1.4:
                turn.append(line)
                continue
            yield turn
            turn = []
        if asking:
            question = line
        elif question and not transcript._SHIFT.match(body):
            turn = [question, line]
            question = None
        else:
            question = None
            if not linked:
                turn = [line]
    if turn:
        yield turn


def choices(doc):
    """Offer complete turns. Never detach an answer or example from its lead."""
    edit.validate(doc)
    _check_boundaries(sorted(doc.get("cues", [])))
    fps = doc["fps"]
    limit = round(edit.length(doc) * fps)
    items = []
    for turn in _turns(doc):
        begin, end = turn[0][0], turn[-1][1]
        start, stop = round(begin * fps), round(end * fps)
        if stop <= start or stop > limit:
            continue
        text = " ".join(line[2] for line in turn)
        bodies = [transcript._body(line[2]) for line in turn]
        signature = transcript._normal(" ".join(bodies))
        if not signature:
            continue
        terms = transcript._terms(signature)
        score = (
            20 * bool(transcript._QUESTION.search(bodies[0]))
            + 4 * (len(turn) > 1)
            + min(8, len(terms))
        )
        items.append(Quote(start, stop, text, signature, score, begin, end))
    if not items:
        raise Problem(
            "Нужны завершённые реплики на шкале / Add complete timed phrases first"
        )
    return tuple(items)


def _copy_tokens(words, ordered, fps):
    """Shift the original ASR tokens, even if labels or punctuation lack timings."""
    tokens = sorted(words, key=lambda row: row[0])
    offset = cursor = 0
    result = []
    for item in ordered:
        while cursor < len(tokens) and tokens[cursor][0] < item.end:
            a, b, text = tokens[cursor]
            cursor += 1
            if a < item.begin:
                continue
            # The timeline can start or end half a frame inside a caption.
            left, right = item.start / fps, item.stop / fps
            x = min(right, max(left, a))
            y = min(right, max(left, b))
            shift = (offset - item.start) / fps
            result.append([round(x + shift, 7), round(y + shift, 7), text])
        offset += item.frames
    return result


def _indexes(items, indexes):
    ids = set(indexes)
    if any(type(i) is not int or i < 0 or i >= len(items) for i in ids):
        raise Problem("Обновите список реплик / Refresh quotes")
    return ids


def frames(seconds, fps):
    return floor(number(seconds, 1, 14400, "Duration") * fps + 1e-8)


def suggest(items, fps, seconds, required=(), exclude=()):
    """Reserve user choices first. Fill the balance across the entire interview."""
    remaining = frames(seconds, fps)
    chosen = _indexes(items, required)
    excluded = _indexes(items, exclude)
    if chosen & excluded:
        raise Problem("Противоречивый выбор / Conflicting selections")
    remaining -= sum(items[i].frames for i in chosen)
    if remaining < 0:
        raise Problem(
            "Увеличьте лимит или снимите обязательную отметку / Increase the limit or unpin quotes"
        )
    seen = {items[i].signature for i in chosen}
    # Rank Q&A before standalone lines and interleave ten equal time sections.
    sections = [[] for _ in range(10)]
    for i, item in enumerate(items):
        if i not in chosen and i not in excluded:
            segment = item.start * len(sections) // items[-1].stop
            sections[segment].append(i)
    order = []
    for group in sections:
        group.sort(key=lambda i: -items[i].score)
        for depth, i in enumerate(group):
            order.append((items[i].score < 20, depth, -items[i].score, i))
    for *_, i in sorted(order):
        item = items[i]
        if item.signature in seen or item.frames > remaining:
            continue
        chosen.add(i)
        seen.add(item.signature)
        remaining -= item.frames
        if not remaining:
            break
    return tuple(sorted(chosen))


def assemble(doc, items, selected, seconds, required=()):
    """Build a fresh timeline only from the reviewed rows. Leave history to the UI."""
    fps = doc["fps"]
    keep = _indexes(items, selected)
    if not keep or not _indexes(items, required) <= keep:
        raise Problem("Выберите все обязательные реплики / Include all pinned quotes")
    if choices(doc) != items:
        raise Problem("Расшифровка изменилась / Transcript changed")
    ordered = [items[i] for i in sorted(keep)]
    cost = sum(item.frames for item in ordered)
    if cost > frames(seconds, fps):
        raise Problem("Превышен лимит времени / Over time limit")
    result = transcript.splice(
        dict(doc, words=[]), [(item.start / fps, item.stop / fps) for item in ordered]
    )
    _check_boundaries(result["cues"])
    result["words"] = _copy_tokens(doc.get("words", []), ordered, fps)
    output = " ".join(" ".join(text.split()) for a, b, text in result["cues"])
    if (
        output != " ".join(item.text for item in ordered)
        or round(edit.length(result) * fps) != cost
    ):
        raise Problem(
            "Проверьте границы реплик и клипов / Check phrase and clip boundaries"
        )
    return edit.validate(result)
