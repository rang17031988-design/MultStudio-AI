"""CFR and VFR integration checks on Qt's offscreen FFmpeg backend."""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


def exercise(source, mode):
    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import QApplication
    from multstudio.player import Deck, clock

    app = QApplication([])
    deck = Deck()
    deck.audio.setMuted(True)
    deck.fps = 24  # Intentionally differs from the preview file.
    result = []
    order = list(range(14)) + list(range(12, -1, -1))

    class Progress(QObject):
        advance = Signal()

        def move(self):
            if not result:
                deck.show_file(source)
                return
            if len(result) == len(order):
                app.quit()
                return
            deck.step(order[len(result)] - order[len(result) - 1])

        def frame(self, frame):
            if not frame.isValid():
                return
            # Verify the original ID encoded in the decoded pixels. A player's
            # reported seek position is not evidence that the image advanced.
            image = deck.screen.image
            if image.size().toTuple() != (160, 96):
                app.exit(8)
                return
            decoded = sum(
                (image.pixelColor(32 * bit + 16, 48).red() > 128) << bit
                for bit in range(5)
            )
            expected = order[len(result)]
            tick = (
                expected
                if mode == "cfr"
                else expected + expected // 2 + 2 * (expected // 3)
            )
            pts = round(1_000_000 * tick / 30)
            ms = round(pts / 1000)
            print(expected, decoded, frame.startTime(), deck.bar.value(), flush=True)
            if (
                decoded != expected
                or abs(frame.startTime() - pts) > 2
                or deck.bar.value() != ms
                or deck.timer.text() != clock(ms)
            ):
                app.exit(9)
                return
            result.append(decoded)
            self.advance.emit()

        def error(self, text):
            print(text, flush=True)
            app.exit(10)

    driver = Progress()
    driver.advance.connect(driver.move, Qt.QueuedConnection)
    deck.error.connect(driver.error)
    deck.sink.videoFrameChanged.connect(driver.frame)
    driver.advance.emit()
    code = app.exec()
    deck.show_file(None)
    if code or result != order:
        raise AssertionError((code, result))


def exercise_playback(source):
    """Check decoded picture and audio timestamps, not the EndOfMedia signal alone."""
    from PySide6.QtCore import QTimer
    from PySide6.QtMultimedia import QAudioBufferOutput, QMediaPlayer
    from PySide6.QtWidgets import QApplication
    from multstudio.player import Deck

    app = QApplication([])
    deck = Deck()
    deck.audio.setMuted(True)
    tap = QAudioBufferOutput()
    deck.player.setAudioBufferOutput(tap)
    original = source.read_bytes()
    pictures, samples, errors = [], [], []
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: app.exit(8))

    def video(frame):
        if not frame.isValid():
            return
        image = deck.screen.image
        n = sum((image.pixelColor(32 * b + 16, 48).red() > 128) << b for b in range(5))
        pictures.append((n, frame.startTime(), deck.bar.value()))
        if len(pictures) == 1:
            QTimer.singleShot(0, (lambda: deck.seek(300)) if resume else deck.toggle)
        elif resume and len(pictures) == 2:
            QTimer.singleShot(0, lambda: deck.step(1))
        elif resume and len(pictures) == 3:
            QTimer.singleShot(0, deck.toggle)

    def audio(buffer):
        if buffer.frameCount():
            samples.append((buffer.startTime(), buffer.frameCount()))

    def status(state):
        if state == QMediaPlayer.EndOfMedia:
            app.quit()

    deck.sink.videoFrameChanged.connect(video)
    tap.audioBufferReceived.connect(audio)
    deck.player.mediaStatusChanged.connect(status)
    deck.error.connect(errors.append)
    for resume in (False, True):
        pictures.clear()
        samples.clear()
        watchdog.start(8000)
        deck.show_file(source)
        code = app.exec()
        watchdog.stop()
        deck.show_file(None)
        ids = [row[0] for row in pictures]
        print("resume" if resume else "linear", pictures, samples[:1], samples[-1:])
        if code or errors or not samples or source.read_bytes() != original:
            raise AssertionError((code, errors, ids))
        if resume:
            # One repeat of the pinned frame on resuming is allowed.
            if ids not in ([0, 5, *range(6, 14)], [0, 5, 6, *range(6, 14)]):
                raise AssertionError(ids)
            if [r[2] for r in pictures[1:3]] != [300, 433]:
                raise AssertionError(pictures[:3])
        elif ids != list(range(14)):
            raise AssertionError(ids)
        for n, pts, _ in pictures:
            tick = n + n // 2 + 2 * (n // 3)
            if abs(pts - round(1_000_000 * tick / 30)) > 2:
                raise AssertionError((n, pts))
        # At resume the first decoded AAC packet may start before the seek.
        first = samples[0][0]
        if (not resume and first != 0) or (resume and abs(first - 433333) > 21334):
            raise AssertionError(first)
        frames = 0
        for pts, count in samples:
            if abs(pts - first - round(frames * 1_000_000 / 48000)) > 2:
                raise AssertionError((pts, frames))
            frames += count
        if abs(first + round(frames * 1_000_000 / 48000) - 950000) > 2:
            raise AssertionError((first, frames))


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
class Step(unittest.TestCase):
    def test_packet_order_and_time_offset(self):
        from multstudio.player import _neighbour, _pts_index

        pts = _pts_index(
            "packet|1.000000\npacket|1.100000\npacket|1.033333\n"
            "packet|N/A\npacket|1.100000\nformat|1.000000"
        )
        self.assertEqual(pts, [0, 33333, 100000])
        self.assertEqual(_neighbour(pts, 33334, -1), 0)
        self.assertEqual(_neighbour(pts, 33333, 1), 100000)
        self.assertIsNone(_neighbour(pts, 33333, 2))
        self.assertIsNone(_neighbour(pts, 90000, 1))
        self.assertIsNone(_neighbour(pts, 0, -1))

    def test_pixel_ids_in_both_directions(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe required")
        data = b"".join(
            b"".join(bytes([231 if i >> bit & 1 else 18]) * 32 for bit in range(5)) * 96
            for i in range(14)
        )
        with tempfile.TemporaryDirectory() as work:
            for mode in ("cfr", "vfr", "vfr-b"):
                with self.subTest(mode=mode):
                    path = Path(work) / (mode + ".mp4")
                    vf = (
                        []
                        if mode == "cfr"
                        else ["-vf", "setpts=N+floor(N/2)+2*floor(N/3)"]
                    )
                    audio = (
                        [
                            "-f",
                            "lavfi",
                            "-i",
                            "anullsrc=r=48000:cl=stereo:d=0.95",
                            "-c:a",
                            "aac",
                        ]
                        if mode == "vfr-b"
                        else []
                    )
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-v",
                            "error",
                            "-f",
                            "rawvideo",
                            "-pix_fmt",
                            "gray",
                            "-video_size",
                            "160x96",
                            "-framerate",
                            "30",
                            "-i",
                            "-",
                            *audio,
                            *vf,
                            "-pix_fmt",
                            "yuv420p",
                            "-fps_mode",
                            "vfr",
                            "-c:v",
                            "libx264",
                            "-threads",
                            "2",
                            "-g",
                            "7",
                            "-bf",
                            "0" if mode == "vfr" else "2",
                            "-crf",
                            "16",
                            str(path),
                        ],
                        input=data,
                        check=True,
                        timeout=30,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    # Isolate callbacks and the multimedia backend from other tests.
                    env = dict(
                        os.environ,
                        QT_QPA_PLATFORM="offscreen",
                        QT_MEDIA_BACKEND="ffmpeg",
                    )
                    env["PYTHONPATH"] = (
                        str(Path(__file__).resolve().parents[1])
                        + os.pathsep
                        + env.get("PYTHONPATH", "")
                    )
                    scenarios = (mode, "playback") if mode == "vfr-b" else (mode,)
                    for scenario in scenarios:
                        check = subprocess.run(
                            [
                                sys.executable,
                                str(Path(__file__).resolve()),
                                str(path),
                                scenario,
                            ],
                            env=env,
                            timeout=30,
                            capture_output=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        self.assertEqual(
                            check.returncode, 0, check.stdout[-1100:] + check.stderr[-600:]
                        )
                        if os.environ.get("MS_STEP_LOG"):
                            print(scenario, check.stdout.decode("utf8", "replace"))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[2] in ("cfr", "vfr", "vfr-b"):
        exercise(Path(sys.argv[1]), sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[2] == "playback":
        exercise_playback(Path(sys.argv[1]))
    else:
        unittest.main()
