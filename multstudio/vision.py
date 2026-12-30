"""Conservative focus estimates. Returns normalized crop anchors for review."""

from pathlib import Path
from .auto import raw
from .project import Problem, STILL


def haar(cv):
    """Read the bundled detector through Python even on non-ASCII install paths."""
    folder = Path(cv.data.haarcascades) if hasattr(cv, "data") else Path(cv.__file__).parent
    xml = folder / "haarcascade_frontalface_default.xml"
    detector = cv.CascadeClassifier()
    fs = cv.FileStorage(
        xml.read_text(encoding="utf-8"), cv.FILE_STORAGE_READ | cv.FILE_STORAGE_MEMORY
    )
    try:
        if not fs.isOpened() or not detector.read(fs.getFirstTopLevelNode()):
            raise Problem("Cannot load face detector")
    finally:
        fs.release()
    return detector


def pinned_onnx(key, path, signature):
    """Pass exactly the verified immutable bytes to the native ONNX reader."""
    from .model_sizes import MODELS
    import hashlib
    import os
    import stat

    reference = MODELS[key].files[0]
    message = "Use the pinned original ONNX model / Нужна проверенная модель: " + key
    if not reference.sha or not reference.size or signature != reference.sha:
        raise Problem(message)
    src = Path(path)
    try:
        if not src.is_file() or src.stat().st_size != reference.size:
            raise Problem(message)
        with src.open("rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != reference.size:
                raise Problem(message)
            data = stream.read(reference.size + 1)
    except OSError as err:
        raise Problem(message) from err
    if len(data) != reference.size or hashlib.sha256(data).hexdigest() != reference.sha:
        raise Problem(message)
    return data


def yunet_model(cv, np, path, size):
    data = np.frombuffer(pinned_onnx("YuNet", path, YUNET_SHA), dtype=np.uint8)
    return cv.FaceDetectorYN.create(
        "onnx", data, np.empty((0,), np.uint8), size, 0.72, 0.3, 100
    )


def follow(path, face=False):
    if face:
        try:
            import cv2 as cv
        except ImportError:
            raise Problem("Optional OpenCV required")
        import numpy as np

        if not hasattr(cv, "CascadeClassifier"):
            raise Problem("OpenCV 4.x with Haar detector required")
        cv.setNumThreads(2)
        det = haar(cv)
        if det.empty():
            raise Problem("Missing face detector")
        effect = "" if path.suffix.lower() in STILL else "fps=3,"
        b = raw(
            path,
            [
                "-vf",
                effect
                + "scale=480:480:force_original_aspect_ratio=decrease,pad=480:480:(ow-iw)/2:(oh-ih)/2,format=gray",
                "-an",
                "-f",
                "rawvideo",
            ],
            60,
        )
        points = []
        from .edit import media

        _, _, _, w, h = media(path)
        rw = 480 * min(w / h, 1)
        for f in np.frombuffer(b, dtype=np.uint8).reshape((-1, 480, 480)):
            rects = det.detectMultiScale(f, 1.1, 5)
            if len(rects):
                x, y, width, height = max(rects, key=lambda r: r[2] * r[3])
                points.append(
                    float(max(0, min(1, ((x + width / 2) - (480 - rw) / 2) / rw)))
                )
    else:
        buf = raw(
            path, ["-vf", "fps=3,scale=96:54,format=gray", "-an", "-f", "rawvideo"], 60
        )
        points = []
        prev = None
        for i in range(0, len(buf), 5184):
            f = buf[i : i + 5184]
            if prev:
                weights = [max(abs(a - b) - 16, 0) for a, b in zip(f, prev)]
                mass = sum(weights)
                if mass > 500:
                    points.append(
                        sum((i % 96) * v for i, v in enumerate(weights)) / (96 * mass)
                    )
            prev = f
    if not points:
        raise Problem("No subject found")
    smooth = [points[0]]
    for x in points[1:]:
        smooth.append(smooth[-1] + max(-0.075, min(0.075, (x - smooth[-1]) * 0.35)))
    return dict(
        fit="cover",
        x=sum(smooth[:4]) / len(smooth[:4]),
        end_x=sum(smooth[-4:]) / len(smooth[-4:]),
    )


def cv_tools():
    try:
        import numpy as np
        import cv2 as cv
    except ImportError:
        raise Problem("OpenCV 4.x + NumPy required")
    cv.setNumThreads(2)
    return cv, np


def bridge_losses(points, counts, cuts, window):
    """Fill short gaps between reliable detections without inventing observations."""
    result = list(points)
    left = None
    for i, count in enumerate(counts):
        if i in cuts:
            left = None
        if not count:
            continue
        if left is not None and 1 < i - left <= window + 1:
            for t in range(left + 1, i):
                w = (t - left) / (i - left)
                result[t] = tuple(
                    a + (b - a) * w for a, b in zip(points[left], points[i])
                )
        left = i
    return result


def path_for(points, duration, width, height, canvas, cuts=()):
    # Store normalized crop offsets, not raw subject x/y, to centre the subject.
    ratio = max(canvas[0] / width, canvas[1] / height)
    sizes = (width * ratio, height * ratio)
    result = []
    # Symmetric filtering avoids the framing delay of a purely causal EMA.
    for i, center in enumerate(points):
        left = center if not i or i in cuts else points[i - 1]
        right = center if i + 1 == len(points) or i + 1 in cuts else points[i + 1]
        coords = tuple((a + 2 * b + c) / 4 for a, b, c in zip(left, center, right))
        key = [i / max(1, len(points) - 1)]
        for j, c in enumerate(coords):
            diff = sizes[j] - canvas[j]
            target = (
                0.5
                if diff < 0.01
                else max(0, min(1, (c * sizes[j] - canvas[j] / 2) / diff))
            )
            if result:
                prev = result[-1][j + 1]
                step = 0.65 * duration / max(1, len(points) - 1)
                target = prev + max(-step, min(step, target - prev))
            key.append(round(float(target), 6))
        result.append(key)
    if len(result) == 1:
        result.append([1, *result[0][1:]])
    return (
        [result[round(i * (len(result) - 1) / 47)] for i in range(48)]
        if len(result) > 48
        else result
    )


YUNET_SHA = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"


def track(path, clip, canvas, selection=(), faces=False, control=None, yunet=None):
    from .edit import media

    cv, np = cv_tools()
    _, video, _, w, h = media(path)
    dur = clip["duration"]
    if (
        not video
        or dur > 90
        or clip.get("speed", 1) != 1
        or any(
            clip.get(k) for k in ("reverse", "rotate", "flip", "loop", "freeze", "crop")
        )
    ):
        raise Problem("Select an untransformed clip up to 90 s at 1×")
    if len(selection) > 5:
        raise Problem("Select up to five subjects")
    width = 384
    height = max(48, min(600, round(width * h / w)))
    fps = min(6, 250 / dur)
    opts = [
        "-ss",
        str(clip.get("start", 0)),
        "-an",
        "-vf",
        f"fps={fps},scale={width}:{height},format=gray",
        "-f",
        "rawvideo",
    ]
    buf = raw(path, opts, dur)
    det = None
    if faces and yunet:
        if yunet[1] != YUNET_SHA:
            raise Problem("Use YuNet 2023mar (original ONNX)")
        det = yunet_model(cv, np, yunet[0], (width, height))
    elif faces:
        if not hasattr(cv, "CascadeClassifier"):
            raise Problem("Use OpenCV 4.x")
        det = haar(cv)
        if det.empty():
            raise Problem("Missing face detection data")
    samples = np.frombuffer(buf, np.uint8).reshape(-1, height, width)
    if len(samples) < 2:
        raise Problem("Select at least two sample frames")
    objects = []
    points = []
    seen = 0
    prev = None
    cuts = []
    counts = []
    trace = []
    for n, frame in enumerate(samples):
        if control:
            control.check()
        delta = cv.absdiff(frame, prev) if prev is not None else None
        cut = delta is not None and float(delta.mean()) > 45
        if cut:
            cuts.append(n)
        old = points[-1] if points else (0.5, 0.5)
        found = []
        if selection:
            for j, (sx, sy) in enumerate(selection):
                if n == 0:
                    x = max(20, min(width - 20, round(sx * width)))
                    y = max(20, min(height - 20, round(sy * height)))
                    patch = frame[y - 20 : y + 20, x - 20 : x + 20]
                    if patch.std() < 2:
                        raise Problem("Select a textured detail or an edge")
                    objects.append((patch, x, y, 0))
                patch, x, y, lost = objects[j]
                # After an occlusion the target may have left the local window.
                wide = cut or lost >= 1
                radius = width + height if wide else 85
                x0 = max(0, x - radius)
                y0 = max(0, y - radius)
                region = frame[y0 : y + radius, x0 : x + radius]
                _, score, _, loc = cv.minMaxLoc(
                    cv.matchTemplate(region, patch, cv.TM_CCOEFF_NORMED)
                )
                if score >= (0.65 if wide else 0.54):
                    x = x0 + loc[0] + 20
                    y = y0 + loc[1] + 20
                    objects[j] = (patch, x, y, 0)
                    found.append((x / width, y / height))
                else:
                    objects[j] = (patch, x, y, lost + 1)
        elif det is not None:
            if yunet:
                _, detected = det.detect(cv.cvtColor(frame, cv.COLOR_GRAY2BGR))
                boxes = [] if detected is None else detected[:, :4]
            else:
                boxes = det.detectMultiScale(
                    cv.equalizeHist(frame), 1.1, 5, minSize=(23, 23)
                )
            weights = []
            for x, y, r, b in boxes:
                x, y = (x + r / 2) / width, (y + b / 2) / height
                found.append((float(x), float(y)))
                weights.append(r * b / (1 if cut else 1 + 4 * abs(x - old[0])))
            if weights:
                found.insert(0, found.pop(int(np.argmax(weights))))
        elif not cut and delta is not None:
            moments = cv.moments(cv.threshold(delta, 18, 255, cv.THRESH_TOZERO)[1])
            if moments["m00"] > 3500:
                found = [
                    (
                        moments["m10"] / moments["m00"] / width,
                        moments["m01"] / moments["m00"] / height,
                    )
                ]
        if found:
            seen += 1
            center = (
                found[0]
                if faces
                else tuple(sum(p[j] for p in found) / len(found) for j in (0, 1))
            )
        else:
            center = (0.5, 0.5) if cut else old
        points.append(center)
        counts.append(len(found))
        trace.append(found)
        prev = frame
    if not seen:
        raise Problem("No subject found")
    points = bridge_losses(points, counts, cuts, max(1, round(1.25 * fps)))
    return dict(
        focus=path_for(points, dur, w, h, canvas, cuts),
        recovered=[i for i in range(1, len(counts)) if counts[i] and not counts[i - 1]],
        seen=seen,
        samples=len(points),
        cuts=cuts,
        counts=counts,
        centres=trace,
    )
