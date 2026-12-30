"""Offscreen interaction, real worker and Qt signal delivery. No desktop required."""

import importlib.util
import os
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest


def exercise():
    import faulthandler

    faulthandler.enable()
    from unittest.mock import patch
    from time import perf_counter
    from multstudio.studio import Editor, QApplication, ed
    from multstudio import diagnostics
    from PySide6.QtCore import QEventLoop, Qt

    app = QApplication([])
    with tempfile.TemporaryDirectory() as work:
        base = Path(work).resolve()
        os.environ["MS_HOME"] = str(base / "profile")
        ui = Editor()
        ui.warn = lambda e: sys.excepthook(type(e), e, e.__traceback__)

        def fail(*error):
            sys.__excepthook__(*error)
            app.exit(1)

        sys.excepthook = fail
        ui.show()
        app.processEvents()
        f = base / "demo.json"
        doc = ed.new()
        ed.save(f, doc)
        ui.open(f)
        ui.hist.set(dict(doc, width=960))
        ui.changed()
        ed.save(f, dict(doc, width=720), True)
        with patch.object(ui, "warn") as warn:
            ui.safe(ui.save)
            assert diagnostics.explain(warn.call_args.args[0])[0] == "CONFLICT"
        assert ui.dirty and ed.read_doc(f)["width"] == 720
        assert ed.restore(ui.recovery)[1]["width"] == 960

        media = [base / f"demo{i:04}.png" for i in range(1200)]
        for p in media:
            p.write_bytes(b"fixture")
        ui.reset()
        results = []

        def read(p, waveform=False):
            results.append(p.name)
            return (1, True, False, 32, 32, b"", [])

        complete = QEventLoop()
        ui.bus.done.connect(lambda *_: complete.quit(), Qt.QueuedConnection)
        pages = QEventLoop()

        def page(gen, names, i):
            if i + 64 >= len(names):
                pages.quit()

        ui.bus.page.connect(page, type=Qt.QueuedConnection)
        with patch("multstudio.studio.card", side_effect=read), patch.object(
            ui, "preview"
        ):
            ui.import_files(media)
            ui.stop.click()
            complete.exec()
            assert not ui.cards and ui.base is None and ui.ctrl is None
            start = perf_counter()
            ui.import_files(media + [media[0]])
            latency = (perf_counter() - start) * 1000
            assert not ui.cards and ui.ctrl is not None
            print("worker started", flush=True)
            complete.exec()
            if ui.library.count() < len(media):
                pages.exec()
            assert len(ui.cards) == ui.library.count() == 1200
            ui.media_filter.setText("1199")
            final = QEventLoop()
            ui.bus.assets.connect(
                lambda *_: final.quit() if not ui.decoding else None,
                Qt.QueuedConnection,
            )
            if ui.decoding:
                final.exec()
            assert results[-1] == "demo1199.png", results
            assert len(results) <= 25, len(results)
            assert not ui.library.item(1199).isHidden()
            assert ui.library.item(0).isHidden()
            ui.insert(media[-1].name)
            assert len(ui.doc["clips"]) == 1
            print(
                "files",
                len(media),
                "ms to return",
                round(latency, 2),
                "decoded",
                len(results),
            )
            ui.reset(base)
            with patch.object(ui, "next_card"):
                ui.add_cards([p.name for p in media[:100]])
                app.processEvents()
                for p in media[:100]:
                    ui.apply_cards(ui.gen, p.name, (1, True, True, 32, 32, b"", [1.0]))
                assert len(ui.loaded) == len(ui.tracks.waves) == 96
                assert ui.cards[media[0].name][1] is None
                with patch.object(ed, "media", return_value=(1, True, False, 32, 32)):
                    ui.insert(media[0].name)
                    print("insert requested", flush=True)
                    assert ui.ctrl and not ui.doc["clips"]
                    complete.exec()
                    assert ui.doc["clips"][0]["file"] == media[0].name
                ui.reset()
                ui.add_cards([p.name for p in media])
                assert len(ui.cards) == 64
                ui.reset()
                app.processEvents()
                assert not ui.cards
        ui.close()


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 required")
class Library(unittest.TestCase):
    def test_worker(self):
        subprocess.run(
            [sys.executable, "-B", __file__],
            env=dict(
                os.environ,
                QT_QPA_PLATFORM="offscreen",
                PYTHONPATH=os.pathsep.join(map(str, sys.path)),
            ),
            check=True,
            timeout=20,
        )


if __name__ == "__main__":
    exercise()
