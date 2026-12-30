"""Cancellable render to an exclusive target with stream and duration checks."""

import threading, subprocess, shutil, json, os, time, copy
from pathlib import Path
from contextlib import contextmanager
import secrets
import stat
from .render import publish, encoder, CODECS, ff
from .edit import (
    local,
    MEDIA,
    STILL,
    media,
    inspect_source,
    validate,
    Problem,
    length,
    number,
    atomic,
    read_doc,
)
from .project import binary, source_options, run
from .filters import compile_graph

FORMATS = ("mp4", "mov", "webm", "mkv", "gif", "mp3", "wav")
COMPAT = {
    "mp4": ["h264", "h265", "av1"],
    "mov": ["h264", "h265"],
    "webm": ["vp9", "av1"],
    "mkv": ["h264", "h265", "av1", "vp9"],
}
CODEC = {"h264": "libx264", "h265": "libx265", "av1": "libsvtav1", "vp9": "libvpx-vp9"}


@contextmanager
def export_workspace(folder):
    """Fail on access denial instead of retrying random names on Windows."""
    directory = Path(folder) / (".ms-" + secrets.token_hex(16))
    directory.mkdir(mode=0o700)
    original = directory.lstat()
    try:
        yield directory
    finally:
        try:
            now = directory.lstat()
        except FileNotFoundError:
            pass
        else:
            if (
                stat.S_ISDIR(now.st_mode)
                and not (getattr(now, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                and original.st_ino
                and os.path.samestat(original, now)
            ):
                shutil.rmtree(directory)


class Cancelled(Problem):
    pass


class RenderFailure(Problem):
    """Keep only an in-memory position and validated effect IDs for the editor."""

    def __init__(self, reason, doc, seconds):
        super().__init__(reason)
        self.position = None
        self.effects = []
        self._signature = None
        if seconds is None:
            return
        self.position = min(max(0, seconds), max(0, length(doc) - 1 / doc["fps"]))
        self._signature = self.signature(doc)
        for i, c in enumerate(doc["clips"], 1):
            t = self.position - c["at"]
            if not 0 <= t < c["duration"]:
                continue
            fx = [
                key
                for key in (
                    "matte",
                    "lut",
                    "focus",
                    "denoise",
                    "sharpen",
                    "stabilize",
                    "interpolate",
                    "reverse",
                    "flicker",
                )
                if c.get(key)
            ]
            if c.get("look", "neutral") != "neutral":
                fx.append(c["look"])
            if c.get("transition", "cut") != "cut" and t < c.get("fade", 0):
                fx.append(c["transition"])
            if c.get("fade_out", 0) > c["duration"] - t:
                fx.append("fade_out")
            if fx:
                self.effects.append(f"#{i} " + ", ".join(fx))
            if len(self.effects) >= 5:
                break

    @staticmethod
    def signature(doc):
        from hashlib import sha256

        return sha256(
            json.dumps(
                [doc["fps"], doc["clips"]], sort_keys=True, allow_nan=False
            ).encode()
        ).digest()

    def matches(self, doc):
        return self.position is not None and self._signature == self.signature(doc)


class Control:
    def __init__(self):
        self.stopped = threading.Event()
        self._lock = threading.Lock()
        self._workers = {}

    @property
    def child(self):
        with self._lock:
            return self._workers.get(threading.get_ident())

    @child.setter
    def child(self, proc):
        key = threading.get_ident()
        with self._lock:
            if proc is None:
                self._workers.pop(key, None)
            else:
                self._workers[key] = proc
                if self.stopped.is_set():
                    self._stop(proc)

    @staticmethod
    def _stop(proc):
        # The encoder writes to our private temporary file. A stalled stdout
        # reader must unblock even when the encoder no longer reads its stdin.
        try:
            if getattr(proc, "_multstudio_ffmpeg", False):
                proc.kill()
            else:
                proc.terminate()
        except (OSError, ValueError):
            pass

    def cancel(self):
        self.stopped.set()
        with self._lock:
            for proc in self._workers.values():
                self._stop(proc)

    def check(self):
        if self.stopped.is_set():
            raise Cancelled("Cancelled")


def estimate(doc, mbps, fmt="mp4"):
    """Planning estimate; do not use a video bitrate for PCM or animations."""
    seconds = length(doc)
    if fmt == "wav":
        return int(seconds * 48000 * 4) + 128
    if fmt == "mp3":
        return int(seconds * 192000 / 8) + 4096
    if fmt == "gif":
        return int(doc["width"] * doc["height"] * doc["fps"] * seconds * 1.5)
    return int(seconds * (mbps + 0.192) * 125000)


def target_info(path, d, control=None, threads=4):
    control = control or Control()

    def probe_output(args, timeout):
        control.check()
        with subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            stdout=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proc:
            control.child = proc
            try:
                control.check()
                out, err = proc.communicate(timeout=timeout)
                control.check()
                if proc.returncode or err.strip():
                    raise Problem(
                        err.decode("utf8", "replace")[-400:] or "Output decode failed"
                    )
                return out
            finally:
                if proc.poll() is None:
                    proc.kill()
                control.child = None

    meta = json.loads(
        probe_output(
            [
                binary("ffprobe"),
                "-v",
                "error",
                "-threads",
                str(min(threads, 6)),
                "-count_frames",
                "-show_entries",
                "stream=codec_type,width,height,nb_read_frames,duration,codec_name,avg_frame_rate:format=duration",
                "-of",
                "json",
                str(path),
            ],
            timeout=1800,
        )
    )
    audio = path.suffix in (".wav", ".mp3")
    streams = meta["streams"]
    if abs(float(meta["format"]["duration"]) - length(d)) > max(0.16, 1 / d["fps"]):
        raise Problem("Duration mismatch")
    if not audio:
        v = next((s for s in streams if s["codec_type"] == "video"), {})
        if [v.get("width"), v.get("height")] != [d["width"], d["height"]] or abs(
            int(v.get("nb_read_frames", 0)) - round(length(d) * d["fps"])
        ) > 0:
            raise Problem("Video size or frames mismatch")
    if path.suffix != ".gif" and not any(s["codec_type"] == "audio" for s in streams):
        raise Problem("Missing audio")
    for stream in streams:
        if (
            stream.get("codec_type") == "audio"
            and stream.get("duration") not in (None, "N/A")
            and abs(float(stream["duration"]) - length(d)) > max(0.16, 1 / d["fps"])
        ):
            raise Problem("Audio duration mismatch")
    return meta


def remuxable(d, meta, ext, codec):
    # Explicit original-stream mode. Never discard intrinsic edits, audio mixes or titles.
    if (
        ext != "mp4"
        or codec != "h264"
        or len(d["clips"]) != 1
        or d.get("cues")
        or d.get("captions_alt", {}).get("cues")
        or d.get("normalize")
        or d.get("duck")
        or d.get("tones")
    ):
        return False
    c = d["clips"][0]
    if (
        set(c) - {"file", "at", "duration", "track", "gain", "fit", "start"}
        or c["at"]
        or c["track"]
        or c.get("start")
        or c.get("gain", 1) != 1
    ):
        return False
    from fractions import Fraction

    try:
        v, a = meta["streams"]
        return (
            v["codec_name"] == "h264"
            and a["codec_name"] == "aac"
            and v["pix_fmt"] == "yuv420p"
            and v.get("sample_aspect_ratio", "1:1") in ("1:1", "N/A")
            and not v.get("side_data_list")
            and v["width"] == d["width"]
            and v["height"] == d["height"]
            and a["channels"] == 2
            and int(a["sample_rate"]) == 48000
            and Fraction(v["avg_frame_rate"]) == Fraction(v["r_frame_rate"]) == d["fps"]
            and all(
                abs(float(s["duration"]) - length(d)) < 0.002
                and abs(float(s["start_time"])) < 0.001
                for s in (v, a)
            )
        )
    except (ValueError, TypeError, KeyError, ZeroDivisionError):
        return False


def _video_start_failure(tail, codec):
    """Match the video encoder, never a generic output, muxer or audio error."""
    msg = tail.decode("utf8", errors="replace").lower()
    if "aost#" in msg or "aac @" in msg or "audio encoder" in msg:
        return False
    specific = (
        "cannot load nvcuda",
        "cannot load libcuda",
        "no nvenc capable devices",
        "openencodesessionex failed",
        "error creating a mfx session",
        "failed to initialise amf",
    )
    related = (
        "unknown encoder",
        "error while opening encoder",
        "error initializing output stream",
        "unsupported device",
        "driver does not support",
        "encoder not found",
        "could not open encoder",
        "could not open encoder before eof",
        "failed to initialise vaapi",
    )
    return any(k in msg for k in specific) or any(
        (codec.lower() in line or "vost#" in line) and any(k in line for k in related)
        for line in msg.splitlines()
    )


def export(
    base,
    d,
    file,
    *,
    codec="auto",
    device="cpu",
    mbps=8,
    clean=False,
    control=None,
    progress=lambda n: None,
    threads=4,
    original=False,
    trace=None,
    policy=None,
    cache=None,
    deliver=None,
    fallback_cpu=False,
    on_fallback=None,
    on_inspect=None,
):
    control = control or Control()
    control.check()
    clock = time.perf_counter()

    def mark(key):
        nonlocal clock
        now = time.perf_counter()
        if trace is not None:
            trace[key] = round(now - clock, 6)
        clock = now

    if type(threads) != int or not 1 <= threads <= 32:
        raise Problem("Threads")
    base = Path(base).resolve()
    file = Path(file).absolute()
    validate(d)
    number(mbps, 0.1, 240, "bitrate")
    if os.path.lexists(file):
        raise FileExistsError(file)
    ext = file.suffix[1:].lower()
    if ext not in FORMATS:
        raise Problem("Extension")
    if not d["clips"]:
        raise Problem("Empty timeline")
    if ext == "gif" and d["fps"] > 50:
        raise Problem("GIF: use 50 fps or less")
    audio = ext in ("wav", "mp3")
    gif = ext == "gif"
    file.parent.mkdir(parents=True, exist_ok=True)
    if (
        shutil.disk_usage(file.parent).free
        < estimate(d, mbps, ext) * 1.3 + 32 * 1024**2
    ):
        raise Problem("Not enough disk space")

    def fallback(reason):
        control.check()
        if trace is not None:
            trace["cpu_fallback"] = reason
        if on_fallback:
            on_fallback(reason)

    if policy is not None:
        from .resources import allocate

        budget = allocate(policy, d)
        threads = budget["threads"]
        if device == "auto":
            device = budget["encoder"]

    mark("validation")
    input_paths = []
    pixels = []
    inputs = []
    infos = []
    known = {}
    for c in d["clips"]:
        control.check()
        src = local(base, c["file"], MEDIA)
        if src not in known:
            known[src] = inspect_source(src)
        info, meta = known[src]
        pixels.append(
            next(
                (
                    s.get("pix_fmt")
                    for s in meta["streams"]
                    if s.get("codec_type") == "video"
                ),
                None,
            )
            if src.suffix.lower() not in STILL
            else None
        )
        still = src.suffix.lower() in STILL
        if c["track"] >= 0 and not info[1]:
            raise Problem("Use audio track")
        if (
            not still
            and not c.get("loop")
            and (
                c.get("start", 0)
                + (0.01 if c.get("freeze") else c["duration"] * c.get("speed", 1))
                > info[0] + 0.06
            )
        ):
            raise Problem("Trim exceeds source: " + src.name)
        if (
            c.get("reverse")
            and (info[3] or 0) * (info[4] or 0) * c["duration"] * c.get("speed", 1)
            > 44000000
        ):
            raise Problem("Split high-resolution reverse into shorter clips")
        infos.append(info)
        inputs += ["-threads", str(min(threads, 2)), *source_options(src)]
        if still:
            inputs += ["-loop", "1", "-framerate", str(d["fps"])]
        elif c.get("loop"):
            inputs += ["-stream_loop", "-1"]
        inputs += ["-i", str(src)]
        input_paths.append(len(inputs) - 1)
    if audio and not any(s[2] for s in infos):
        raise Problem("No audio source")
    if ext in COMPAT:
        if codec == "auto":
            codec = COMPAT[ext][0]
        if codec not in COMPAT[ext]:
            raise Problem(f"{codec} / {ext}")
    mark("inputs")
    copy_only = original and remuxable(d, meta, ext, codec)
    if not (audio or copy_only):
        from .resources import admit_render, memory_free

        if policy is None:
            free = memory_free()
            budget = {
                "threads": threads,
                "ram_mib": max(0, (3072 if free is None else free) - 384),
                "estimated_mib": 0,
            }
        budget = admit_render(budget, d, infos, pixels)
        if trace is not None:
            trace["render_mib"] = budget["estimated_mib"]
            trace["available_mib"] = budget["ram_mib"]
    selected = "cpu"
    if codec == "h264" and not (copy_only or audio or gif):
        if device == "nvenc" and policy is not None and not budget["gpu_safe"]:
            if not fallback_cpu:
                raise Problem("Not enough free VRAM for NVENC")
            fallback("GPU_MEMORY")
        else:
            try:
                selected = encoder(device)
            except Problem:
                if not fallback_cpu or device == "cpu" or device not in CODECS:
                    raise
                fallback("GPU_PROBE")
    mark("device")
    with export_workspace(file.parent) as tmp:
        from .extensions import cube

        for i, c in enumerate(d["clips"]):
            if c.get("lut"):
                cube(local(base, c["lut"], {".cube"}), tmp / f"grade{i}.cube")
        pieces = {}
        if cache is not None and not audio and not copy_only:
            pieces = cache.prepare(base, d, infos, pixels, control, threads)
            for i, artifact in pieces.items():
                if infos[i][2]:
                    inputs += [
                        "-threads",
                        str(min(threads, 2)),
                        *source_options(artifact),
                        "-i",
                        str(artifact),
                    ]
                else:
                    inputs[input_paths[i]] = str(artifact)
        from .filters import repeat_unit

        repetitions = None
        if not (pieces or audio or copy_only):
            spare = budget["ram_mib"] - budget["estimated_mib"]
            repetitions = repeat_unit(d, pixels, infos, min(768, max(0, spare // 2)))
        g = compile_graph(
            d, infos, tmp, not clean, audio, gif, pixels, pieces, repetitions
        )
        (tmp / "edit.txt").write_text(g, encoding="utf8")
        path = tmp / ("render." + ext)
        mark("temporary_graph")
        if trace is not None:
            trace["loop_frames"] = repetitions[1] if repetitions else 0
            trace["route"] = (
                "remux" if copy_only else "concat" if "[sequence]" in g else "layers"
            )
        # A failed initialization may switch to CPU only by opt-in. Never replay
        # an encode after a reported video frame, timestamp or partial output.
        attempts = (
            (selected, "cpu") if fallback_cpu and selected != "cpu" else (selected,)
        )
        for hardware in attempts:
            control.check()
            args = ff() + [
                "-progress",
                "pipe:1",
                "-filter_complex_threads",
                str(min(threads, 3)),
                *inputs,
                "-/filter_complex",
                "edit.txt",
            ]
            if not audio:
                args += ["-map", "[picture]"]
            if not gif:
                args += [
                    "-map",
                    "[sound]",
                    "-c:a",
                    dict(wav="pcm_s16le", mp3="libmp3lame", webm="libopus").get(
                        ext, "aac"
                    ),
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-b:a",
                    "192k",
                ]
            if ext in COMPAT:
                name = CODECS[hardware] if hardware != "cpu" else CODEC[codec]
                args += [
                    "-c:v",
                    name,
                    "-threads",
                    str(threads),
                    "-b:v",
                    f"{round(mbps*1000)}k",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    str(d["fps"]),
                ]
                if name == "libx264":
                    args += [
                        "-preset",
                        (
                            "medium"
                            if policy and policy.get("mode") == "quality"
                            else "veryfast"
                        ),
                    ]
                if name == "libx265":
                    args += [
                        "-preset",
                        "fast",
                        "-x265-params",
                        f"pools={min(2,threads)}:frame-threads={min(threads,2)}",
                    ]
                if name == "libvpx-vp9":
                    args += ["-cpu-used", "4", "-row-mt", "1"]
                if name == "libsvtav1":
                    args += ["-preset", "10", "-svtav1-params", f"lp={min(threads,2)}"]
            if ext in ("mp4", "mov"):
                args += ["-movflags", "+faststart"]
            args += [
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-t",
                str(round(length(d) * d["fps"]) / d["fps"]),
                path.name,
            ]
            if copy_only:
                args = ff() + [
                    "-progress",
                    "pipe:1",
                    *inputs,
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-map_metadata",
                    "-1",
                    "-map_chapters",
                    "-1",
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    path.name,
                ]
            # Communicate over one pipe. A named stderr file can stay locked on Windows
            # after abrupt cancellation and mask Cancelled during workspace cleanup.
            tail = b""
            last_time = None
            frames_reported = 0
            timestamp_seen = False
            # Graceful EOF lets Windows release the output and working directory.
            args[args.index("-nostdin")] = "-stdin"
            from .encoder_limit import start_encoder

            cap = (
                budget["ram_mib"]
                if policy and policy.get("limit_encoder") is True
                else None
            )
            p, guard = start_encoder(
                args,
                cap,
                cwd=tmp,
                stdin=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdout=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            p._multstudio_ffmpeg = True
            control.child = p
            try:
                control.check()
                for line in p.stdout:
                    if b"=" not in line or b" " in line.split(b"=", 1)[0]:
                        tail = (tail + line)[-2048:]
                    if line.startswith(b"frame=") and line[6:].strip().isdigit():
                        frames_reported = max(frames_reported, int(line[6:]))
                    if line.startswith(b"out_time_us="):
                        value = line.partition(b"=")[2].strip()
                        if value.removeprefix(b"-").isdigit():
                            pos = int(value)
                            timestamp_seen |= pos != 0
                            if pos >= 0:
                                last_time = max(last_time or 0, pos / 1e6)
                                progress(min(0.995, last_time / length(d)))
                    control.check()
                p.wait()
            finally:
                control.child = None
                if guard:
                    try:
                        if trace is not None:
                            trace["guard_mib"] = cap
                            trace["peak_commit_bytes"] = guard.stats().peak_process
                    except OSError:
                        pass
                    finally:
                        guard.close()
                if p.poll() is None:
                    try:
                        p.communicate(input=b"q\n", timeout=6)
                    except (OSError, ValueError, subprocess.TimeoutExpired):
                        if p.poll() is None:
                            p.kill()
                        p.wait()
                p.stdout.close()
                if not p.stdin.closed:
                    p.stdin.close()
            control.check()
            if p.returncode == 0:
                break
            error = tail.decode("utf8", errors="replace")[-850:] or "Codec error"
            if hardware != "cpu":
                if (
                    fallback_cpu
                    and not frames_reported
                    and not timestamp_seen
                    and not (path.exists() and path.stat().st_size)
                    and _video_start_failure(tail, CODECS[hardware])
                ):
                    fallback("GPU_INIT")
                    path = tmp / ("cpu." + ext)
                    continue
                error += (
                    "\nEncoder stopped. Choose CPU and start a new export manually."
                )
            raise RenderFailure(error, d, last_time)
        mark("process")
        control.check()
        if on_inspect:
            on_inspect()
        meta = target_info(path, d, control, threads)
        mark("verify")
        control.check()
        (deliver or publish)(path, file)
        mark("publish")
        progress(1.0)
        return meta


def unique(folder, stem, fmt):
    if fmt not in FORMATS or not stem or any(x in stem for x in "/\\:"):
        raise Problem("Output name")
    for i in range(10000):
        path = Path(folder) / (stem + ("" if not i else f"-{i:02}") + "." + fmt)
        if not os.path.lexists(path):
            return path
    raise Problem("Too many files")


def batch(
    base,
    docs,
    folder,
    formats,
    stem="Edit",
    clean=False,
    control=None,
    progress=lambda p: None,
    **opts,
):
    folder = Path(folder)
    control = control or Control()
    work = [
        (i, d, f, v)
        for i, d in enumerate(docs, 1)
        for f in formats
        for v in ([False, True] if clean and f not in ("mp3", "wav") else [False])
    ]
    if not work:
        raise Problem("No outputs")
    done = []
    for n, (i, d, f, v) in enumerate(work):
        control.check()
        path = unique(folder, f"{stem}-{i:02}" + ("-clean" if v else ""), f)
        export(
            base,
            d,
            path,
            clean=v,
            control=control,
            progress=lambda p: progress((n + p) / len(work)),
            **opts,
        )
        done.append(path)
    return done
