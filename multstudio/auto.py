"""Local deterministic edit suggestions. All intermediate plans are plain data."""

import math, statistics, subprocess, array, re, shutil, json
from pathlib import Path
from .edit import new, clip, length, media, STILL, VIDEO, number, Problem
from .project import binary, source_options, natural


def raw(p, opts, limit, *, cut_times=False):
    cmd = [
        binary("ffmpeg"),
        "-v",
        "error",
        "-nostdin",
        "-threads",
        "2",
        *source_options(p),
        "-i",
        str(p),
        "-t",
        str(limit),
        *opts,
        "-",
    ]
    r = subprocess.run(
        cmd,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode:
        if cut_times and any(
            msg in r.stderr.lower()
            for msg in (
                b"no such filter",
                b"option not found",
                b"error applying option",
                b"filter not found",
            )
        ):
            return None
        raise Problem(f"Cannot decode {p.name}")
    if cut_times:
        hits = re.findall(rb"(?m)^lavfi\.scd\.time=(\d+(?:\.\d+)?)\s*$", r.stderr)
        return r.stdout, sorted(
            set(float(value) for value in hits if 0 < float(value) < limit)
        )
    return r.stdout


def overview(p, duration):
    """Ask FFmpeg for at most 2,000 peak values instead of holding PCM in Qt."""
    window = max(400, math.ceil(min(3600, duration) * 8000 / 2000))
    graph = (
        "aresample=8000,aformat=sample_fmts=s16:channel_layouts=mono,"
        f"asetnsamples=n={window}:p=0,"
        "astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=Peak_level,"
        "ametadata=mode=print:key=lavfi.astats.Overall.Peak_level:file=-"
    )
    raw_values = raw(
        p, ["-map", "0:a:0", "-vn", "-af", graph, "-f", "null"], min(duration, 3600)
    )
    return [
        min(1.0, 10 ** (float(db) / 20))
        for db in re.findall(rb"Peak_level=(-inf|[-+.0-9eE]+)", raw_values)[:2000]
    ]


def levels(p):
    data = array.array(
        "h", raw(p, ["-vn", "-ar", "8000", "-ac", "1", "-f", "s16le"], 3600)
    )
    return [max(map(abs, data[i : i + 400])) / 32768 for i in range(0, len(data), 400)]


def beats(volume):
    if len(volume) < 35:
        return 0
    diff = [max(0, b - a) for a, b in zip(volume, volume[1:])]
    score, n = max(
        (sum(a * b for a, b in zip(diff, diff[lag:])) / len(diff), lag)
        for lag in range(7, 17)
    )
    return n / 20 if score > 0.0001 else 0


def beat_grid(volume):
    """Dominant interval and onset phase, in seconds at 20 level samples/s."""
    period = beats(volume)
    if not period:
        return 0.0, 0.0
    stride = round(period * 20)
    onsets = [max(0, v - (volume[i - 1] if i else 0)) for i, v in enumerate(volume)]
    phase = max(range(stride), key=lambda j: sum(onsets[j::stride]))
    return period, phase / 20


def align_duration(at, duration, period, phase, overlap=0.25):
    """Place the next transition onset on the grid, including the first cut."""
    if not period or duration < max(2 * period, overlap * 4):
        return duration
    k = math.floor((at + duration - overlap - phase) / period + 1e-8)
    span = round(phase + k * period - at + overlap, 6)
    return min(duration, span) if span >= max(period, overlap * 4) else duration


def pauses(volume, minimum=0.6):
    ranges = []
    start = None
    for i, v in enumerate(volume + [1]):
        if v < 0.022:
            if start is None:
                start = i
        elif start is not None:
            if (i - start) / 20 >= minimum:
                ranges.append((round(start / 20 + 0.08, 3), round(i / 20 - 0.08, 3)))
            start = None
    return ranges


def pause_edit(path, clip):
    """Offer a cut only for pauses that overlap this clip's source interval."""
    if not media(path)[2]:
        raise Problem("No audio to trim")
    start = clip.get("start", 0)
    end = start + clip["duration"]
    ranges = [(a, b) for a, b in pauses(levels(path)) if b > start and a < end]
    return remove_ranges(clip, ranges) if ranges else None


def remove_ranges(c, ranges):
    if c.get("focus"):
        raise Problem("Сначала снимите слежение / Clear tracking before ripple edits")
    if c.get("reverse") or c.get("speed", 1) != 1:
        raise Problem("Use a forward 1x clip")
    pos = c.get("start", 0)
    end = pos + c["duration"]
    at = c["at"]
    out = []
    for a, b in sorted(ranges) + [(end, end)]:
        if a > end:
            continue
        if b <= pos:
            continue
        if a - pos > 0.08:
            out.append(
                dict(c, at=at, start=pos, duration=a - pos, fade=0.025, fade_out=0.025)
            )
            at += a - pos
        pos = max(pos, b)
    if not out:
        raise Problem("Selection would remove all audio")
    return out


def signature(frame):
    return tuple(
        sum(frame[y * 48 + x : y * 48 + x + 6]) // 6
        for y in range(2, 27, 6)
        for x in range(0, 48, 6)
    )


def delta(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


from functools import lru_cache
import copy


def _overview_frames(p, duration, still):
    """Use source timestamps for hard cuts and keep scoring on the sparse grid."""
    sparse = ("" if still else "fps=2,") + "scale=48:28,format=gray"
    # Bound extra downscaling on long media. Keep the existing path on minimal builds.
    if not still and duration <= 120:
        graph = (
            "scale=48:28:flags=fast_bilinear,format=gray,scdet=threshold=13.3,"
            r"metadata=mode=print:key=lavfi.scd.time:file='pipe\:2',fps=2"
        )
        result = raw(
            p, ["-an", "-vf", graph, "-f", "rawvideo"], duration, cut_times=True
        )
        if result is not None:
            return result
    return raw(p, ["-an", "-vf", sparse, "-f", "rawvideo"], duration), []


def _snap_cuts(coarse, exact, duration):
    """Only refine boundaries already supported by the coarse, flash-resistant pass."""
    from bisect import bisect_left

    if not exact:
        return coarse
    result = [0]
    for cut in coarse[1:]:
        i = bisect_left(exact, cut)
        near = exact[max(0, i - 1) : i + 1]
        point = min(near, key=lambda value: abs(value - cut))
        if abs(point - cut) <= 0.25 and result[-1] < point < duration:
            cut = point
        if result[-1] < cut < duration:
            result.append(cut)
    return result


def analyze(p):
    p = Path(p).resolve()
    st = p.stat()
    return copy.deepcopy(
        _analysis(p, (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
    )


@lru_cache(maxsize=24)
def _analysis(p, identity):
    duration, video, a, *_ = media(p)
    duration = min(duration, 3600)
    still = p.suffix.lower() in STILL
    buf, exact = _overview_frames(p, duration, still)
    frames = [buf[i : i + 1344] for i in range(0, len(buf), 1344)]
    vol = levels(p) if a else []
    flags = []
    cuts = [0]
    prev = None
    scores = []
    for i, f in enumerate(frames):
        mean = sum(f) / 1344
        sharp = sum(abs(f[z] - f[z - 1]) for z in range(1, len(f), 3)) / 448
        motion = delta(f, prev) if prev else 0
        if motion > 34:
            cuts.append(i / 2)
        bad = (
            "black"
            if mean < 11
            else (
                "freeze"
                if prev and motion < 0.2
                else ("motion spike" if motion > 26 else ("soft" if sharp < 1 else ""))
            )
        )
        if bad:
            flags.append([i / 2, bad])
        score = (
            min(sharp, 24)
            + min(6, motion)
            - ({"black": 100, "freeze": 20, "motion spike": 12}.get(bad, 0))
        )
        scores.append(score)
        prev = f
    if not frames:
        raise Problem("No frames")
    cuts = _snap_cuts(cuts, exact, duration)
    cuts.append(duration)
    segments = []
    for a, b in zip(cuts, cuts[1:]):
        for j in range(math.ceil((b - a) / 5)):
            begin = a + 5 * j
            dur = min(5, b - begin)
            if dur < 0.48:
                continue
            region = scores[round(begin * 2) : max(1, round((begin + dur) * 2))]
            if not region:
                continue
            peak = max(range(len(region)), key=region.__getitem__)
            thumb = signature(frames[min(len(frames) - 1, round(begin * 2) + peak)])
            if statistics.mean(region) > -8:
                segments.append(
                    dict(
                        file=p.name,
                        start=begin,
                        duration=dur,
                        score=statistics.mean(region),
                        signature=thumb,
                    )
                )
    return dict(
        segments=segments,
        seconds=duration,
        cuts=cuts[1:-1],
        warnings=flags,
        peak=max(vol, default=0),
        clipped=sum(x > 0.995 for x in vol),
        has_audio=bool(vol),
        silent=pauses(vol) if vol else [],
    )


def instruction(text):
    t = text.casefold().strip()
    if (
        not t
        or len(t) > 500
        or re.search(r"[;&|<>$\\\x00]|https?:|powershell|cmd\.exe|system\(", t)
    ):
        raise Problem("Unsupported instruction")
    if not re.search(
        "ролик|видео|фото|субтит|пауз|улучш|качеств|переход|музык|клип|short|reels|video|caption|pause|transition|improve|montage|highlight|photo|fps",
        t,
    ):
        raise Problem("Unknown command")

    def find(p, d):
        m = re.search(p, t)
        return int(m[1]) if m else d

    seconds = find(r"(\d+)\s*(?:сек|с\b|s\b|sec)", 30)
    count = find(
        r"(\d+)\s*(?:вертикальн\w* |коротк\w* |vertical |short )?(?:видео|ролик|клип|video|short|reel)",
        5 if re.search("пять|five", t) else 1,
    )
    fps = find(r"(\d+)\s*(?:fps|кадр)", 30)
    if count < 1 or not 1 <= seconds <= 600 or fps not in (24, 25, 30, 50, 60, 120):
        raise Problem("Unsupported count, length or FPS")
    return dict(
        count=count,
        seconds=seconds,
        fps=fps,
        portrait=bool(re.search("вертик|short|reel|portrait|vertical|тикто", t)),
        captions=bool(re.search("субтит|caption", t)),
        pauses=bool(re.search("пауз|pause", t)),
        enhance=bool(re.search("улучш|качеств|improve", t)),
        music=bool(re.search("такт|музык|beat|music", t)),
        photos=bool(re.search("фото|photo", t)),
    )


def assemble(folder, plan, music=None, report=None, notify=lambda x: None):
    files = sorted(
        [
            p
            for p in Path(folder).iterdir()
            if p.is_file()
            and not p.is_symlink()
            and p.suffix.lower() in (STILL if plan["photos"] else VIDEO | STILL)
        ],
        key=natural,
    )
    unique = []
    allinfo = {}
    for i, p in enumerate(files):
        notify(f"{i+1}/{len(files)} · {p.name}")
        info = analyze(p)
        allinfo[p.name] = info
        for s in info["segments"]:
            if not any(delta(s["signature"], x["signature"]) < 3.2 for x in unique):
                unique.append(s)
    if not unique:
        raise Problem("No usable media")
    if report is not None:
        report.update(allinfo)
    unique.sort(key=lambda s: -s["score"])
    beat, phase = beat_grid(levels(Path(folder) / music)) if music else (0, 0)
    docs = []
    sequences = set()
    # Do not let a requested count create a document the project reader cannot reopen.
    import json

    budget = 4_000_000 - 256
    for n in range(plan["count"]):
        d = new()
        d.update(fps=plan["fps"])
        if plan["portrait"]:
            d.update(width=720, height=1280)
        at = 0
        target = plan["seconds"]
        order = unique[n % len(unique) :] + unique[: n % len(unique)]
        if n >= len(unique):
            import random

            random.Random(n).shuffle(order)
        for s in order:
            overlap = 0.25 if at else 0
            dur = min(s["duration"], target - at)
            if beat and at + dur < target - 0.05 and not plan["pauses"]:
                dur = align_duration(at, dur, beat, phase)
            if dur < 0.1:
                break
            c = clip(
                s["file"],
                at,
                dur,
                start=s["start"],
                transition="fade" if overlap else "cut",
                fade=overlap,
                fit="cover",
                sharpen=plan["enhance"],
                denoise=plan["enhance"],
            )
            if plan["pauses"] and allinfo[s["file"]]["has_audio"]:
                edits = remove_ranges(c, allinfo[s["file"]]["silent"])
            else:
                edits = [c]
            d["clips"].extend(edits)
            end = length(d)
            if end >= target - 0.03:
                break
            at = end - min(0.25, dur / 4)
        seq = tuple((c["file"], c["start"]) for c in d["clips"])
        if seq in sequences:
            raise Problem("Not enough distinct shots for this batch")
        sequences.add(seq)
        if music:
            d["clips"].append(
                clip(music, 0, length(d), -1, gain=0.4, loop=True, fade_out=0.35)
            )
        from .edit import validate

        if length(d) < target - 0.04:
            notify(f"{length(d):.2f} / {target} s")
        budget -= len(json.dumps(d, ensure_ascii=False, indent=2).encode("utf-8")) + 16
        if budget < 0:
            raise Problem("Oversized document")
        docs.append(validate(d))
    return docs
