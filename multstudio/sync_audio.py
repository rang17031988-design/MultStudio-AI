"""Match a recording to camera sound using capped, overlap-normalized correlation."""

import copy
from pathlib import Path
import tempfile

from . import edit
from .inference import invoke
from .output import Control
from .project import Problem, source_options
from .render import ff

RATE = 8000
WINDOW = 45
SEARCH = 12


def delay(camera, recorder, rate=RATE):
    """Lag in seconds in recorder relative to camera. Reject ambiguous peaks."""
    import numpy as np

    def signal(raw):
        x = np.asarray(raw[: WINDOW * rate], dtype=np.float64)
        if x.ndim != 1 or len(x) < rate or not np.isfinite(x).all():
            raise Problem("Sync sample too short")
        x = x - x.mean()
        if np.max(np.abs(x)) < 1e-5:
            raise Problem("Sync uncertain")
        return x

    x, y = signal(camera), signal(recorder)
    length = 1 << (len(x) + len(y) - 2).bit_length()
    fft = np.fft
    cross = fft.irfft(fft.rfft(y, length) * fft.rfft(x, length).conj(), length)
    minimum = max(rate, min(len(x), len(y)) // 2)
    offsets = np.arange(
        max(-SEARCH * rate, minimum - len(x)),
        min(SEARCH * rate, len(y) - minimum) + 1,
    )
    left = np.maximum(0, -offsets)
    right = np.minimum(len(x), len(y) - offsets)
    xx = np.r_[0.0, np.cumsum(x * x)]
    yy = np.r_[0.0, np.cumsum(y * y)]
    ex = xx[right] - xx[left]
    ey = yy[right + offsets] - yy[left + offsets]
    scores = np.abs(cross[offsets]) / np.sqrt(np.maximum(ex * ey, 1e-24))
    scores[(ex < 0.1 * xx[-1]) | (ey < 0.1 * yy[-1])] = 0
    peak = int(np.argmax(scores))
    best = float(scores[peak])
    lag = int(offsets[peak])
    rivals = scores[np.abs(offsets - lag) > 0.035 * rate]
    if best < 0.35 or (rivals.size and rivals.max() > best * 0.82):
        raise Problem("Sync uncertain")
    return lag / rate, min(1.0, best)


def align(base, doc, camera, recorder, control=None):
    """Return a new document and a measured lag. Never change media or other clips."""
    import numpy as np

    ctl = control or Control()
    ctl.check()
    edit.validate(doc)
    ref, mic = (doc["clips"][i] for i in (camera, recorder))
    if ref["track"] < 0 or mic["track"] >= 0:
        raise Problem("Sync selection")
    with tempfile.TemporaryDirectory() as folder:

        def read(part, name):
            ctl.check()
            if part.get("speed", 1) != 1 or any(
                part.get(k) for k in ("freeze", "loop", "reverse")
            ):
                raise Problem("Sync speed")
            path = edit.local(base, part["file"], edit.MEDIA)
            if not edit.media(path)[2]:
                raise Problem("Sync selection")
            if part["duration"] < 1:
                raise Problem("Sync sample too short")
            invoke(
                ff()
                + [
                    "-ss",
                    part.get("start", 0),
                    *source_options(path),
                    "-i",
                    path,
                    "-map",
                    "0:a:0",
                    "-vn",
                    "-t",
                    min(WINDOW, part["duration"]),
                    "-ac",
                    1,
                    "-ar",
                    RATE,
                    "-f",
                    "f32le",
                    name,
                ],
                folder,
                ctl,
                timeout=90,
            )
            return np.fromfile(Path(folder) / name, dtype="<f4", count=WINDOW * RATE)

        lag, score = delay(read(ref, "camera.raw"), read(mic, "recorder.raw"))
    ctl.check()
    result = copy.deepcopy(doc)
    clip = result["clips"][recorder]
    at = ref["at"] - lag
    trim = max(0.0, -at)
    if clip["duration"] - trim < edit.min_clip(doc):
        raise Problem("Sync uncertain")
    clip.update(at=round(max(0.0, at), 6))
    if trim:
        clip.update(
            start=round(clip.get("start", 0) + trim, 6),
            duration=round(clip["duration"] - trim, 6),
        )
    edit.validate(result)
    return result, lag, score, trim
