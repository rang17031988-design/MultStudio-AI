"""Captions must keep text logical, visible, and tied to measured timings."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from multstudio import brand, catalog, edit, speech
from multstudio.text_layout import ass_layout


JP = "世界の楽しい旅へ出かけよう。旅行に持っていくものを準備しました。"


def message(text, **config):
    doc = dict(edit.new(), width=540, height=960, size=70)
    doc.update(config)
    return (
        speech.serialize([[0, 2, text]], "ass", doc).splitlines()[-1].split(",", 9)[9]
    )


class Layout(unittest.TestCase):
    def test_japanese_wrap(self):
        rows = message(JP).split(r"\N")
        landscape = message(JP, width=960, height=540).split(r"\N")
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(landscape), 2)
        for group in [rows, landscape]:
            self.assertEqual("".join(group), JP)
            self.assertTrue(all(not row.startswith("。") for row in group))
        self.assertLessEqual(max(map(len, rows)), 13)
        self.assertEqual(ass_layout("世界は「今日」", 4), r"世界は\N「今日」")

    def test_clusters_survive_narrow_column(self):
        for unit in (
            "は\u3099",
            "猫\U000e0100",
            "☕\ufe0f",
            "👩🏽‍🎓",
            "🇯🇵",
            "ｶﾞ",
            "한",
            "е\u0308",
        ):
            with self.subTest(unit=unit):
                self.assertEqual(
                    ass_layout("山" + unit + "空", 1), r"\N".join(("山", unit, "空"))
                )

    def test_utf8_logical_roundtrip(self):
        cues = [[0, 2, "מוצר ABC-123 כחול\n1200,00 ₽"], [2, 4, "ثوب XL\n日本語 한글"]]
        with tempfile.TemporaryDirectory() as d:
            for ext in ("ass", "srt", "vtt"):
                path = Path(d) / ("字幕." + ext)
                exported = speech.serialize(cues, ext)
                self.assertEqual(exported.count("\u2067"), 2 if ext == "ass" else 0)
                for codec in ("utf-8-sig", "utf-8"):
                    path.write_text(exported, encoding=codec)
                    self.assertEqual(speech.parse(path), cues)

    def test_isolate_each_rtl_line_and_strip_foreign_overrides(self):
        label = "מוצר ABC-123 כחול"
        self.assertEqual(
            message(label + "\n1200,00 ₽"), "\u2067" + label + "\u2069" + r"\N1200,00 ₽"
        )
        self.assertEqual(message("\u202e12\u202c\u2067 Привет\u2069"), "12 Привет")
        self.assertNotIn(r"{\pos", message(r"{\pos(0,0)}שלום"))
        rows = message("ثوب أزرق جميل مصنوع من القطن الخالص").split(r"\N")
        self.assertGreater(len(rows), 1)
        self.assertTrue(
            all(r.startswith("\u2067") and r.endswith("\u2069") for r in rows)
        )

    def test_catalog_price_separate_for_rtl(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "01.jpg").touch()
            row = dict(id="01", name="מוצר ABC-123 כחול", price="1200,00")
            for name, sep in (
                (row["name"], "\n"),
                ("ثوب XL", "\n"),
                ("Синий XL", "  ·  "),
            ):
                item = catalog.match(d, [dict(row, name=name)])[0]
                plan = catalog.plan(d, item, brand.Kit(), variant=2)
                self.assertEqual(plan["cues"][0][2], name + sep + "1200,00 ₽")
            for field in ("name", "price", "description", "benefit"):
                bad = dict(row, **{field: "\u202e123"})
                self.assertTrue(catalog.match(d, [bad])[0].errors)

    def test_karaoke_measured_once(self):
        for text in ("Привет\nВика", "Good\nmorning", JP + "\n旅行"):
            a, b = text.splitlines()
            words = [[0.1, 0.4, a], [1, 1.3, b]]
            msg = message(text, style="karaoke", words=words)
            self.assertEqual(
                re.findall(r"\{[^}]+\}", msg), [r"{\kt10\kf30}", r"{\kt100\kf30}"]
            )
            self.assertEqual(re.sub(r"\{[^}]+\}", "", msg), message(text))
            self.assertNotIn(
                r"\kf", message(text + "?", style="karaoke", words=words[:1])
            )

    @unittest.skipUnless(
        shutil.which("ffmpeg")
        and (Path(os.environ.get("WINDIR", "")) / "Fonts" / "msgothic.ttc").is_file(),
        "Requires FFmpeg/libass and MS Gothic for a repeatable reference",
    )
    def test_ass_frames_keep_margins(self):
        with tempfile.TemporaryDirectory() as d:
            for w, h in ((540, 960), (960, 540)):
                doc = dict(
                    edit.new(), width=w, height=h, font="MS Gothic", size=70, align=5
                )
                Path(d, "text.ass").write_text(
                    speech.serialize([[0, 1, JP]], "ass", doc), encoding="utf-8-sig"
                )
                run = subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-f",
                        "lavfi",
                        "-i",
                        f"color=black:s={w}x{h}:r=1:d=1",
                        "-vf",
                        "ass=text.ass",
                        "-frames:v",
                        "1",
                        "-threads",
                        "1",
                        "-pix_fmt",
                        "gray",
                        "-f",
                        "rawvideo",
                        "pipe:1",
                    ],
                    cwd=d,
                    capture_output=True,
                    check=True,
                    timeout=30,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.assertEqual(len(run.stdout), w * h)
                xs = [i % w for i, pixel in enumerate(run.stdout) if pixel > 100]
                self.assertGreater(len(xs), 500)
                self.assertGreater(min(xs), 10)
                self.assertLess(max(xs), w - 10)
