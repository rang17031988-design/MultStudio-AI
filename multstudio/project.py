"""Validated timelines use frame counts throughout. Inputs remain read-only."""
from dataclasses import dataclass
from collections import OrderedDict
from threading import Lock
import json
import math
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess

FPS = 30
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
STILL = {".jpg", ".jpeg", ".png", ".webp"}
SOUND = {".wav", ".m4a", ".mp3", ".flac", ".ogg", ".aac"}
MODES = ("portrait", "landscape", "both")
EFFECTS = ("cut", "fade", "wipeleft", "slideleft", "circleopen")
ENGINES = ("cpu", "auto", "nvenc", "qsv", "amf", "videotoolbox")
DEMUX = "mov,matroska,webm,avi,wav,mp3,flac,ogg,aac,png_pipe,jpeg_pipe,webp_pipe,image2"


class Problem(ValueError):
    """Project or media unsuitable for this operation."""


def binary(name):
    exe = name + (".exe" if os.name == "nt" else "")
    paths = [p for p in os.get_exec_path() if p and Path(p).is_absolute()]
    for p in paths:
        f = Path(p) / exe
        if f.is_file() and os.access(f, os.X_OK):
            return str(f)
    raise Problem(f"Missing {exe} on PATH. See docs/INSTALL.md")


def run(args, cwd=None, timeout=None):
    try:
        p = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Problem(f"{Path(args[0]).name} could not finish: {type(exc).__name__}") from exc
    if p.returncode:
        raise Problem(p.stderr.decode("utf-8", "replace").strip()[-1000:] or "Codec error")
    return p.stdout.decode("utf-8", "replace")


def source_options(path):
    args = ["-protocol_whitelist", "file", "-format_whitelist", DEMUX]
    if path.suffix.lower() in STILL:
        args += ["-f", "image2", "-pattern_type", "none"]
    return args


def _identity(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


_SOURCE_CACHE = OrderedDict()
_SOURCE_LOCK = Lock()


def probe(path, *, refresh=False):
    """Reuse small input analyses across project formats, never cache verification."""
    path = Path(path).resolve()
    if refresh:
        return json.loads(_probe_json(path))
    identity = _identity(path)
    key = path, identity
    with _SOURCE_LOCK:
        raw = _SOURCE_CACHE.get(key)
        if raw is not None:
            _SOURCE_CACHE.move_to_end(key)
    if raw is not None:
        return json.loads(raw)
    raw = _probe_json(path)
    if _identity(path) != identity:
        raise Problem("Source changed during analysis")
    result = json.loads(raw)
    if len(raw) <= 65536:
        with _SOURCE_LOCK:
            _SOURCE_CACHE[key] = raw
            if len(_SOURCE_CACHE) > 64:
                _SOURCE_CACHE.popitem(last=False)
    return result


def _probe_json(path):
    data = run([binary("ffprobe"), "-v", "error", *source_options(path),
                "-show_entries", "stream=codec_type,width,height,duration,nb_frames,pix_fmt,codec_name,avg_frame_rate,r_frame_rate,sample_rate,channels,sample_aspect_ratio,start_time:"
                "format=duration", "-of", "json", str(path.resolve())], timeout=30)
    return data


def number(n, lo, hi, label):
    if type(n) not in (int, float) or not lo <= n <= hi or not math.isfinite(n):
        raise Problem(f"{label} must be a number in [{lo}, {hi}]")
    return n


def check_keys(obj, keys):
    if not isinstance(obj, dict):
        raise Problem("Expected a JSON object")
    extra = obj.keys() - set(keys.split())
    if extra:
        raise Problem("Unknown fields: " + ", ".join(sorted(extra)))


def reserved_component(part):
    """Apply Windows device name rules even when a project is inspected elsewhere."""
    check = getattr(ntpath, "isreserved", None)
    if check is not None:
        return check(part)
    return PureWindowsPath(part).is_reserved()


def local(root, name, types):
    if not isinstance(name, str) or not name or any(ord(c) < 32 for c in name):
        raise Problem("A local filename is required")
    parts = name.replace("\\", "/").split("/")
    if any(p in ("", ".", "..") or ":" in p or p.endswith((" ", "."))
           or reserved_component(p) for p in parts):
        raise Problem("Use relative files inside the project folder")
    f = root.joinpath(*parts).resolve()
    if not f.is_relative_to(root) or not f.is_file() or f.suffix.lower() not in types:
        raise Problem(f"Missing or unsupported local input: {Path(name).name}")
    return f


@dataclass(frozen=True)
class Shot:
    file: Path
    start: int
    length: int
    sound: bool
    gain: float
    caption: str
    x: float
    y: float


@dataclass(frozen=True)
class Timeline:
    shots: tuple
    mode: str
    size: int
    fit: str
    effect: str
    overlap: int
    music: Path | None
    bed: float
    srt: Path | None
    normalize: bool

    @property
    def frames(self):
        return sum(s.length for s in self.shots) - self.overlap * (len(self.shots) - 1)

    def dimensions(self):
        a, b = self.size, self.size * 16 // 9
        return {k: v for k, v in {"portrait": (a, b), "landscape": (b, a)}.items()
                if self.mode in ("both", k)}


def project(root, doc):
    root = Path(root).resolve()
    check_keys(doc, "version mode size fit transition overlap music music_gain srt normalize scenes")
    if type(doc.get("version")) is not int or doc["version"] != 1:
        raise Problem("Expected project version 1")
    mode, size = doc.get("mode", "portrait"), doc.get("size", 1080)
    fit, effect = doc.get("fit", "contain"), doc.get("transition", "cut")
    if mode not in MODES or type(size) is not int or size not in (360, 540, 720, 1080):
        raise Problem("Invalid mode or size")
    if fit not in ("contain", "cover") or effect not in EFFECTS:
        raise Problem("Unknown fit or transition")
    duration = number(doc.get("overlap", 0 if effect == "cut" else .4), 0, 3, "overlap")
    overlap = round(duration * FPS)
    if (effect == "cut") != (overlap == 0):
        raise Problem("Cuts need zero overlap. Transitions need at least one frame")
    normalize = doc.get("normalize", True)
    if not isinstance(normalize, bool):
        raise Problem("normalize must be true or false")
    scenes = doc.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 24:
        raise Problem("Select 1–24 scenes")
    shots, known = [], {}
    for i, row in enumerate(scenes):
        check_keys(row, "file start duration gain caption x y")
        path = local(root, row.get("file"), VIDEO | STILL)
        if path not in known:
            known[path] = probe(path)
        info = known[path]
        streams = info.get("streams", [])
        video = next((s for s in streams if s["codec_type"] == "video"), None)
        if not video or not video.get("width"):
            raise Problem(f"Scene {i+1}: missing picture")
        static = path.suffix.lower() in STILL
        start = round(FPS * number(row.get("start", 0), 0, 86400, "start"))
        if static and start:
            raise Problem("Still images must start at zero")
        try:
            available = float(video.get("duration") or info["format"].get("duration", 0))
        except (TypeError, ValueError):
            available = 0
        default = 3 if static else available - start/FPS
        length = round(FPS * number(row.get("duration", default), .1, 3600, "duration"))
        if not static and available > 0 and start + length > round(available * FPS) + 1:
            raise Problem(f"Scene {i+1}: trim exceeds source duration")
        joins = int(i > 0) + int(i < len(scenes)-1)
        if length <= overlap * joins:
            raise Problem(f"Scene {i+1}: shorten the transition or lengthen the shot")
        caption = row.get("caption", "")
        if not isinstance(caption, str) or len(caption) > 180:
            raise Problem("Caption must be text of at most 180 characters")
        sound = not static and any(s["codec_type"] == "audio" for s in streams)
        shots.append(Shot(path, start, length, sound, number(row.get("gain", 1), 0, 3, "gain"),
                          caption, number(row.get("x", .5), 0, 1, "x"),
                          number(row.get("y", .5), 0, 1, "y")))
    music = local(root, doc["music"], SOUND) if doc.get("music") is not None else None
    if music and not any(s["codec_type"] == "audio" for s in probe(music).get("streams", [])):
        raise Problem("Music must contain audio")
    srt = local(root, doc["srt"], {".srt"}) if doc.get("srt") is not None else None
    if srt and any(s.caption for s in shots):
        raise Problem("Use either SRT or scene captions")
    return Timeline(tuple(shots), mode, size, fit, effect, overlap, music,
                    number(doc.get("music_gain", .17), 0, 2, "music_gain"), srt, normalize)


def read(path):
    path = Path(path)
    if path.stat().st_size > 256000:
        raise Problem("Project exceeds 256 KB")
    return project(path.parent, json.loads(path.read_text(encoding="utf-8-sig")))


def natural(path):
    return [int(s) if s.isdigit() else s.casefold() for s in re.split(r"(\d+)", path.name)]


def album(folder):
    files = sorted((p for p in Path(folder).iterdir() if p.is_file()
                    and p.suffix.lower() in VIDEO | STILL), key=natural)
    return {"version": 1, "scenes": [{"file": p.name} for p in files]}
