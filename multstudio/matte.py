"""Local PP-HumanSeg alpha, blur, replacement and transparent output."""

import subprocess, contextlib, tempfile, time, shutil
from pathlib import Path
from .vision import cv_tools
from .edit import local, MEDIA, STILL, media, clip, new, number, Problem
from .output import target_info, Control
from .render import publish, ff
from .project import source_options
from .vision import pinned_onnx
from .inference import invoke


def motion_mask(frame, prob, previous):
    """Align the previous posterior and reject cuts, disocclusions and outliers."""
    cv, np = cv_tools()
    h, w = prob.shape
    gray = cv.cvtColor(
        cv.resize(frame, (w, h), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY
    )
    if previous is not None:
        old, alpha = previous
        if cv.absdiff(gray, old).mean() < 42:
            flow = cv.calcOpticalFlowFarneback(
                gray, old, None, 0.5, 3, 13, 2, 5, 1.1, 0
            )
            yy, xx = np.indices((h, w), dtype=np.float32)
            mx, my = xx + flow[:, :, 0], yy + flow[:, :, 1]
            warped = cv.remap(alpha, mx, my, cv.INTER_LINEAR)
            delta = cv.absdiff(gray, cv.remap(old, mx, my, cv.INTER_LINEAR))
            weight = np.where(
                (delta < 18) & (np.abs(prob - warped) < 0.24),
                np.float32(0.32),
                np.float32(0),
            )
            prob = prob + weight * (warped - prob)
    return gray, prob


def separate(
    folder,
    name,
    weights,
    mode,
    *,
    ref=None,
    threshold=0.5,
    start=0,
    duration=1,
    fps=30,
    control=None,
    notify=lambda n: None,
):
    ctl = control or Control()
    ctl.check()
    model, signature = weights
    weights_blob = pinned_onnx("PP-HumanSeg", model, signature)
    if mode not in ("alpha", "blur", "replace"):
        raise Problem("Matte mode")
    cv, np = cv_tools()
    src = local(folder, name, MEDIA)
    still = src.suffix.lower() in STILL
    total, video, audio, w, h = media(src)
    if not video or w * h > 4096 * 2160:
        raise Problem("Select an image or video up to 4K")
    if not still:
        number(start, 0, total, "start")
        number(duration, 0.033, total - start + 0.01, "duration")
    number(threshold, 0.15, 0.85, "threshold")
    n = 1 if still else round(duration * fps)
    if n < 1 or type(fps) != int or not 1 <= fps <= 120:
        raise Problem("Invalid FPS/range")
    if (
        shutil.disk_usage(folder).free
        < n * w * h * (5 if mode == "alpha" else 0.4) + 67108864
    ):
        raise Problem("Disk space")
    from .resources import memory_free

    if (memory_free() or 4096) < 700 + w * h * 100 / 1048576:
        raise Problem("RAM")
    net = cv.dnn.readNetFromONNX(np.frombuffer(weights_blob, np.uint8))
    ext = ".png" if still else ".mov" if mode == "alpha" else ".mp4"
    out = folder / f"Subject-{time.time_ns()}{ext}"
    with tempfile.TemporaryDirectory(
        dir=folder, prefix=".multstudio-seg-"
    ) as raw, contextlib.ExitStack() as stack:
        tmp = Path(raw)
        target = tmp / ("out" + ext)
        if mode == "replace":
            bg = local(folder, ref, STILL)
            invoke(
                ff()
                + [
                    *source_options(bg),
                    "-i",
                    bg,
                    "-frames:v",
                    1,
                    "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                    "-pix_fmt",
                    "bgr24",
                    "-threads",
                    "1",
                    "-f",
                    "rawvideo",
                    "background.bgr",
                ],
                tmp,
                ctl,
            )
            raw_bg = tmp / "background.bgr"
            if raw_bg.stat().st_size != w * h * 3:
                raise Problem("Unexpected background size")
            backing = np.fromfile(raw_bg, dtype=np.uint8).reshape(h, w, 3)

        def child(args, src, dst):
            p = stack.enter_context(
                subprocess.Popen(
                    list(map(str, args)),
                    cwd=tmp,
                    stdin=src,
                    stdout=dst,
                    stderr=stack.enter_context(tempfile.TemporaryFile(dir=tmp)),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            )
            stack.callback(lambda: p.kill() if p.poll() is None else None)
            return p

        dec = (
            ff()
            + ([] if still else ["-ss", start])
            + [
                *source_options(src),
                "-i",
                src,
                "-an",
                "-vf",
                f"scale={w}:{h}"
                + ("" if still else f",fps={fps},tpad=stop_mode=clone:stop=1"),
                "-frames:v",
                n,
                "-c:v",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-threads",
                1,
                "-f",
                "rawvideo",
                "pipe:1",
            ]
        )
        enc = ff() + [
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgra",
            "-video_size",
            f"{w}x{h}",
            "-framerate",
            fps,
            "-i",
            "pipe:0",
        ]
        if not still:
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
                n / fps,
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-map_metadata",
                "-1",
            ]
            enc += (
                ["-c:v", "qtrle", "-pix_fmt", "argb"]
                if mode == "alpha"
                else ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", 16]
            )
        else:
            enc += ["-frames:v", 1, "-update", 1]
        a = child(dec, subprocess.DEVNULL, subprocess.PIPE)
        b = child(
            enc + ["-threads", 2, target.name], subprocess.PIPE, subprocess.DEVNULL
        )
        prev = None
        seen = False
        for i in range(n):
            ctl.check()
            buf = a.stdout.read(w * h * 3)
            if len(buf) != w * h * 3:
                raise Problem("Frame unavailable")
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            blob = cv.dnn.blobFromImage(
                frame, 1 / 127.5, (192, 192), (127.5, 127.5, 127.5), swapRB=True
            )
            net.setInput(blob)
            prob = net.forward()[0, 1]
            prev = motion_mask(frame, prob, prev)
            prob = prev[1]
            seen = seen or float((prob > threshold).mean()) > 0.005
            mask = cv.resize(np.clip((prob - threshold) * 4 + 0.5, 0, 1), (w, h))
            mask = cv.GaussianBlur(mask, (5, 5), 0)
            if mode == "alpha":
                pixels = cv.cvtColor(frame, cv.COLOR_BGR2BGRA)
                pixels[:, :, 3] = (mask * 255).astype(np.uint8)
            else:
                background = (
                    backing
                    if mode == "replace"
                    else cv.GaussianBlur(frame, (0, 0), min(w, h) / 42)
                )
                pixels = cv.cvtColor(
                    (
                        mask[:, :, None] * frame + (1 - mask[:, :, None]) * background
                    ).astype(np.uint8),
                    cv.COLOR_BGR2BGRA,
                )
            b.stdin.write(pixels.tobytes())
            notify(0.98 * (i + 1) / n)
        b.stdin.close()
        if a.wait(60) or b.wait(120):
            raise Problem("Matte stream failed")
        if not seen:
            raise Problem("No person detected")
        if not still:
            d = new()
            d.update(width=w, height=h, fps=fps, clips=[clip(name, duration=n / fps)])
            target_info(target, d, ctl)
        elif media(target)[3:] != (w, h):
            raise Problem("Matte dimensions")
        ctl.check()
        publish(target, out)
        notify(1)
    return out.name
