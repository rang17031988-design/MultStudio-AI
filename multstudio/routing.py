"""Bind task preferences to real editor actions. Models never receive project files."""

from . import connections as c
from .project import Problem


def confirm(parent, item, purpose, content, eng=False):
    from PySide6.QtWidgets import QMessageBox
    from PySide6.QtCore import Qt

    msg = QMessageBox(parent)
    msg.setWindowTitle("One request" if eng else "Один запрос")
    msg.setIcon(QMessageBox.Warning)
    msg.setTextFormat(Qt.PlainText)
    msg.setText(c.warning(item, purpose, content[:340], eng))
    if len(content) > 340:
        msg.setDetailedText(content)
    msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    msg.setDefaultButton(QMessageBox.No)
    return msg.exec() == QMessageBox.Yes


def request_text(editor, parent, task, text):
    """Prepare a closure on the UI thread, run only in the worker."""
    root = editor.prefs.parent
    state = c.load(root)
    item = c.selected(state, task)
    system, user = c.messages(task, text)
    if item:
        if not confirm(
            parent, item, editor.tr2(c.TASKS[task]), system + "\n\n" + user, editor.eng
        ):
            return None
        return lambda: c.execute(
            root,
            state,
            item,
            "run",
            task=task,
            text=text,
            consent=True,
            ctrl=editor.ctrl,
        )
    from . import copilot as ai

    config = c.native_config(editor.conf, state, task)
    policy = config.get("policy", {})
    doc = editor.doc

    def run():
        model = ai.choose_model(config, policy, doc)
        if not model:
            raise Problem(
                editor.tr2(
                    "Подключите GGUF или проверенный текстовый API|Connect a GGUF or a tested text endpoint"
                )
            )
        reply = ai.language_model(
            model, system, user, doc, policy, editor.ctrl, limit=384
        )
        if not reply.strip():
            c.fail(c.FORMAT)
        return reply

    return run


def chat_request(editor, parent, text, known):
    """Use deterministic actions locally, ask before a remote classification or script."""
    task = "script" if known == "scripts" else "edit"
    if not hasattr(editor, "prefs") or known not in ("unknown", "scripts"):
        return editor.conf, None, None
    state = c.load(editor.prefs.parent)
    item = c.selected(state, task)
    if not item:
        return c.native_config(editor.conf, state, task), None, None
    sys_msg, msg = c.messages(task, text)
    if not confirm(
        parent, item, editor.tr2(c.TASKS[task]), sys_msg + "\n\n" + msg, editor.eng
    ):
        return editor.conf, item, None
    runner = lambda: c.execute(
        editor.prefs.parent,
        state,
        item,
        "run",
        task=task,
        text=text,
        consent=True,
        ctrl=editor.ctrl,
    )
    return editor.conf, item, runner


def external_proposal(text, doc, item, reply, known):
    from . import copilot as ai

    if known == "scripts":
        p = ai.prepare(text, doc)
        p.update(
            ideas=reply, external=True, model_used=True, generated=True, guided=False
        )
    else:
        if reply == "scripts":
            c.fail("Попросите сценарий прямо / Request scripts explicitly")
        p = ai.prepare(text, doc, classification=reply)
    p["backend"] = item["label"] + " · " + item["model"]
    return p


def translate_request(editor, parent, state, item, cues, target):
    """One bounded batch, retaining all timing on the client and reviewing a draft."""
    import json

    if not cues or target not in ("ru", "en"):
        c.fail(c.FORMAT)
    content = (
        ("RU" if target == "ru" else "EN")
        + "\n"
        + json.dumps([r[2] for r in cues], ensure_ascii=False)
    )
    prompt, text = c.messages("translate", content)
    if not confirm(
        parent,
        item,
        editor.tr2("Текст реплик → |Caption text → ") + target.upper(),
        prompt + "\n\n" + text,
        editor.eng,
    ):
        return None

    def run():
        answer = c.execute(
            editor.prefs.parent,
            state,
            item,
            "run",
            task="translate",
            text=content,
            consent=True,
            ctrl=editor.ctrl,
        )
        try:
            rows = json.loads(answer)
        except (ValueError, RecursionError):
            c.fail(c.FORMAT)
        if not isinstance(rows, list) or len(rows) != len(cues):
            c.fail(c.FORMAT)
        if any(
            not isinstance(x, str)
            or not x.isprintable()
            or not x.strip()
            or len(x) > 500
            for x in rows
        ):
            c.fail(c.FORMAT)
        return [[a, b, rows[n].strip()] for n, (a, b, _) in enumerate(cues)]

    return run
