"""Short local Piper auditions. A preview never enters the media bin or history."""

from dataclasses import dataclass, field
import io
import json
from pathlib import Path
import subprocess
import tempfile
import wave

from PySide6.QtCore import QBuffer, QIODevice, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)
from .enrollment import local_stamp
from .inference import offline_env, resolve
from .model_sizes import MODELS
from .output import Cancelled
from .project import Problem, number
from .speech import token


EXAMPLES = {
    "Piper RU": "В 12 часов мы увидели старый замок.",
    "Piper": "At 12 o'clock we saw the old castle.",
}
LIMIT = 140


@dataclass(frozen=True)
class Request:
    voice: str
    text: str = field(repr=False)
    speed: float


@dataclass(frozen=True)
class Sample:
    request: Request
    wav: bytes = field(repr=False)
    duration: float


def _render(req, record, control):
    control.check()
    if (
        req.voice not in EXAMPLES
        or not req.text.strip()
        or len(req.text) > LIMIT
        or any(ord(c) < 32 for c in req.text)
    ):
        raise Problem("Invalid voice preview")
    number(req.speed, 0.5, 2, "Speed")
    if len(record) != 4:
        raise Problem("Invalid model")
    exe, model = map(Path, record[:2])
    companion = Path(str(model) + ".json")
    stamps = tuple(local_stamp(p) for p in (exe, model, companion))
    if stamps[2][2] > 1_000_000:
        raise Problem("Invalid voice config")
    # Use the same four-field enrolment as Editor.model. Hash both the engine
    # and weights here in the background, and check known voice sidecars too.
    resolve(record)
    control.check()
    for slot in EXAMPLES:
        weights, config = MODELS[slot].files
        if weights.sha == record[2] and token(companion) != config.sha:
            raise Problem("Voice config differs")
    rate = json.loads(companion.read_text(encoding="utf-8-sig"))["audio"]["sample_rate"]
    if type(rate) is not int or not 8000 <= rate <= 48000:
        raise Problem("Invalid sample rate")
    if stamps != tuple(local_stamp(p) for p in (exe, model, companion)):
        raise Problem("Changed voice")
    control.check()
    env = dict(
        offline_env(),
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
        PYTHONDONTWRITEBYTECODE="1",
    )
    # No user text on the command line and no paths from Piper on stderr.
    # Both the legacy Windows CLI and piper-tts support raw mono S16.
    with tempfile.TemporaryDirectory(prefix="voice-") as folder:
        with subprocess.Popen(
            [
                str(exe),
                "-m",
                str(model),
                "--length_scale",
                str(1 / req.speed),
                "--output_raw",
            ],
            cwd=folder,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as child:
            control.child = child
            try:
                control.check()
                pcm, _ = child.communicate(
                    (req.text.strip() + "\n").encode("utf-8"), timeout=45
                )
                control.check()
            finally:
                if child.poll() is None:
                    child.kill()
                control.child = None
            if (
                child.returncode
                or not 1000 <= len(pcm) <= 2 * rate * 45
                or len(pcm) % 2
                or not any(pcm)
            ):
                raise Problem("Invalid sample")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes(pcm)
    control.check()
    return Sample(req, buf.getvalue(), len(pcm) / (rate * 2))


def render(req, record, control):
    try:
        return _render(req, record, control)
    except Cancelled:
        raise
    except Exception:
        control.check()
        raise Problem(
            "Проверьте Piper, голос, JSON и длину фразы / Check Piper, voice, JSON and phrase length"
        ) from None


def audio_buffer(sample, parent):
    device = QBuffer(parent)
    device.setData(sample.wav)
    if not device.open(QIODevice.ReadOnly):
        raise Problem("Audio buffer")
    return device


class TrialDialog(QDialog):
    def __init__(self, editor, sample=None):
        super().__init__(editor)
        self.t = t = editor.tr2
        self.sample = sample
        self.player = self.device = None
        self.setWindowTitle(t("Проба озвучки|Voice preview"))
        self.resize(min(510, self.screen().availableGeometry().width()), 210)
        layout = QVBoxLayout(self)
        note = QLabel(
            t(
                "До 140 символов. Проба не добавляется в проект. Проверьте числа, ударения и темп.|Up to 140 characters. No changes to the project. Check numbers, stress and pace."
            )
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.voice = QComboBox()
        for key in EXAMPLES:
            if key in editor.conf:
                self.voice.addItem("Piper EN" if key == "Piper" else key, key)
        if not self.voice.count():
            raise Problem(
                t(
                    "Подключите Piper RU или Piper в меню «Речь и текст»|Connect Piper RU or Piper under Speech & text"
                )
            )
        self.text = QLineEdit()
        self.text.setMaxLength(LIMIT)
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.5, 2.0)
        self.speed.setSingleStep(0.05)
        self.speed.setSuffix(" ×")
        self.speed.setValue(1.0)
        if sample:
            self.voice.setCurrentIndex(self.voice.findData(sample.request.voice))
            self.speed.setValue(sample.request.speed)
            self.text.setText(sample.request.text)
        else:
            self.text.setText(EXAMPLES[self.voice.currentData()])
        form.addRow(t("Голос|Voice"), self.voice)
        form.addRow(t("Фраза|Phrase"), self.text)
        form.addRow(t("Скорость|Speed"), self.speed)
        layout.addLayout(form)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        self.play = QPushButton(t("Прослушать|Play"))
        self.make = QPushButton(t("Создать пробу|Synthesize"))
        close = QPushButton(t("Закрыть|Close"))
        for btn in (self.play, self.make, close):
            controls.addWidget(btn)
            btn.setAutoDefault(False)
        layout.addLayout(controls)
        self.make.clicked.connect(self.accept)
        close.clicked.connect(self.reject)
        self.play.clicked.connect(self.toggle)
        self.voice.currentIndexChanged.connect(self.changed_voice)
        self.text.textChanged.connect(self.update_state)
        self.speed.valueChanged.connect(self.update_state)
        self.finished.connect(self.release)
        self.update_state()

    def request(self):
        return Request(
            self.voice.currentData(), self.text.text().strip(), self.speed.value()
        )

    def changed_voice(self):
        if self.text.text() in EXAMPLES.values():
            self.text.setText(EXAMPLES[self.voice.currentData()])
        self.update_state()

    def update_state(self):
        if self.player:
            self.player.stop()
        req = self.request()
        current = self.sample is not None and req == self.sample.request
        self.play.setEnabled(current)
        self.make.setEnabled(bool(req.text) and not current)
        self.play.setDefault(current)
        self.make.setDefault(not current)
        if current:
            self.status.setText(
                f"{self.voice.currentText()}   ·   {req.speed:.2f} ×   ·   {self.sample.duration:.2f} "
                + self.t("с|s")
            )
        else:
            self.status.setText(f"{len(req.text)} / {LIMIT}")

    def toggle(self):
        if not self.sample or self.request() != self.sample.request:
            return
        if not self.player:
            self.device = audio_buffer(self.sample, self)
            self.player = QMediaPlayer(self)
            self.player.setAudioOutput(QAudioOutput(self))
            self.player.playbackStateChanged.connect(
                lambda s: self.play.setText(
                    self.t("Стоп|Stop")
                    if s == QMediaPlayer.PlayingState
                    else self.t("Прослушать|Play")
                )
            )
            self.player.errorOccurred.connect(
                lambda *_: self.status.setText(
                    self.t("Проверьте аудиовыход|Check the audio output")
                )
            )
            self.player.setSourceDevice(self.device, QUrl("memory:/voice.wav"))
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.stop()
        else:
            self.player.play()

    def release(self):
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())
            self.player.setAudioOutput(None)
            self.player = None
        if self.device:
            self.device.close()
            self.device.setData(b"")
            self.device = None
        self.sample = None


def audition(editor, sample=None):
    """Return control to Editor.run so its Stop button stays usable."""
    dlg = TrialDialog(editor, sample)
    try:
        if not dlg.exec():
            return
        req = dlg.request()
        record = tuple(editor.conf[req.voice])
    finally:
        dlg.deleteLater()
    editor.run(
        lambda: render(req, record, editor.ctrl),
        lambda result: audition(editor, result),
        True,
    )
