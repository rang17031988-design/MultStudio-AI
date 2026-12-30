"""Offscreen acceptance of the frozen application, no user's desktop input."""

import tempfile, sys
from pathlib import Path
from .edit import atomic, new, clip
from .output import export
from .project import run, binary


def _play_probe(src, *, voice=False):
    """Render into a private sink in the offscreen smoke test only."""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
    from .voice_trial import Sample, audio_buffer

    loop = QEventLoop()
    player = QMediaPlayer()
    track = QAudioOutput()
    track.setMuted(True)
    player.setAudioOutput(track)
    frames = []
    sink = QVideoSink()
    sink.videoFrameChanged.connect(
        lambda f: (
            frames.append(f.startTime())
            if f.isValid() and not f.toImage().isNull()
            else None
        )
    )
    if not voice:
        player.setVideoSink(sink)

    def event(state):
        if state in (QMediaPlayer.EndOfMedia, QMediaPlayer.InvalidMedia):
            loop.quit()

    player.mediaStatusChanged.connect(event)
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(loop.quit)
    if voice:
        buf = audio_buffer(Sample(None, src.read_bytes(), 0), player)
        player.setSourceDevice(buf, QUrl("memory:/voice.wav"))
    else:
        player.setSource(QUrl.fromLocalFile(str(src)))
    guard.start(16000)
    player.play()
    if player.mediaStatus() != QMediaPlayer.InvalidMedia:
        loop.exec()
    guard.stop()
    ok = player.mediaStatus() == QMediaPlayer.EndOfMedia
    ok = ok and (player.hasAudio() if voice else len(frames) >= 15)
    player.stop()
    player.setSource(QUrl())
    if not ok:
        raise RuntimeError("Audio preview" if voice else "Video preview")


def runtime_report():
    """Only during an explicit frozen offscreen check in an isolated profile."""
    import json
    import os
    import ssl
    import pyexpat

    from .bootstrap import QT_PARTS, VC_PARTS, loaded
    from PySide6 import QtCore, __version__ as binding
    import shiboken6
    from .vision import cv_tools

    cv, np = cv_tools()
    internal = Path(sys._MEIPASS).resolve()
    system = (Path(os.environ["SystemRoot"]) / "System32").resolve()
    modules = {}
    groups = [
        (internal, [f"Qt6{k}.dll" for k in QT_PARTS] +
         ["pyside6.abi3.dll", "shiboken6.abi3.dll", "python314.dll", "cv2.pyd",
          "libcrypto-3.dll", "libssl-3.dll", "pyexpat.pyd", "qoffscreen.dll", "windowsmediaplugin.dll"]),
        (system, [k + ".dll" for k in VC_PARTS]),
    ]
    for root, files in groups:
        for name in files:
            p = loaded(name)
            if p is None:
                continue
            if not p.is_relative_to(root):
                raise RuntimeError("Unexpected DLL location: " + name)
            modules[name] = ("System32/" if root == system else "_internal/") + p.relative_to(root).as_posix()
    for name in ["Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "pyside6.abi3.dll", "shiboken6.abi3.dll"]:
        if name not in modules:
            raise RuntimeError("Missing runtime module: " + name)
    payload = dict(python=sys.version.split()[0], qt=QtCore.qVersion(), binding=binding,
                   shiboken=shiboken6.__version__, opencv=cv.__version__, numpy=np.__version__,
                   openssl=ssl.OPENSSL_VERSION, expat=pyexpat.EXPAT_VERSION, modules=modules)
    directory = Path(os.environ.get("MS_HOME", ""))
    if directory.is_absolute() and directory.is_dir() and not directory.is_symlink():
        with tempfile.NamedTemporaryFile(mode="w", prefix="self-check-", suffix=".json",
                                         encoding="utf-8", dir=directory, delete=False) as out:
            json.dump(payload, out, indent=2)


def packaged_check(app, ui):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        run(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=320x180:r=30:d=1",
                "-c:v",
                "libx264",
                str(p / "test.mp4"),
            ]
        )
        d = new()
        d.update(width=320, height=180, clips=[clip("test.mp4", 0, 1)])
        from .vision import cv_tools, haar
        from .conversation import Chat
        from .compare import Split
        from .copilot import prepare, change

        cv, np = cv_tools()
        if haar(cv).empty():
            raise RuntimeError("Haar missing")
        if not hasattr(cv, "dnn") or not hasattr(cv.dnn, "readNetFromONNX"):
            raise RuntimeError("DNN missing")
        if "--check-russian-voice" in sys.argv:
            from .speech import speak
            from .edit import media

            sample = p / "voice.wav"
            speak("Звуковая дорожка готова.", sample, *ui.model("Piper RU"))
            info = media(sample)
            if info[0] < 0.3 or not info[2]:
                raise RuntimeError("Russian voice unavailable")
            if "--check-preview" in sys.argv:
                _play_probe(sample, voice=True)
        ui.show()
        ui.reset(p, d)
        chat = Chat(ui)
        chat.pending = prepare("Сделай вертикальную версию", ui.doc)
        if change(p, d, chat.pending)[0]["height"] != 1920:
            raise RuntimeError("Assistant")
        if Split().z != 1:
            raise RuntimeError("Comparison")
        chat.deleteLater()
        ui.put(0.5)
        ui.split()
        ui.undo()
        assert len(ui.doc["clips"]) == 1
        meta = export(p, ui.doc, p / "out.mp4")
        if "--check-preview" in sys.argv:
            _play_probe(p / "out.mp4")
        app.processEvents()
        assert not ui.grab().isNull()
        ui.dirty = False
        ui.close()
        app.processEvents()
        if getattr(sys, "frozen", False) and sys.platform == "win32":
            runtime_report()
        return 0 if meta["streams"] else 2
