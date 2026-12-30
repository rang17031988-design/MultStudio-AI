"""The fixed single-frame RGB stream emitted by the editor's FFmpeg calls."""

import re
from PySide6.QtGui import QImage


def read_frame(data, max_side=3840):
    header = re.match(rb"P6\n(\d{1,4}) (\d{1,4})\n255\n", data)
    if not header:
        return QImage()
    w, h = map(int, header.groups())
    if not (0 < w <= max_side and 0 < h <= max_side and w * h <= 10_000_000):
        return QImage()
    if len(data) != header.end() + w * h * 3:
        return QImage()
    return QImage(
        memoryview(data)[header.end() :], w, h, 3 * w, QImage.Format_RGB888
    ).copy()
