"""Qt preview transport. No native desktop input or external player."""

from bisect import bisect_left
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal, QProcess, QTimer

from .project import binary, source_options, Problem
from PySide6.QtGui import (
    QImage,
    QPainter,
    QColor,
    QFont,
    QPolygonF,
    QPen,
    QLinearGradient,
)
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSlider,
    QLabel,
    QPushButton,
    QComboBox,
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink


def mark(p, x, y, s):
    from PySide6.QtCore import QPointF, QRectF

    p.save()
    p.translate(x, y)
    p.scale(s / 64, s / 64)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    g = QLinearGradient(0, 0, 64, 64)
    g.setColorAt(0, QColor("#daff8a"))
    g.setColorAt(1, QColor("#53deba"))
    p.setBrush(g)
    p.drawRoundedRect(QRectF(1, 1, 62, 62), 17, 17)
    p.setBrush(QColor("#112126"))
    for pts in [
        [(12, 46), (12, 17), (31, 31), (23, 37), (21, 35), (21, 46)],
        [(25, 41), (51, 16), (51, 47), (42, 47), (42, 35), (31, 46)],
    ]:
        p.drawPolygon(QPolygonF([QPointF(a, b) for a, b in pts]))
    p.restore()


class Monitor(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.zoom = 1.0
        self.setMinimumSize(250, 142)
        self.hint = "MultStudio AI"

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#090c10"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.image.isNull():
            cx = self.width() / 2
            cy = self.height() / 2
            mark(p, cx - 24, cy - 43, 48)
            p.setPen(QColor("#aab7ca"))
            p.setFont(QFont("Segoe UI", 11))
            p.drawText(0, int(cy + 14), self.width(), 30, Qt.AlignCenter, self.hint)
        else:
            box = self.image.size().scaled(self.size(), Qt.KeepAspectRatio) * self.zoom
            p.drawImage(
                (self.width() - box.width()) // 2,
                (self.height() - box.height()) // 2,
                self.image.scaled(box, Qt.KeepAspectRatio, Qt.SmoothTransformation),
            )

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.isFullScreen():
            self.inline()
        else:
            super().keyPressEvent(e)

    def inline(self):
        self.setWindowFlag(Qt.Window, False)
        self.show()

    def closeEvent(self, e):
        if self.isFullScreen():
            e.ignore()
            self.inline()
        else:
            super().closeEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.inline() if self.isFullScreen() else self.full()

    def full(self):
        self.setWindowFlag(Qt.Window, True)
        self.showFullScreen()


def clock(ms):
    s = ms // 1000
    return f"{s//60:02}:{s%60:02}.{ms%1000:03}"


def _pts_index(data):
    """Nearby video packet timestamps in presentation order, not decode order."""
    points = set()
    start = 0
    for line in data.splitlines():
        try:
            kind, value, *_ = line.split("|")
            us = round(float(value) * 1_000_000)
        except (ValueError, OverflowError):
            continue
        if kind == "format":
            start = us
        elif kind == "packet":
            points.add(us)
    return sorted(t - start for t in points if t >= start)


def _neighbour(index, pts, delta):
    # ffprobe and Qt can differ by one microsecond due to rounding.
    i = bisect_left(index, pts - 2)
    if i < len(index) and abs(index[i] - pts) <= 2 and 0 <= i + delta < len(index):
        return index[i + delta]
    return None


def _timing_runs(values, count):
    """Fit new sample runs into an existing MP4 table without moving payloads."""
    from struct import pack

    merge = len(values) - count
    runs = []
    for value in values:
        if not 0 <= value < 2**32:
            return None
        if merge and runs and runs[-1][1] == value:
            runs[-1][0] += 1
            merge -= 1
        else:
            runs.append([1, value])
    if merge:
        return None
    return b"".join(pack(">II", n, value) for n, value in runs)


def _preview_clip(path, player):
    """Keep short, reordered MP4 streams from ending early in Qt FFmpeg."""
    import os
    from struct import iter_unpack, unpack

    from PySide6.QtCore import QBuffer, QFile, QIODevice

    if (
        os.getenv("QT_MEDIA_BACKEND", "ffmpeg").lower() != "ffmpeg"
        or path.suffix.lower() not in (".mp4", ".mov", ".m4v")
        or str(path).startswith(("\\\\", "//"))
        or not path.is_file()
    ):
        return None, ()
    file = QFile(str(path))
    if not file.open(QIODevice.ReadOnly):
        return None, ()

    # Accept only bounded, unambiguous timing tables. Skip media payloads.
    def read(offset, length):
        if not file.seek(offset):
            raise ValueError
        data = file.read(length)
        if data.size() != length:
            raise ValueError
        return bytes(data)

    def box(parent, name, minimum=0):
        pos, end = parent
        for _ in range(64):
            if pos + 8 > end:
                break
            length, tag = unpack(">I4s", read(pos, 8))
            if length < 8 or pos + length > end:
                break
            if tag == name and length >= 8 + minimum:
                return pos + 8, pos + length
            pos += length
        raise ValueError

    def samples(name):
        start, end = box(table, name, 8)
        version, count = unpack(">II", read(start, 8))
        if version or not 0 < count <= 4096 or end - start != 8 + count * 8:
            raise ValueError
        values = []
        for n, value in iter_unpack(">II", read(start + 8, count * 8)):
            if not 0 < n <= 4096 - len(values):
                raise ValueError
            values.extend([value] * n)
        return start + 8, count, values

    try:
        size = file.size()
        if not 0 < size <= 16 * 1024 * 1024:
            return None, ()
        movie = box((0, size), b"moov")
        track = box(movie, b"trak")
        media = box(track, b"mdia")
        handler, _ = box(media, b"hdlr", 12)
        if read(handler + 8, 4) != b"vide":
            return None, ()
        header, _ = box(media, b"mdhd", 20)
        version, scale, duration = unpack(">I8xII", read(header, 20))
        table = box(box(media, b"minf"), b"stbl")
        edit, _ = box(box(track, b"edts"), b"elst", 20)
        flags, count, span, origin, rate = unpack(">IIIiI", read(edit, 20))
        movie_header, _ = box(movie, b"mvhd", 16)
        movie_ver, clock_rate = unpack(">I8xI", read(movie_header, 16))
        if (
            version or flags or movie_ver or not clock_rate or not scale
            or count != 1 or origin < 0 or rate != 65536
            or span * scale <= duration * clock_rate
        ):
            return None, ()
        cpos, cn, offsets = samples(b"ctts")
        spos, sn, intervals = samples(b"stts")
        if len(offsets) != len(intervals) or sum(intervals) != duration:
            return None, ()
        pts = []
        dts = -origin
        for shift, step in zip(offsets, intervals):
            pts.append(dts + shift)
            dts += step
        ordered = sorted(pts)
        end = round(span * scale / clock_rate)
        if (
            ordered[0] != 0 or not duration <= ordered[-1] < end < 2**32
            or len(set(pts)) != len(pts)
        ):
            return None, ()
        # A reference packet beyond the declared decode duration may precede
        # several B-frames and the audio tail. Change only the preview copy.
        if not file.seek(0):
            return None, ()
        copy = file.read(size)
        if copy.size() != size:
            return None, ()
        # Qt can also skip an entire B-frame on resume if the preceding
        # packet overlaps it. Use successive presentation times as durations
        # and compensate each composition offset to preserve every source PTS.
        spans = {a: b - a for a, b in zip(ordered, ordered[1:] + [end])}
        dts = -origin
        shifts = []
        for t in pts:
            shifts.append(t - dts)
            dts += spans[t]
        ctts = _timing_runs(shifts, cn)
        stts = _timing_runs([spans[t] for t in pts], sn)
        if ctts and stts:
            copy.replace(cpos, len(ctts), ctts)
            copy.replace(spos, len(stts), stts)
        else:
            end = 0  # No space to rewrite both tables. Use the movie clock.
        copy.replace(header + 16, 4, end.to_bytes(4, "big"))
        device = QBuffer(player)
        device.setData(copy)
        device.open(QIODevice.ReadOnly)
        return device, [round(t * 1_000_000 / scale) for t in ordered]
    except ValueError:
        return None, ()
    finally:
        file.close()


class Deck(QWidget):
    changed = Signal(int)
    error = Signal(str)
    _more = Signal()

    def __init__(self):
        super().__init__()
        self._preview = None
        self._sample_pts = ()
        self.fps = 30
        self._pts = []
        self._ends = {}
        self._probe = None
        self._requested_us = None
        self._pending = 0
        self._step_ms = None
        self._opening = False
        self._preroll_us = 0
        self._more.connect(self._advance, Qt.QueuedConnection)
        self.screen = Monitor()
        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.65)
        # Publish only decoded frames that passed the requested timestamp.
        # Some FFmpeg backends land on an adjacent B-frame during VFR seeks.
        self._decoder = QVideoSink(self)
        self._decoder.videoFrameChanged.connect(self._decoded)
        # A paused seek can clear the sink or leave its frame unchanged.
        # In the latter case Qt never emits videoFrameChanged.
        self._seek_timer = QTimer(self)
        self._seek_timer.setSingleShot(True)
        self._seek_timer.setInterval(200)
        self._seek_timer.timeout.connect(self._exact_frame)
        self.player.setVideoSink(self._decoder)
        self.player.setAudioOutput(self.audio)
        self.sink.videoFrameChanged.connect(self.receive)
        self.player.errorOccurred.connect(lambda c, t: self.error.emit(t))
        self.player.playbackStateChanged.connect(self._resume)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        lay.addWidget(self.screen, 1)
        self.bar = QSlider(Qt.Horizontal)
        self.bar.setRange(0, 0)
        self.bar.sliderMoved.connect(self.seek)
        self.bar.sliderReleased.connect(lambda: self.seek(self.bar.value()))
        self.player.durationChanged.connect(lambda d: self.bar.setMaximum(int(d)))
        self.player.positionChanged.connect(self.position)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        lay.addLayout(row)
        self.timer = QLabel("00:00.000")
        self.timer.setObjectName("time")
        row.addWidget(self.timer)
        row.addStretch()
        for name, fn in [
            ("|◀", lambda: self.step(-1)),
            ("▶", self.toggle),
            ("▶|", lambda: self.step(1)),
        ]:
            b = QPushButton(name)
            b.clicked.connect(fn)
            row.addWidget(b)
            if name == "▶":
                self.play = b
        self.player.playbackStateChanged.connect(
            lambda s: self.play.setText("II" if s == QMediaPlayer.PlayingState else "▶")
        )
        row.addStretch()
        self.zoom = QComboBox()
        self.zoom.addItems(["Fit", "125%", "150%", "200%"])
        self.zoom.currentIndexChanged.connect(self.size_change)
        row.addWidget(self.zoom)
        b = QPushButton("⛶")
        b.clicked.connect(self.screen.full)
        row.addWidget(b)

    def size_change(self, i):
        self.screen.zoom = [1.0, 1.25, 1.5, 2.0][i]
        self.screen.update()

    def _decoded(self, frame):
        target = self._requested_us
        # Freeze the displayed frame while indexing it. A paused decoder
        # can still deliver queued frames before ffprobe finishes.
        if self._probe is not None and (self._pending or target is not None):
            return
        if target is not None:
            self._seek_timer.stop()
            if not frame.isValid() or abs(frame.startTime() - target) > 2:
                self._exact_frame()
                return
        elif self._step_ms is not None:
            # Late notifications from a previous seek must not overwrite
            # the confirmed frame while paused. Play and seek clear the pin.
            return
        elif self._opening and frame.isValid():
            self._opening = False
            if (
                frame.startTime() > 2
                and not self.player.position()
                and not self.player.isPlaying()
            ):
                # Media Foundation can add a decoder preroll to every PTS.
                # Check the first *source* timestamp, preserving audio leads.
                self._requested_us = 0
                self._exact_frame(first=frame)
                return
        self.sink.setVideoFrame(frame)

    def _exact_frame(self, first=None):
        """One indexed seek to a real decoded frame when Qt lands off target."""
        import re
        from PySide6.QtMultimedia import QVideoFrame

        target = self._requested_us
        if target is None or self._probe is not None:
            return
        source = Path(self.player.source().toLocalFile())
        job = self._probe = QProcess(self)

        def finish(*_):
            job.deleteLater()
            if self._probe is not job:
                return
            self._probe = None
            raw = bytes(job.readAllStandardOutput())
            log = bytes(job.readAllStandardError())
            base = re.search(rb"config in time_base:\s*(\d+)/(\d+)", log)
            pts = re.search(rb"\bn:\s*0\s+pts:\s*(-?\d+)", log)
            result = None
            if (
                base and pts and int(base[2])
                and not job.exitCode()
                and job.error() == QProcess.UnknownError
            ):
                actual = round(int(pts[1]) * int(base[1]) * 1_000_000 / int(base[2]))
                if abs(actual - target) <= 2 or (first is not None and actual >= 0):
                    from .rgb import read_frame

                    image = read_frame(raw)
                    if not image.isNull():
                        result = QVideoFrame(image.convertToFormat(QImage.Format_RGB32))
                        result.setStartTime(actual)
                        end = _neighbour(self._pts, actual, 1)
                        if end:
                            result.setEndTime(end)
            if result is None or not result.isValid():
                self._requested_us = None
                if first is not None:
                    self.sink.setVideoFrame(first)
                    return
                self._pending = 0
                self.error.emit("Не удалось точно перейти к кадру / Exact seek unavailable")
                return
            if first is not None:
                self._preroll_us = max(0, first.startTime() - actual)
                self._requested_us = actual
            self.sink.setVideoFrame(result)

        job.finished.connect(finish)
        job.errorOccurred.connect(finish)
        try:
            path = binary("ffmpeg")
        except Problem:
            finish()
            return
        # A reordered keyframe's DTS can precede the requested PTS. Seek
        # earlier, trim on the presentation clock, then verify the actual PTS.
        filters = (
            f"trim=start={max(0, target - 2) / 1e6:.6f},showinfo,"
            "scale='min(iw,3840)':'min(ih,3840)':force_original_aspect_ratio=decrease"
        )
        job.start(path, [
            "-nostdin", "-hide_banner", "-v", "info", "-threads", "2",
            "-copyts", "-start_at_zero", "-ss", f"{max(0, target - 1_000_000) / 1e6:.6f}",
            *source_options(source), "-i", str(source.resolve()), "-map", "0:v:0",
            "-an", "-frames:v", "1", "-vf", filters, "-threads", "1",
            "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-c:v", "ppm",
            "-f", "image2pipe", "-",
        ])

    def receive(self, frame):
        if frame.isValid():
            self.screen.image = frame.toImage()
            self.screen.update()
            if self._requested_us is not None:
                exact = abs(frame.startTime() - self._requested_us) <= 2
                self._requested_us = None
                if not exact:
                    self._pending = 0
                    self.error.emit("Неточный переход / Decoder returned another frame")
                self._step_ms = max(0, round(frame.startTime() / 1000))
                self.position(self._step_ms)
            if self._pending:
                self._more.emit()

    def position(self, t):
        if self._requested_us is not None or (self._probe is not None and self._pending):
            return
        if self._step_ms is not None:
            t = self._step_ms
        self.timer.setText(clock(t))
        if not self.bar.isSliderDown():
            self.bar.setValue(t)
        self.changed.emit(t)

    def toggle(self):
        if self.player.isPlaying():
            self.player.pause()
        elif not self.player.source().isEmpty():
            self.player.play()

    def _cancel_steps(self):
        self._seek_timer.stop()
        self._pending = 0
        self._step_ms = self._requested_us = None
        if self._probe is not None:
            job, self._probe = self._probe, None
            job.kill()

    def _resume(self, state):
        if state != QMediaPlayer.PausedState:
            self._cancel_steps()

    def step(self, delta):
        if not delta or self.player.source().isEmpty():
            return
        self.player.pause()
        if self.player.hasAudio() and not self.player.hasVideo():
            self.seek(round(self.player.position() + delta * 1000 / self.fps))
            return
        self._pending = max(-120, min(120, self._pending + delta))
        self._advance()

    def _advance(self, indexed=False):
        if not self._pending or self._probe or self._requested_us is not None:
            return
        frame = self.sink.videoFrame()
        if not frame.isValid():
            return  # Deferred until the first decoded frame.
        pts = frame.startTime()
        if self._step_ms is None and pts >= 0:
            pts = max(0, pts - self._preroll_us)
        delta = 1 if self._pending > 0 else -1
        if pts < 0 or (delta < 0 and pts == 0):
            self._pending = 0
            return
        next_us = _neighbour(self._pts, pts, delta)
        if next_us is None:
            if (
                delta > 0
                and frame.endTime() >= self.player.duration() * 1000 - 1000
                and self._pts
            ):
                self._pending = 0
                return
            if not indexed:
                self._read_pts(pts)
                return
            self._pending = 0
            self.error.emit("Нет метки кадра / No adjacent presentation timestamp")
            return
        # A reordered VFR stream may contain a gap between the preceding
        # QVideoFrame end and this PTS. Seek just past its decoded boundary:
        # Qt can still return the preceding frame at the exact millisecond.
        if frame.endTime() > pts:
            self._ends[pts] = frame.endTime()
        previous = _neighbour(self._pts, next_us, -1)
        # For a repaired preview the old boundary can be 100 ms before
        # the displayed frame. Resume its audio on the presentation clock.
        boundary = next_us
        if not self._sample_pts:
            boundary = min(next_us, self._ends.get(previous, next_us))
        pos = boundary // 1000 + 1 if boundary else 0
        if pos >= self.player.duration():
            self._pending = 0
            self.error.emit(
                "Кадр за пределами длительности / Frame beyond container duration"
            )
            return
        self._pending -= delta
        self._requested_us = next_us
        if self._preroll_us:
            # A seek in the backend's clock may clip the sample timestamp.
            # Keep playback in sync, but get the frame on the source clock.
            self._exact_frame()
            play_ms = (next_us + self._preroll_us) // 1000 + 1
            self.player.setPosition(min(play_ms, self.player.duration() - 1))
            return
        self._seek_timer.start()
        self.player.setPosition(pos)

    def _read_pts(self, pts):
        # Lazy, bounded, media-local probe. No whole-file decode or UI-thread wait.
        path = Path(self.player.source().toLocalFile())
        try:
            exe = binary("ffprobe")
        except Problem as ex:
            self._pending = 0
            self.error.emit(str(ex))
            return
        self._ends.clear()
        job = self._probe = QProcess(self)

        def finish(*_):
            job.deleteLater()
            if self._probe is not job:
                return
            self._probe = None
            if job.error() != QProcess.UnknownError or job.exitCode():
                self._pending = 0
                self.error.emit("Нет индекса кадров / Could not read video timestamps")
                return
            self._pts = _pts_index(
                bytes(job.readAllStandardOutput()).decode("ascii", "replace")
            )
            self._advance(indexed=True)

        job.finished.connect(finish)
        job.errorOccurred.connect(finish)
        job.start(
            exe,
            [
                "-v",
                "error",
                *source_options(path),
                "-select_streams",
                "v:0",
                "-read_intervals",
                f"{max(0,pts-1000000)/1000000:.6f}%+#1024",
                "-show_entries",
                "packet=pts_time:format=start_time",
                "-of",
                "compact=p=1:nk=1",
                str(path.resolve()),
            ],
        )

    def seek(self, ms):
        self._cancel_steps()
        self._opening = False
        ms = max(0, min(self.player.duration(), int(ms)))
        if (
            self._sample_pts and self.player.duration() > 0
            and not self.player.isPlaying()
            and not self.bar.isSliderDown()
        ):
            # The preceding frame may overlap this exact source timestamp.
            i = bisect_left(self._sample_pts, ms * 1000 - 500)
            if i < len(self._sample_pts) and round(self._sample_pts[i] / 1000) == ms:
                target = self._sample_pts[i]
                if target:
                    # At an exact boundary Qt may still show the previous frame.
                    ms = min(self.player.duration() - 1, target // 1000 + 1)
                try:
                    binary("ffmpeg")
                except Problem:
                    pass  # Plain Qt seeking remains available without the helper.
                else:
                    self._requested_us = target
                    self._seek_timer.start()
        self.player.setPosition(ms)

    def show_file(self, path, still=False, play=False):
        self._cancel_steps()
        self._pts = []
        self._preroll_us = 0
        self._opening = False
        self._ends.clear()
        self.player.stop()
        self.player.setSource(QUrl())
        if self._preview is not None:
            self._preview.close()
            self._preview.setData(b"")
            self._preview.deleteLater()
            self._preview, self._sample_pts = None, ()
        self.screen.image = QImage()
        self.screen.update()
        if not path:
            return
        if still:
            self.screen.image = QImage(str(path))
            self.screen.update()
            return
        self._opening = not play
        url = QUrl.fromLocalFile(str(path))
        self._preview, self._sample_pts = _preview_clip(Path(path), self.player)
        if self._preview is None:
            self.player.setSource(url)
        else:
            self.player.setSourceDevice(self._preview, url)
        if play:
            self.player.play()
        else:
            self.player.pause()
