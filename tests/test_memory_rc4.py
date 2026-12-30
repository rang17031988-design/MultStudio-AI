"""Bounded offscreen failures. Never exhaust the host's actual memory."""
import errno
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from multstudio import __main__ as cli, bootstrap, diagnostics, edit, jobs


class ResourceFailures(unittest.TestCase):
    def test_resource_messages(self):
        for error in (
            MemoryError("private"),
            OSError(errno.ENOMEM, "private"),
            ValueError("Insufficient RAM for ASR"),
            ValueError("RAM 200 < 1000 MiB."),
            ValueError("RAM"),
        ):
            for en in (False, True):
                code, hint = diagnostics.explain(error, en)
                self.assertEqual(code, "RAM")
                self.assertNotIn("private", hint)
        for winerror in (8, 14, 1455):
            cause = OSError("private")
            cause.winerror = winerror
            problem = ValueError("tool failed")
            problem.__cause__ = cause
            self.assertEqual(diagnostics.explain(problem)[0], "RAM")
        hint = diagnostics.explain(ValueError("Low RAM · ~683 MiB"), True)[1]
        self.assertIn("timeline", hint)
        self.assertEqual(diagnostics.explain(ValueError("Low VRAM"))[0], "VRAM")
        self.assertEqual(diagnostics.explain(OSError(errno.ENOSPC, "disk"))[0], "SPACE")

    def test_memory_check_is_redacted(self):
        def low():
            raise MemoryError("private")

        with tempfile.TemporaryDirectory() as td, patch("sys.stderr", None):
            self.assertEqual(bootstrap.run_check(low, td), 42)
            raw = next(Path(td).glob("failed-check-*.json")).read_text("utf8")
            self.assertNotIn("private", raw)
            self.assertEqual(json.loads(raw)["reason"], "insufficient memory")

    def test_source_qt_import_failure(self):
        original = __import__

        def missing(name, *args, **kwargs):
            if name == "studio":
                raise ImportError("DLL load failed while importing QtWidgets")
            return original(name, *args, **kwargs)

        with patch.object(bootstrap, "show_error") as warn, patch("builtins.__import__", missing):
            self.assertEqual(cli.main(["gui"]), 41)
            self.assertIn("QtWidgets", warn.call_args.args[0])
            self.assertIn("окружение", warn.call_args.args[0])

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
    def test_editor_recovery(self):
        subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve())],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(map(str, sys.path)),
            ),
            check=True,
            timeout=30,
        )


def exercise():
    from PySide6.QtCore import QEventLoop, Qt
    from PySide6.QtGui import QAction
    from multstudio import studio

    app = studio.QApplication([])
    assert app.platformName() == "offscreen"
    with patch.object(studio, "Editor", side_effect=MemoryError("private")), patch.object(
        bootstrap, "show_error"
    ) as warn:
        assert cli.main(["gui"]) == 41
        message = warn.call_args.args[0]
        assert "memory" in message and "памяти" in message and "private" not in message

    with tempfile.TemporaryDirectory() as td, patch("sys.excepthook") as unhandled:
        base = Path(td).resolve()
        os.environ["MS_HOME"] = str(base / "profile")
        ui = studio.Editor()
        ui.base = base
        ui.hist = edit.History(dict(edit.new(), clips=[edit.clip("one.mp4")]))
        ui.dirty = True
        actions = {a.shortcut().toString(): a for a in ui.findChildren(QAction)}
        project = base / "demo.json"

        def defaults(parent, title, rows, *args, **kwargs):
            return {r[0]: r[2] for r in rows}

        with patch.object(studio.QMessageBox, "exec", return_value=0):
            for error, code in (
                (MemoryError(), "RAM"),
                (RuntimeError("can't start new thread"), "WORKER"),
            ):
                with patch.object(studio, "ask", defaults), patch.object(
                    threading.Thread, "start", side_effect=error
                ):
                    actions["Ctrl+E"].trigger()
                assert ui.status.text().startswith(code) and ui.dirty
                assert not ui.ctrl and ui.menuBar().isEnabled()
                assert ui.progress.isHidden() and ui.stop.isHidden()
                assert all(ui.surface.layout().itemAt(i).widget().isEnabled() for i in (0, 1))

            plan = jobs.ExportPlan([ui.doc], "Canvas", "", ["mp4"], studio.Control(), td)
            with patch.object(studio.QFileDialog, "getExistingDirectory", return_value=td), patch.object(
                threading.Thread, "start", side_effect=MemoryError()
            ):
                ui.export_plan((plan, 1), None, ["mp4"], {})
            assert plan.stream.closed and not ui.ctrl and not ui.export_stage

            ui.status.clear()
            with patch.object(studio.QFileDialog, "getSaveFileName", return_value=(str(project), "")):
                with patch.object(edit, "save", side_effect=MemoryError()), patch.object(
                    studio, "QMessageBox", side_effect=MemoryError()
                ):
                    actions["Ctrl+S"].trigger()
                    assert ui.status.text().startswith("RAM") and ui.dirty and not project.exists()
                actions["Ctrl+S"].trigger()
                assert not ui.dirty and edit.read_doc(project) == ui.doc
            with patch.object(Path, "open", side_effect=MemoryError()):
                assert diagnostics.log_error(base, MemoryError())[0] == "RAM"

            # Deliver the next thumbnail through the actual Qt signal, then retry.
            ui.reset(base)
            (base / "two.mp4").write_bytes(b"fixture")
            with patch.object(ui, "next_card"):
                ui.add_cards(["one.mp4", "two.mp4"])
            ui.pending.clear()
            ui.pending.append("two.mp4")
            ui.decoding = True
            frame = (3, True, False, 32, 32, b"", [])
            with patch.object(threading.Thread, "start", side_effect=MemoryError()):
                ui.bus.assets.emit(ui.gen, "one.mp4", frame)
            assert not ui.decoding and list(ui.pending) == ["two.mp4"]
            assert ui.status.text().startswith("RAM")

            loop = QEventLoop()
            ui.bus.assets.connect(lambda *_: loop.quit(), Qt.QueuedConnection)
            with patch.object(studio, "card", return_value=frame):
                ui.next_card()
                loop.exec()
            assert not ui.decoding and ui.cards["two.mp4"][1] == frame[:5]
            with patch.object(studio, "QPixmap", side_effect=MemoryError()):
                ui.bus.assets.emit(ui.gen, "two.mp4", (*frame[:5], b"thumb", []))
            assert ui.cards["two.mp4"][1] is None and "two.mp4" not in ui.loaded

            ui.status.clear()
            with patch.object(studio, "QListWidgetItem", side_effect=MemoryError()):
                ui.bus.page.emit(ui.gen, ("one.mp4", "three.mp4"), 1)
                app.processEvents()
            assert ui.status.text().startswith("RAM") and "three.mp4" not in ui.cards
            assert ui.close()
            unhandled.assert_not_called()


if __name__ == "__main__":
    exercise()
