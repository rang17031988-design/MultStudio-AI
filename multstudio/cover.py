"""A shortlist of source frames and a local, editable cover compositor."""

from dataclasses import dataclass
from pathlib import Path
import math
import subprocess
import tempfile

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QPainter, QColor, QFont, QFontMetrics

from .project import binary, source_options, Problem, VIDEO, STILL
from .render import publish
from .edit import media

SIZES = {"portrait": (1080, 1920), "landscape": (1920, 1080), "square": (1080, 1080)}


@dataclass
class Pick:
    timestamp: float
    quality: float
    picture: QImage
    cx: float
    cy: float
    faces: int


def shortlist(path, start=0, span=None, control=None, notify=lambda n: None):
    """Sample at most 5 frames, ranking by sharpness, exposure and frontal faces."""
    from .vision import cv_tools

    cv2, np = cv_tools()

    path = Path(path).resolve()
    if path.suffix.lower() not in VIDEO | STILL:
        raise Problem("Select a video or image")
    duration = media(path)[0]
    still = path.suffix.lower() in STILL
    if not still and not 0 <= start < duration:
        raise Problem("Select a source interval")
    span = max(0, min(duration - start, duration if span is None else span))
    detector = None
    if hasattr(cv2, "CascadeClassifier"):
        from .vision import haar

        detector = haar(cv2)
    picks = []
    instants = (
        [0]
        if still
        else (
            [start]
            if span < 0.3
            else [start + span * a for a in (0.06, 0.26, 0.48, 0.7, 0.91)]
        )
    )
    for i, sec in enumerate(instants):
        if control:
            control.check()
        args = [
            binary("ffmpeg"),
            "-v",
            "error",
            "-nostdin",
            "-threads",
            "2",
            *source_options(path),
        ]
        if sec:
            args += ["-ss", str(round(sec, 5))]
        args += [
            "-i",
            str(path),
            "-an",
            "-frames:v",
            "1",
            "-vf",
            "scale=1920:1920:force_original_aspect_ratio=decrease",
            "-threads",
            "1",
            "-c:v",
            "ppm",
            "-pix_fmt",
            "rgb24",
            "-f",
            "image2pipe",
            "-",
        ]
        run = subprocess.run(
            args,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=35,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        notify((i + 1) / len(instants))
        if run.returncode or not run.stdout:
            continue
        # FFmpeg writes a fixed P6 header. Share RGB samples with the preview
        # and analysis without a second PNG encoder or an OpenCV image parser.
        from .rgb import read_frame

        image = read_frame(run.stdout, 1920)
        if image.isNull():
            continue
        height, width = image.height(), image.width()
        pixels = np.frombuffer(image.constBits(), np.uint8).reshape(
            height, image.bytesPerLine()
        )
        rgb = pixels[:, : width * 3].reshape(height, width, 3)
        frame = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        small = cv2.resize(
            frame,
            (max(1, width // 4), max(1, height // 4)),
            interpolation=cv2.INTER_AREA,
        )
        faces = (
            detector.detectMultiScale(small, 1.1, 5)
            if detector and not detector.empty()
            else []
        )
        if len(faces):
            x, y, a, b = max(faces, key=lambda item: item[2] * item[3])
            cy = (y + b / 2) / small.shape[0]
            cx = (x + a / 2) / small.shape[1]
        else:
            cx = cy = 0.5
        sharp = cv2.Laplacian(small, cv2.CV_32F).var()
        score = (
            math.log1p(sharp)
            - 3 * float(((small < 10) | (small > 246)).mean())
            + 0.45 * bool(len(faces))
        )
        picks.append(Pick(sec, score, image, cx, cy, len(faces)))
    if not picks:
        raise Problem("Cannot extract a cover")
    return sorted(picks, key=lambda p: -p.quality)


def compose(pick, heading, kit, mode="portrait", cx=None, cy=None, crop=False):
    """Crop around subject or user-specified anchor, then lay out a high-contrast title."""
    width, height = SIZES[mode]
    source = pick.picture
    if not heading.strip() or len(heading) > 120 or any(ord(c) < 32 for c in heading):
        raise Problem("Use a title of 1–120 characters")
    canvas = QImage(width, height, QImage.Format_RGB32)
    canvas.fill(QColor("#111827"))
    margin = int(width * 0.07)
    space = width - 2 * margin
    flags = Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap
    font = QFont(kit.font)
    font.setBold(True)
    font.setPixelSize(min(kit.size + 12, 120))
    while font.pixelSize() >= 32:
        metrics = QFontMetrics(font)
        box = metrics.boundingRect(QRect(0, 0, space, height), flags, heading)
        if box.height() <= height * 0.33 and box.width() <= space:
            break
        font.setPixelSize(font.pixelSize() - 2)
    else:
        raise Problem("Title does not fit. Shorten it or add spaces")
    p = QPainter(canvas)
    try:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.TextAntialiasing)
        text = QColor("#" + kit.color)
        # Choose the black/white pole with higher relative-luminance contrast.
        lum = sum(
            weight
            * (
                channel / 12.92
                if channel <= 0.04045
                else ((channel + 0.055) / 1.055) ** 2.4
            )
            for weight, channel in zip((0.2126, 0.7152, 0.0722), text.getRgbF()[:3])
        )
        plate = QColor("#000000" if lum >= 0.179 else "#FFFFFF")
        dy = round(min(height, width) * 0.055)
        strip = box.height() + 2 * dy
        origin = 0 if kit.layout == "header" else height - strip
        view = QRect(0, 0 if origin else strip, width, height - strip)
        aspect = view.width() / view.height()
        cw = max(1, min(source.width(), int(source.height() * aspect)))
        ch = max(1, min(source.height(), int(source.width() / aspect)))

        def offset(ratio, total, window):
            return max(0, min(round(ratio * total - window * 0.5), total - window))

        rect = QRect(
            offset(pick.cx if cx is None else cx, source.width(), cw),
            offset(pick.cy if cy is None else cy, source.height(), ch),
            cw,
            ch,
        )
        if crop:
            p.drawImage(view, source, rect)
        else:
            soft = source.copy(rect).scaled(
                32, 32, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
            )
            p.drawImage(view, soft)
            size = source.size().scaled(view.size(), Qt.KeepAspectRatio)
            region = QRect(0, 0, size.width(), size.height())
            region.moveCenter(view.center())
            p.drawImage(region, source)
        p.fillRect(0, origin, width, strip, plate)
        p.fillRect(
            margin, origin + dy // 2, round(width * 0.147), 10, QColor("#" + kit.accent)
        )
        p.setPen(text)
        p.setFont(font)
        p.drawText(QRect(margin, origin + dy, space, box.height()), flags, heading)
    finally:
        p.end()
    return canvas


def write(image, path):
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp") or path.is_symlink():
        raise Problem("Use JPG, PNG or WebP")
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        f = Path(temp) / ("poster" + ext)
        if (
            not image.save(str(f), None, -1 if ext == ".png" else 94)
            or QImage(str(f)).size() != image.size()
        ):
            raise Problem("Image encoder unavailable")
        publish(f, path)
    return path
