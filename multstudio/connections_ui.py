"""Bilingual local-first connection manager, task bindings and text workshop."""

from __future__ import annotations
import copy
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGridLayout,
    QLineEdit,
    QComboBox,
    QPlainTextEdit,
    QPushButton,
    QMessageBox,
    QCheckBox,
    QLabel,
    QTabWidget,
    QScrollArea,
    QListWidget,
    QListWidgetItem,
)
from PySide6.QtCore import Qt
from . import connections as c
from .routing import request_text, confirm
from .project import Problem


class Connections(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.e = editor
        self.t = t = editor.tr2
        self.root = editor.prefs.parent
        self.state = c.load(self.root)
        self.busy = False
        self.uid = None
        self.setWindowTitle(t("Нейросети и подключения|AI models and connections"))
        self.resize(880, 674)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(21, 17, 21, 17)
        header = QHBoxLayout()
        lay.addLayout(header)
        title = QLabel(self.windowTitle())
        title.setStyleSheet("font-size:21px;font-weight:650")
        header.addWidget(title, 1)
        self.local = QCheckBox(t("На этом ПК|Loopback"))
        self.cloud = QCheckBox(t("Облако|Cloud"))
        for cb, k in [(self.local, "loopback"), (self.cloud, "cloud")]:
            cb.setChecked(self.state[k])
            cb.clicked.connect(
                lambda on, key=k: self.guard(lambda: self.permission(key, on))
            )
            header.addWidget(cb)
        self.off = self.button("Автономно|Offline", self.offline)
        header.addWidget(self.off)
        self.hint = self.label(
            "Подключения выключены по умолчанию. Обычный монтаж и локальные файлы моделей работают автономно.|Connections are off by default. Local editing and model files work offline."
        )
        lay.addWidget(self.hint)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        lay.addWidget(self.tabs, 1)
        self.build_accounts()
        self.build_tasks()
        self.build_desk()
        self.status = self.label(
            "Приложение бесплатно. Сторонние сервисы могут брать плату.|The editor is free. Third-party services may charge fees."
        )
        footer = QHBoxLayout()
        footer.addWidget(self.status, 1)
        footer.addWidget(self.button("Закрыть|Close", self.reject))
        lay.addLayout(footer)
        self.reload()

    def button(self, name, fn):
        b = QPushButton(self.t(name))
        b.setAutoDefault(False)
        b.clicked.connect(lambda: self.guard(fn))
        return b

    def label(self, text):
        l = QLabel(self.t(text))
        l.setTextFormat(Qt.PlainText)
        l.setWordWrap(True)
        return l

    def build_accounts(self):
        t = self.t
        page = QWidget()
        self.tabs.addTab(page, t("Подключения|Connections"))
        body = QHBoxLayout(page)
        left = QVBoxLayout()
        self.empty_hint = self.label(
            "Сохранённые подключения появятся здесь.|Saved connections appear here."
        )
        self.empty_hint.setObjectName("dim")
        left.addWidget(self.empty_hint)
        self.accounts = QListWidget()
        self.accounts.setMinimumWidth(178)
        self.accounts.setMaximumWidth(255)
        self.accounts.currentRowChanged.connect(lambda _: self.guard(self.select_row))
        left.addWidget(self.accounts, 1)
        left.addWidget(self.button("+ Добавить|+ Add", self.new))
        self.drop = self.button("Удалить подключение|Remove connection", self.delete)
        left.addWidget(self.drop)
        body.addLayout(left)
        right = QVBoxLayout()
        body.addLayout(right, 1)
        form = QFormLayout()
        right.addLayout(form)
        self.title = QLineEdit()
        self.title.setMaxLength(60)
        self.title.setPlaceholderText(t("Имя без секретов|Label without secrets"))
        form.addRow(t("Название|Label"), self.title)
        self.provider = QComboBox()
        for k, r in c.DRIVERS.items():
            self.provider.addItem(r.label, k)
        form.addRow(t("Поставщик|Provider"), self.provider)
        self.url = QLineEdit()
        self.url.setMaxLength(320)
        self.url.setPlaceholderText("https://api.example.org/v1")
        form.addRow(t("Адрес API|API base"), self.url)
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setMaxLength(1200)
        self.secret.setContextMenuPolicy(Qt.NoContextMenu)
        self.secret.setDragEnabled(False)
        form.addRow(t("Ключ API|API key"), self.secret)
        self.clear_key = QCheckBox(t("Убрать сохранённый ключ|Remove saved key"))
        form.addRow("", self.clear_key)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.lineEdit().setMaxLength(196)
        self.model.setInsertPolicy(QComboBox.NoInsert)
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model.setMinimumContentsLength(12)
        form.addRow(t("Модель|Model"), self.model)
        self.provider.currentIndexChanged.connect(self.provider_change)
        self.url.textEdited.connect(self.destination_changed)
        row = QHBoxLayout()
        self.get_models = self.button("Список моделей|List models", self.list_models)
        row.addWidget(self.get_models)
        self.store = self.button("Сохранить|Save", self.save)
        self.store.setObjectName("cta")
        row.addWidget(self.store)
        right.addLayout(row)
        self.about = self.label("")
        right.addWidget(self.about)
        row = QHBoxLayout()
        self.test_kind = QComboBox()
        for k in c.TEXT:
            self.test_kind.addItem(t(c.TASKS[k]), k)
        self.test = self.button("Проверить задачу|Test task", self.probe)
        row.addWidget(self.test_kind, 1)
        row.addWidget(self.test)
        right.addLayout(row)
        self.checks = self.label("")
        right.addWidget(self.checks)
        right.addStretch()

    def build_tasks(self):
        t = self.t
        area = QScrollArea()
        area.setWidgetResizable(True)
        pane = QWidget()
        area.setWidget(pane)
        self.tabs.addTab(area, t("Назначения|Task routing"))
        body = QVBoxLayout(pane)
        body.addWidget(
            self.label(
                "Проверенные подключения можно назначить на текстовые задачи. Изображения, звук и видео обрабатываются на ПК. Сначала сохраните назначения.|Tested connections can serve text tasks. Pictures, sound and video stay local. Save your choices before use."
            )
        )
        grid = QGridLayout()
        body.addLayout(grid)
        self.default = QComboBox()
        grid.addWidget(self.label("По умолчанию|Default"), 0, 0)
        grid.addWidget(self.default, 0, 1)
        self.routes = {}
        for i, (k, name) in enumerate(c.TASKS.items(), 1):
            cb = QComboBox()
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(26)
            self.routes[k] = cb
            grid.addWidget(self.label(name), i, 0)
            grid.addWidget(cb, i, 1)
            grid.addWidget(
                self.button("Открыть|Open", lambda key=k: self.launch(key)), i, 2
            )
        grid.setColumnStretch(1, 1)
        self.route_save = self.button("Сохранить назначения|Save routing", self.assign)
        self.route_save.setObjectName("cta")
        body.addWidget(self.route_save)
        body.addWidget(
            self.label(
                "Модель по умолчанию используется только для пройденных проверок. Других поставщиков редактор не выбирает.|The default model applies only to its tested tasks. There is no provider failover."
            )
        )
        for title, fn in [
            ("Файлы локальных моделей|Local model files", self.e.models),
            (
                "Установить или убрать копии моделей|Install or remove local copies",
                self.e.manage_weights,
            ),
            (
                "Оборудование, требования и место|Hardware, requirements and space",
                self.e.resources,
            ),
        ]:
            body.addWidget(self.button(title, lambda run=fn: self.leave(run)))

    def build_desk(self):
        t = self.t
        page = QWidget()
        self.tabs.addTab(page, t("Работа с текстом|Text workspace"))
        box = QVBoxLayout(page)
        self.kind = QComboBox()
        for k in ("script", "board", "analysis", "translate"):
            self.kind.addItem(t(c.TASKS[k]), k)
        box.addWidget(self.kind)
        self.dest = self.label("")
        box.addWidget(self.dest)
        self.kind.currentIndexChanged.connect(self.describe)
        self.ask = QPlainTextEdit()
        self.ask.setPlaceholderText(
            t(
                "Только этот текст будет добавлен к инструкции задачи. Не вводите ключи или персональные данные.|Only this text will accompany the task prompt. Do not enter credentials or personal data."
            )
        )
        box.addWidget(self.ask, 1)
        self.generate = self.button(
            "Подготовить ответ|Generate response", self.run_text
        )
        self.generate.setObjectName("cta")
        box.addWidget(self.generate)
        self.answer = QPlainTextEdit()
        self.answer.setPlaceholderText(t("Редактируемый результат|Editable result"))
        box.addWidget(self.answer, 1)
        box.addWidget(
            self.button("Открыть как сценарий…|Open as screenplay…", self.screenplay)
        )

    def guard(self, call):
        if self.busy:
            return
        try:
            call()
        except Exception as ex:
            self.notice(ex)
            self.cloud.setChecked(self.state["cloud"])
            self.local.setChecked(self.state["loopback"])

    def notice(self, ex):
        if isinstance(ex, c.Refused):
            self.status.setText(str(ex).split(" / ")[-1 if self.e.eng else 0])
        else:
            self.status.setText(
                self.t(
                    "Не удалось выполнить. Проверьте ввод, модель, доступ и свободное место.|Check input, model, permissions and available space."
                )
            )

    def work(self, fn, done):
        if self.e.ctrl:
            c.fail(c.ABSENT)
        self.busy = True
        for w in (self.tabs, self.local, self.cloud, self.off):
            w.setEnabled(False)
        self.status.setText(self.t("Обработка…|Processing…"))

        def safe():
            try:
                return True, fn()
            except c.Refused as x:
                return False, str(x)
            except Exception:
                return False, c.transport.NETWORK

        def finish(pair):
            self.busy = False
            for w in (self.tabs, self.local, self.cloud, self.off):
                w.setEnabled(True)
            if pair[0]:
                self.guard(lambda: done(pair[1]))
            else:
                self.notice(c.Refused(pair[1]))

        self.e.run(safe, finish, False)

    def reject(self):
        if not self.busy:
            self.secret.clear()
            super().reject()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)

    def permission(self, key, on):
        if on:
            message = (
                self.t(
                    "Запросы к серверу на компьютере могут пересылаться дальше. Включайте только для доверенного сервера.|A local server could forward data. Enable only for a trusted server."
                )
                if key == "loopback"
                else self.t(
                    "Текст передаётся поставщику с вашего компьютера. Поставщик может брать плату по вашему ключу. Подписка на чат не включает API автоматически.|Requests go directly to the provider and may cost money on your account. A chat subscription does not imply API access."
                )
            )
            if (
                QMessageBox.question(
                    self,
                    self.windowTitle(),
                    message,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                self.local.setChecked(self.state["loopback"])
                self.cloud.setChecked(self.state["cloud"])
                return
        self.update_state({key: on})

    def offline(self):
        self.update_state(dict(loopback=False, cloud=False))
        self.local.setChecked(False)
        self.cloud.setChecked(False)
        self.secret.clear()

    def update_state(self, fields):
        new = {**self.state, **fields}
        c.persist(self.root, self.state, new)
        self.state = new
        self.describe()
        self.status.setText(self.t("Настройки сохранены|Settings saved"))

    def reload(self, uid=None):
        self.state = c.load(self.root)
        self.cloud.setChecked(self.state["cloud"])
        self.local.setChecked(self.state["loopback"])
        self.accounts.blockSignals(True)
        self.accounts.clear()
        self.empty_hint.setVisible(not self.state["items"])
        pos = -1
        for i, r in enumerate(self.state["items"]):
            line = QListWidgetItem(r["label"] + "\n" + r["model"])
            line.setData(Qt.UserRole, r["id"])
            self.accounts.addItem(line)
            if r["id"] == uid:
                pos = i
        self.accounts.setCurrentRow(pos)
        self.accounts.blockSignals(False)
        self.select_row()
        for task, cb in {"": self.default, **self.routes}.items():
            cb.clear()
            cb.addItem(
                (
                    self.t("Локально · авто|Local · auto")
                    if not task or task not in c.TEXT
                    else self.t("По умолчанию|Use default")
                ),
                "",
            )
            if task in c.TEXT:
                cb.addItem(self.t("Только на ПК|Local files only"), "builtin")
            if task == "vision":
                cb.addItem("Haar", "builtin")
            for key in c.NATIVE.get(task, ()):
                if key in self.e.conf:
                    cb.addItem(key, key)
            for r in self.state["items"]:
                if (not task and r["verified"]) or task in r["verified"]:
                    cb.addItem(r["label"] + "  ·  " + r["model"], r["id"])
            value = self.state["tasks"].get(task, "") if task else self.state["default"]
            if value and cb.findData(value) < 0:
                cb.addItem(self.t("Отключено|Disconnected"), value)
            cb.setCurrentIndex(max(0, cb.findData(value)))
        self.describe()

    def describe(self):
        try:
            k = self.kind.currentData()
            row = c.selected(self.state, k)
            name = (
                (row["label"] + "  ·  " + row["model"])
                if row
                else self.state["tasks"].get(k, "")
            )
            self.dest.setText(
                name
                if name and name != "builtin"
                else self.t("Локальный GGUF|Local GGUF")
            )
        except c.Refused as x:
            self.dest.setText(str(x).split(" / ")[-1 if self.e.eng else 0])

    def new(self):
        self.accounts.clearSelection()
        self.accounts.setCurrentRow(-1)
        self.select_row()
        self.title.setFocus()

    def select_row(self):
        line = self.accounts.currentItem()
        self.uid = line.data(Qt.UserRole) if line else None
        r = c.find(self.state, self.uid)
        self.provider.blockSignals(True)
        self.provider.setCurrentIndex(
            self.provider.findData(r["provider"] if r else "llama")
        )
        self.provider.blockSignals(False)
        self.provider_change()
        self.title.setText(r["label"] if r else "")
        if r:
            self.url.setText(r["url"])
            self.model.setEditText(r["model"])
        self.drop.setEnabled(bool(r))
        self.clear_key.setVisible(bool(r and r["key"]))
        if r and r["key"]:
            self.secret.setPlaceholderText(
                self.t("Сохранён для этого адреса|Stored for this endpoint")
            )
        self.checks.setText(
            self.t("Проверено · |Tested · ")
            + (
                ", ".join(self.t(c.TASKS[k]) for k in r["verified"])
                if r and r["verified"]
                else "—"
            )
        )

    def destination_changed(self):
        self.secret.clear()
        self.secret.setPlaceholderText(
            self.t("Системное хранилище Windows|Windows Credential Manager")
        )
        self.model.clear()
        self.clear_key.setChecked(False)

    def provider_change(self):
        key = self.provider.currentData()
        d = c.DRIVERS[key]
        self.url.setReadOnly(not d.editable)
        self.url.setText(d.url)
        self.destination_changed()
        self.test.setEnabled(d.wire != "comfy")
        self.test_kind.setEnabled(d.wire != "comfy")
        self.about.setText(
            self.t(
                "Только список локальных контрольных точек. Для переноса параметров используйте «Инструменты → Параметры из ComfyUI». Граф не запускается.|Lists local checkpoints only. Use Tools → ComfyUI preset to transfer settings. No graph runs."
            )
            if d.wire == "comfy"
            else self.t(
                "Сохраните модель. Для каждого назначения выполните короткий тест с примером. Список моделей сам по себе не подтверждает совместимость.|Save the model, then test each task with a sample. Listing a model does not verify its capabilities."
            )
        )

    def item(self):
        return c.entry(
            self.provider.currentData(),
            self.url.text().strip(),
            self.model.currentText().strip(),
            self.title.text().strip(),
            self.uid,
        )

    def save(self):
        r = self.item()
        c.save(self.root, self.state, r, self.secret.text(), self.clear_key.isChecked())
        self.secret.clear()
        self.reload(r["id"])
        self.status.setText(self.t("Подключение сохранено|Connection saved"))

    def delete(self):
        if (
            self.uid
            and QMessageBox.question(
                self,
                self.windowTitle(),
                self.t(
                    "Удалить это подключение и ключ из хранилища?|Remove this connection and its stored key?"
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            c.remove(self.root, self.state, self.uid)
            self.reload()
            self.status.setText(self.t("Подключение удалено|Connection removed"))

    def list_models(self):
        item = self.item()
        c.allowed(self.state, item)
        if not confirm(
            self, item, self.t("Список моделей|List models"), "GET", self.e.eng
        ):
            return
        key = self.secret.text()
        omit = self.clear_key.isChecked()

        def received(names):
            current = item["model"]
            self.model.clear()
            self.model.addItems(names)
            if current in names:
                self.model.setCurrentText(current)
            self.status.setText(
                self.t("Подключение доступно. Моделей · |Reachable. Models · ")
                + str(len(names))
            )

        self.work(
            lambda: c.execute(
                self.root,
                self.state,
                item,
                "list",
                consent=True,
                temporary=key,
                omit_key=omit,
                ctrl=self.e.ctrl,
            ),
            received,
        )

    def probe(self):
        item = c.find(self.state, self.uid)
        if (
            not item
            or any(
                item[k] != v
                for k, v in self.item().items()
                if k not in ("key", "verified")
            )
            or self.secret.text()
            or self.clear_key.isChecked()
        ):
            c.fail("Сначала сохраните изменения / Save changes first")
        c.allowed(self.state, item)
        task = self.test_kind.currentData()
        if not confirm(
            self,
            item,
            self.t(c.TASKS[task]),
            "\n\n".join(c.messages(task, c.PROBES[task][0])),
            self.e.eng,
        ):
            return

        def passed(ok):
            if ok:
                c.mark(self.root, self.state, item, task)
                self.reload(self.uid)
                self.status.setText(
                    self.t(
                        "Проверка пройдена. Выберите назначение.|Task test passed. Choose task routing."
                    )
                )

        self.work(
            lambda: c.execute(
                self.root,
                self.state,
                item,
                "probe",
                task=task,
                consent=True,
                ctrl=self.e.ctrl,
            ),
            passed,
        )

    def assign(self):
        self.update_state(
            dict(
                default=self.default.currentData(),
                tasks={
                    k: cb.currentData()
                    for k, cb in self.routes.items()
                    if cb.currentData()
                },
            )
        )

    def leave(self, fn):
        self.reject()
        self.e.safe(fn)

    def launch(self, task):
        self.assign()
        if task in c.TEXT and task != "edit":
            self.kind.setCurrentIndex(self.kind.findData(task))
            self.tabs.setCurrentIndex(2)
            return
        e = self.e
        self.leave(
            dict(
                edit=e.chat,
                image=e.generative,
                video=lambda: e.generative(
                    {
                        "mode": "video",
                        "reference": self.state["tasks"].get("video") == "Video Ref",
                    }
                ),
                recognition=e.transcribe,
                speech=e.dub,
                dub=e.timed_voice,
                upscale=e.neural,
                vision=lambda: e.reframe(True),
                captions=lambda: e.transcribe(purpose="captions"),
            )[task]
        )

    def run_text(self):
        text = self.ask.toPlainText().strip()
        runner = request_text(self.e, self, self.kind.currentData(), text)
        if not runner:
            return
        self.answer.clear()

        def ready(reply):
            self.answer.setPlainText(reply)
            self.status.setText(self.t("Готово. Проверьте текст.|Ready for review."))

        self.work(runner, ready)

    def screenplay(self):
        from .screenplay_ui import script_dialog

        text = self.answer.toPlainText().strip()
        if not text:
            return
        self.leave(lambda: script_dialog(self.e, text))
