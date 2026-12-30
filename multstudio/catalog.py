"""Read bounded data-only tables. A filename can belong to exactly one SKU."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from io import StringIO
import csv
from pathlib import Path
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import zipfile

from . import edit, jobs, brand
from .project import VIDEO, STILL, SOUND, Problem, local
from .output import Control
from .text_layout import BIDI_CONTROLS, has_rtl

FIELDS = ("id", "name", "price", "description", "benefit", "url", "template")
TEMPLATES = ("portrait", "square", "landscape")
ALIASES = dict(
    zip(
        ("артикул", "название", "цена", "описание", "преимущества", "ссылка", "шаблон"),
        FIELDS,
    )
)
ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}"


def _xlsx(path):
    """No Excel, COM, formulas or external relationships. Single UTF-8 worksheet."""
    with zipfile.ZipFile(path) as book:
        details = book.infolist()
        names = {x.filename for x in details}
        if (
            len(details) > 256
            or len(names) != len(details)
            or sum(x.file_size for x in details) > 12 * 1024**2
        ):
            raise Problem("Oversized or ambiguous XLSX")
        if any(
            "vba" in n.lower()
            or n.lower().endswith(".bin")
            or "externallinks" in n.lower()
            for n in names
        ):
            raise Problem("Remove embedded content or macros")

        def xml(name):
            raw = book.read(name).decode("utf-8-sig")
            if "\x00" in raw or re.search(r"<!DOCTYPE|<!ENTITY", raw, re.I):
                raise Problem("No DTDs or entities")
            return ET.fromstring(raw)

        for n in names:
            if n.lower().endswith(".rels") and any(
                e.get("TargetMode", "").lower() == "external" for e in xml(n)
            ):
                raise Problem("Remove external links. Use plain text for URLs")
        sheets = [n for n in names if re.fullmatch("xl/worksheets/[^/]+[.]xml", n)]
        if len(sheets) != 1:
            raise Problem("Use one data sheet per workbook")
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = [
                "".join(t.text or "" for t in s.iterfind(".//{*}t"))
                for s in xml("xl/sharedStrings.xml").iterfind("{*}si")
            ]
        root = xml(sheets[0])
        if root.find(".//{*}f") is not None or root.find(".//{*}hyperlink") is not None:
            raise Problem(
                "Only plain values are allowed. Remove formulas and hyperlinks"
            )
        table = []
        for row in root.iterfind(".//{*}sheetData/{*}row"):
            cells = {}
            for c in row.iterfind("{*}c"):
                m = re.fullmatch(r"([A-G])\d{1,7}", c.get("r", ""))
                if not m or m[1] in cells:
                    raise Problem("Expected columns A to G without duplicates")
                kind = c.get("t", "n")
                value = c.findtext("{*}v", "")
                if kind == "s":
                    if not value.isdecimal() or int(value) >= len(strings):
                        raise Problem("Unknown shared string")
                    value = strings[int(value)]
                elif kind == "inlineStr":
                    value = "".join(t.text or "" for t in c.iterfind(".//{*}t"))
                elif kind not in ("str", "n"):
                    raise Problem("Use text and numeric cells")
                elif kind == "n" and table and value:
                    index = ord(m[1]) - 65
                    if index < len(table[0]) and table[0][index].strip().lower() in (
                        "id",
                        "артикул",
                    ):
                        raise Problem(
                            "Use text cells for product IDs to preserve leading zeroes"
                        )
                cells[m[1]] = value
            if any(cells.values()):
                table.append(
                    [cells.get(chr(i), "") for i in range(65, ord(max(cells)) + 1)]
                )
        return table


def read_table(path):
    path = Path(path)
    if path.is_dir():
        names = sorted(
            {
                f.stem.split("~")[0]
                for f in path.iterdir()
                if f.is_file()
                and f.suffix.lower() in VIDEO | STILL
                and re.fullmatch(ID + r"(?:~\d\d)?", f.stem)
            }
        )
        if not names:
            raise Problem("Choose a folder with at least one item ID")
        return [dict(id=name) for name in names]
    if path.stat().st_size > 4 * 1024**2 or path.suffix.lower() not in (
        ".csv",
        ".xlsx",
    ):
        raise Problem("Use a CSV/XLSX file up to 4 MiB")
    if path.suffix.lower() == ".csv":
        data = path.read_text(encoding="utf-8-sig")
        delimiter = ";" if ";" in data.partition("\n")[0] else ","
        rows = []
        for row in csv.reader(StringIO(data), delimiter=delimiter, strict=True):
            if any(row):
                rows.append(row)
    else:
        rows = _xlsx(path)
    if len(rows) < 2:
        raise Problem("Use a header and at least one row")
    cols = [ALIASES.get(n.strip().casefold(), n.strip().casefold()) for n in rows[0]]
    if not {"id", "name", "price"} <= set(cols) <= set(FIELDS) or len(cols) != len(
        set(cols)
    ):
        raise Problem(
            "Required columns: id, name, price. Optional: description, benefit, url, template"
        )
    if any(len(r) > len(cols) for r in rows):
        raise Problem("Check field separators")
    return [dict(zip(cols, (value.strip() for value in row))) for row in rows[1:]]


@dataclass(frozen=True)
class Item:
    fields: dict
    media: tuple
    voice: str
    errors: tuple

    @property
    def key(self):
        return self.fields["id"]


def _valid_link(value):
    try:
        p = urlsplit(value)
        return bool(
            p.scheme == "https"
            and p.hostname
            and not p.username
            and not p.password
            and not p.port
            and not any(c.isspace() or c in "<>\\" for c in value)
        )
    except ValueError:
        return False


def match(folder, rows):
    """Never infer a partial ID or choose one of two files for the same slot."""
    folder = Path(folder).resolve()
    if not rows:
        raise Problem("Expected at least one row")
    slots = defaultdict(list)
    for p in folder.iterdir():
        ext = p.suffix.lower()
        if ext not in VIDEO | STILL | SOUND or not p.is_file():
            continue
        key, _, suffix = p.stem.partition("~")
        if ext not in SOUND or suffix == "voice":
            slots[key.casefold()].append(
                (suffix or ("bad" if "~" in p.stem else "00"), p)
            )
    counts = Counter(r.get("id", "").strip().casefold() for r in rows)
    out = []
    for r in rows:
        rec = {k: r.get(k, "").strip() for k in FIELDS}
        key = rec["id"].casefold()
        errors = []
        pictures = []
        voice = ""
        seen = set()
        if not re.fullmatch(ID, rec["id"]):
            errors.append("ID")
        if counts[key] > 1:
            errors.append("duplicate ID / повтор ID")
        if not rec["name"]:
            errors.append("name / название")
        if any(
            len(x) > 130
            or x.startswith(("=", "+", "-", "@"))
            or BIDI_CONTROLS.search(x)
            or any(ord(c) < 32 for c in x)
            for x in rec.values()
        ):
            errors.append("unsafe or long text / проверьте текст")
        price = rec["price"].replace(",", ".")
        if not re.fullmatch(r"\d{1,9}(?:\.\d{1,2})?", price) or Decimal(price) <= 0:
            errors.append("price / цена")
        if rec["url"] and not _valid_link(rec["url"]):
            errors.append("HTTPS")
        if rec["template"] and rec["template"] not in TEMPLATES:
            errors.append("template / шаблон")
        for slot, file in sorted(slots[key]):
            if (
                slot in seen
                or file.is_symlink()
                or file.resolve() != file
                or file.stem.split("~")[0].casefold() != key
            ):
                errors.append("ambiguous / " + file.name)
                continue
            seen.add(slot)
            if slot == "voice" and file.suffix.lower() in SOUND:
                voice = file.name
            elif (
                re.fullmatch("[0-9]{2}", slot) and file.suffix.lower() in VIDEO | STILL
            ):
                pictures.append(file.name)
            else:
                errors.append("invalid slot / " + file.name)
        if not 1 <= len(pictures) <= 12:
            errors.append("1–12 media / нужны файлы")
        out.append(Item(rec, tuple(pictures), voice, tuple(errors)))
    return out


def plan(folder, item, kit, variant=0, template="portrait"):
    if item.errors or not 0 <= variant < 3:
        raise Problem(f"Invalid record: {item.key}")
    folder = Path(folder).resolve()
    rec = item.fields
    mode = rec["template"] or template
    w, h = {"portrait": (720, 1280), "landscape": (1280, 720), "square": (1080, 1080)}[
        mode
    ]
    doc = dict(edit.new(), width=w, height=h, normalize=True)
    names = item.media[variant:] + item.media[:variant]
    for i, name in enumerate(names):
        doc["clips"].append(
            edit.clip(
                name,
                round(i * 450 / len(names)) / 30,
                (round((i + 1) * 450 / len(names)) - round(i * 450 / len(names))) / 30,
                fit="contain",
                loop=Path(name).suffix.lower() in VIDEO,
                gain=0,
                background="blur",
                # Adjacent clips have no overlap. Fading the next clip alone
                # exposes the blank canvas for a frame at every cut.
                transition="cut",
                fade=0,
            )
        )
    if item.voice:
        sec = edit.media(local(folder, item.voice, SOUND))[0]
        if sec > 15:
            raise Problem(f"{item.key}: voice over 15 s")
        doc["clips"].append(edit.clip(item.voice, 0, sec, -1, voice=True))
    price = rec["price"] + " ₽"
    headings = [rec["name"], rec["benefit"], rec["description"]]
    headings = [s for s in headings if s]
    if variant == 1:
        headings = list(reversed(headings))
    if variant == 2:
        # Separate direction contexts. Leave the logical text intact for editors,
        # speech and SRT instead of reversing Hebrew/Arabic letters or ASCII digits.
        separator = "\n" if has_rtl(headings[0]) else "  ·  "
        headings[0] += separator + price
    if variant != 2:
        headings.append(price)
    link = rec["url"]
    content = 12 if (kit.cta or link) and not kit.outro else 15
    doc["cues"] = [
        [
            round(i * content / len(headings), 3),
            round((i + 1) * content / len(headings), 3),
            s,
        ]
        for i, s in enumerate(headings)
    ]
    if variant == 1 and len(headings) == 2:
        doc["cues"][0][1] = doc["cues"][1][0] = 4.0
    return brand.apply(folder, doc, kit, line=link)


def projects(folder, item, kit, variants, template):
    """Both canvases rebuild the layout, even with a per-row template."""
    from dataclasses import replace

    if template != "both":
        return [plan(folder, item, kit, i, template) for i in range(variants)]
    return [
        plan(
            folder, replace(item, fields=dict(item.fields, template=mode)), kit, i, mode
        )
        for i in range(variants)
        for mode in ("portrait", "landscape")
    ]


def render(
    folder,
    items,
    kit,
    destination,
    variants=1,
    template="portrait",
    control=None,
    notify=lambda n: None,
    policy=None,
):
    """Use the host's checkpointed queue per product. Preserve item-specific folders."""
    folder = Path(folder).resolve()
    destination = Path(destination).resolve()
    control = control or Control()
    if not items or not 1 <= variants <= 3 or any(item.errors for item in items):
        raise Problem("Resolve flagged rows before exporting")
    if match(folder, [i.fields for i in items]) != list(items):
        raise Problem("Media mapping changed. Reload the table")
    outputs = []
    for idx, item in enumerate(items):
        control.check()
        target = destination / ("item-" + item.key)
        if target.is_symlink() or target.resolve().parent != destination:
            raise Problem("Unsafe output folder")
        docs = projects(folder, item, kit, variants, template)
        outputs.extend(
            jobs.render_queue(
                folder,
                docs,
                target,
                ["mp4"],
                control=control,
                progress=lambda n: notify((idx + n) / len(items)),
                policy=policy,
            )
        )
    return outputs
