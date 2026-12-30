"""Catalog and non-destructive brand tests. No web, store data or desktop."""

import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

from multstudio import catalog as cat, edit, brand
from multstudio.project import Problem


class CatalogTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name).resolve()
        self.row = dict(
            id="01", name="Тест", price="250,00", url="https://item.example"
        )
        (self.folder / "01.png").touch()

    def book(self, content, other=None):
        path = self.folder / "table.xlsx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("xl/worksheets/sheet1.xml", content)
            for name, data in (other or {}).items():
                z.writestr(name, data)
        return path

    def test_csv_and_folder_preview(self):
        table = self.folder / "list.csv"
        table.write_text("Артикул;Название;Цена\n01;Шар;42,20\n", encoding="utf-8-sig")
        row = cat.read_table(table)
        self.assertEqual(row, [dict(id="01", name="Шар", price="42,20")])
        self.assertEqual(cat.read_table(self.folder), [dict(id="01")])
        self.assertTrue(cat.match(self.folder, cat.read_table(self.folder))[0].errors)
        self.assertFalse(cat.match(self.folder, row)[0].errors)

    def test_sheet_safe_values(self):
        xml = """<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
        <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="inlineStr"><is><t>name</t></is></c><c r="C1" t="inlineStr"><is><t>price</t></is></c></row>
        <row r="2"><c r="A2" t="inlineStr"><is><t>01</t></is></c><c r="B2" t="inlineStr"><is><t>Лот</t></is></c><c r="C2"><v>23</v></c></row>
        </sheetData></worksheet>"""
        shared = {"xl/sharedStrings.xml": "<sst><si><t>id</t></si></sst>"}
        self.assertEqual(
            cat.read_table(self.book(xml, shared)),
            [dict(id="01", name="Лот", price="23")],
        )
        with self.assertRaises(Problem):
            cat.read_table(
                self.book(
                    xml.replace(
                        '<c r="A2" t="inlineStr"><is><t>01</t></is></c>',
                        '<c r="A2"><v>1</v></c>',
                    ),
                    shared,
                )
            )

    def test_blocks_active_xlsx(self):
        for xml, extra in [
            ("<!DOCTYPE x><sheet/>", {}),
            ("<sheet><f>CMD()</f></sheet>", {}),
            ("<sheet/>", {"xl/vbaProject.bin": "empty"}),
            (
                "<sheet/>",
                {"xl/_rels/workbook.xml.rels": '<rr><r TargetMode="External"/></rr>'},
            ),
            ("<sheet><hyperlink/></sheet>", {}),
        ]:
            with self.subTest(xml=xml, extra=extra):
                with self.assertRaisesRegex(
                    Problem, "DTD|plain values|embedded|external"
                ):
                    cat.read_table(self.book(xml, extra))

    def test_price_and_formula_guards(self):
        for change in (
            dict(price="0"),
            dict(price="-1"),
            dict(price="1,8.0"),
            dict(url="file:///abs"),
            dict(url="https://a@b"),
            dict(name="=1+1"),
            dict(name=" @Value"),
            dict(id="../01"),
            dict(template="exec"),
        ):
            with self.subTest(change=change):
                self.assertTrue(cat.match(self.folder, [self.row | change])[0].errors)

    def test_ambiguity_and_duplicates(self):
        self.assertTrue(
            all(x.errors for x in cat.match(self.folder, [self.row, self.row]))
        )
        (self.folder / "01~00.jpg").touch()
        self.assertTrue(cat.match(self.folder, [self.row])[0].errors)

    def test_exact_key_and_audio(self):
        for name in (
            "001.jpg",
            "01~02.jpg",
            "01~01.png",
            "001~voice.wav",
            "01~voice.wav",
        ):
            (self.folder / name).touch()
        r = cat.match(self.folder, [self.row])[0]
        self.assertEqual(r.media, ("01.png", "01~01.png", "01~02.jpg"))
        self.assertEqual(r.voice, "01~voice.wav")
        with patch(
            "multstudio.catalog.edit.media", return_value=(5, False, True, None, None)
        ):
            clips = cat.plan(self.folder, r, brand.Kit())["clips"]
        self.assertTrue(all(c["fade"] == 0 for c in clips if c["track"] >= 0))
        self.assertEqual([c["at"] for c in clips if c["track"] >= 0], [0, 5, 10])

    def test_hundred_items_planned(self):
        rows = []
        for i in range(100):
            key = f"K{i:03}"
            (self.folder / (key + ".mp4")).touch()
            rows.append(dict(id=key, name=key, price=str(i + 1)))
        checked = cat.match(self.folder, rows)
        self.assertEqual(len(checked), 100)
        for item in checked:
            versions = [cat.plan(self.folder, item, brand.Kit(), i) for i in range(3)]
            self.assertTrue(
                all(d["clips"][0]["file"] == item.key + ".mp4" for d in versions)
            )
            self.assertNotEqual(versions[0], versions[1])
            self.assertNotEqual(versions[1], versions[2])

    def test_reject_stale_mapping(self):
        records = cat.match(self.folder, [self.row])
        (self.folder / "01~01.png").touch()
        with self.assertRaisesRegex(Problem, "mapping changed"):
            cat.render(self.folder, records, brand.Kit(), self.folder / "out")

    def test_brand_snapshot_and_reopen(self):
        for name in ("intro.png", "outro.png", "mark.png", "bed.wav"):
            (self.folder / name).touch()
        a = brand.Kit(
            intro="intro.png",
            outro="outro.png",
            logo="mark.png",
            watermark="mark.png",
            cta="Выбрать",
            color="DEFF21",
            music="bed.wav",
        )
        b = brand.Kit(color="009933", size=50, font="Arial")
        original = edit.new()
        original.update(
            clips=[edit.clip("01.png", 0, 6)], cues=[[0, 1, "A"]], words=[[0, 0.5, "A"]]
        )
        for name, kit in (("primary", a), ("second", b)):
            preset = self.folder / (name + ".json")
            kit.save(preset)
            with self.assertRaises(Problem):
                kit.save(preset)
            self.assertEqual(kit, brand.Kit.load(preset))
            for n in (1, 2):
                applied = brand.apply(self.folder, original, kit)
                dest = self.folder / (name + str(n) + ".json")
                edit.save(dest, applied)
                self.assertEqual(edit.read_doc(dest), applied)
        self.assertEqual(len(original["clips"]), 1)
        self.assertEqual(original["words"][0][0], 0)
        first = edit.read_doc(self.folder / "primary1.json")
        self.assertEqual(first["words"][0][0], 2)
        self.assertEqual(first["cues"][-1], [8, 10, "Выбрать"])
        self.assertEqual(len(first["clips"]), 6)
        second = edit.read_doc(self.folder / "second2.json")
        self.assertEqual(len(second["clips"]), 1)
        self.assertEqual(second["color"], "009933")

    def test_brand_rejects_bad_path_and_collisions(self):
        d = dict(edit.new(), clips=[edit.clip("01.png")], cues=[[0, 2, "A"]])
        with self.assertRaises(Problem):
            brand.apply(self.folder, d, brand.Kit(logo="../01.png"))
        with self.assertRaises(Problem):
            brand.apply(self.folder, d, brand.Kit(cta="Try"))

    @patch("multstudio.catalog.jobs.render_queue")
    def test_batch_isolated_and_project_local(self, queue):
        records = cat.match(self.folder, [self.row])
        queue.return_value = [1, 2]
        self.assertEqual(
            cat.render(
                self.folder, records, brand.Kit(), self.folder / "out", variants=2
            ),
            [1, 2],
        )
        self.assertEqual(queue.call_args.args[2].name, "item-01")
        self.assertEqual(len(queue.call_args.args[1]), 2)
