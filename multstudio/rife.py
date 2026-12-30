"""Offline x2 interpolation. Only a pinned Windows RIFE backend can be launched."""

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import uuid

from . import edit as ed
from .admission import exclusive
from .enrollment import identity, local_stamp
from .inference import invoke, offline_env
from .output import Control, target_info
from .project import Problem, VIDEO, source_options
from .render import ff
from .resources import allocate

# https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029
# Windows ZIP SHA256 d8e4d772d26cd8006ef0ad0bc82eb191b53c68677d1ae2f42506d74cbbbea606
ENGINE = "rife-ncnn-vulkan.exe"
PIN = {
    ENGINE: (
        6974464,
        "4b970319db2814c82b15fceed8193151560a676a9eb63f20d4877be77b98f44f",
    ),
    "vcomp140.dll": (
        181680,
        "54fe6b087528b33c2969143d811eb62f1bd49071d37de9db0745fc079764d698",
    ),
    "rife-v4.6/flownet.bin": (
        10614320,
        "f334ed2260149ce0188a6dcf049844e8b0cdd912e01cbcfb63553157d2508958",
    ),
    "rife-v4.6/flownet.param": (
        16749,
        "28df14d57a225725ee5386f52eba422488450d37c9f40800ed4f62e8ba846692",
    ),
}


def _stage(exe, work, ctl):
    """Run only verified copies. Never load DLLs directly from the selected directory."""
    exe = Path(exe)
    if exe.name != ENGINE or ".." in exe.parts:
        raise Problem("Select the original rife-ncnn-vulkan.exe (20221029)")
    local_stamp(exe)
    local_stamp(exe.parent / "rife-v4.6" / "flownet.bin")
    for directory in (exe.parent, exe.parent / "rife-v4.6"):
        if any(
            f.suffix.lower() == ".dll" and f != exe.parent / "vcomp140.dll"
            for f in directory.iterdir()
        ):
            raise Problem("Unexpected DLL in RIFE directory")
    for item, (size, digest) in PIN.items():
        ctl.check()
        src, dst = exe.parent / item, work / item
        stamp = local_stamp(src)
        if stamp[2] != size:
            raise Problem(f"RIFE size mismatch: {item}")
        dst.parent.mkdir(exist_ok=True)
        with src.open("rb") as stream:
            if identity(os.fstat(stream.fileno())) != stamp:
                raise Problem("RIFE file changed")
            data = stream.read(size + 1)
        if hashlib.sha256(data).hexdigest() != digest:
            raise Problem(f"RIFE SHA-256 mismatch: {item}")
        with dst.open("xb") as target:
            target.write(data)


def _neural(work, n, ctl):
    ctl.check()
    env = offline_env()
    system = Path(os.environ["SystemRoot"])
    env.update(
        PATH=str(system / "System32"),
        TEMP=str(work),
        TMP=str(work),
        TMPDIR=str(work),
        CUDA_CACHE_DISABLE="1",
        __GL_SHADER_DISK_CACHE="0",
    )
    args = [
        str(work / ENGINE),
        "-i",
        "src",
        "-o",
        "dst",
        "-m",
        "rife-v4.6",
        "-n",
        str(2 * n),
        "-f",
        "%06d.png",
        "-j",
        "1:1:1",
    ]
    with subprocess.Popen(
        args,
        cwd=work,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as child:
        ctl.child = child
        try:
            ctl.check()
            child.wait(timeout=min(3600, 60 + n * 10))
            ctl.check()
            if child.returncode:
                raise Problem(f"RIFE/Vulkan failed ({child.returncode})")
        except subprocess.TimeoutExpired as exc:
            raise Problem("RIFE timeout") from exc
        finally:
            if child.poll() is None:
                child.kill()
            ctl.child = None


def _rate(stream):
    try:
        rate = Fraction(stream["avg_frame_rate"])
        if rate != Fraction(stream["r_frame_rate"]) or not 1 <= rate <= 60:
            raise ValueError
        return rate
    except (KeyError, ValueError, ZeroDivisionError, TypeError) as exc:
        raise Problem("RIFE: constant 1–60 fps required") from exc


def _cut(a, b):
    # RGB thumbnails. Hold the outgoing frame on a hard scene change.
    return sum(abs(x - y) for x, y in zip(a, b)) >= 38 * len(a)


def _cuts(work, count, rate):
    # Timestamps of the decoded frames guard against VFR even with equal tag rates.
    times = [
        float(line.split("pts_time:")[1])
        for line in (work / "pts.txt").read_text().splitlines()
        if line.startswith("frame:")
    ]
    if len(times) != count or any(
        abs(t - times[0] - i / rate) > min(0.002, 0.1 / float(rate))
        for i, t in enumerate(times)
    ):
        raise Problem("Incomplete range or variable frame rate")
    stride = 32 * 18 * 3
    data = (work / "sample.rgb").read_bytes()
    if len(data) != count * stride:
        raise Problem("Incomplete cut analysis")
    return {
        i
        for i in range(1, count)
        if _cut(
            data[(i - 1) * stride : i * stride], data[i * stride : (i + 1) * stride]
        )
    }


def _restore(work, count, w, h, cuts, ctl):
    """Replace even samples with the actual originals, never the network estimates."""
    for i in range(1, count + 1):
        ctl.check()
        original = work / "src" / f"{i:06d}.png"
        between = work / "dst" / f"{2*i:06d}.png"
        if i in cuts or i == count:
            shutil.copyfile(original, between)
        original.replace(work / "dst" / f"{2*i-1:06d}.png")
        with between.open("rb") as f:
            head = f.read(24)
        if (
            len(head) != 24
            or head[:8] != b"\x89PNG\r\n\x1a\n"
            or struct.unpack(">II", head[16:]) != (w, h)
        ):
            raise Problem("RIFE output mismatch")


@dataclass(frozen=True)
class Result:
    path: Path
    start: float
    duration: float
    fps: Fraction
    cuts: int
    trial_only: bool


@exclusive
def interpolate(
    base,
    name,
    exe,
    *,
    start,
    duration,
    destination=None,
    trial=False,
    policy=None,
    control=None,
    notify=lambda n: None,
):
    """A frame-aligned source range. Preserve decoded RGB samples and PCM timing."""
    ctl = control or Control()
    ctl.check()
    if os.name != "nt":
        raise Problem("RIFE 20221029 requires Windows x64")
    src = ed.local(Path(base).resolve(), name, VIDEO)
    stamp = local_stamp(src)
    folder = Path(destination or base).resolve(strict=True)
    (length, _, audio, w, h), info = ed.inspect_source(src)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    rate = _rate(v)
    if (
        min(w, h) < 32
        or max(w, h) > 1920
        or w * h > 1920 * 1080
        or v.get("sample_aspect_ratio", "1:1") not in ("1:1", "N/A")
        or v.get("side_data_list")
        or v.get("pix_fmt")
        not in ("rgb24", "bgr0", "yuv420p", "yuv422p", "yuv444p", "nv12", "yuvj420p")
    ):
        raise Problem(
            "RIFE: choose upright 8-bit SDR video up to 1080p with square pixels"
        )
    ed.number(start, 0, length, "start")
    ed.number(duration, 0.001, length - start + 0.001, "duration")
    first = round(rate * start)
    start = float(first / rate)
    n = min(round(duration * rate), round(length * rate) - first)
    limit = min(n, max(2, round(rate))) if trial else n
    short_trial = limit != n
    if not 2 <= n <= 1800:
        raise Problem("RIFE: select 2–1800 input frames")
    n, seconds = limit, float(limit / rate)
    doc = dict(
        width=w,
        height=h,
        fps=float(rate * 2),
        clips=[dict(file=name, at=0, duration=seconds, track=0)],
    )
    budget = allocate(policy or {}, doc)
    if (
        budget["ram_mib"] < 512 + w * h // 4096
        or (budget["vram_mib"] or 0) < 640 + w * h // 1700
    ):
        raise Problem("RIFE: insufficient verified RAM or VRAM")
    # Private staging outside any project. No selected path is passed to the CLI.
    with tempfile.TemporaryDirectory(
        prefix="multstudio-rife-"
    ) as raw, tempfile.TemporaryDirectory(dir=folder, prefix=".rife-output-") as output:
        work = Path(raw)
        needed = n * (w * h * 20 + 16384) + round(seconds * 512000) + 128 * 2**20
        if min(shutil.disk_usage(p).free for p in (work, folder)) < needed:
            raise Problem(f"RIFE: need {needed//2**20+1} MiB disk space")
        _stage(exe, work, ctl)
        (work / "src").mkdir()
        (work / "dst").mkdir()
        threads = min(3, budget["threads"])
        graph = (
            f"[0:v:0]trim=end_frame={n},settb=AVTB,"
            "metadata=mode=add:key=sample:value=1,metadata=mode=print:file=pts.txt,"
            "format=rgb24,split[original][small];"
            "[small]scale=32:18:flags=area,format=rgb24[thumb]"
        )
        invoke(
            ff()
            + [
                "-xerror",
                "-filter_complex_threads",
                "1",
                "-threads",
                threads,
                "-ss",
                f"{start:.9f}",
                *source_options(src),
                "-i",
                src,
                "-filter_complex",
                graph,
                "-map",
                "[original]",
                "-fps_mode",
                "passthrough",
                "-threads",
                "1",
                "src/%06d.png",
                "-map",
                "[thumb]",
                "-fps_mode",
                "passthrough",
                "-threads",
                "1",
                "-f",
                "rawvideo",
                "sample.rgb",
            ],
            work,
            ctl,
            600,
        )
        notify(0.15)
        cuts = _cuts(work, n, rate)
        if len(cuts) < n - 1:
            _neural(work, n, ctl)
        _restore(work, n, w, h, cuts, ctl)
        notify(0.75)
        out = Path(output) / "interpolated.mkv"
        snd = (
            ["-ss", f"{start:.9f}", *source_options(src), "-i", src]
            if audio
            else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        )
        invoke(
            ff()
            + [
                "-xerror",
                "-framerate",
                str(rate * 2),
                "-start_number",
                1,
                "-threads",
                threads,
                "-i",
                "dst/%06d.png",
                *snd,
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-c:v",
                "ffv1",
                "-pix_fmt",
                "bgr0",
                "-threads",
                threads,
                "-af",
                "apad",
                "-c:a",
                "pcm_s16le",
                "-ar",
                48000,
                "-ac",
                2,
                "-t",
                f"{seconds:.9f}",
                out,
            ],
            work,
            ctl,
            900,
        )
        notify(0.93)
        meta = target_info(out, doc, ctl, threads)
        video = next(s for s in meta["streams"] if s["codec_type"] == "video")
        if Fraction(video["avg_frame_rate"]) != rate * 2 or local_stamp(src) != stamp:
            raise Problem("Frame rate or source changed")
        ctl.check()
        final = folder / f"RIFE-2x-{uuid.uuid4().hex[:12]}.mkv"
        # Same-volume Windows rename refuses any pre-existing target.
        out.rename(final)
        notify(1)
        return Result(final, start, seconds, rate * 2, len(cuts), short_trial)
