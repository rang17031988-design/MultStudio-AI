# Version 2 Python API

Python 3.14 and FFmpeg 8+. The GUI dependency is optional for headless imports. From the repository root, put the sample pack under a local samples directory and run the following.

```python
from pathlib import Path
from multstudio import edit, auto, jobs, output

root = Path("samples").resolve()
doc = edit.read_doc(root / "03-Voice.json")
model = edit.History(doc)
model.change(0, gain=0.8, look="warm")
edit.save(root / "custom.json", model.doc)
output.export(root, model.doc, Path("custom.mp4"), mbps=5)

plan = auto.instruction("Make 2 vertical videos 16s to music")
cuts = auto.assemble(root, plan, music="Pulse.wav")
for n, cut in enumerate(cuts):
    edit.save(root / f"cut-{n}.json", cut)
files = jobs.render_queue(root, cuts, Path("exports"), ["mp4", "webm"], clean=True)
```

All names inside projects are relative to the project root. Use a fresh target name for direct export. render_queue accepts a Control instance and a progress callback from 0 to 1. Call Control.cancel() on a running export. Successful files are verified individually. The receipt covers the document, source hashes and settings. A receipt is local bookkeeping, not a signature of authenticity.

## Document

Use edit.new() and edit.clip(file, at, duration, track, **options). Timeline times use seconds. Track 0 is the lowest video layer, 1..7 overlay it. Tracks −1 to −8 mix sound. start selects the first source second. speed changes source time. gain is a multiplier. fit uses contain or cover. x, y, end_x, end_y are normalized anchors. end_scale controls a linear zoom over the shot. Use fade plus an overlap to crossfade. A hard cut leaves images intact. Subtitles use [in, out, text] triples. The authoritative limits live in edit.validate. Large files, unrecognized fields, remote URLs, unsafe names and parent traversal fail on read or media resolution. Use speech.parse() and speech.serialize() for interchange.

## Compatibility

The legacy CLI init, check, batch and render still operate on [v1 documents](PROJECT.md). Version 2 uses this API or the desktop editor. read_doc returns the primary canvas. Use read_bundle for v1 projects with both orientations or v2 variant sets. Save a separate JSON and retain the original. A restored document references the original files. No API in this package uploads a movie.

## Alpha 3 project bundles

Use a fresh destination. The source project and its media must remain together. This example expects a local `samples/take.json` and the referenced files.

```python
from pathlib import Path
from multstudio import edit, jobs

root = Path("samples").resolve()
main, variants, migrated = edit.read_bundle(root / "take.json")
edit.save(root / "saved.json", main, variants=variants)
results = jobs.render_queue(
    root, [main, *variants], root / "renders", ["mp4"],
    device="cpu", policy={"mode": "economy", "threads": 2}
)
```

* An extra document must satisfy the same schema as the main document. At most 19 extras fit alongside the primary. The entire saved JSON must fit in 4,000,000 bytes. Passing only the primary to save omits all extras.
* `edit.checkpoint(file, root, main, variants)` takes an application-owned local path and an absolute media root. `edit.restore(file)` returns a root, a document and the extra documents. These snapshots may contain local paths. Never distribute them with examples.
* `edit.locate(root, main)` suggests missing-file matches by unique leaf name. Ask the user to confirm the proposed replacement. Source identity, timing and appearance still require review.
* `output.export(..., trace=trace)` fills a dictionary with stage times in seconds. The process stage includes external work. A nonzero `loop_frames` indicates a reused visual unit. `route` distinguishes remux, concatenation and layered output. Per-stage counters are diagnostic and omit the caller's own work.

## New local operations

```python
from multstudio import catalog, brand, edit

rows = catalog.read_table(root / "items.csv")
items = catalog.match(root, rows)
# Inspect the row and its media before accepting it.
first = catalog.plan(root, items[0], brand.Kit(), variant=0)
edit.save(root / "item.json", first)
```

The example requires local media matching the first row. See [catalogue](CATALOG.md) for the schema, limits and editing workflow. For captions, see [speech](SPEECH.md). For optional bounded clip recipes use the [plugin API](PLUGINS.md). This alpha Python interface can change. Prefer the versioned project and recipe formats for interchange.

## Script API / Пример сборки по сценарию

Place two approved images in a local project directory. Put the script file beside the folder and run it using the configured interpreter. The example uses no neural model.

Положите свои изображения в папку samples. Выполняйте пример из её родительского каталога. Имена в документе проекта относительные. Для повторного запуска выберите новое имя экспорта.

```python
from pathlib import Path
from multstudio import edit, output, screenplay

base = Path("samples").resolve()
names = ["river.png", "bridge.png"]
text = "The river is still.\nWe cross the bridge."
print(screenplay.board(text, names))
doc = screenplay.build(base, text, names, order=names, portrait=True)
edit.save(base / "story.json", doc)
output.export(base, doc, base / "story.mp4", device="cpu")
```

Функция board предлагает пары из текста и файлов. Параметр order фиксирует выбранные кадры. Передайте общий объект output.Control в build и export через аргумент control, если нужна отмена. Для пакетного рендера используйте jobs.render_queue. Успешные результаты проверяются до записи квитанции. Сохраняйте документы в корне проекта, а результаты экспорта под новыми именами.
