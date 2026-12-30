"""Non-destructive v2 editing. Coordinates are seconds and normalized anchor points."""

from pathlib import Path
import hashlib
import copy, json, os, tempfile, math, uuid, re
from .project import (
    VIDEO,
    STILL,
    SOUND,
    local,
    Problem,
    number,
    probe,
    project,
    FPS,
    check_keys,
)

MEDIA = VIDEO | STILL | SOUND
TRANSITIONS = (
    "cut",
    "fade",
    "black",
    "white",
    "slideleft",
    "slideright",
    "wipeleft",
    "circleopen",
    "zoom",
    "blur",
)
LOOKS = ("neutral", "warm", "cool", "mono", "cinema", "restore", "auto")


def new():
    return dict(
        version=2,
        width=1280,
        height=720,
        fps=30,
        clips=[],
        cues=[],
        normalize=False,
        duck=False,
        style="clean",
        font="Arial",
        color="FFFFFF",
        size=54,
        align=2,
    )


def length(d):
    return max((c["at"] + c["duration"] for c in d["clips"]), default=0)


def min_clip(doc):
    # Legacy timelines allowed 33 ms at all frame rates. One complete frame
    # can be shorter. Accommodate the precision used by clip() and JSON.
    return min(0.033, 1 / doc["fps"] - 0.000001)


def clip(file, at=0, duration=3, track=0, **more):
    return dict(
        file=file, at=round(at, 6), duration=round(duration, 6), track=track, **more
    )


from functools import lru_cache


@lru_cache(maxsize=256)
def _inspect(path, identity):
    info = probe(path)
    return _media(path, info), info


def inspect_source(path):
    path = Path(path).resolve()
    st = path.stat()
    return _inspect(path, (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))


def media(path):
    return inspect_source(path)[0]


def _media(path, info):
    streams = info.get("streams", [])
    v = next((x for x in streams if x["codec_type"] == "video"), {})
    a = any(x["codec_type"] == "audio" for x in streams)
    still = path.suffix.lower() in STILL
    if path.suffix.lower() in SOUND:
        if not a:
            raise Problem("No audio")
    elif not v.get("width"):
        raise Problem("No picture")
    duration = (
        3 if still else float(v.get("duration") or info["format"].get("duration", 0))
    )
    number(duration, 0.01, 86400, "duration")
    return (
        duration,
        bool(v) and path.suffix.lower() not in SOUND,
        a,
        v.get("width"),
        v.get("height"),
    )


def from_v1(base, raw):
    plan = project(base, raw)
    doc = new()
    fmt, dims = next(iter(plan.dimensions().items()))
    doc.update(width=dims[0], height=dims[1], normalize=plan.normalize)
    at = 0
    for i, s in enumerate(plan.shots):
        doc["clips"].append(
            clip(
                s.file.relative_to(base).as_posix(),
                at / FPS,
                s.length / FPS,
                start=s.start / FPS,
                gain=s.gain,
                fit=plan.fit,
                x=s.x,
                y=s.y,
                title=s.caption,
                transition=plan.effect if i else "cut",
                fade=plan.overlap / FPS if i else 0,
            )
        )
        at += s.length - plan.overlap
    if plan.music:
        doc["clips"].append(
            clip(
                plan.music.relative_to(base).as_posix(),
                0,
                plan.frames / FPS,
                -1,
                loop=True,
                gain=plan.bed,
            )
        )
    if plan.srt:
        from .speech import parse

        doc["cues"] = parse(plan.srt)
    return doc


def validate(doc):
    check_keys(
        doc,
        "version width height fps clips cues words tones normalize duck style font color size align captions_alt",
    )
    if doc.get("version") != 2:
        raise Problem("Unsupported timeline version")
    for k, lo, hi in [("width", 64, 4096), ("height", 64, 4096), ("fps", 1, 120)]:
        if (
            type(doc.get(k)) != int
            or not lo <= doc[k] <= hi
            or (k != "fps" and doc[k] % 2)
        ):
            raise Problem(k)
    if doc["width"] * doc["height"] > 8912896:
        raise Problem("Frame exceeds 4K")
    if not isinstance(doc.get("clips"), list) or len(doc["clips"]) > 250:
        raise Problem("Use 0–250 clips")
    for c in doc["clips"]:
        check_keys(
            c,
            "file at duration track start gain fit x y title transition fade speed reverse flip rotate scale end_scale opacity end_x end_y freeze loop look brightness contrast saturation warmth denoise sharpen flicker stabilize voice fade_out interpolate crop background lut focus soft_start soft_end matte",
        )
        if not isinstance(c.get("file"), str) or not c["file"]:
            raise Problem("Filename required")
        for k, lo, hi, d in [
            ("at", 0, 14400, None),
            ("duration", min_clip(doc), 14400, None),
            ("track", -8, 7, None),
            ("start", 0, 86400, 0),
            ("speed", 0.25, 4, 1),
            ("gain", 0, 4, 1),
            ("scale", 0.05, 3, 1),
            ("end_scale", 0.05, 3, 1),
            ("opacity", 0, 1, 1),
            ("fade", 0, 10, 0),
            ("fade_out", 0, 10, 0),
            ("brightness", -0.7, 0.7, 0),
            ("saturation", 0, 3, 1),
            ("contrast", 0.2, 3, 1),
            ("warmth", -1, 1, 0),
            ("crop", 0, 0.42, 0),
        ] + [(s, 0, 1, 0.5) for s in ("x", "y", "end_x", "end_y")]:
            number(c.get(k, d), lo, hi, k)
        if (
            type(c.get("track")) != int
            or c.get("fit", "contain") not in ("contain", "cover")
            or c.get("transition", "cut") not in TRANSITIONS
            or c.get("look", "neutral") not in LOOKS
        ):
            raise Problem("Invalid clip settings")
        if (
            c.get("rotate", 0) not in [0, 90, 180, 270]
            or not isinstance(c.get("title", ""), str)
            or len(c.get("title", "")) > 420
        ):
            raise Problem("Invalid rotation or caption")
        if (c.get("reverse") or c.get("freeze")) and c["duration"] * c.get(
            "speed", 1
        ) > 15:
            raise Problem("Split reverse or freeze segments to 15 seconds or less")
        if "matte" in c:
            from .brush_map import validate as validate_matte

            validate_matte(c["matte"])
            if c["track"] < 0:
                raise Problem("Use a video clip for a matte")
        if "focus" in c:
            points = c["focus"]
            if not isinstance(points, list) or not 2 <= len(points) <= 48:
                raise Problem("Focus path")
            before = -1
            for point in points:
                if not isinstance(point, list) or len(point) != 3:
                    raise Problem("Focus key")
                for v in point:
                    number(v, 0, 1, "Focus")
                if point[0] - before < 1e-6:
                    raise Problem("Focus order")
                before = point[0]
            if points[0][0] != 0 or points[-1][0] != 1:
                raise Problem("Focus endpoints")
        if "lut" in c and (
            not isinstance(c["lut"], str) or not c["lut"].lower().endswith(".cube")
        ):
            raise Problem("Expected .cube")
        if c.get("background", "solid") not in ["solid", "blur", "green"]:
            raise Problem("Background")
        for k in (
            "reverse",
            "flip",
            "freeze",
            "loop",
            "denoise",
            "sharpen",
            "flicker",
            "stabilize",
            "voice",
            "interpolate",
            "soft_start",
            "soft_end",
        ):
            if k in c and type(c[k]) != bool:
                raise Problem(k)
    for k in ("duck", "normalize"):
        if type(doc.get(k, False)) != bool:
            raise Problem(k)
    if not re.fullmatch(
        "[a-zA-Zа-яА-ЯёЁ0-9 _-]{1,60}", doc.get("font", "Arial")
    ) or not re.fullmatch("[a-fA-F0-9]{6}", doc.get("color", "FFFFFF")):
        raise Problem("Font or colour")
    if doc.get("style", "clean") not in ("clean", "pop", "karaoke") or doc.get(
        "align", 2
    ) not in (2, 5, 8):
        raise Problem("Caption style")
    number(doc.get("size", 54), 12, 145, "size")
    tones = doc.get("tones", [])
    if not isinstance(tones, list) or len(tones) > 50000:
        raise Problem("Tone markers")
    last = 0
    stop = length(doc) + 1e-6
    for span in tones:
        if not isinstance(span, list) or len(span) != 2:
            raise Problem("Tone interval")
        number(span[0], last, stop, "Tone start")
        number(span[1], span[0], stop, "Tone end")
        if round(span[1] * 48000) <= round(span[0] * 48000):
            raise Problem("Tone shorter than one sample")
        last = span[1]
    _validate_captions(doc)
    if "captions_alt" in doc:
        from .caption_layers import validate as validate_track

        validate_track(doc["captions_alt"])
        _validate_captions(doc["captions_alt"])
    if length(doc) > 14400:
        raise Problem("Project exceeds four hours")
    return doc


def _validate_captions(doc):
    if not isinstance(doc.get("cues", []), list) or len(doc.get("cues", [])) > 10000:
        raise Problem("Cue count")
    for a, b, t in doc.get("cues", []):
        number(a, 0, 86400, "cue")
        number(b, a + 0.001, 86400, "cue")
        if not isinstance(t, str) or len(t) > 1500:
            raise Problem("Caption length")
    if not isinstance(doc.get("words", []), list) or len(doc.get("words", [])) > 50000:
        raise Problem("Word count")
    for a, b, w in doc.get("words", []):
        number(a, 0, 86400, "word")
        number(b, a, 86400, "word")
        if not isinstance(w, str) or len(w) > 512:
            raise Problem("Word token")


def revision(path):
    """Bounded content fingerprint, independent of clock and timestamp resolution."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise Problem("Project changed on disk")
    with path.open("rb") as stream:
        raw = stream.read(4_000_001)
    if len(raw) > 4_000_000:
        raise Problem("Oversized document")
    return hashlib.sha256(raw).digest()


def check_revision(path, expected):
    if expected is not None and revision(path) != expected:
        raise Problem("Project changed on disk")


def read_bundle(path):
    path = Path(path).resolve()
    if path.stat().st_size > 4_000_000:
        raise Problem("Oversized document")
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise Problem("Expected an object")
    if raw.get("version") == 1:
        primary = validate(from_v1(path.parent, raw))
        extra = []
        if raw.get("mode") == "both":
            extra = [validate(from_v1(path.parent, dict(raw, mode="landscape")))]
        return primary, extra, True
    other = raw.pop("variants", [])
    return validate(raw), validate_alternates(other), False


def validate_alternates(other):
    if not isinstance(other, list):
        raise Problem("Expected a list of variants")
    return [validate(d) for d in other]


def read_doc(path):
    return read_bundle(path)[0]


def atomic(path, data, *, compact=False, expected=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", newline="\n", encoding="utf8", dir=path.parent, delete=False
        ) as f:
            name = f.name
            json.dump(
                data,
                f,
                ensure_ascii=False,
                indent=None if compact else 2,
                allow_nan=False,
                separators=(",", ":") if compact else None,
            )
            f.flush()
            os.fsync(f.fileno())
        check_revision(path, expected)
        os.replace(name, path)
        name = None
    finally:
        if name:
            Path(name).unlink(missing_ok=True)


def checkpoint(file, base, doc, others):
    """Keep the one previous valid edit if a write fails or the current file is truncated."""
    previous = file.with_name("recovery.previous.json")
    data = dict(doc=doc, folder=str(base), variants=others)
    if (
        len(
            json.dumps(
                data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf8")
        )
        > 16_000_000
    ):
        raise Problem(
            "Recovery file exceeds 16 MB. Save smaller projects or split variants."
        )
    backup = data
    if file.exists() and not file.is_symlink() and file.stat().st_size <= 16000000:
        try:
            old = restore(file)
        except (ValueError, TypeError, KeyError, OSError):
            pass
        else:
            if old[0] == Path(base):
                backup = dict(folder=str(old[0]), doc=old[1], variants=old[2])
    atomic(previous, backup, compact=True)
    atomic(file, data, compact=True)


def restore(file):
    if file.stat().st_size > 16000000 or file.is_symlink():
        raise Problem("Invalid recovery file")
    data = json.loads(file.read_text(encoding="utf8"))
    folder = Path(data["folder"])
    if not folder.is_absolute() or str(folder).startswith(("//", chr(92) * 2)):
        raise Problem("Local recovery folder required")
    return folder, validate(data["doc"]), validate_alternates(data.get("variants", []))


def locate(base, doc, limit=5000):
    """Offer unique leaf names inside the root only, never silently remap."""
    missing = set()
    for c in doc["clips"]:
        try:
            local(base, c["file"], MEDIA)
        except (ValueError, OSError):
            missing.add(c["file"])
    if not missing:
        return {}
    index = {}
    n = 0
    for folder, dirs, files in os.walk(base, followlinks=False):
        root = Path(folder)
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and not (root / d).is_symlink()
            and not getattr((root / d).lstat(), "st_file_attributes", 0) & 1024
        ]
        n += len(files) + len(dirs)
        if n > limit:
            raise Problem("Search limit exceeded. Relink manually.")
        for name in files:
            if Path(name).suffix.lower() not in MEDIA:
                continue
            path = root / name
            if path.is_symlink():
                continue
            rel = path.relative_to(base).as_posix()
            try:
                local(base, rel, MEDIA)
            except (ValueError, OSError):
                continue
            index.setdefault(name.casefold(), []).append(rel)
    return {
        old: paths[0]
        for old in missing
        if len(paths := index.get(Path(old).name.casefold(), [])) == 1
    }


def save(path, doc, replace=False, variants=None, *, expected=None):
    from .exclusive import writing

    path = Path(path)
    with writing(path):
        return _save(path, doc, replace, variants, expected)


def _save(path, doc, replace, variants, expected):
    if path.suffix.lower() != ".json" or path.is_symlink():
        raise Problem("Use a .json file")
    validate(doc)
    if variants:
        doc = dict(doc, variants=validate_alternates(variants))
    data = json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8")
    if len(data) > 4_000_000:
        raise Problem("Oversized document")
    check_revision(path, expected)
    if path.exists():
        if not replace:
            raise FileExistsError(path)
        old, others, _ = read_bundle(path)
        if others:
            old = dict(old, variants=others)
        backup = path.with_name(path.name + ".backup")
        if backup.exists():
            read_doc(backup)
        atomic(backup, old)
        atomic(path, doc, expected=expected)
    else:
        from .render import publish

        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            file = Path(tmp) / "project.json"
            file.write_bytes(data)
            publish(file, path)
    return hashlib.sha256(data).digest()


class History:
    def __init__(self, doc=None):
        self.doc = doc or new()
        self.past = []
        self.variants = []
        self.future = []

    def set(self, doc, variants=None):
        validate(doc)
        if variants is not None:
            for d in variants:
                validate(d)
        if doc != self.doc or (variants is not None and variants != self.variants):
            self.past = (self.past + [(self.doc, self.variants)])[-80:]
            if variants is not None:
                self.variants = copy.deepcopy(variants)
            self.doc = copy.deepcopy(doc)
            self.future = []

    def undo(self, redo=False):
        p, f = (self.future, self.past) if redo else (self.past, self.future)
        if p:
            f.append((self.doc, self.variants))
            self.doc, self.variants = p.pop()

    def relink(self, mapping):
        documents = copy.deepcopy([self.doc, *self.variants])
        for doc in documents:
            for c in doc["clips"]:
                c["file"] = mapping.get(c["file"], c["file"])
        self.set(documents[0], documents[1:])

    def change(self, i, **kw):
        d = copy.deepcopy(self.doc)
        c = d["clips"][i]
        if c.get("focus") and any(
            k in kw and kw[k] != c.get(k, v)
            for k, v in {
                "duration": 0,
                "start": 0,
                "speed": 1,
                "reverse": False,
                "rotate": 0,
                "flip": False,
                "crop": 0,
            }.items()
        ):
            raise Problem(
                "Сначала снимите слежение / Clear tracking before retiming or transforming"
            )
        d["clips"][i].update(kw)
        self.set(d)

    def split(self, i, t):
        d = copy.deepcopy(self.doc)
        r = d["clips"]
        a = r[i]
        b = a.copy()
        cut = round(t * d["fps"]) / d["fps"] - a["at"]
        if min(cut, a["duration"] - cut) < min_clip(d):
            raise Problem("Place playhead inside the clip")
        if (
            a.get("scale", 1) != a.get("end_scale", a.get("scale", 1))
            or a.get("transition") == "zoom"
        ):
            raise Problem("Split before applying animated zoom")
        for k in ("x", "y"):
            if "end_" + k in a:
                origin = a.get(k, 0.5)
                a["end_" + k] = b[k] = (
                    origin + (a["end_" + k] - origin) * cut / a["duration"]
                )
        if a.get("matte", {}).get("reveal"):
            if cut < a["matte"]["reveal"]:
                raise Problem(
                    "Разрежьте за пределами перехода / Split after the brush reveal"
                )
            b.pop("matte", None)
        if a.get("focus"):
            u = cut / a["duration"]
            pts = a["focus"]
            left, right = next(
                (x, y) for x, y in zip(pts, pts[1:]) if x[0] <= u <= y[0]
            )
            mid = [
                left[j] + (right[j] - left[j]) * (u - left[0]) / (right[0] - left[0])
                for j in (1, 2)
            ]
            a["focus"] = [[t / u, x, y] for t, x, y in pts if t < u - 1e-6] + [
                [1, *mid]
            ]
            b["focus"] = [[0, *mid]] + [
                [(t - u) / (1 - u), x, y] for t, x, y in pts if t > u + 1e-6
            ]
        a["duration"] = cut
        b.update(
            at=a["at"] + cut, duration=b["duration"] - cut, transition="cut", fade=0
        )
        speed = a.get("speed", 1)
        if not a.get("freeze") and Path(a["file"]).suffix.lower() not in STILL:
            if a.get("reverse"):
                a["start"] = a.get("start", 0) + speed * b["duration"]
            else:
                b["start"] = a.get("start", 0) + speed * cut
        a["fade_out"] = 0
        a.pop("soft_end", None)
        b.pop("soft_start", None)
        r.insert(i + 1, b)
        self.set(d)
