"""Real-ESRGAN NCNN, bounded frame groups, one decode and one final encode."""

from pathlib import Path
import tempfile, subprocess, struct, shutil, contextlib, time
from . import edit as ed
from .inference import invoke, resolve, offline_env
from .resources import allocate
from .output import Control, target_info
from .project import Problem, source_options
from .render import publish, ff


def png(pipe):
    magic = pipe.read(8)
    if magic != b"\x89PNG\r\n\x1a\n":
        raise Problem("Incomplete PNG stream")
    buf = bytearray(magic)
    while len(buf) < 67108864:
        chunk = pipe.read(8)
        if len(chunk) != 8:
            break
        n = struct.unpack(">I", chunk[:4])[0]
        if n > 67108864:
            break
        payload = pipe.read(n + 4)
        if len(payload) != n + 4:
            break
        buf.extend(chunk)
        buf.extend(payload)
        if chunk[4:] == b"IEND":
            return buf
    raise Problem("Corrupt frame")


def recommend(w, h):
    if min(w, h) >= 1080:
        return "native"
    return (
        "4x"
        if min(w, h) < 360 and max(w, h) <= 960
        else "2x" if max(w, h) <= 1920 else "native"
    )


from .admission import exclusive


@exclusive
def upscale(
    folder,
    name,
    record,
    *,
    destination=None,
    start=0.0,
    duration=1.0,
    fps=30,
    policy=None,
    control=None,
    notify=lambda n: None,
):
    ctl = control or Control()
    ctl.check()
    src = ed.local(folder, name, ed.MEDIA)
    folder = Path(destination or folder).resolve(strict=True)
    length, video, audio, w, h = ed.media(src)
    if not video or src.suffix.lower() in ed.STILL:
        raise Problem("Choose video")
    ed.number(start, 0, length, "start")
    ed.number(duration, 0.033, length - start + 0.01, "duration")
    if type(fps) != int or not 1 <= fps <= 120:
        raise Problem("FPS")
    count = round(duration * fps)
    if count < 1:
        raise Problem("Empty range")
    if len(record) != 5:
        raise Problem("Reconnect the .bin + .param model pair")
    exe, m = resolve(record)
    if (
        m.stem
        not in (
            "realesr-animevideov3-x2",
            "realesr-animevideov3-x4",
            "realesrgan-x4plus",
        )
        or not m.with_suffix(".param").is_file()
    ):
        raise Problem("Choose the official NCNN .bin and .param pair")
    factor = 2 if m.stem.endswith("x2") else 4
    net = "realesr-animevideov3" if m.stem.startswith("realesr-") else m.stem
    width, height = w * factor, h * factor
    d = ed.new()
    d.update(
        width=width, height=height, fps=fps, clips=[ed.clip(name, duration=count / fps)]
    )
    ed.validate(d)
    budget = allocate(policy or {}, d)
    if budget["vram_mib"] is not None and budget["vram_mib"] < 640:
        raise Problem("Low VRAM")
    block = min(count, budget["block"], max(1, 128000000 // (width * height * 4)))
    if (
        shutil.disk_usage(folder).free
        < (block + 2) * width * height * 5 + count * width * height * 0.25 + 67108864
    ):
        raise Problem("Disk space")
    with tempfile.TemporaryDirectory(
        dir=folder, prefix=".multstudio-sr-"
    ) as raw, contextlib.ExitStack() as stack:
        tmp = Path(raw)
        output = tmp / "up.mp4"
        dec = ff() + [
            "-threads",
            min(2, budget["threads"]),
            "-ss",
            start,
            *source_options(src),
            "-i",
            src,
            "-an",
            "-vf",
            f"fps={fps},tpad=stop_mode=clone:stop=1,format=rgb24",
            "-frames:v",
            count,
            "-c:v",
            "png",
            "-threads",
            1,
            "-f",
            "image2pipe",
            "pipe:1",
        ]
        enc = ff() + [
            "-framerate",
            fps,
            "-f",
            "image2pipe",
            "-c:v",
            "png",
            "-i",
            "pipe:0",
        ]
        enc += (
            ["-ss", start, *source_options(src), "-i", src]
            if audio
            else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        )
        enc += [
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-af",
            "apad",
            "-t",
            count / fps,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            16,
            "-threads",
            budget["threads"],
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-map_metadata",
            "-1",
            output.name,
        ]

        def child(args, src, dst):
            err = stack.enter_context(tempfile.TemporaryFile(dir=tmp))
            p = stack.enter_context(
                subprocess.Popen(
                    list(map(str, args)),
                    cwd=tmp,
                    env=offline_env(),
                    stdin=src,
                    stdout=dst,
                    stderr=err,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            )
            stack.callback(lambda: p.kill() if p.poll() is None else None)
            return p

        reader = child(dec, subprocess.DEVNULL, subprocess.PIPE)
        writer = child(enc, subprocess.PIPE, subprocess.DEVNULL)
        for offset in range(0, count, block):
            ctl.check()
            with tempfile.TemporaryDirectory(dir=tmp) as batch:
                b = Path(batch)
                (b / "in").mkdir()
                (b / "out").mkdir()
                n = min(block, count - offset)
                for idx in range(n):
                    ctl.check()
                    (b / "in" / f"{idx:06d}.png").write_bytes(png(reader.stdout))
                invoke(
                    [
                        exe,
                        "-i",
                        "in",
                        "-o",
                        "out",
                        "-m",
                        m.parent,
                        "-n",
                        net,
                        "-f",
                        "png",
                        "-s",
                        factor,
                        "-t",
                        "128",
                        "-j",
                        "1:1:1",
                    ],
                    b,
                    ctl,
                    900,
                )
                frames = sorted((b / "out").glob("*.png"))
                if len(frames) != n:
                    raise Problem("Incomplete neural render")
                for i, path in enumerate(frames):
                    ctl.check()
                    data = path.read_bytes()
                    if not path.name.startswith(f"{i:06d}") or struct.unpack(
                        ">II", data[16:24]
                    ) != (width, height):
                        raise Problem("Neural output mismatch")
                    writer.stdin.write(data)
                notify((offset + n) / count * 0.98)
        writer.stdin.close()
        if reader.wait(45) or writer.wait(180):
            raise Problem("Decode/encode error")
        target_info(output, d, ctl, budget["threads"])
        ctl.check()
        final = Path(folder) / f"SR-{factor}x-{time.time_ns()}.mp4"
        publish(output, final)
        notify(1)
        return final.name
