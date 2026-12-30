"""Plain subtitle interchange and explicit, opt-in local inference."""

import hashlib, json, subprocess, re, tempfile, os, shutil
from pathlib import Path
from .project import binary, source_options, Problem, number
from .render import publish
from .text_layout import BIDI_CONTROLS, ass_layout


def stamp(s, kind="srt"):
    d = 100 if kind == "ass" else 1000
    a, sub = divmod(round(s * d), d)
    m, sec = divmod(a, 60)
    h, m = divmod(m, 60)
    if kind == "ass":
        return f"{h}:{m:02}:{sec:02}.{sub:02}"
    return f"{h:02}:{m:02}:{sec:02}" + ("," if kind == "srt" else ".") + f"{sub:03}"


def seconds(s):
    a = s.replace(",", ".").split(":")
    return sum(float(v) * 60**i for i, v in enumerate(reversed(a)))


def parse(path):
    path = Path(path)
    if path.stat().st_size > 2000000:
        raise Problem("Caption file exceeds 2 MB")
    s = path.read_text(encoding="utf-8-sig")
    if path.suffix.casefold() == ".ass":
        cues = []
        for l in s.splitlines():
            if l.startswith("Dialogue:"):
                cols = l.split(",", 9)
                cues.append(
                    [
                        seconds(cols[1]),
                        seconds(cols[2]),
                        BIDI_CONTROLS.sub("", re.sub(r"\{[^}]*\}", "", cols[9]))
                        .replace(r"\N", "\n")
                        .replace(r"\n", "\n"),
                    ]
                )
    else:
        cues = [
            [seconds(a), seconds(b), t.strip()]
            for a, b, t in re.findall(
                r"(?m)^([\d:,.]+) --> ([\d:,.]+)[^\n]*\n((?:[^\n]+\n?)+)", s
            )
        ]
    if not cues:
        raise Problem("Expected SRT, WebVTT or ASS cues")
    return cues


def serialize(cues, kind, doc=None):
    if kind in ("srt", "vtt"):
        return ("WEBVTT\n\n" if kind == "vtt" else "") + "".join(
            f"{i}\n{stamp(a,kind)} --> {stamp(b,kind)}\n{t}\n\n"
            for i, (a, b, t) in enumerate(cues, 1)
        )
    if kind != "ass":
        raise Problem("Format")
    from .edit import new, validate

    d = validate(doc or new())
    color = d.get("color", "FFFFFF")
    style = d.get("style")
    w, h = d["width"], d["height"]
    scale = 1080 / min(w, h)
    size = d.get("size", 54)
    lines = [
        f"""[Script Info]
ScriptType: v4.00+
PlayResX: {round(w*scale)}
PlayResY: {round(h*scale)}
ScaledBorderAndShadow: yes
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{d.get('font','Arial')},{size},&H00{color[4:]+color[2:4]+color[:2]},&H00FFEEFF,&H00181014,&HA0101012,-1,0,0,0,100,100,0,0,1,2.6,1, {d.get('align',2)},65,65,{round(.12*h*scale)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""
    ]
    from bisect import bisect_left

    tokens = sorted(d.get("words", []))
    onsets = [w[0] for w in tokens]
    for a, b, t in cues:
        clean = "\n".join(
            " ".join(line.split()) for line in BIDI_CONTROLS.sub("", t).splitlines()
        ).translate(str.maketrans("{}\\", "()／"))
        tags = []
        if style == "karaoke":
            words = clean.split()
            timed = tokens[bisect_left(onsets, a) : bisect_left(onsets, b)]
            times = word_times(words, timed)
            if times and all(a <= x < y <= b + 0.0001 for x, y in times):
                tags = [
                    r"{\kt"
                    + str(round(100 * (x - a)))
                    + r"\kf"
                    + str(max(1, round(100 * (y - x))))
                    + "}"
                    for x, y in times
                ]
        msg = ass_layout(clean, (w * scale - 160) / size, tags)
        if style == "pop":
            msg = r"{\fad(110,120)\fscx90\fscy90\t(0,175,\fscx100\fscy100)}" + msg
        lines.append(f"Dialogue: 0,{stamp(a,kind)},{stamp(b,kind)},Main,,0,0,0,,{msg}")
    return "\n".join(lines) + "\n"


def token(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked(exe, model, expected):
    if (
        not Path(exe).is_file()
        or not Path(exe).is_absolute()
        or Path(exe).suffix.lower() in (".bat", ".cmd")
    ):
        raise Problem("Select a trusted local executable")
    if not expected or token(model) != expected:
        raise Problem("Model SHA-256 mismatch")


def tool(args, folder, data=b""):
    from .inference import offline_env

    p = subprocess.run(
        list(map(str, args)),
        env=dict(offline_env(), PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
        input=data,
        capture_output=True,
        timeout=3600,
        cwd=folder,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if p.returncode:
        raise Problem(p.stderr.decode("utf8", "replace")[-320:] or "Tool failed")


def speak(text, dest, exe, model, expected, speed=1):
    checked(exe, model, expected)
    number(speed, 0.5, 2, "speed")
    if not text.strip() or len(text) > 8000:
        raise Problem("1–8000 characters")
    dest = Path(dest).resolve()
    if dest.suffix.lower() != ".wav":
        raise Problem("WAV required")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "dub.wav"
        tool(
            [exe, "-m", model, "-f", p, "--length_scale", 1 / speed],
            td,
            (text + "\n").encode(),
        )
        if p.stat().st_size < 1000:
            raise Problem("No speech")
        publish(p, dest)


def replace_cues(existing, fresh, start, end):
    """Replace only the selected interval, retaining tails of intersected cues."""
    out = list(fresh)
    for a, b, text in existing:
        if b <= start or a >= end:
            out.append([a, b, text])
        else:
            if a < start:
                out.append([a, start, text])
            if b > end:
                out.append([end, b, text])
    return sorted(out)


def listen(
    path,
    exe,
    model,
    expected,
    language="auto",
    translate=False,
    *,
    start=0,
    span=3600,
    threads=3,
    control=None,
):
    from .inference import invoke

    number(start, 0, 86400, "start")
    number(span, 0.001, 3600, "span")
    if type(threads) != int or not 1 <= threads <= 32:
        raise Problem("Threads")

    def transcribe(args, folder):
        invoke(args, folder, control, 3600)

    checked(exe, model, expected)
    if not re.fullmatch("[a-z]{2}|auto", language):
        raise Problem("Language code")
    with tempfile.TemporaryDirectory() as td:
        transcribe(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-nostdin",
                "-ss",
                str(start),
                *source_options(path),
                "-i",
                path,
                "-vn",
                "-t",
                str(span),
                "-ar",
                "16000",
                "-ac",
                "1",
                "speech.wav",
            ],
            td,
        )
        transcribe(
            [
                exe,
                "-m",
                model,
                "-f",
                "speech.wav",
                "-of",
                "out",
                "-ojf",
                "-t",
                str(threads),
                "-sow",
                "-ml",
                "38",
                "-l",
                language,
            ]
            + (["-tr"] if translate else []),
            td,
        )
        raw = json.loads((Path(td) / "out.json").read_text(encoding="utf8"))
        cues = []
        tokens = []
        for s in raw["transcription"]:
            a, b = s["offsets"]["from"], s["offsets"]["to"]
            t = s["text"].strip()
            if b > a and t:
                cues.append([a / 1000, b / 1000, t])
            if b > a and t:
                tokens.extend(whisper_words(s))
        if not cues:
            raise Problem("No speech detected")
        if not translate:
            cues, tokens = align_silences(Path(td) / "speech.wav", cues, tokens)
        return dict(language=raw["result"]["language"], cues=cues, tokens=tokens)


def whisper_words(segment):
    """Join subwords (including 0 ms prefixes) without inventing timestamps."""
    words = []
    left, right = (segment["offsets"][key] for key in ("from", "to"))
    for v in segment.get("tokens", []):
        text = v.get("text", "")
        if not text or text.startswith("["):
            continue
        if not words or text[0].isspace():
            words.append(["", []])
        words[-1][0] += text
        off = v.get("offsets", {})
        a, b = off.get("from", -1), off.get("to", -1)
        if b > a >= 0 and any(ch.isalnum() for ch in text):
            words[-1][1].append((max(a, left), min(b, right)))
    for text, spans in words:
        if spans and spans[-1][1] > spans[0][0] and text.strip() and len(text) <= 512:
            yield [spans[0][0] / 1000, spans[-1][1] / 1000, text]


def fillers(result):
    return [
        w
        for w in result["tokens"]
        if w[2].casefold().strip(" ,.!?")
        in ("uh", "um", "erm", "ээ", "эм", "значит", "типа")
    ]


def word_times(words, tokens):
    """Use measured offsets only if ASR tokens still match the edited cue."""

    def norm(s):
        return "".join(c for c in s.casefold() if c.isalnum())

    timed = []
    i = 0
    for word in words:
        target = norm(word)
        current = ""
        begin = None
        if not target:
            return []
        while i < len(tokens) and len(current) < len(target):
            a, b, s = tokens[i]
            i += 1
            if not norm(s):
                continue
            if begin is None:
                begin = a
            current += norm(s)
        if current != target:
            return []
        if b <= begin or (timed and begin < timed[-1][1]):
            return []
        timed.append((begin, b))
    return [] if any(norm(t[2]) for t in tokens[i:]) else timed


def align_words(cues, raw, duration):
    """Match existing captions exactly to measured Whisper words, including pauses."""
    if not isinstance(raw, dict) or not cues:
        raise Problem("Word timing mismatch")
    try:
        if isinstance(raw.get("tokens"), list):
            tokens = raw["tokens"]
        else:
            tokens = [
                [w["start"], w["end"], w["word"]]
                for s in raw["segments"]
                for w in s["words"]
            ]
        if len(tokens) > 50000 or any(
            type(a) not in (int, float)
            or type(b) not in (int, float)
            or not isinstance(w, str)
            or not 0 <= a < b <= duration
            for a, b, w in tokens
        ):
            raise Problem("Word timing mismatch")
        words = [word for _, _, text in cues for word in text.split()]
        times = word_times(words, tokens)
    except (ValueError, KeyError, TypeError, IndexError):
        raise Problem("Word timing mismatch") from None
    if not times or len(times) != len(words):
        raise Problem("Word timing mismatch")
    result = []
    i = 0
    for _, _, text in cues:
        end = i + len(text.split())
        if end == i:
            raise Problem("Word timing mismatch")
        result.append([times[i][0], times[end - 1][1], text])
        i = end
    return result, [[a, b, w] for (a, b), w in zip(times, words)]


def time_voice(
    cues, dest, exe, model, expected, speed=1.0, control=None, notify=lambda n: None
):
    """Render a mono 48k dialogue stem, only from approved non-overlapping dialogue."""
    import wave
    from .output import Control
    from .inference import invoke
    from .render import ff
    from .edit import media

    ctl = control or Control()
    if not cues:
        raise Problem("Select captions")
    last = 0
    for a, b, t in cues:
        number(a, last, 14400, "Dialogue overlap")
        number(b, a + 0.2, 14400, "Dialogue end")
        if not t.strip() or len(t) > 480:
            raise Problem("Dialogue length")
        last = b
    dest = Path(dest).resolve()
    if dest.suffix.lower() != ".wav" or dest.exists():
        raise Problem("Choose a new WAV")
    if shutil.disk_usage(dest.parent).free < last * 96000 + 64 * 1024**2:
        raise Problem("Disk space")
    with tempfile.TemporaryDirectory(dir=dest.parent) as raw:
        tmp = Path(raw)
        path = tmp / "stem.wav"
        with wave.open(str(path), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(48000)
            pos = 0

            def silence(count):
                while count > 0:
                    ctl.check()
                    n = min(48000, count)
                    stream.writeframesraw(b"\0\0" * n)
                    count -= n

            for i, (a, b, text) in enumerate(cues):
                ctl.check()
                wav = tmp / f"line{i}.wav"
                pcm = tmp / f"line{i}.pcm"
                speak(text, wav, exe, model, expected, speed)
                k = max(1.0, media(wav)[0] / (b - a) * 1.025)
                if k > 2:
                    raise Problem(f"Extend caption {i+1} or shorten the text")
                invoke(
                    ff()
                    + [
                        "-i",
                        wav,
                        "-af",
                        f"atempo={k:.6f}",
                        "-ar",
                        48000,
                        "-ac",
                        1,
                        "-f",
                        "s16le",
                        pcm,
                    ],
                    tmp,
                    ctl,
                )
                samples = pcm.read_bytes()
                left, right = round(a * 48000), round(b * 48000)
                if len(samples) // 2 > right - left:
                    raise Problem(f"Extend caption {i+1}")
                silence(left - pos)
                stream.writeframesraw(samples)
                pos = left + len(samples) // 2
                notify((i + 1) / len(cues) * 0.99)
            silence(round(last * 48000) - pos)
        ctl.check()
        duration = media(path)[0]
        if abs(duration - last) > 0.001:
            raise Problem("Dialogue duration")
        publish(path, dest)
        return duration


def align_silences(wav, cues, tokens):
    """Correct leading-silence drift using energy anchors, never add missing marks.

    Work conservatively on isolated spoken sentences only. If punctuation and
    acoustic regions disagree, preserve the original ASR result.
    """
    import wave
    import numpy as np

    phrases = []
    current = []
    for cue in cues:
        current.append(cue)
        if re.search(r'[.!?…][»"”)]*$', cue[2].strip()):
            phrases.append(current)
            current = []
    if current or not phrases or not tokens or len(phrases) > 180:
        return cues, tokens
    energy = []
    with wave.open(str(wav), "rb") as stream:
        if stream.getsampwidth() != 2 or stream.getnchannels() != 1:
            return cues, tokens
        n = stream.getframerate() // 100
        while raw := stream.readframes(n * 512):
            pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32)
            if len(pcm) < n:
                break
            energy.append(
                np.sqrt((pcm[: len(pcm) // n * n].reshape(-1, n) ** 2).mean(axis=1))
            )
    if not energy:
        return cues, tokens
    v = np.concatenate(energy)
    threshold = max(55, float(np.percentile(v, 90)) * 0.04)
    active = np.flatnonzero(v > threshold)
    if len(active) < 10:
        return cues, tokens
    edges = np.split(active, np.flatnonzero(np.diff(active) > 55) + 1)
    windows = [(int(x[0]) / 100, (int(x[-1]) + 1) / 100) for x in edges if len(x) >= 28]
    if len(windows) != len(phrases):
        return cues, tokens
    result = []
    aligned = []
    for (x, y), group in zip(windows, phrases):
        a, b = group[0][0], group[-1][1]
        marks = [m for m in tokens if a <= m[0] < b]
        if len(marks) < 2 or abs(a - x) > 5.0 or abs(y - b) > 2.1:
            return cues, tokens
        lo, hi = marks[0][0], marks[-1][1]
        if hi <= lo or not 0.42 <= (y - x) / (hi - lo) <= 1.9:
            return cues, tokens

        def at(t):
            return round(x + (y - x) * max(0, min(1, (t - lo) / (hi - lo))), 5)

        for start, end, text in group:
            if at(end) - at(start) < 0.002:
                return cues, tokens
            result.append([at(start), at(end), text])
        for start, end, text in marks:
            if at(end) > at(start):
                aligned.append([at(start), at(end), text])
    if len(aligned) != len(tokens):
        return cues, tokens
    return result, aligned
