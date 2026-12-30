"""MultStudio AI desktop. Model changes go through History; workers never touch widgets."""

import collections
import sys, os, copy, json, tempfile, threading, hashlib, time, traceback, subprocess, shutil
from pathlib import Path

# Scope to this editor. Qt's D3D11 preview pool and Vulkan can compete on 4 GiB cards.
# FFmpeg export remains free to use QSV/NVENC.
if sys.platform == "win32":
    os.environ.setdefault("QT_FFMPEG_DECODING_HW_DEVICE_TYPES", ",")
    if getattr(sys, "frozen", False):
        os.environ.setdefault("QT_MEDIA_BACKEND", "windows")
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QScrollArea,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QInputDialog,
    QSlider,
    QProgressBar,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QVBoxLayout,
    QDialog,
    QDialogButtonBox,
    QStyle,
)
from PySide6.QtCore import QPoint, Qt, Signal, QObject, QSize, QStandardPaths, QUrl
from PySide6.QtGui import QIcon, QImage, QAction, QKeySequence, QPixmap
from .widgets import bar, button, label, combo, form, ask, read_all, sheet, emblem
from . import edit as ed, auto, speech, styles, jobs
from .player import Deck, clock
from .tracks import Tracks
from .filters import PRESETS
from .output import export, Control, Cancelled, estimate, FORMATS
from .project import binary, source_options, ENGINES, Problem
from .vision import follow
from . import free_tools as tools


def profile():
    return Path(
        os.getenv("MS_HOME")
        or QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
    )


def card(path, waveform=False):
    seconds, video, audio, w, h = ed.media(path)
    pic = b""
    if video:
        p = subprocess.run(
            [
                binary("ffmpeg"),
                "-v",
                "error",
                "-nostdin",
                *source_options(path),
                "-i",
                str(path),
                "-vframes",
                "1",
                "-vf",
                "scale=224:140:force_original_aspect_ratio=decrease",
                "-f",
                "image2pipe",
                "-c:v",
                "png",
                "-",
            ],
            capture_output=True,
            timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        pic = p.stdout
    return (
        seconds,
        video,
        audio,
        w,
        h,
        pic,
        auto.overview(path, seconds) if audio and waveform else [],
    )


class Bus(QObject):
    done = Signal(object, object)
    tick = Signal(str, float)
    page = Signal(int, object, int)
    assets = Signal(object, object, object)


class Editor(QMainWindow):
    def __init__(self):
        super().__init__()
        if QApplication.platformName() == "offscreen" and os.name == "nt":
            from PySide6.QtGui import QFontDatabase

            for f in (
                "segoeui",
                "segoeuib",
                "seguisb",
                "seguisym",
                "consola",
                "consolab",
            ):
                QFontDatabase.addApplicationFont(
                    str(Path(os.environ["SystemRoot"]) / "Fonts" / (f + ".ttf"))
                )
        self.setWindowTitle("MultStudio AI 2.0   /   RC 4")
        self.setWindowIcon(QIcon(emblem()))
        self.resize(1420, 930)
        self.setAcceptDrops(True)
        self.prefs = profile() / "settings.json"
        from uuid import uuid4

        self.recovery = profile() / "sessions" / uuid4().hex / "recovery.json"
        try:
            self.conf = json.loads(self.prefs.read_text(encoding="utf8"))
        except (ValueError, OSError):
            self.conf = {}
        self.eng = self.conf.get("eng", False)
        self.light = self.conf.get("light", False)
        self.setStyleSheet(sheet(self.light))
        self.hist = ed.History()
        from .dub import Draft

        self.translation_draft = Draft()
        self.base = None
        self.path = None
        self.revision = None
        self.copied = None
        self.more = []
        self.dirty = False
        self.view = ""
        self.ctrl = None
        self.gen = 0
        self.cards = {}
        self.recipe_export = {}
        self.temp = tempfile.TemporaryDirectory(prefix="multstudio-")
        from .segments import Segments

        self.segments = Segments(self.temp.name)
        self.bus = Bus(self)
        self.bus.done.connect(self.completed)
        self.bus.tick.connect(self.tick)
        from PySide6.QtCore import QTimer

        self.no_progress = QTimer(self)
        self.no_progress.setSingleShot(True)
        self.no_progress.timeout.connect(self.report_stall)
        self.export_stage = ""
        self.pending = collections.deque()
        self.failed = set()
        self.required = {}
        self.loaded = collections.OrderedDict()
        self.decoding = False
        self.bus.assets.connect(self.finish_card)
        self.bus.page.connect(self._queued_page, Qt.QueuedConnection)
        self.layout_editor()
        self.menus()
        self.show_doc()

    def tr2(self, t):
        return t.split("|")[-1 if self.eng else 0]

    @property
    def doc(self):
        return self.hist.doc

    @property
    def more(self):
        return self.hist.variants

    @more.setter
    def more(self, value):
        self.hist.variants = value

    def safe(self, f, *args):
        try:
            return f(*args)
        except Exception as e:
            self.warn(e)

    def warn(self, e):
        try:
            self._show_warning(e)
        except MemoryError:
            # Even constructing a warning dialog can fail under memory pressure.
            self.status.setText(self.tr2(
                "RAM · Не хватает памяти. Закройте ненужные приложения."
                "|RAM · Memory is low. Close unused apps."
            ))

    def _show_warning(self, e):
        from .diagnostics import log_error

        code, message = log_error(profile(), e, self.eng)
        self.status.setText(f"{code} · {message}")
        box = QMessageBox(self)
        box.setWindowTitle("MultStudio · " + code)
        box.setIcon(QMessageBox.Warning)
        box.setTextFormat(Qt.PlainText)
        box.setText(message)
        box.setInformativeText(
            self.tr2(
                "Технические подробности могут содержать имена файлов и личные данные. Проверьте их перед передачей.|Technical details may contain filenames or private data. Review before sharing."
            )
        )
        from .output import RenderFailure

        jump = None
        if isinstance(e, RenderFailure) and e.position is not None:
            detail = (
                self.tr2("Последняя отметка кодера|Last encoder timestamp")
                + f" · {e.position:.3f} s"
            )
            if e.effects:
                detail += "\n" + "\n".join(e.effects)
            detail += "\n" + self.tr2(
                "Место сбоя может отличаться.|The actual fault may be elsewhere."
            )
            box.setText(message + "\n\n" + detail)
            if e.matches(self.doc):
                box.setStandardButtons(QMessageBox.Close)
                jump = box.addButton(
                    self.tr2("К отметке|Go to timestamp"), QMessageBox.ActionRole
                )
        from .diagnostics import details

        box.setDetailedText(details(e, self.eng))
        box.exec()
        if jump is not None and box.clickedButton() is jump and e.matches(self.doc):
            # Move only the cursor. Do not select or play media on an error path.
            self.put(e.position)
            if self.view == "@":
                self.deck.seek(round(e.position * 1000))

    def act(self, row, title, fn, role=""):
        b = button(self.tr2(title), lambda: self.safe(fn), role)
        row.addWidget(b)
        return b

    def layout_editor(self):
        t = self.tr2
        body, col = bar(True, 9, 7)
        self.surface = body
        viewport = QScrollArea()
        viewport.setWidgetResizable(True)
        viewport.setWidget(body)
        self.setCentralWidget(viewport)
        top, r = bar(False, 9, 9, "header")
        col.addWidget(top)
        badge = label("")
        badge.setPixmap(emblem(34))
        r.addWidget(badge)
        r.addWidget(label("MultStudio AI", "heading"))
        r.addWidget(label("2.0   RC 4", "violet"))
        r.addSpacing(15)
        self.project_title = label("", "dim")
        r.addWidget(self.project_title, 1)
        self.act(r, "Открыть|Open", self.open)
        self.act(r, "Сохранить|Save", self.save)
        self.act(r, "Помощник|Assistant", self.chat, "ai")
        self.act(r, "Автомонтаж|Auto edit", self.assistant)
        self.act(r, "Экспорт|Export", self.render, "cta")
        vs = QSplitter(Qt.Vertical)
        col.addWidget(vs, 1)
        hs = QSplitter()
        vs.addWidget(hs)
        left, box = bar(True, 11, 8, "card")
        hs.addWidget(left)
        left.setMinimumWidth(207)
        wr, r = bar()
        box.addWidget(wr)
        r.addWidget(label(t("Медиа|Media"), "heading"))
        r.addStretch()
        self.act(r, "+ Импорт|+ Import", self.import_files)
        from PySide6.QtWidgets import QLineEdit

        self.media_filter = QLineEdit()
        self.media_filter.setClearButtonEnabled(True)
        self.media_filter.setPlaceholderText(t("Найти файл…|Filter files…"))
        self.media_filter.setAccessibleName(self.media_filter.placeholderText())
        self.media_filter.textChanged.connect(self.filter_media)
        box.addWidget(self.media_filter)
        self.library = QListWidget()
        self.library.setIconSize(QSize(78, 54))
        self.library.setSpacing(2)
        self.library.setUniformItemSizes(True)
        self.library.verticalScrollBar().valueChanged.connect(self.load_visible)
        self.library.setMinimumWidth(170)
        self.library.itemClicked.connect(
            lambda i: self.safe(self.preview, i.data(Qt.UserRole))
        )
        self.library.itemDoubleClicked.connect(
            lambda i: self.safe(self.insert, i.data(Qt.UserRole))
        )
        box.addWidget(self.library)
        self.act(
            box,
            "+ На дорожку|+ Add to timeline",
            lambda: (
                self.insert(self.library.currentItem().data(Qt.UserRole))
                if self.library.currentItem()
                else self.import_files()
            ),
        )
        mid, box = bar(True, 8, 2, "card")
        hs.addWidget(mid)
        wr, r = bar()
        box.addWidget(wr)
        self.monitor_label = label(t("Просмотр|Preview"), "heading")
        r.addWidget(self.monitor_label)
        r.addStretch()
        self.act(r, "Исходник|Source", self.source)
        self.act(r, "Монтаж|Sequence", self.proxy, "ai")
        self.deck = Deck()
        box.addWidget(self.deck)
        self.deck.screen.hint = t(
            "Добавьте медиа или откройте проект|Import media or open a project"
        )
        self.deck.changed.connect(self.playhead)
        self.deck.error.connect(lambda x: self.status.setText(x))
        right, box = bar(True, 9, 6, "card")
        hs.addWidget(right)
        right.setMinimumWidth(252)
        wr, r = bar()
        box.addWidget(wr)
        r.addWidget(label(t("Клип|Inspector"), "heading"))
        r.addStretch()
        self.parts = combo(
            t("Монтаж|Edit").split()
            + [
                t(s)
                for s in (
                    "Движение|Motion",
                    "Цвет|Colour",
                    "Эффекты|Effects",
                    "Звук|Audio",
                    "Холст|Canvas",
                )
            ]
        )
        r.addWidget(self.parts)
        self.parts.currentIndexChanged.connect(self.inspector)
        self.info = label("", "dim")
        box.addWidget(self.info)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        box.addWidget(self.scroll)
        self.apply_button = self.act(box, "Применить|Apply", self.apply, "cta")
        hs.setSizes([255, 810, 310])
        hs.setStretchFactor(1, 1)
        low, box = bar(True, 8, 6, "card")
        vs.addWidget(low)
        wr, r = bar()
        box.addWidget(wr)
        self.pos = label("00:00.000", "time")
        r.addWidget(self.pos)
        r.addSpacing(6)
        for n, f in [
            ("↶", self.undo),
            ("↷", lambda: self.undo(True)),
            ("Разрез|Split", self.split),
            ("Копия|Duplicate", self.duplicate),
            ("Удалить|Delete", self.remove),
            ("Титры|Captions", self.cues),
        ]:
            self.act(r, n, f)
        r.addStretch()
        self.act(r, "Привязка|Snap", self.snap).setCheckable(True)
        r.itemAt(r.count() - 1).widget().setChecked(True)
        r.addWidget(label("−"))
        z = QSlider(Qt.Horizontal)
        z.setRange(3, 240)
        z.setValue(69)
        z.setFixedWidth(105)
        r.addWidget(z)
        r.addWidget(label("+"))
        z.valueChanged.connect(self.zoom)
        self.tracks = Tracks()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(self.tracks)
        box.addWidget(area)
        self.tracks.chosen.connect(lambda i: self.safe(self.select, i))
        self.tracks.moved.connect(lambda *a: self.safe(self.move, *a))
        self.tracks.scrub.connect(lambda t: self.safe(self.seek, t))
        vs.setSizes([535, 313])
        vs.setStretchFactor(0, 1)
        footer, r = bar()
        col.addWidget(footer)
        self.status = label(
            t("Готово   ·   Ctrl+I для импорта|Ready   ·   Ctrl+I to import"), "dim"
        )
        self.status.setTextFormat(Qt.PlainText)
        self.status.setMinimumWidth(10)
        r.addWidget(self.status, 1)
        self.progress = QProgressBar()
        self.progress.setFixedSize(156, 18)
        r.addWidget(self.progress)
        self.progress.hide()
        self.stop = self.act(r, "Отмена|Cancel", lambda: self.ctrl.cancel())
        self.stop.hide()
        self.stats = label("", "dim")
        r.addWidget(self.stats)

        self.deck.screen.hint = t("Ctrl+I   ·   Импорт медиа|Ctrl+I   ·   Import media")
        self.hs = hs
        self.vs = vs
        self.sides = (left, right)
        self.views = (mid, low)
        self.tracks.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tracks.customContextMenuRequested.connect(self.timeline_menu)
        self.library.setContextMenuPolicy(Qt.CustomContextMenu)
        self.library.customContextMenuRequested.connect(self.media_menu)
        from PySide6.QtWidgets import QPushButton

        for b in self.findChildren(QPushButton):
            names = {
                "↶": "Отменить|Undo",
                "↷": "Повторить|Redo",
                "▶": "Воспроизвести|Play",
                "▶|": "Следующий кадр|Next frame",
                "|◀": "Предыдущий кадр|Previous frame",
                "⛶": "Полный экран|Fullscreen",
            }
            b.setAccessibleName(t(names.get(b.text(), b.text())))
            if not b.toolTip():
                b.setToolTip(b.accessibleName())
        self.set_simple(self.conf.get("simple", False), False)

    def set_simple(self, value, save=True):
        self.conf["simple"] = value
        self.sides[1].setVisible(not value)
        if save:
            ed.atomic(self.prefs, self.conf)
        if hasattr(self, "status"):
            self.status.setText(
                self.tr2(
                    "Импорт → Шаблоны → Автомонтаж → Экспорт|Import → Templates → Auto edit → Export"
                )
                if value
                else self.tr2("Монтаж · Ctrl+K для поиска|Edit · Ctrl+K for commands")
            )

    def filter_media(self, text):
        needle = text.casefold()
        for name, (item, _) in self.cards.items():
            item.setHidden(needle not in name.casefold())
        self.load_visible()

    def media_menu(self, pos):
        from PySide6.QtWidgets import QMenu

        it = self.library.itemAt(pos)
        if not it:
            return
        m = QMenu(self)
        n = it.data(Qt.UserRole)
        m.addAction(self.tr2("На шкалу|Insert")).triggered.connect(
            lambda: self.safe(self.insert, n)
        )
        m.addAction(self.tr2("Просмотреть|Preview")).triggered.connect(
            lambda: self.safe(self.preview, n)
        )
        m.exec(self.library.mapToGlobal(pos))
        m.deleteLater()

    def timeline_menu(self, pos):
        from PySide6.QtWidgets import QMenu

        m = QMenu(self)
        for i in reversed(range(len(self.doc["clips"]))):
            if self.tracks.rect_for(i).contains(pos):
                self.select(i)
                self.put(max(0, (pos.x() - 77) / self.tracks.pps))
                break
        else:
            return
        for title, fn in [
            ("Разрез|Split", self.split),
            ("Копия|Duplicate", self.duplicate),
            ("Заменить исходник|Relink", self.relink),
            ("Удалить|Delete", self.remove),
        ]:
            m.addAction(self.tr2(title)).triggered.connect(
                lambda _=False, fn=fn: self.safe(fn)
            )
        m.exec(self.tracks.mapToGlobal(pos))
        m.deleteLater()

    def palette_search(self):
        from PySide6.QtWidgets import QLineEdit

        q = QDialog(self)
        q.setWindowTitle(self.tr2("Команды|Commands"))
        box = QVBoxLayout(q)
        search = QLineEdit()
        search.setPlaceholderText(
            self.tr2("Название команды или клавиши|Command or shortcut")
        )
        items = QListWidget()
        box.addWidget(search)
        box.addWidget(items)
        choices = []
        for a in self.menuBar().findChildren(QAction):
            if a.menu() or a.isSeparator() or not a.isEnabled() or not a.text():
                continue
            if a.shortcut().toString() == "Ctrl+K":
                continue
            choices.append(a)
            items.addItem(a.text() + "    " + a.shortcut().toString())

        def refresh(text):
            start = -1
            for i in range(len(choices)):
                hide = text.casefold() not in items.item(i).text().casefold()
                items.item(i).setHidden(hide)
                if start < 0 and not hide:
                    start = i
            items.setCurrentRow(start)

        refresh("")
        search.textChanged.connect(refresh)
        search.returnPressed.connect(q.accept)
        items.itemActivated.connect(q.accept)
        q.resize(510, 400)
        if q.exec() == QDialog.Accepted and items.currentRow() >= 0:
            choices[items.currentRow()].trigger()
        q.deleteLater()

    def menus(self):
        from .brush import paint
        from .word_dialog import edit_word_times
        from .rife_ui import interpolate_selected
        from .quick_edits_ui import caption_at_playhead, batch_attributes
        from .quotes_ui import choose_interview
        from .voice_trial import audition
        from .caption_layers import settings as track_settings

        def menu(name, items):
            m = self.menuBar().addMenu(self.tr2(name))
            for title, f, key in items:
                a = m.addAction(self.tr2(title))
                a.triggered.connect(lambda _, fn=f: self.safe(fn))
                if key:
                    a.setShortcut(QKeySequence(key))
            return m

        recent = menu(
            "Файл|File",
            [
                ("Новый|New", self.clear, "Ctrl+N"),
                ("Открыть|Open", self.open, "Ctrl+O"),
                ("Восстановить|Recover", self.recover, ""),
                ("Сохранить|Save", self.save, "Ctrl+S"),
                ("Сохранить как|Save as", lambda: self.save(True), "Ctrl+Shift+S"),
                ("Импорт|Import", self.import_files, "Ctrl+I"),
                (
                    "Собрать папку с исходниками…|Collect project and media…",
                    self.collect_media,
                    "",
                ),
                (
                    "Проверить копию проекта…|Verify collected project…",
                    self.verify_media,
                    "",
                ),
                ("Экспорт|Export", self.render, "Ctrl+E"),
            ],
        ).addMenu(self.tr2("Последние|Recent"))
        for path in self.conf.get("recent", []):
            recent.addAction(Path(path).name).triggered.connect(
                lambda _, p=path: self.safe(self.open, p)
            )
        menu(
            "Правка|Edit",
            [
                ("Отменить|Undo", self.undo, "Ctrl+Z"),
                ("Повторить|Redo", lambda: self.undo(True), "Ctrl+Y"),
                ("Разрезать|Split", self.split, "Ctrl+B"),
                ("Склеить|Join", self.join, ""),
                (
                    "Скопировать эффект…|Copy one effect…",
                    lambda: tools.choose_effect(self),
                    "",
                ),
                (
                    "Вставить эффект|Paste one effect",
                    lambda: tools.apply_effect(self),
                    "",
                ),
                (
                    "Применить к дорожке…|Paste effect on track…",
                    lambda: tools.apply_to_track(self),
                    "",
                ),
                (
                    "Свойства выбранных клипов…|Batch clip settings…",
                    lambda: batch_attributes(self),
                    "",
                ),
                ("Копировать|Copy", self.copy_clip, "Ctrl+Shift+C"),
                ("Вставить|Paste", self.paste, "Ctrl+Shift+V"),
                ("Дублировать|Duplicate", self.duplicate, "Ctrl+D"),
                ("Удалить|Delete", self.remove, "Ctrl+Del"),
                ("Пуск / пауза|Play / pause", self.deck.toggle, "Space"),
                (
                    "Предыдущий кадр|Previous frame",
                    lambda: self.deck.step(-1),
                    "Alt+Left",
                ),
                ("Следующий кадр|Next frame", lambda: self.deck.step(1), "Alt+Right"),
            ],
        )
        menu(
            "Инструменты|Tools",
            [
                ("Помощник монтажа…|Edit assistant…", self.chat, "Ctrl+J"),
                ("Мастер генерации…|Generation wizard…", self.generative, "Ctrl+G"),
                ("Параметры из ComfyUI…|ComfyUI preset…", self.comfy, ""),
                (
                    "Нейроувеличение и сравнение…|Neural upscale and compare…",
                    self.neural,
                    "",
                ),
                ("Автомонтаж|Auto edit", self.assistant, "Ctrl+M"),
                (
                    "Проверить проект для MP4|Check project for MP4",
                    lambda: tools.check_project(self),
                    "",
                ),
                (
                    "Смягчить стыки звука|Smooth audio cuts",
                    lambda: tools.apply(self, tools.smooth(self.doc)),
                    "",
                ),
                (
                    "9∶16 без обрезки|9∶16 without cropping",
                    lambda: tools.apply(self, tools.safe_portrait(self.doc)),
                    "",
                ),
                ("Анализ клипа|Analyse clip", self.analyse, ""),
                ("Удалить паузы|Remove pauses", self.trim_silence, ""),
                (
                    "Выбрать объекты…|Pick subjects…",
                    lambda: self.reframe(False, True),
                    "",
                ),
                (
                    "Ключевые кадры и траектория…|Keyframes and tracking…",
                    self.focus_edit,
                    "",
                ),
                ("Фон человека…|Person matte…", self.background, ""),
                ("Кисть и переход…|Brush and reveal…", lambda: paint(self), ""),
                ("Следить за движением|Follow motion", lambda: self.reframe(False), ""),
                ("Кадрировать по лицу|Follow face", lambda: self.reframe(True), ""),
                ("Улучшить|Enhance", self.improve, ""),
                (
                    "Удвоить частоту кадров · RIFE…|Double frame rate · RIFE…",
                    lambda: interpolate_selected(self),
                    "",
                ),
                ("Извлечь звук|Extract audio", self.extract, ""),
                (
                    "Нейросети и подключения…|AI models and connections…",
                    self.connections,
                    "Ctrl+Alt+M",
                ),
            ],
        )
        menu(
            "Речь и текст|Speech && text",
            [
                ("Сдвинуть субтитры…|Shift captions…", lambda: tools.offset(self), ""),
                (
                    "Надпись у курсора…|Caption at playhead…",
                    lambda: caption_at_playhead(self),
                    "",
                ),
                (
                    "Дорожки субтитров…|Caption tracks…",
                    lambda: track_settings(self),
                    "",
                ),
                ("Титры|Edit captions", self.cues, "Ctrl+T"),
                ("Взять субтитры|Import subtitles", self.import_cues, ""),
                ("Выгрузить субтитры|Export subtitles", self.export_cues, ""),
                (
                    "Привязать слова по JSON…|Align words from JSON…",
                    self.align_json,
                    "",
                ),
                ("Тайминг слов…|Word timing…", lambda: edit_word_times(self), ""),
                ("Распознать речь|Transcribe speech", self.transcribe, ""),
                (
                    "Перевести на английский|Translate to English",
                    lambda: self.transcribe(True),
                    "",
                ),
                ("Синхронизировать звук…|Sync recording…", self.sync_recording, ""),
                ("Проба озвучки…|Voice preview…", lambda: audition(self), ""),
                ("Озвучить|Read aloud", self.dub, ""),
                ("Озвучить по титрам…|Dub captions…", self.timed_voice, ""),
                ("Локальные модели|Local models", self.models, ""),
                (
                    "Установить или убрать копии моделей…|Install or remove model copies…",
                    self.manage_weights,
                    "",
                ),
            ],
        )
        menu(
            "Шаблоны|Templates",
            [
                (
                    k if self.eng else styles.MENU_RU[k],
                    lambda n=k: self.template(styles.BUILTINS[n]),
                    "",
                )
                for k in styles.BUILTINS
            ]
            + [
                ("Загрузить шаблон|Load preset", self.load_template, ""),
                ("Сохранить шаблон|Save preset", self.save_template, ""),
                ("Применить расширение…|Apply recipe…", self.recipe, ""),
                ("Цветовой LUT…|Colour LUT…", self.grade, ""),
                ("Найти перемещённые файлы…|Locate missing files…", self.locate, ""),
                ("Заменить исходник…|Relink source…", self.relink, ""),
                ("Производительность…|Performance…", self.performance, ""),
                ("Модели и оборудование|Models and hardware", self.resources, ""),
            ],
        )
        from .screenplay_ui import script_dialog
        from .catalog_ui import catalog_dialog, cover_dialog, brand_dialog
        from .transcript_ui import workspace
        from .insights import suggest

        menu(
            "Студия|Studio",
            [
                ("Поиск команд…|Find command…", self.palette_search, "Ctrl+K"),
                (
                    "Видео по сценарию…|Script to video…",
                    lambda: script_dialog(self),
                    "",
                ),
                ("Лучшие моменты…|Highlights…", lambda: suggest(self), "Ctrl+Shift+H"),
                (
                    "Расшифровка и Shorts…|Transcript and Shorts…",
                    lambda: workspace(self),
                    "Ctrl+Shift+T",
                ),
                (
                    "Короткая версия интервью…|Interview cut…",
                    lambda: choose_interview(self),
                    "",
                ),
                ("Каталог роликов…|Product videos…", lambda: catalog_dialog(self), ""),
                ("Фирменный стиль…|Brand Kit…", lambda: brand_dialog(self), ""),
                ("Обложка…|Cover designer…", lambda: cover_dialog(self), ""),
            ],
        )
        menu(
            "Вид|View",
            [
                (
                    "Простой / Расширенный|Simple / Advanced",
                    lambda: self.set_simple(not self.conf.get("simple", False)),
                    "Ctrl+Shift+P",
                ),
                ("Сменить тему|Switch theme", self.theme, ""),
                ("English / Русский", self.language, ""),
                ("Полный экран|Fullscreen", self.deck.screen.full, "F11"),
                (
                    "О программе|About",
                    lambda: QMessageBox.information(
                        self,
                        "MultStudio AI",
                        self.tr2(
                            "2.0.0 RC 4   •   Код редактора MIT\nPySide6 / Qt • LGPLv3\nНужны FFmpeg и FFprobe • См. уведомления|2.0.0 RC 4   •   Editor code MIT\nPySide6 / Qt • LGPLv3\nFFmpeg + FFprobe required • See NOTICES"
                        ),
                    ),
                    "",
                ),
            ],
        )

    def theme(self):
        self.light = not self.light
        self.conf["light"] = self.light
        ed.atomic(self.prefs, self.conf)
        self.setStyleSheet(sheet(self.light))

    def language(self):
        self.conf["eng"] = not self.conf.get("eng", False)
        ed.atomic(self.prefs, self.conf)
        self.status.setText("Перезапустите редактор  /  Restart to apply")

    def snap(self):
        self.tracks.snap = not self.tracks.snap

    def zoom(self, n):
        self.tracks.pps = n
        self.tracks.load(self.doc)

    def report_stall(self):
        if self.ctrl and self.export_stage:
            self.status.setText(
                self.export_stage
                + self.tr2(
                    " · 30 с без прогресса. Можно отменить и продолжить из той же папки."
                    "| · No progress for 30 s. Cancel and resume in the same folder."
                )
            )

    def tick(self, s, p):
        if self.export_stage:
            if s == self.export_stage and p == self.last_fraction:
                return
            self.no_progress.start(30000)
            self.export_stage, self.last_fraction = s, p
        if s:
            self.status.setText(s[:110])
        if p >= 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(int(p * 100))
            if p > 0.01:
                self.status.setText(
                    f"{s}   ·   ≈ {round((time.monotonic()-self.started)*(1-p)/p)} s"
                )

    def run(self, work, done, cancellable=False):
        if self.ctrl:
            raise Problem(self.tr2("Задача выполняется|Job in progress"))
        self.ctrl = Control()
        self.started = time.monotonic()
        self.progress.setRange(0, 0)
        self.progress.show()
        self.stop.setVisible(cancellable)
        self.status.setText(self.tr2("Обработка…|Processing…"))
        self.surface.layout().itemAt(0).widget().setEnabled(False)
        self.surface.layout().itemAt(1).widget().setEnabled(False)
        self.menuBar().setEnabled(False)

        def task():
            try:
                out = work()
            except Exception as e:
                out = e
            self.bus.done.emit(out, done)

        try:
            threading.Thread(target=task, daemon=True).start()
        except (MemoryError, OSError, RuntimeError) as exc:
            # No worker will emit done. Restore controls just as for a failed job.
            self.completed(exc, done)
            return False
        return True

    def completed(self, out, done):
        self.no_progress.stop()
        self.export_stage = ""
        self.surface.layout().itemAt(0).widget().setEnabled(True)
        self.surface.layout().itemAt(1).widget().setEnabled(True)
        self.menuBar().setEnabled(True)
        cancelled = self.ctrl and self.ctrl.stopped.is_set()
        self.ctrl = None
        self.progress.hide()
        self.stop.hide()
        self.status.setText(self.tr2("Готово|Done"))
        if cancelled and (not isinstance(out, Exception) or isinstance(out, Cancelled)):
            self.status.setText(
                self.tr2(
                    "Остановлено. Проверьте уже сохранённые файлы в папке проекта.|Stopped. Check the folder for completed files."
                )
            )
            return
        if isinstance(out, Exception):
            self.warn(out)
        else:
            self.safe(done, out)

    def confirm(self):
        if not self.dirty:
            return True
        return (
            QMessageBox.question(
                self,
                "MultStudio",
                self.tr2("Закрыть без сохранения изменений?|Discard unsaved changes?"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def closeEvent(self, e):
        if self.ctrl or not self.confirm():
            e.ignore()
            return
        self.deck.show_file(None)
        self.gen += 1
        self.pending.clear()
        self.failed.clear()
        self.loaded.clear()
        self.required.clear()
        self.temp.cleanup()
        e.accept()

    def remember(self):
        self.conf["recent"] = (
            [str(self.path)]
            + [p for p in self.conf.get("recent", []) if p != str(self.path)]
        )[:9]
        ed.atomic(self.prefs, self.conf)

    def reset(self, base=None, doc=None, path=None, dirty=False):
        self.gen += 1
        self.pending.clear()
        self.failed.clear()
        self.loaded.clear()
        self.required.clear()
        self.recipe_export = {}
        self.path = path
        self.revision = None
        self.base = base
        self.hist = ed.History(doc)
        self.translation_draft.clear()
        self.more = []
        self.dirty = dirty
        self.copied = None
        self.cards = {}
        self.tracks.waves.clear()
        self.tracks.thumbs.clear()
        self.library.clear()
        self.media_filter.clear()
        self.tracks.selection = -1
        self.tracks.playhead = 0
        self.deck.show_file(None)
        self.view = ""
        self.show_doc()
        self.add_cards([c["file"] for c in self.doc["clips"]])
        if self.doc["clips"]:
            self.select(0)

    def clear(self):
        if self.confirm():
            self.reset()

    def recover(self):
        slots = [profile() / "recovery.json"]
        home = profile() / "sessions"
        if home.is_dir() and not home.is_symlink():
            slots.extend(
                sub / "recovery.json"
                for sub in home.iterdir()
                if len(sub.name) == 32
                and not sub.is_symlink()
                and sub.is_dir()
                and not (getattr(sub.lstat(), "st_file_attributes", 0) & 1024)
            )
        recent = []
        for slot in slots:
            for candidate in (slot, slot.with_name("recovery.previous.json")):
                if not candidate.is_symlink() and candidate.is_file():
                    recent.append((candidate.stat().st_mtime, slot))
                    break
        if not recent:
            raise Problem("No recovery snapshots")
        recent.sort(reverse=True)
        slot = recent[0][1]
        if len(recent) > 1:
            labels = []
            for stamp, item in recent:
                date = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stamp))
                key = item.parent.name[:8] if item.parent.parent == home else "v3"
                labels.append(f"{date}   ·   {key}")
            choice, ok = QInputDialog.getItem(
                self,
                self.tr2("Восстановление|Recovery"),
                self.tr2("Выберите сеанс|Select session"),
                labels,
                0,
                False,
            )
            if not ok:
                return
            slot = recent[labels.index(choice)][1]
        try:
            folder, d, others = ed.restore(slot)
        except (OSError, ValueError, TypeError, KeyError):
            folder, d, others = ed.restore(slot.with_name("recovery.previous.json"))
            if (
                QMessageBox.question(
                    self,
                    "MultStudio",
                    self.tr2("Восстановить предыдущую копию?|Restore previous copy?"),
                )
                != QMessageBox.Yes
            ):
                return
        if self.confirm():
            self.reset(folder, d, dirty=True)
            self.more = others

    def locate(self):
        if not self.base:
            return

        def ready(found):
            if not found:
                self.status.setText(
                    self.tr2("Однозначных совпадений нет|No unique matches")
                )
                return
            text = (
                self.tr2("Проверьте соответствие файлов|Verify replacements")
                + "\n"
                + "\n".join(f"{a} → {b}" for a, b in found.items())
            )
            if (
                QMessageBox.question(
                    self,
                    "MultStudio",
                    text,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
            self.hist.relink(found)
            self.changed()
            self.add_cards(list(found.values()))

        media = dict(clips=[c for doc in [self.doc, *self.more] for c in doc["clips"]])
        self.run(lambda: ed.locate(self.base, media), ready)

    def open(self, path=None):
        if not path:
            path = QFileDialog.getOpenFileName(self, "MultStudio", "", "*.json")[0]
        if not path or not self.confirm():
            return
        path = Path(path).resolve()
        revision = ed.revision(path)
        d, others, v1 = ed.read_bundle(path)
        ed.check_revision(path, revision)
        self.reset(path.parent, d, None if v1 else path, v1)
        self.more = others
        if not v1:
            self.revision = revision
            self.remember()
        if v1:
            self.status.setText(
                self.tr2(
                    "v1 → v2   ·   Сохраните новый файл|v1 → v2   ·   Save as new file"
                )
            )

    def save(self, as_new=False):
        target = self.path if not as_new else None
        if not target:
            target = QFileDialog.getSaveFileName(
                self,
                "MultStudio",
                str((self.base or Path.home()) / "Studio.json"),
                "*.json",
            )[0]
            if not target:
                return
            target = Path(target).absolute()
            if self.base and self.base != target.parent:
                raise Problem(
                    self.tr2(
                        "Сохраните рядом с исходниками|Save in the root media folder"
                    )
                )
        self.revision = ed.save(
            target,
            self.doc,
            replace=(target == self.path and not as_new),
            variants=self.more,
            expected=self.revision if target == self.path and not as_new else None,
        )
        self.base = target.parent
        self.path = target
        self.dirty = False
        self.remember()
        self.show_doc()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not self.ctrl:
            e.acceptProposedAction()

    def dropEvent(self, e):
        if self.ctrl:
            e.ignore()
            return
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if len(paths) == 1 and paths[0].lower().endswith(".json"):
            self.safe(self.open, paths[0])
        elif paths:
            self.safe(self.import_files, paths)

    def import_files(self, files=None):
        if not files:
            files = QFileDialog.getOpenFileNames(
                self,
                self.tr2("Импорт|Import"),
                str(self.base or ""),
                self.tr2("Медиа (|Media (")
                + " ".join("*" + s for s in sorted(ed.MEDIA))
                + ")",
            )[0]
        if not files:
            return
        files = tuple(files)
        generation = self.gen
        base = self.base
        t = self.tr2
        message = t("Проверка файлов|Checking files")

        def collect():
            folder = base or Path(files[0]).resolve().parent
            names = {}
            for i, source in enumerate(files):
                if self.ctrl:
                    self.ctrl.check()
                path = Path(source).resolve()
                if not path.is_relative_to(folder):
                    raise Problem("Use relative files inside the project folder")
                n = path.relative_to(folder).as_posix()
                if n not in names:
                    ed.local(folder, n, ed.MEDIA)
                    names[n] = None
                if len(files) > 32 and i % 64 == 0:
                    self.bus.tick.emit(message, i / len(files))
            return folder, tuple(names)

        def ready(result):
            if generation != self.gen:
                return
            self.base, names = result
            self.add_cards(names)
            if not self.doc["clips"]:
                self.preview(names[0])

        if len(files) > 32:
            self.run(collect, ready, True)
        else:
            ready(collect())

    def add_cards(self, names):
        self._page(self.gen, tuple(names), 0)

    def _queued_page(self, gen, names, start):
        # The originating import action has already returned to the Qt event loop.
        self.safe(self._page, gen, names, start)

    def _page(self, gen, names, start):
        """Yield to Qt between insertions. Reject stale pages after a project switch."""
        if gen != self.gen:
            return
        needle = self.media_filter.text().casefold()
        for n in names[start : start + 64]:
            if n in self.cards:
                continue
            item = QListWidgetItem(Path(n).name)
            item.setData(Qt.UserRole, n)
            item.setSizeHint(QSize(150, 65))
            item.setToolTip(n)
            self.library.addItem(item)
            item.setHidden(needle not in n.casefold())
            self.cards[n] = item, None
        if start + 64 < len(names):
            self.bus.page.emit(gen, names, start + 64)
        if not start or needle:
            self.load_visible()

    def load_visible(self, *_):
        # Decode a bounded window, never start a decoder per import.
        if not self.cards:
            return
        top = self.library.indexAt(QPoint(8, 8)).row()
        targets = []
        for i in range(max(0, top), self.library.count()):
            item = self.library.item(i)
            if not item.isHidden():
                targets.append(item.data(Qt.UserRole))
                if len(targets) >= 24:
                    break
        self.pending = collections.deque(
            n
            for n in targets
            if n in self.cards and self.cards[n][1] is None and n not in self.failed
        )
        self.next_card()

    def next_card(self):
        if self.decoding or not (self.pending or self.required):
            return
        required = bool(self.required)
        n = self.required.popitem()[0] if required else self.pending.popleft()
        gen, folder = self.gen, self.base
        self.decoding = True
        waveform = any(c["file"] == n for c in self.doc["clips"])

        def task():
            try:
                out = card(ed.local(folder, n, ed.MEDIA), waveform)
            except Exception as exc:
                out = exc
            try:
                self.bus.assets.emit(gen, n, out)
            except RuntimeError:
                pass  # The editor was closed.

        try:
            threading.Thread(target=task, daemon=True).start()
        except (MemoryError, OSError, RuntimeError) as exc:
            # Keep the request for a later interaction. Do not retry in this slot.
            self.decoding = False
            if required:
                self.required[n] = None
            else:
                self.pending.appendleft(n)
            self.apply_cards(gen, n, exc)

    def finish_card(self, gen, n, result):
        self.decoding = False
        if gen == self.gen and n in self.cards:
            try:
                self.apply_cards(gen, n, result)
            except MemoryError as exc:
                # A partially built thumbnail must not suppress a later retry.
                self.loaded.pop(n, None)
                self.tracks.thumbs.pop(n, None)
                self.tracks.waves.pop(n, None)
                self.cards[n] = self.cards[n][0], None
                self.warn(exc)
                return
            if isinstance(result, Exception):
                self.failed.add(n)
        while self.pending and (
            self.pending[0] in self.failed or self.cards[self.pending[0]][1] is not None
        ):
            self.pending.popleft()
        self.next_card()

    def apply_cards(self, gen, n, a):
        if gen != self.gen:
            return
        item = self.cards[n][0]
        if isinstance(a, Exception):
            item.setText("!  " + Path(n).name)
            from .diagnostics import explain

            code, hint = explain(a, self.eng)
            item.setToolTip(hint)
            self.status.setText(f"{code} · {hint}")
            return
        # QPixmap owns the thumbnail. Avoid keeping a second compressed copy.
        self.loaded[n] = None
        self.loaded.move_to_end(n)
        while len(self.loaded) > 96:
            key, _ = self.loaded.popitem(last=False)
            old = self.cards[key][0]
            old.setIcon(QIcon())
            self.cards[key] = old, None
            self.tracks.waves.pop(key, None)
            self.tracks.thumbs.pop(key, None)
        self.cards[n] = item, a[:5]
        sec, v, s, w, h, pic, wave = a
        item.setText(
            Path(n).name
            + "\n"
            + clock(round(sec * 1000))[:7]
            + ("   •   " + str(h) + "p" if h else self.tr2("   •   Звук|   •   Audio"))
        )
        if pic:
            pm = QPixmap()
            pm.loadFromData(pic)
            item.setIcon(QIcon(pm))
            self.tracks.thumbs[n] = pm
            if self.view == n and self.deck.screen.image.isNull():
                self.deck.screen.image = pm.toImage()
                self.deck.screen.update()
        else:
            item.setIcon(self.style().standardIcon(QStyle.SP_MediaVolume))
        if wave:
            self.required.pop(n, None)
            self.tracks.waves[n] = wave
        self.tracks.update()

    def insert(self, n):
        data = self.cards[n][1]
        if data is None:
            base, gen = self.base, self.gen
            self.run(
                lambda: ed.media(ed.local(base, n, ed.MEDIA)),
                lambda result: (
                    self.append_source(n, result) if gen == self.gen else None
                ),
                True,
            )
            return
        self.append_source(n, data)

    def append_source(self, n, data):
        track = 0 if data[1] else -1
        at = max(
            (c["at"] + c["duration"] for c in self.doc["clips"] if c["track"] == track),
            default=0,
        )
        d = copy.deepcopy(self.doc)
        d["clips"].append(ed.clip(n, at, data[0], track))
        self.hist.set(d)
        self.changed(len(d["clips"]) - 1)
        self.select(len(d["clips"]) - 1)
        if data[2] and n not in self.tracks.waves:
            self.required[n] = None
            self.next_card()

    def preview(self, n):
        p = ed.local(self.base, n, ed.MEDIA)
        if n in self.cards and self.cards[n][1] is None:
            self.failed.discard(n)
            self.pending.appendleft(n)
            self.next_card()
        self.monitor_label.setText(self.tr2("Исходник|Source"))
        self.view = n
        self.deck.show_file(p, p.suffix.lower() in ed.STILL)
        if n in self.tracks.thumbs and self.deck.screen.image.isNull():
            self.deck.screen.image = self.tracks.thumbs[n].toImage()
            self.deck.screen.update()

    def source(self):
        if self.tracks.selection >= 0:
            self.preview(self.selected()["file"])

    def proxy(self):
        if not self.doc["clips"]:
            return
        doc = copy.deepcopy(self.doc)
        policy = self.conf.get("policy", {})
        px = (
            policy.get("preview", 640)
            if policy.get("mode") == "manual"
            else {"economy": 360, "speed": 720, "quality": 1080}.get(
                policy.get("mode"), 640
            )
        )
        scale = min(1.0, px / max(doc["width"], doc["height"]))
        for k in ("width", "height"):
            doc[k] = max(64, round(doc[k] * scale / 2) * 2)
        # ASS layout is expressed at a fixed 1080-unit reference scale.
        key = hashlib.sha256(
            json.dumps(
                [
                    str(self.base),
                    doc,
                    [
                        (p.stat().st_mtime_ns, p.stat().st_size)
                        for p in [
                            ed.local(self.base, c["file"], ed.MEDIA)
                            for c in doc["clips"]
                        ]
                    ],
                ]
            ).encode()
        ).hexdigest()
        p = Path(self.temp.name) / (key + ".mp4")

        def ready(_):
            self.monitor_label.setText(self.tr2("Монтаж|Sequence"))
            self.view = "@"
            self.deck.show_file(p, play=True)

        if p.exists():
            ready(None)
        else:
            self.run(
                lambda: export(
                    self.base,
                    doc,
                    p,
                    mbps=2,
                    policy=policy,
                    control=self.ctrl,
                    progress=lambda n: self.bus.tick.emit("Proxy", n),
                ),
                ready,
                True,
            )

    def show_doc(self):
        d = self.doc
        self.deck.fps = d["fps"]
        self.tracks.load(d)
        self.project_title.setText(
            ("* " if self.dirty else "")
            + (self.path.stem if self.path else self.tr2("Новый проект|Untitled"))[:35]
        )
        self.stats.setText(
            f"{d['width']} × {d['height']}     {d['fps']} fps     /     {clock(round(ed.length(d)*1000))}"
            + (
                self.tr2(" · Сигналы| · Tones") + f" × {len(d['tones'])}"
                if d.get("tones")
                else ""
            )
            + (
                " · "
                + d["captions_alt"]["active_name"]
                + (
                    ""
                    if d["captions_alt"]["active_visible"]
                    else self.tr2(" (скрыта)| (hidden)")
                )
                if "captions_alt" in d
                else ""
            )
        )
        self.inspector()

    def changed(self, i=None):
        self.dirty = True
        if self.view == "@":
            self.deck.show_file(None)
            self.view = ""
        self.tracks.selection = min(
            self.tracks.selection if i is None else i, len(self.doc["clips"]) - 1
        )
        self.show_doc()
        if self.base:
            ed.checkpoint(self.recovery, self.base, self.doc, self.more)

    def select(self, i):
        self.tracks.selection = i
        self.tracks.update()
        self.inspector()
        if i >= 0:
            c = self.selected()
            self.put(c["at"])
            if self.view == "@":
                self.deck.seek(round(c["at"] * 1000))
            elif self.cards.get(c["file"]):
                try:
                    self.preview(c["file"])
                except Problem as ex:
                    self.status.setText(str(ex)[:100])

    def selected(self):
        if self.tracks.selection < 0:
            raise Problem(self.tr2("Выберите клип на дорожке|Select a clip first"))
        return self.doc["clips"][self.tracks.selection]

    def put(self, t):
        self.pos.setText(clock(round(t * 1000)))
        self.tracks.playhead = t
        self.tracks.update()

    def playhead(self, ms):
        if self.view == "@":
            self.put(ms / 1000)
        elif self.tracks.selection >= 0:
            c = self.selected()
            if c["file"] == self.view and ms:
                pos = (ms / 1000 - c.get("start", 0)) / c.get("speed", 1)
                self.put(c["at"] + max(0, min(c["duration"], pos)))

    def seek(self, t):
        self.put(t)
        if self.view == "@":
            self.deck.seek(t * 1000)
            return
        visible = [
            (c["track"], i)
            for i, c in enumerate(self.doc["clips"])
            if c["at"] <= t < c["at"] + c["duration"]
        ]
        if visible:
            i = max(visible)[1]
            if i != self.tracks.selection or self.view != self.doc["clips"][i]["file"]:
                self.select(i)
            c = self.selected()
            self.deck.seek(
                1000 * (c.get("start", 0) + (t - c["at"]) * c.get("speed", 1))
            )
            self.put(t)

    def move(self, i, at, duration, track):
        c = self.doc["clips"][i]
        if (track < 0) != (c["track"] < 0):
            raise Problem("Video ↔ audio: use Extract audio")
        self.hist.change(i, at=at, duration=duration, track=track)
        self.changed(i)

    def undo(self, redo=False):
        self.hist.undo(redo)
        self.changed()

    def split(self):
        self.selected()
        self.hist.split(self.tracks.selection, self.tracks.playhead)
        self.changed(self.tracks.selection + 1)

    def join(self):
        a = self.selected()
        d = copy.deepcopy(self.doc)
        i = self.tracks.selection
        if i + 1 >= len(d["clips"]):
            raise Problem("Select the first half")
        b = d["clips"][i + 1]
        if (
            any(
                a.get(k) != b.get(k)
                for k in set(a) | set(b)
                if k
                not in (
                    "at",
                    "start",
                    "duration",
                    "fade",
                    "fade_out",
                    "transition",
                    "soft_start",
                    "soft_end",
                )
            )
            or abs(a["at"] + a["duration"] - b["at"]) > 0.002
        ):
            raise Problem("Join adjacent pieces of the same source")
        if Path(a["file"]).suffix.lower() not in ed.STILL and not a.get("freeze"):
            x, y = (b, a) if a.get("reverse") else (a, b)
            if (
                abs(
                    x.get("start", 0)
                    + x["duration"] * x.get("speed", 1)
                    - y.get("start", 0)
                )
                > 0.002
            ):
                raise Problem("Source discontinuity")
        d["clips"][i].update(
            duration=a["duration"] + b["duration"],
            start=min(a.get("start", 0), b.get("start", 0)),
            fade_out=b.get("fade_out", 0),
        )
        d["clips"][i].pop("soft_end", None)
        if b.get("soft_end"):
            d["clips"][i]["soft_end"] = True
        d["clips"].pop(i + 1)
        self.hist.set(d)
        self.changed()

    def copy_clip(self):
        self.copied = self.selected().copy()

    def paste(self):
        if not self.copied:
            return
        d = copy.deepcopy(self.doc)
        d["clips"].append(dict(self.copied, at=self.tracks.playhead))
        self.hist.set(d)
        self.changed(len(d["clips"]) - 1)

    def duplicate(self):
        self.copy_clip()
        self.put(self.copied["at"] + self.copied["duration"])
        self.paste()

    def remove(self):
        self.selected()
        d = copy.deepcopy(self.doc)
        d["clips"].pop(self.tracks.selection)
        self.hist.set(d)
        self.changed()

    def inspector(self):
        t = self.tr2
        k = self.parts.currentIndex()
        i = self.tracks.selection
        self.apply_button.setEnabled(k == 5 or i >= 0)
        if i < 0 and k != 5:
            self.info.setText(
                t("Выберите клип на дорожке|Select a clip on the timeline")
            )
            guide = label(
                t(
                    "1   Импортируйте медиа\n\n2   Дважды нажмите на файл,\n     чтобы добавить на шкалу\n\n3   Выберите «Монтаж»\n     для просмотра результата|1   Import your files\n\n2   Double click a source\n     to add it to the timeline\n\n3   Click Sequence to preview"
                ),
                "dim",
            )
            guide.setAlignment(Qt.AlignTop)
            self.scroll.setWidget(guide)
            return
        c = self.doc if k == 5 else self.selected()
        self.info.setText("MultStudio AI" if k == 5 else Path(c["file"]).name[:27])
        rows = []

        def add(key, name, default, spec=None):
            rows.append((key, t(name), type(default)(c.get(key, default)), spec))

        if k == 0:
            add("at", "На шкале|Timeline", 0.0, (0, 14400))
            add("start", "Начало|Start", 0.0, (0, 86400))
            add("duration", "Длина|Length", 3.0, (ed.min_clip(self.doc), 14400))
            add("track", "Дорожка|Track", 0, (-8, -1) if c["track"] < 0 else (0, 7))
            add("speed", "Скорость|Speed", 1.0, (0.25, 4))
            add("transition", "Переход|Transition", "cut", list(ed.TRANSITIONS))
            add("fade", "Вход|Fade in", 0.0, (0, 10))
            add("fade_out", "Выход|Fade out", 0.0, (0, 10))
            add("title", "Текст|Title", "")
        elif k == 1:
            add("fit", "Рамка|Fit", "contain", ["contain", "cover"])
            add("rotate", "Поворот|Rotation", 0, [0, 90, 180, 270])
            add("flip", "Зеркало|Mirror", False)
            add("crop", "Обрезка|Crop", 0.0, (0, 0.42))
            for key, a, b, default in [
                ("x", "X", "X →", 0.5),
                ("y", "Y", "Y →", 0.5),
                ("scale", "Масштаб|Scale", "Масштаб →|Scale →", 1.0),
            ]:
                spec = (0.05, 3) if key == "scale" else (0, 1)
                add(key, a, default, spec)
                add("end_" + key, b, float(c.get(key, default)), spec)
            add("opacity", "Видимость|Opacity", 1.0, (0, 1))
        elif k == 2:
            add("look", "Образ|Look", "neutral", list(ed.LOOKS))
            add("warmth", "Теплота|Warmth", 0.0, (-1, 1))
            add("contrast", "Контраст|Contrast", 1.0, (0.2, 3))
            add("saturation", "Насыщенность|Saturation", 1.0, (0, 3))
            add("brightness", "Яркость|Brightness", 0.0, (-0.7, 0.7))
        elif k == 3:
            add("background", "Фон|Backdrop", "solid", ["solid", "blur", "green"])
            for key, name in [
                ("reverse", "Реверс|Reverse"),
                ("freeze", "Стоп-кадр|Freeze"),
                ("sharpen", "Резкость|Sharpen"),
                ("flicker", "Мерцание ↓|Deflicker"),
                ("denoise", "Шум ↓|Denoise"),
                ("stabilize", "Стабилизация|Stabilize"),
                ("interpolate", "Плавность|Interpolate"),
            ]:
                add(key, name, False)
        elif k == 4:
            add("gain", "Громкость|Volume", 1.0, (0, 4))
            add("voice", "Усилить речь|Enhance voice", False)
            add("loop", "Повтор|Loop", False)
            add("fade", "Вход|Fade in", 0.0, (0, 10))
            add("fade_out", "Выход|Fade out", 0.0, (0, 10))
        else:
            add("width", "Ширина|Width", 1280, (64, 4096))
            add("height", "Высота|Height", 720, (64, 4096))
            add("fps", "FPS", 30, [24, 25, 30, 50, 60, 120])
            add("normalize", "Нормализация|Loudness", False)
            add("duck", "Тише под речь|Ducking", False)
            add("style", "Титры|Captions", "clean", ["clean", "pop", "karaoke"])
            add("font", "Шрифт|Font", "Arial")
            add("size", "Размер|Size", 54.0, (12, 145))
            add("color", "RGB", "FFFFFF")
            add("align", "Позиция|Position", 2, [2, 5, 8])
        panel, self.mapping = form(rows)
        self.scroll.setWidget(panel)

    def update_doc(self, **kwargs):
        self.hist.set(dict(self.doc, **kwargs))
        self.changed()

    def apply(self):
        kw = read_all(self.mapping)
        if self.parts.currentIndex() == 5:
            self.update_doc(**kw)
            return
        c = self.selected()
        if (
            "speed" in kw
            and kw["speed"] != c.get("speed", 1)
            and abs(kw["duration"] - c["duration"]) < 0.001
        ):
            kw["duration"] = c["duration"] * c.get("speed", 1) / kw["speed"]
        if c.get("focus") and any(
            k in kw and kw[k] != c.get(k, c.get(k.removeprefix("end_"), 0.5))
            for k in ("x", "y", "end_x", "end_y")
        ):
            raise Problem(
                self.tr2(
                    "Измените точки траектории или снимите слежение|Adjust tracking keys or clear the path"
                )
            )
        self.hist.change(self.tracks.selection, **kw)
        self.changed()

    def template(self, p):
        self.hist.set(styles.apply(self.doc, p))
        self.changed()

    def load_template(self):
        p = QFileDialog.getOpenFileName(
            self, self.tr2("Открыть шаблон|Open preset"), "", "*.json"
        )[0]
        if p:
            self.template(styles.load(p))

    def save_template(self):
        p = QFileDialog.getSaveFileName(
            self, self.tr2("Сохранить шаблон|Save preset"), "Template.json", "*.json"
        )[0]
        if p:
            with open(p, "x", encoding="utf8") as f:
                json.dump(
                    styles.preset(self.doc, max(0, self.tracks.selection)), f, indent=2
                )

    def file(self):
        return ed.local(self.base, self.selected()["file"], ed.MEDIA)

    def improve(self):
        self.selected()
        s, ok = QInputDialog.getItem(
            self,
            "MultStudio",
            self.tr2("Настройки улучшения|Preset"),
            list(PRESETS),
            1,
            False,
        )
        if ok:
            if s == "manual":
                self.parts.setCurrentIndex(2)
                return
            self.hist.change(
                self.tracks.selection,
                **dict(
                    dict(
                        look="neutral", interpolate=False, denoise=False, sharpen=False
                    ),
                    **PRESETS[s],
                ),
            )
            self.changed()

    def analyse(self):
        p = self.file()

        def ready(a):
            a["segments"] = len(a["segments"])
            QMessageBox.information(
                self, p.name, json.dumps(a, ensure_ascii=False, indent=1)[:900]
            )

        self.run(lambda: auto.analyze(p), ready)

    def focus_edit(self):
        from .motion_keys import Keys
        from PySide6.QtWidgets import QDialog

        if self.selected()["track"] < 0:
            raise Problem(self.tr2("Выберите видеодорожку|Select a video track"))
        dialog = Keys(self, self.selected(), self.tr2)
        if dialog.exec() == QDialog.Accepted:
            d = copy.deepcopy(self.doc)
            dialog.apply_to(d["clips"][self.tracks.selection])
            self.hist.set(d)
            self.changed()
        dialog.deleteLater()

    def background(self):
        from .matte import separate

        t = self.tr2
        c = self.selected()
        if c.get("speed", 1) != 1 or any(
            c.get(k) for k in ("reverse", "freeze", "loop")
        ):
            raise Problem("Use a forward 1× clip")
        if not self.conf.get("matte"):
            p = QFileDialog.getOpenFileName(
                self, "OpenCV PP-HumanSeg 2023mar", "", "*.onnx"
            )[0]
            if not p:
                return
            self.connect_files("matte", p, after=self.background)
            return
        modes = [
            t(s)
            for s in ("Прозрачный|Transparent", "Размытие|Blur", "Замена|Replacement")
        ]
        o = ask(
            self,
            t("Маска человека|Person mask"),
            [
                ("mode", t("Фон|Background"), modes[0], modes),
                ("threshold", t("Порог маски|Matte threshold"), 0.50, (0.15, 0.85)),
            ],
            t(
                "Новая копия появится в медиатеке. Прозрачное видео требует много места.|Adds a new file to the library. Alpha video uses substantial storage."
            ),
        )
        if not o:
            return
        mode = ["alpha", "blur", "replace"][modes.index(o["mode"])]
        ref = None
        if mode == "replace":
            path = QFileDialog.getOpenFileName(
                self,
                t("Изображение|Image"),
                str(self.base),
                self.tr2("Изображения|Images") + " (*.png *.jpg *.jpeg *.webp)",
            )[0]
            if not path:
                return
            ref = Path(path).resolve().relative_to(self.base).as_posix()

        def ready(n):
            self.add_cards([n])
            self.preview(n)

        self.run(
            lambda: separate(
                self.base,
                c["file"],
                self.conf["matte"],
                mode,
                ref=ref,
                threshold=o["threshold"],
                start=c.get("start", 0),
                duration=c["duration"],
                fps=self.doc["fps"],
                control=self.ctrl,
                notify=lambda n: self.bus.tick.emit("Matte", n),
            ),
            ready,
            True,
        )

    def reframe(self, face, manual=False):
        p = self.file()
        if p.suffix.lower() not in ed.STILL:
            from .vision import track
            from .picking import pick

            pts = pick(self) if manual else []
            if manual and not pts:
                return
            c = self.selected()
            i = self.tracks.selection
            vertical = QMessageBox.question(
                self,
                "9:16",
                self.tr2(
                    "Перевести весь проект в 1080 × 1920? Нет — сохранить текущий размер.|Use 1080 × 1920? No keeps the current canvas."
                ),
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                QMessageBox.No,
            )
            if vertical == QMessageBox.Cancel:
                return
            canvas = (
                (1080, 1920)
                if vertical == QMessageBox.Yes
                else (self.doc["width"], self.doc["height"])
            )

            def tracked(result):
                d = copy.deepcopy(self.doc)
                d.update(width=canvas[0], height=canvas[1])
                d["clips"][i].update(fit="cover", focus=result["focus"])
                self.hist.set(d)
                self.changed()
                self.status.setText(
                    f'{result["seen"]} / {result["samples"]}   •   '
                    + self.tr2("Проверьте через «Монтаж»|Review in Sequence")
                )

            from .connections import load

            detector = self.conf.get("YuNet")
            if face:
                option = load(self.prefs.parent)["tasks"].get("vision")
                if option == "YuNet" and not detector:
                    from .connections import fail, ABSENT

                    fail(ABSENT)
                if option == "builtin":
                    detector = None
            self.run(
                lambda: track(p, c, canvas, pts, face, self.ctrl, detector),
                tracked,
                True,
            )
            return
        if manual:
            raise Problem("Select a video clip")

        def ready(kw):
            self.hist.change(self.tracks.selection, **kw)
            self.changed()
            self.parts.setCurrentIndex(1)

        self.run(lambda: follow(p, face), ready)

    def trim_silence(self):
        p = self.file()
        c = self.selected()
        idx = self.tracks.selection

        def ready(rows):
            if rows is None:
                self.status.setText(
                    self.tr2(
                        "В выделенном клипе нет длинных пауз|No long pauses in this clip"
                    )
                )
                return
            d = copy.deepcopy(self.doc)
            d["clips"][idx : idx + 1] = rows
            self.hist.set(d)
            self.changed()

        self.run(lambda: auto.pause_edit(p, c), ready)

    def extract(self):
        p = self.file()
        dest = QFileDialog.getSaveFileName(
            self, "WAV", str(self.base / (p.stem + ".wav")), "*.wav"
        )[0]
        if not dest:
            return
        d = ed.new()
        d.update(clips=[dict(self.selected(), track=-1, at=0)])
        self.run(
            lambda: export(self.base, d, dest, control=self.ctrl),
            lambda _: self.status.setText(dest),
            True,
        )

    def cues(self):
        t = self.tr2
        q = QDialog(self)
        name = self.doc.get("captions_alt", {}).get("active_name")
        q.setWindowTitle(
            t("Субтитры · секунды|Captions · seconds") + (" · " + name if name else "")
        )
        q.resize(700, 470)
        box = QVBoxLayout(q)
        grid = QTableWidget(0, 3)
        grid.setHorizontalHeaderLabels([t("С|In"), t("До|Out"), t("Текст|Text")])
        grid.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        box.addWidget(grid)

        def append(row):
            i = grid.rowCount()
            grid.insertRow(i)
            for j, s in enumerate(row):
                grid.setItem(i, j, QTableWidgetItem(str(s)))

        for row in self.doc.get("cues", []):
            append(row)
        wr, r = bar()
        box.addWidget(wr)
        self.act(
            r,
            "+",
            lambda: append(
                [round(self.tracks.playhead, 3), round(self.tracks.playhead + 2, 3), ""]
            ),
        )
        self.act(r, "−", lambda: grid.removeRow(grid.currentRow()))
        r.addStretch()
        self.act(r, "Отмена|Cancel", q.reject)
        self.act(r, "Применить|Apply", q.accept, "cta")
        if q.exec():
            rows = [
                [grid.item(i, j).text() for j in range(3)]
                for i in range(grid.rowCount())
            ]
            cues = sorted(
                [
                    [float(a.replace(",", ".")), float(b.replace(",", ".")), s]
                    for a, b, s in rows
                    if s.strip()
                ]
            )
            if cues != self.doc.get("cues", []):
                self.update_doc(cues=cues, words=[])

    def import_cues(self):
        path = QFileDialog.getOpenFileName(
            self, self.tr2("Субтитры|Subtitles"), "", "*.vtt *.srt *.ass"
        )[0]
        if path:
            self.update_doc(cues=speech.parse(path), words=[])

    def align_json(self):
        t = self.tr2
        path = QFileDialog.getOpenFileName(
            self, t("Метки слов Whisper|Whisper word timings"), "", "*.json"
        )[0]
        if not path:
            return
        path = Path(path)
        if path.stat().st_size > 8_000_000:
            raise Problem("Word timing mismatch")
        fresh, words = speech.align_words(
            self.doc["cues"],
            json.loads(path.read_text(encoding="utf-8-sig")),
            ed.length(self.doc),
        )
        if (
            QMessageBox.question(
                self,
                t("Привязка слов|Word alignment"),
                t("Заменить временные метки? Слов|Replace timings? Words")
                + f" · {len(words)}",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.update_doc(cues=fresh, words=words)

    def export_cues(self):
        p = QFileDialog.getSaveFileName(
            self, self.tr2("Субтитры|Subtitles"), "Captions.srt", "*.srt;;*.ass;;*.vtt"
        )[0]
        if p:
            kind = Path(p).suffix[1:].lower()
            if kind not in ("srt", "ass", "vtt"):
                raise Problem("Format")
            with open(p, "x", encoding="utf8") as f:
                f.write(speech.serialize(self.doc["cues"], kind, self.doc))

    def performance(self):
        from .resources import MODES, allocate

        t = self.tr2
        old = self.conf.get("policy", {})
        names = [
            t(k)
            for k in (
                "Экономичный|Economy",
                "Сбалансированный|Balanced",
                "Максимальная скорость|Speed",
                "Максимальное качество|Quality",
                "Ручной|Manual",
            )
        ]
        v = ask(
            self,
            t("Производительность|Performance"),
            [
                (
                    "mode",
                    t("Режим|Mode"),
                    names[MODES.index(old.get("mode", "balanced"))],
                    names,
                ),
                (
                    "threads",
                    t("Потоки кодека, макс.|Codec threads, max"),
                    old.get("threads", 8),
                    (1, 32),
                ),
                (
                    "ram",
                    t("Бюджет памяти, МиБ|Memory budget, MiB"),
                    old.get("ram", 4096),
                    (256, 131072),
                ),
                (
                    "preview",
                    t("Просмотр, пикс.|Preview, px"),
                    old.get("preview", 640),
                    (240, 1920),
                ),
                ("block", t("Блок кадров|Frame block"), old.get("block", 8), (1, 48)),
                (
                    "diffusion_cpu",
                    t("Генерация только на CPU|Diffusion on CPU only"),
                    old.get("diffusion_cpu", False),
                    None,
                ),
                *(
                    [
                        (
                            "limit_encoder",
                            t(
                                "Ограничивать память FFmpeg при экспорте|Limit FFmpeg memory on export"
                            ),
                            old.get("limit_encoder", False),
                            None,
                        )
                    ]
                    if os.name == "nt"
                    else []
                ),
            ],
            t(
                "Лимит Windows действует на выделение памяти кодером после его запуска. При нехватке экспорт прервётся. Размер блока и просмотр доступны в ручном режиме.|On Windows, the optional limit covers committed memory after encoder launch. Exports may fail if it runs out. Preview and block size apply in Manual mode."
            ),
        )
        if v:
            v["mode"] = MODES[names.index(v["mode"])]
            d = copy.deepcopy(self.doc)

            def ready(b):
                self.store_connection("policy", v)
                self.status.setText(
                    f'{names[MODES.index(v["mode"])]}   •   CPU ×{b["threads"]}   •   {b["preview"]} px   •   RAM ~{b["estimated_mib"]} MiB   •   {b["encoder"]}'
                )

            def inspect_profile():
                from .resources import render_mib

                b = allocate(v, d)
                b["estimated_mib"] = max(
                    b["estimated_mib"], render_mib(d, b["threads"])
                )
                return b

            self.run(inspect_profile, ready)

    def resources(self):
        from .resources import catalog_entries

        def ready(entries):
            from PySide6.QtWidgets import QComboBox, QPlainTextEdit

            q = QDialog(self)
            q.resize(760, 590)
            q.setMinimumSize(520, 360)
            q.setWindowTitle(self.tr2("Модели и оборудование|Models and hardware"))
            box = QVBoxLayout(q)
            box.addWidget(label(self.tr2("Локальные модули|Local modules"), "heading"))
            chooser = QComboBox()
            chooser.addItem(self.tr2("Все модели|All models"), "")
            for key in entries:
                if key:
                    chooser.addItem(key, key)
            box.addWidget(chooser)
            view = QPlainTextEdit()
            view.setReadOnly(True)

            def show_entry(*_):
                key = chooser.currentData()
                view.setPlainText(
                    entries[key] + "\n\n" + entries[""]
                    if key
                    else "\n\n".join(entries.values())
                )

            chooser.currentIndexChanged.connect(show_entry)
            show_entry()
            box.addWidget(view)
            box.addWidget(button(self.tr2("Закрыть|Close"), q.accept, "cta"))
            q.exec()
            q.deleteLater()

        self.run(lambda: catalog_entries(self.conf), ready)

    def relink(self):
        old = self.selected()["file"]
        p = QFileDialog.getOpenFileName(
            self,
            self.tr2("Перепривязать файл|Relink"),
            str(self.base),
            self.tr2("Медиа (|Media (") + " ".join("*" + s for s in ed.MEDIA) + ")",
        )[0]
        if not p:
            return
        name = Path(p).resolve().relative_to(self.base).as_posix()
        ed.media(ed.local(self.base, name, ed.MEDIA))
        d = copy.deepcopy(self.doc)
        for c in d["clips"]:
            if c["file"] == old:
                c["file"] = name
        self.hist.set(d)
        self.changed()
        self.add_cards([name])
        self.source()

    def grade(self):
        from .extensions import cube

        self.selected()
        p = QFileDialog.getOpenFileName(self, "3D LUT", str(self.base), "*.cube")[0]
        if not p:
            return
        name = Path(p).resolve().relative_to(self.base).as_posix()
        cube(ed.local(self.base, name, {".cube"}), Path(self.temp.name) / "grade.cube")
        self.hist.change(self.tracks.selection, lut=name)
        self.changed()

    def recipe(self):
        from . import extensions

        p = QFileDialog.getOpenFileName(
            self, self.tr2("Схема обработки|Recipe"), "", "*.json"
        )[0]
        if not p:
            return
        x = extensions.read(p)
        if (
            QMessageBox.question(
                self,
                "MultStudio AI",
                self.tr2("Применить один раз?|Allow once?")
                + "\n"
                + json.dumps(x["settings"], ensure_ascii=False, indent=2),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        if "neural" in x["permissions"]:
            return self.neural(extensions.neural_model(x, x["permissions"]))
        d, self.recipe_export = extensions.apply(
            self.doc, self.tracks.selection, x, x["permissions"]
        )
        self.hist.set(d)
        self.changed()

    def comfy(self):
        from .workflow import parse

        path = QFileDialog.getOpenFileName(self, "ComfyUI API JSON", "", "*.json")[0]
        if path:
            values = parse(path)
            if (
                QMessageBox.question(
                    self,
                    "ComfyUI",
                    self.tr2(
                        "Перенести текст, seed, шаги и размер в локальный мастер? Сам граф, модель и прочие параметры не загружаются.|Use prompt, seed, steps and size in the local wizard? Graph, models and other parameters are ignored."
                    ),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                self.generative(values)

    def generative(self, preset=None):
        from .generate import generate

        t = self.tr2
        if not self.base:
            folder = QFileDialog.getExistingDirectory(
                self, t("Папка локального проекта|Local project folder")
            )
            if not folder:
                return
            self.base = Path(folder).resolve()
        modes = [
            t(s)
            for s in (
                "Иллюстрация|Illustration",
                "Обложка|Cover",
                "Раскадровка|Storyboard",
                "Видео · эксперимент|Video · experimental",
            )
        ]
        from .connections import load, fail, ABSENT

        video_pref = load(self.prefs.parent)["tasks"].get("video")
        prev = preset or self.conf.get("generator", {})
        sizes = [
            "256x256",
            "384x384",
            "384x256",
            "512x320",
            "512x512",
            "640x384",
            "384x640",
            "768x448",
            "448x768",
            "832x480",
        ]
        params = ask(
            self,
            t("Локальная генерация|Local generation"),
            [
                (
                    "type",
                    t("Результат|Output"),
                    modes[3] if prev.get("mode") == "video" else modes[0],
                    modes,
                ),
                ("size", t("Размер|Size"), prev.get("size", "512x512"), sizes),
                ("steps", t("Шаги|Steps"), prev.get("steps", 18), (1, 60)),
                ("seed", "Seed", prev.get("seed", 42), (0, 2147483000)),
                (
                    "ref",
                    t("Взять за основу изображение|Use reference"),
                    bool(
                        (preset or {}).get("reference")
                        or (prev.get("mode") == "video" and video_pref == "Video Ref")
                    ),
                    None,
                ),
                (
                    "strength",
                    t("Сила изменения|Strength"),
                    prev.get("strength", 0.66),
                    (0.1, 1.0),
                ),
                ("insert", t("Добавить на шкалу|Insert on timeline"), True, None),
            ],
            t(
                "SD.cpp · Данные остаются в папке проекта. У каждого результата свой seed и файл настроек. Видео требует отдельной модели, VAE и T5.|SD.cpp · Local files only. Each result gets a seed and settings. Video requires separate weights, VAE and T5."
            ),
        )
        if not params:
            return
        mode = modes.index(params.pop("type"))
        insert = params.pop("insert")
        ref = None
        if params.pop("ref"):
            path = QFileDialog.getOpenFileName(
                self,
                t("Референс|Reference"),
                str(self.base),
                self.tr2("Изображения|Images") + " (*.png *.jpg *.jpeg *.webp)",
            )[0]
            if not path:
                return
            ref = Path(path).resolve().relative_to(self.base).as_posix()
        key = (
            ("Video Ref" if ref and "Video Ref" in self.conf else "Video UNet")
            if mode == 3
            else "SD"
        )
        if mode == 3 and video_pref in ("Video Ref", "Video UNet"):
            if not self.conf.get(video_pref):
                fail(ABSENT)
            if bool(ref) != (video_pref == "Video Ref"):
                raise Problem(
                    t(
                        "Проверьте назначение модели и выбор референса|Check video routing and reference selection"
                    )
                )
            key = video_pref
        for k in [key, "Video VAE", "Video T5"] if mode == 3 else [key]:
            if not self.conf.get(k):
                raise Problem(
                    k
                    + " · "
                    + t("Подключите в «Локальные модели»|Connect under Local models")
                )

        video = (
            dict(vae=self.conf["Video VAE"], encoder=self.conf["Video T5"])
            if mode == 3
            else None
        )
        text, ok = QInputDialog.getMultiLineText(
            self,
            modes[mode],
            t(
                "По одной сцене на строку, до 12. Для SD 1.5 лучше на английском.|One prompt per line, up to 12. English preferred for SD 1.5."
            ),
            (preset or {}).get("prompt", ""),
        )
        if not ok:
            return
        prompts = [s.strip() for s in text.splitlines() if s.strip()]
        if mode == 1:
            prompts = [
                "editorial cover photograph, negative space, " + p for p in prompts
            ]
        if mode == 2:
            prompts = [
                "cinematic storyboard, pencil illustration, " + p for p in prompts
            ]
        self.conf["generator"] = params
        ed.atomic(self.prefs, self.conf)

        def ready(names):
            self.add_cards(names)
            if insert:
                d = copy.deepcopy(self.doc)
                at = ed.length(d)
                for n in names:
                    dur = ed.media(self.base / n)[0]
                    d["clips"].append(ed.clip(n, at, dur))
                    at += dur
                self.hist.set(d)
                self.changed(len(d["clips"]) - 1)
            self.preview(names[0])
            self.status.setText(f"{modes[mode]}  ·  {len(names)}")

        self.run(
            lambda: generate(
                self.base,
                self.conf[key],
                prompts,
                **params,
                reference=ref,
                video=video,
                policy=self.conf.get("policy", {}),
                control=self.ctrl,
                notify=lambda n: self.bus.tick.emit(modes[mode], n),
            ),
            ready,
            True,
        )

    def neural(self, preset=None):
        from .enhance import upscale, recommend
        from .compare import Compare, pair

        t = self.tr2
        src = self.file()
        c = self.selected()
        length, video, audio, w, h = ed.media(src)
        if not video or src.suffix.lower() in ed.STILL:
            raise Problem(t("Выберите видео|Select video"))
        if (
            any(c.get(k) for k in ("loop", "reverse", "freeze"))
            or c.get("speed", 1) != 1
        ):
            raise Problem("Select forward 1x")
        opts = [k for k in ("RealESRGAN", "RealESRGAN 4x") if k in self.conf]
        from .connections import native_choices

        opts = native_choices(self, "upscale", opts)
        if preset:
            opts = [k for k in opts if k == preset]
        if not opts:
            raise Problem(
                t(
                    "Подключите RealESRGAN в локальных моделях|Connect RealESRGAN under Local models"
                )
            )
        limit = min(length - c.get("start", 0), c["duration"])
        values = ask(
            self,
            t("Нейроувеличение|Neural upscale"),
            [
                ("record", t("Модель|Network"), opts[0], opts),
                ("test", t("Проба в 1 секунду|One second trial"), True, None),
                (
                    "offset",
                    t("Отступ пробы, с|Trial offset, s"),
                    0.0,
                    (0.0, max(0.0, limit - 0.1)),
                ),
            ],
            f"{w} × {h}  ·  "
            + t("По разрешению|Based on dimensions")
            + f" · {recommend(w,h)}. "
            + t(
                "Сравните детали на пробе. Полная обработка добавит новый файл в библиотеку, исходник сохранится.|Inspect a trial first. Full processing adds a file to your library, preserving the original."
            ),
        )
        if not values:
            return
        trial = values["test"]
        off = values["offset"] if trial else 0
        start = c.get("start", 0) + off
        dur = min(limit - off, 1.0) if trial else limit
        tmp = Path(self.temp.name)
        view = tmp / (str(time.time_ns()) + ".mp4")
        fps = self.doc["fps"]

        def worker():
            name = upscale(
                self.base,
                c["file"],
                self.conf[values["record"]],
                start=start,
                duration=dur,
                fps=fps,
                policy=self.conf.get("policy", {}),
                control=self.ctrl,
                notify=lambda v: self.bus.tick.emit("Real-ESRGAN", v),
                destination=tmp if trial else self.base,
            )
            result = (tmp if trial else self.base) / name
            pair(src, result, view, start, fps, dur, self.ctrl)
            return name

        def ready(n):
            if not trial:
                self.add_cards([n])
            dialog = Compare(self, view)
            dialog.exec()
            dialog.deleteLater()
            self.status.setText(t("Проба завершена|Trial completed") if trial else n)

        self.run(worker, ready, True)

    def connections(self):
        from .connections_ui import Connections

        panel = Connections(self)
        panel.exec()
        panel.deleteLater()

    def chat(self):
        from .conversation import Chat

        q = Chat(self)
        q.exec()
        q.deleteLater()

    def manage_weights(self):
        from .library_ui import manage

        manage(self, profile())

    def models(self):
        t = self.tr2
        key, ok = QInputDialog.getItem(
            self,
            "AI",
            t("Локальные модули|Local tools"),
            [
                "Whisper",
                "Whisper small",
                "Piper",
                "Piper RU",
                "LLM",
                "LLM Lite",
                "SD",
                "RealESRGAN",
                "RealESRGAN 4x",
                "Video UNet",
                "Video Ref",
                "YuNet",
                "PP-HumanSeg",
                "Video VAE",
                "Video T5",
            ],
            0,
            False,
        )
        if not ok:
            return
        if key in ("YuNet", "PP-HumanSeg"):
            slot = "YuNet" if key == "YuNet" else "matte"
            if slot in self.conf:
                if (
                    QMessageBox.question(
                        self, key, t("Отключить модуль?|Disconnect tool?")
                    )
                    == QMessageBox.Yes
                ):
                    self.store_connection(slot, None)
            else:
                model = QFileDialog.getOpenFileName(
                    self, key + " 2023mar", "", "*.onnx"
                )[0]
                if model:
                    self.connect_files(slot, model)
            return
        if key in self.conf:
            exe, model, sha, eh = self.conf[key][:4]
            if (
                QMessageBox.question(
                    self,
                    key,
                    f"{exe}\n{model}\nSHA256 {sha}\n"
                    + t("Отключить модуль?|Disconnect tool?"),
                )
                == QMessageBox.Yes
            ):
                self.store_connection(key, None)
            return
        exe = QFileDialog.getOpenFileName(
            self,
            {
                "LLM": "llama-completion.exe",
                "LLM Lite": "llama-completion.exe",
                "SD": "sd-cli.exe",
                "RealESRGAN": "realesrgan-ncnn-vulkan.exe",
                "RealESRGAN 4x": "realesrgan-ncnn-vulkan.exe",
            }.get(
                key,
                (
                    "whisper-cli.exe"
                    if key.startswith("Whisper")
                    else "sd-cli.exe" if key.startswith("Video") else "piper.exe"
                ),
            ),
            "",
            "*.exe",
        )[0]
        if not exe:
            return
        model = QFileDialog.getOpenFileName(
            self,
            key,
            "",
            {
                "LLM": "*.gguf",
                "LLM Lite": "*.gguf",
                "SD": "*.gguf *.safetensors",
                "RealESRGAN": "realesr-animevideov3-x2.bin",
                "RealESRGAN 4x": "realesr-animevideov3-x4.bin realesrgan-x4plus.bin",
            }.get(
                key,
                (
                    "*.bin"
                    if key.startswith("Whisper")
                    else "*.gguf *.safetensors" if key.startswith("Video") else "*.onnx"
                ),
            ),
        )[0]
        if not model:
            return
        self.connect_files(key, model, exe)

    def store_connection(self, key, record):
        # A failed disk write must not silently enable or disable a module.
        pending = dict(self.conf)
        if record is None:
            pending.pop(key, None)
        else:
            pending[key] = record
        ed.atomic(self.prefs, pending)
        self.conf.clear()
        self.conf.update(pending)

    def connect_files(self, key, model, exe=None, after=None):
        from .enrollment import inspect_files

        t = self.tr2
        label = t("Проверка файлов|Checking files") + " · " + key

        def worker():
            return inspect_files(
                key,
                model,
                exe,
                self.ctrl,
                lambda fraction: self.bus.tick.emit(label, fraction),
            )

        def accept(candidate):
            if exe:
                details = "\n\n".join(
                    f"{p}\n{stamp[2]:,} B\nSHA256 {sha}"
                    for p, stamp, sha in zip(
                        candidate.files, candidate.stamps, candidate.hashes
                    )
                )
                question = QMessageBox(self)
                question.setWindowTitle(key)
                question.setTextFormat(Qt.PlainText)
                question.setText(
                    t(
                        "Проверьте источник и лицензию. Разрешить запуск?|Verify the source and licence. Allow execution?"
                    )
                    + "\n\n"
                    + str(exe)
                    + "\n"
                    + str(model)
                    + f"\n{candidate.stamps[0][2] / 1e6:.1f} MB"
                )
                question.setDetailedText(details)
                question.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
                question.setDefaultButton(QMessageBox.No)
                if question.exec() != QMessageBox.Yes:
                    return
            self.store_connection(key, candidate.record())
            if after is not None:
                after()

        self.run(worker, accept, True)

    def model(self, key):
        if key not in self.conf:
            raise Problem(
                self.tr2(
                    "Сначала подключите модель через меню «Речь и текст»|Connect a model under Speech & text first"
                )
            )
        exe, m, h, eh = self.conf[key][:4]
        if speech.token(exe) != eh:
            raise Problem("Executable changed")
        return exe, m, h

    def transcribe(
        self,
        translate=False,
        *,
        language="auto",
        on_applied=None,
        purpose="recognition",
    ):
        p = self.file()
        c = self.selected()
        keys = [k for k in ("Whisper", "Whisper small") if k in self.conf] or [
            "Whisper"
        ]
        from .resources import memory_free

        chosen = (
            keys[-1]
            if (memory_free() or 0) > 2100
            and self.conf.get("policy", {}).get("mode") != "economy"
            else keys[0]
        )
        from .connections import native_choices

        chosen = native_choices(
            self, purpose, [chosen] + [k for k in keys if k != chosen]
        )[0]
        sel = ask(
            self,
            "Whisper",
            [
                (
                    "lang",
                    self.tr2("Язык|Language"),
                    language,
                    [
                        "auto",
                        "ru",
                        "en",
                        "fr",
                        "de",
                        "es",
                        "it",
                        "zh",
                        "ar",
                        "he",
                        "ja",
                        "ko",
                        "hi",
                        "pt",
                        "uk",
                        "tr",
                        "pl",
                    ],
                ),
                ("ver", self.tr2("Модель|Model"), chosen, keys),
            ],
        )
        if not sel:
            return
        model = self.model(sel["ver"])
        if sel["lang"] not in ("auto", "en") and ".en." in Path(model[1]).name.lower():
            raise Problem("Whisper multilingual model required")
        if any(c.get(k) for k in ("reverse", "freeze", "loop")):
            raise Problem("Select a forward clip")
        speed = c.get("speed", 1)
        dur = c["duration"]
        at = c["at"]
        if dur * speed > 3600:
            raise Problem("Split clips longer than 60 minutes before transcription")
        if any(a < at + dur and b > at for a, b, _ in self.doc.get("cues", [])):
            if (
                QMessageBox.question(
                    self,
                    "Whisper",
                    self.tr2(
                        "Заменить существующие титры в пределах выбранного клипа? Это можно отменить.|Replace captions within the selected clip? This is undoable."
                    ),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        from .resources import allocate

        budget = allocate(self.conf.get("policy", {}), self.doc)
        if budget["ram_mib"] < (900 if sel["ver"] == "Whisper small" else 450):
            raise Problem("Insufficient RAM for ASR")

        def ready(result):
            def align(key, origin):
                new = [
                    [at + a / speed, at + min(dur, b / speed), s]
                    for a, b, s in result[origin]
                    if b > a >= 0 and a < dur * speed
                ]
                if key == "cues" and not new:
                    raise Problem("No speech in range")
                return speech.replace_cues(self.doc.get(key, []), new, at, at + dur)

            self.update_doc(cues=align("cues", "cues"), words=align("words", "tokens"))
            if on_applied:
                on_applied()
            self.status.setText(
                f'{result["language"]}   •   {len(result["cues"])}   /   {speech.fillers(result)[:3]}'
            )

        self.run(
            lambda: speech.listen(
                p,
                *model,
                language=sel["lang"],
                translate=translate,
                start=c.get("start", 0),
                span=dur * speed,
                threads=min(6, budget["threads"]),
                control=self.ctrl,
            ),
            ready,
            True,
        )

    def sync_recording(self):
        from .sync_audio import align

        t = self.tr2
        if not self.base or self.selected()["track"] >= 0:
            raise Problem("Sync selection")
        source, generation, base = self.doc, self.gen, self.base
        mic = self.tracks.selection
        choices = {
            f"{i + 1} · {c['file']} @ {c['at']:.3f}": i
            for i, c in enumerate(source["clips"])
            if c["track"] >= 0
        }
        if not choices:
            raise Problem("Sync selection")
        title = t("Синхронизация по звуку|Sync by waveform")
        answer = ask(
            self,
            title,
            [("reference", t("Камера|Camera"), next(iter(choices)), list(choices))],
            t(
                "Сравним первые 45 секунд. Нужен общий звук, сдвиг до 12 секунд. "
                "Камера останется на месте.|Compares the first 45 seconds. Both recordings "
                "need shared sound within 12 seconds. The video stays in place."
            ),
            width=570,
        )
        if not answer:
            return
        ref = choices[answer["reference"]]

        def ready(result):
            updated, lag, strength, trim = result
            if generation != self.gen or self.doc is not source:
                raise Problem("Project changed on disk")
            if updated == source:
                self.status.setText(t("Звук уже совмещён|Already aligned"))
                return
            prompt = t(
                "Позиция звука {at:.3f} с. Пропустить в начале {trim:.3f} с. "
                "Совпадение формы сигнала {score:.2f}. Применить?"
                "|Audio starts at {at:.3f} s. Skip {trim:.3f} s at the start. "
                "Waveform correlation {score:.2f}. Apply?"
            ).format(at=updated["clips"][mic]["at"], trim=trim, score=strength)
            if (
                QMessageBox.question(
                    self,
                    title,
                    prompt,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
            ):
                self.hist.set(updated)
                self.changed(mic)

        self.run(lambda: align(base, source, ref, mic, self.ctrl), ready, True)

    def timed_voice(self):
        t = self.tr2
        if not self.base or not self.doc.get("cues"):
            raise Problem(t("Сначала добавьте титры|Add captions first"))
        voices = [k for k in ("Piper RU", "Piper") if k in self.conf] or ["Piper"]
        from .connections import native_choices

        voices = native_choices(self, "dub", voices)
        req = ask(
            self,
            "Piper",
            [
                ("voice", t("Голос|Voice"), voices[0], voices),
                ("speed", t("Скорость|Speed"), 1.0, (0.5, 2.0)),
                (
                    "mute",
                    t(
                        "Отключить звук видео и речь, оставить музыку|Mute camera and voices, keep music"
                    ),
                    False,
                    None,
                ),
            ],
            t(
                "Сверьте текст и время. Каждая реплика начнётся по метке. Изменения шкалы можно отменить.|Check dialogue and timing. Each cue starts on its timestamp. Timeline edits can be undone."
            ),
        )
        if not req:
            return
        model = self.model(req["voice"])
        path = self.base / f"Dialogue-{time.time_ns()}.wav"
        d = copy.deepcopy(self.doc)
        if req["mute"]:
            for c in d["clips"]:
                if c["track"] >= 0 or c.get("voice"):
                    c["gain"] = 0

        ready = self.voice_receiver(d, path, 0)
        self.run(
            lambda: speech.time_voice(
                d["cues"],
                path,
                *model,
                speed=req["speed"],
                control=self.ctrl,
                notify=lambda n: self.bus.tick.emit("Piper", n),
            ),
            ready,
            True,
        )

    def dub(self):
        voices = [k for k in ("Piper RU", "Piper") if k in self.conf] or ["Piper"]
        if not self.base:
            raise Problem("Open a project folder first")
        from .connections import native_choices

        voices = native_choices(self, "speech", voices)
        params = ask(
            self,
            "Piper",
            [
                ("voice", self.tr2("Голос|Voice"), voices[0], voices),
                ("text", self.tr2("Текст|Text"), "", None),
                ("speed", self.tr2("Скорость|Speed"), 1.0, (0.5, 2)),
            ],
        )
        if not params:
            return
        model = self.model(params["voice"])
        path = self.base / ("Voice-" + str(time.time_ns()) + ".wav")

        at = self.tracks.playhead if self.tracks.playhead < ed.length(self.doc) else 0
        ready = self.voice_receiver(copy.deepcopy(self.doc), path, at)

        def speak():
            speech.speak(params["text"], path, *model, speed=params["speed"])
            return ed.media(path)[0]

        self.run(speak, ready)

    def voice_receiver(self, doc, path, at):
        # One undo step. Never target a previously selected or asynchronously
        # inserted clip. A late worker cannot overwrite another open document.
        generation, source = self.gen, self.doc

        def ready(duration):
            if self.gen != generation or self.doc is not source:
                raise Problem("Project changed on disk")
            updated = dict(
                doc,
                clips=doc["clips"] + [ed.clip(path.name, at, duration, -2, voice=True)],
            )
            self.hist.set(updated)
            self.add_cards([path.name])
            self.changed(len(updated["clips"]) - 1)
            self.required[path.name] = None
            self.next_card()

        return ready

    def assistant(self):
        t = self.tr2
        folder = QFileDialog.getExistingDirectory(
            self, t("Папка исходников|Choose media folder"), str(self.base or "")
        )
        if not folder:
            return
        text, ok = QInputDialog.getMultiLineText(
            self,
            "MultStudio AI",
            t("Опишите монтаж|Describe the edit"),
            t("Собери вертикальное видео на 30 секунд|Make a 30 second vertical video"),
        )
        if not ok:
            return
        plan = auto.instruction(text)
        folder = Path(folder)
        fields = [
            ("count", "Видео|Videos", (1, 2147483647)),
            ("seconds", "Секунды|Seconds", (1, 600)),
            ("fps", "FPS", [24, 25, 30, 50, 60, 120]),
            ("portrait", "9:16", None),
            ("enhance", "Улучшить|Enhance", None),
            ("photos", "Только фото|Photos only", None),
            ("pauses", "Убрать паузы|Remove pauses", None),
            ("music", "Под музыку|To the beat", None),
            ("captions", "Субтитры Whisper|Whisper captions", None),
        ]
        plan = ask(
            self,
            t("План монтажа|Edit plan"),
            [(k, t(n), plan[k], s) for k, n, s in fields],
            t(
                "Локальные правила. Длина ограничена уникальным материалом. Первый вариант откроется на шкале. Остальные сохраняются вместе с проектом.|Local rules. Length depends on unique shots. Only the first variant is editable. Extra variants are saved in the project."
            ),
        )
        if not plan:
            return
        music = None
        if plan["music"]:
            p = QFileDialog.getOpenFileName(
                self,
                self.tr2("Музыка|Soundtrack"),
                str(folder),
                "Audio (" + " ".join("*" + s for s in ed.SOUND) + ")",
            )[0]
            if not p:
                return
            music = Path(p).resolve().relative_to(folder).as_posix()
            ed.local(folder, music, ed.SOUND)
        from .connections import native_choices

        wh = (
            native_choices(
                self,
                "captions",
                [k for k in ("Whisper", "Whisper small") if k in self.conf]
                or ["Whisper"],
            )[0]
            if plan["captions"]
            else None
        )
        model = self.model(wh) if plan["captions"] else None
        if not self.confirm():
            return

        def work():
            docs = auto.assemble(
                folder, plan, music, notify=lambda s: self.bus.tick.emit(s, -1)
            )
            if model:
                for i, d in enumerate(docs):
                    path = Path(self.temp.name) / (str(time.time_ns()) + ".wav")
                    export(folder, d, path, control=self.ctrl)
                    asr = speech.listen(path, *model)
                    d.update(cues=asr["cues"], words=asr["tokens"])
            return docs

        def ready(docs):
            self.reset(folder, docs[0], dirty=True)
            self.more = docs[1:]
            self.changed(0)
            self.status.setText(
                t("Вариантов в экспорте|Variants ready for export")
                + f"  ·  {len(docs)}   /   {min(map(ed.length,docs)):.1f}–{max(map(ed.length,docs)):.1f} s   /   {plan['seconds']} s"
            )

        self.run(work, ready)

    def collect_media(self):
        from .transfer import collect

        t = self.tr2
        if not self.base or not self.doc["clips"]:
            raise Problem(t("Добавьте клип|Add a clip first"))
        folder = QFileDialog.getExistingDirectory(
            self,
            t(
                "Копия проекта со всеми использованными оригиналами|Copy project with all referenced originals"
            ),
            str(self.base),
        )
        if not folder:
            return
        base = self.base
        docs = [self.doc, *self.more]
        label = t("Копирование медиа|Collecting media")
        self.run(
            lambda: collect(
                base, docs, folder, self.ctrl, lambda n: self.bus.tick.emit(label, n)
            ),
            lambda path: QMessageBox.information(
                self, t("Проект скопирован|Project collected"), str(path)
            ),
            True,
        )

    def verify_media(self):
        from .transfer import verify

        t = self.tr2
        filename, _ = QFileDialog.getOpenFileName(
            self,
            t("Проверить копию проекта|Verify collected project"),
            str(self.base or ""),
            "Project (*.json)",
        )
        if not filename:
            return
        label = t("Проверка копии|Verifying copy")
        self.run(
            lambda: verify(
                Path(filename), self.ctrl, lambda n: self.bus.tick.emit(label, n)
            ),
            lambda result: QMessageBox.information(
                self,
                t("Копия проверена|Copy verified"),
                t("Файлов|Files")
                + f" · {result['files']}\n"
                + t("Байт|Bytes")
                + f" · {result['bytes']}\n"
                + t("Дополнительных вариантов|Additional variants")
                + f" · {result['variants']}",
            ),
            True,
        )

    def render(self):
        t = self.tr2
        if not self.doc["clips"]:
            raise Problem(t("Добавьте клип|Add a clip first"))
        opt = ask(
            self,
            t("Экспорт|Export"),
            [
                (
                    "format",
                    t("Форматы|Formats"),
                    self.recipe_export.get("format", "mp4"),
                    None,
                ),
                (
                    "codec",
                    t("Кодек|Codec"),
                    self.recipe_export.get("codec", "auto"),
                    ["auto", "h264", "h265", "vp9", "av1"],
                ),
                ("device", t("Устройство|Device"), "auto", list(ENGINES)),
                (
                    "fallback_cpu",
                    t(
                        "Перейти на CPU при отказе запуска H.264|Use CPU if H.264 hardware fails to start"
                    ),
                    False,
                    None,
                ),
                (
                    "smart",
                    t(
                        "Кэш сцен с отдельным звуком · до 1 ГиБ|Session cache for separate audio · 1 GiB"
                    ),
                    False,
                    None,
                ),
                (
                    "original",
                    t(
                        "Сохранить потоки исходного MP4, если возможно|Keep original MP4 streams if possible"
                    ),
                    False,
                    None,
                ),
                (
                    "mbps",
                    "Mbit/s",
                    float(self.recipe_export.get("mbps", 8)),
                    (0.1, 240),
                ),
                ("ranges", t("Отрезки в секундах|Ranges in seconds"), "", None),
                (
                    "cutlist",
                    t("Загрузить отрезки CSV/TSV|Load ranges from CSV/TSV"),
                    False,
                    None,
                ),
                (
                    "parallel",
                    t(
                        "Два формата параллельно · CPU без кэша, если хватает памяти|Two formats at once · CPU without cache, if memory allows"
                    ),
                    False,
                    None,
                ),
                ("clean", t("Также без титров|Also without captions"), False, None),
                (
                    "all",
                    t("Все варианты|All variants") + " × " + str(1 + len(self.more)),
                    True,
                    None,
                ),
                (
                    "size",
                    t("Размер|Frame size"),
                    t("Как в проекте|Canvas"),
                    [
                        t("Как в проекте|Canvas"),
                        *jobs.PAIRS,
                        "3840x2160",
                        "1920x1080",
                        "1080x1920",
                        "1080x1080",
                        "1080x1350",
                        "1280x720",
                        "720x1280",
                    ],
                ),
            ],
            ", ".join(FORMATS)
            + "\n"
            + t(
                "Форматы через запятую, кодек auto. Оставьте отрезки пустыми для всего проекта или укажите 0-5; 8-12. Каждая пара размеров даст два видео в указанном порядке. Большие очереди делятся на блоки по 20. Проверьте кадрирование.|Separate formats with commas and use auto. Leave ranges blank for the whole project or enter 0-5; 8-12. Paired sizes produce two videos in order. Larger queues use chunks of 20. Check framing."
            ),
            width=620,
            fit_choices=True,
        )
        if not opt:
            return
        self.recipe_export = {}
        docs = copy.deepcopy([self.doc] + (self.more if opt.pop("all") else []))
        cache = self.segments if opt.pop("smart") else None
        size = opt.pop("size")
        if size == t("Как в проекте|Canvas"):
            size = "Canvas"
        fmts = list(
            dict.fromkeys(x.strip().lower() for x in opt.pop("format").split(","))
        )
        codec = tools.suggested_codec(opt["codec"], fmts)
        if codec != opt["codec"]:
            if (
                QMessageBox.question(
                    self,
                    t("Кодек|Codec"),
                    t(
                        "Выбранный кодек не подходит для всех форматов. Подобрать совместимые кодеки автоматически?"
                        "|The codec is incompatible with some formats. Choose a compatible codec per format?"
                    ),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
            opt["codec"] = codec
        ranges = opt.pop("ranges", "")
        if opt.pop("cutlist", False):
            if ranges.strip():
                raise Problem(
                    t(
                        "Выберите либо CSV, либо ручные отрезки|Choose either CSV or typed ranges"
                    )
                )
            filename, _ = QFileDialog.getOpenFileName(
                self,
                "CSV · source,in,out[,variant]",
                str(self.base),
                "CSV / TSV (*.csv *.tsv)",
            )
            if not filename:
                return
            ranges = Path(filename)

        def plan():
            result = jobs.ExportPlan(
                docs, size, ranges, fmts, self.ctrl, self.temp.name
            )
            try:
                total = 0
                for d in result:
                    self.ctrl.check()
                    total += sum(
                        estimate(d, opt["mbps"], fmt)
                        * (1 + int(opt["clean"] and fmt not in ("mp3", "wav")))
                        for fmt in fmts
                    )
                return result, total
            except Exception:
                result.close()
                raise

        self.run(plan, lambda pair: self.export_plan(pair, cache, fmts, opt), True)

    def export_plan(self, pair, cache, fmts, opt):
        docs, total = pair
        t = self.tr2
        folder = QFileDialog.getExistingDirectory(
            self,
            t("Папка экспорта|Destination") + f"   ≈ {total/1e6:.1f} MB",
            str(self.base),
        )
        if not folder:
            docs.close()
            return
        labels = {
            "check": t("Проверка источников|Checking sources"),
            "hash": t("Чтение файлов|Reading files"),
            "file": t("Экспорт|Export"),
            "cpu": t(
                "Аппаратный кодер не запустился. Экспорт на CPU|Hardware unavailable. Encoding on CPU"
            ),
            "probe": t("Проверка кадров и звука|Checking frames and audio"),
            "verify": t("Контрольная сумма|Checksum"),
            "commit": t("Сохранение файла|Saving output"),
        }
        self.export_stage = labels["check"]
        self.last_fraction = -2
        state = [self.export_stage]
        switches = []

        def stage(key, i, count):
            if key == "cpu":
                switches.append(i)
            state[0] = labels[key] + (f" · {i}/{count}" if i else "")
            self.bus.tick.emit(state[0], -1)

        def execute():
            try:
                return jobs.render_queue(
                    self.base,
                    docs,
                    folder,
                    fmts,
                    control=self.ctrl,
                    stage=stage,
                    progress=lambda n: self.bus.tick.emit(state[0], n),
                    cache=cache,
                    policy=self.conf.get("policy", {}),
                    **opt,
                )
            finally:
                docs.close()

        started = self.run(
            execute,
            lambda paths: QMessageBox.information(
                self,
                t("Готово|Done"),
                "\n".join(map(str, paths[:12]))
                + f"\n× {len(paths)}"
                + (f"\n{labels['cpu']} · {len(switches)}" if switches else ""),
            ),
            True,
        )
        if not started:
            docs.close()


def launch():
    app = QApplication.instance() or QApplication(["MultStudio AI"])
    app.setApplicationName("MultStudio AI")
    from PySide6.QtGui import QImageReader

    QImageReader.setAllocationLimit(min(192, QImageReader.allocationLimit() or 192))
    app.setStyle("Fusion")
    checking = "--self-check" in sys.argv and app.platformName() == "offscreen"
    if getattr(sys, "frozen", False) and sys.platform == "win32" and not checking:
        from .windows_terms import review

        if not review(profile(), Path(sys.executable).parent):
            return 1
    ui = Editor()
    if checking:
        from .check import packaged_check

        return packaged_check(app, ui)
    if "onboard" not in ui.conf:
        from .welcome import welcome

        welcome(ui)
        ui.temp.cleanup()
        ui.deleteLater()
        ui = Editor()
    ui.show()
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".json"):
        ui.safe(ui.open, sys.argv[1])
    return app.exec()
