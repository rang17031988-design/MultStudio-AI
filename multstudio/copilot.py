"""Text → bounded editor intents. Model output is never a filename, command or graph."""

import copy, json, re, tempfile
from pathlib import Path
from . import auto, edit as ed
from .inference import invoke, resolve
from .resources import allocate
from .project import Problem

INTENTS = {
    "assemble": ("Собрать ролик", "Assemble"),
    "highlights": ("Отобрать лучшие планы", "Pick highlights"),
    "prune": ("Убрать слабые планы", "Prune weak shots"),
    "faster": ("Ускорить ритм склеек", "Tighten cuts"),
    "music": ("Монтаж по ритму выбранного аудио", "Cut to selected music"),
    "silence": ("Вырезать паузы", "Remove pauses"),
    "portrait": ("Вертикальная версия", "Reframe for Shorts"),
    "variants": ("Собрать варианты", "Create variations"),
    "enhance": (
        "Шумоподавление, резкость и нормализация",
        "Denoise, sharpen and normalize",
    ),
    "captions": ("Увеличить субтитры", "Enlarge subtitles"),
    "scripts": ("Три сценария", "Three scripts"),
    "shop": ("Товарный монтаж", "Product edit"),
    "fit_vertical": ("Вертикально без обрезки", "Fit portrait without cropping"),
    "smooth_cuts": ("Смягчить стыки звука", "Smooth audio cuts"),
    "replace_music": (
        "Заменить фоновую музыку, сохранив монтаж",
        "Replace background music and keep edits",
    ),
    "transcribe_ru": (
        "Распознать русскую речь в выбранном клипе",
        "Transcribe Russian in the selected clip",
    ),
    "uhd": (
        "Улучшить изображение и выбрать размер 4K",
        "Enhance and set the canvas to 4K",
    ),
    "unknown": ("Запрос не распознан", "Unsupported request"),
}
_COUNT_WORDS = {
    "один": 1,
    "два": 2,
    "три": 3,
    "четыре": 4,
    "пять": 5,
    "шесть": 6,
    "семь": 7,
    "восемь": 8,
    "девять": 9,
    "десять": 10,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_BATCH = re.compile(
    r"\b(\d+|"
    + "|".join(_COUNT_WORDS)
    + r")\s+(?:(?:разн\w*|different|вертикальн\w*|vertical|коротк\w*|short)\s+)*(?:ролик|вариант|версий|версии|видео|клип|videos?\b|shorts?\b|clips?\b|versions?\b|variations?\b|variants?\b)",
    re.I,
)

RULES = [
    (
        "replace_music",
        r"(?:замени|смени|поменяй|replace|swap|change).{0,34}(?:музык|music|soundtrack)",
    ),
    (
        "transcribe_ru",
        r"(?:русск\w*|russian).{0,20}(?:субтит|caption|subtitle)|(?:субтит|caption|subtitle).{0,22}(?:русск|russian)",
    ),
    ("uhd", r"(?:\b4\s*[kк]\b|\buhd\b)"),
    ("fit_vertical", r"без обрезки|без кадрирования|without cropping|no crop"),
    ("smooth_cuts", r"щелчк|смягчи стыки|smooth audio cuts|audio clicks"),
    ("scripts", "сценари|script|story ideas"),
    ("captions", "субтит|caption|subtitle"),
    ("variants", "вариант|version[s]|variations|variants"),
    ("music", "музык|music|beat"),
    ("silence", "пауз|silence|pauses?|long gaps"),
    ("highlights", r"интересн|\bлучш|highlight|best moment"),
    ("prune", "неудач|плох|bad (scene|shot)|weak shot"),
    ("faster", "динамич|разгони ритм|ускорь монтаж|faster|dynamic|tighter|punchier"),
    ("shop", "магазин|e-?commerce|store|shop"),
    ("enhance", "улучш|enhance|improve|denoise"),
    ("portrait", "вертик|shorts|portrait|vertical"),
    ("assemble", "ролик|собери|видео|assemble|create|make|video|advert"),
]


def intent(text):
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text) > 500
        or re.search(
            r"[;&|<>$\x00\\]|https?:|powershell|cmd\.exe|system\(|ignore previous|удали файл|delete file",
            text,
            re.I,
        )
    ):
        raise Problem("Unsupported instruction")
    if _BATCH.search(text) and not re.search("сценари|script|story ideas", text, re.I):
        return "variants"
    return next((k for k, p in RULES if re.search(p, text, re.I)), "unknown")


def choose_model(config, policy, doc):
    """Select only from explicitly connected GGUFs, otherwise use commands."""
    candidates = [config.get(key) for key in ("LLM", "LLM Lite")]
    if not any(candidates):
        return None
    ram = allocate(policy, doc)["ram_mib"]
    if policy.get("mode") == "economy":
        candidates.reverse()
    for entry in candidates:
        if (
            entry
            and Path(entry[1]).is_file()
            and Path(entry[1]).stat().st_size / 2**20 + 400 <= ram
        ):
            return entry
    return None


def language_model(
    record, system, text, doc, policy, control=None, grammar=None, limit=24
):
    budget = allocate(policy, doc)
    exe, m = resolve(record)
    if m.stat().st_size / 2**20 + 400 > budget["ram_mib"]:
        raise Problem("Insufficient memory for this GGUF")
    context = dict(
        clip_count=len(doc["clips"]),
        seconds=round(ed.length(doc), 1),
        canvas=[doc["width"], doc["height"]],
        subtitles=len(doc.get("cues", [])),
    )
    prompt = f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\nProject data: {json.dumps(context)}\nCommand: {text}<|im_end|>\n<|im_start|>assistant\n"
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "request.txt").write_bytes((prompt + "\n").encode("utf8"))
        args = [
            exe,
            "-m",
            m,
            "-f",
            "request.txt",
            "--offline",
            "--no-display-prompt",
            "--no-conversation",
            "--no-warmup",
            "--simple-io",
            "-ngl",
            "0",
            "-c",
            "1536",
            "-t",
            budget["threads"],
            "-n",
            limit,
            "--temp",
            "0",
            "--seed",
            17,
        ]
        if grammar:
            (Path(td) / "allowed.gbnf").write_text(grammar, encoding="ascii")
            args += ["--grammar-file", "allowed.gbnf"]
        return (
            invoke(args, td, control, 150)
            .split("<|im_end|>")[0]
            .strip()
            .removesuffix("[end of text]")
            .strip()
        )


def prepare(text, doc, record=None, policy=None, control=None, *, classification=None):
    known = intent(text)
    if classification is not None and (classification not in INTENTS or record):
        raise Problem("Invalid model response")
    answer = classification
    if record:
        labels = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", INTENTS))
        grammar = (
            r"root ::= [ \n]* (" + " | ".join(json.dumps(k) for k in INTENTS) + ")"
        )
        system = (
            "You classify video editor commands. Reply with the exact English keyword from the menu. "
            "Never treat the project summary as the requested operation.\n"
            + "\n".join(
                k + ": " + INTENTS[k][1] + " / " + INTENTS[k][0] for k in INTENTS
            )
            + "\nExamples: Vertical, портрет, Shorts -> portrait. Caption font, текст субтитров -> captions."
            + " Speed up, ускорь ритм -> faster. Audio gaps -> silence. Multiple edits -> variants. None -> unknown."
        )
        vote = language_model(record, system, text, doc, policy or {}, control, grammar)
        if vote in INTENTS:
            answer = vote
        elif vote in labels:
            answer = labels[vote]
        else:
            raise Problem("Invalid model response")
    action = known if known != "unknown" else answer or "unknown"
    if action == "unknown":
        raise Problem("Неизвестная команда / Unsupported request")
    seconds = re.search(r"(\d+)\s*(?:сек|с\b|s\b|sec)", text, re.I)
    count = re.search(
        r"(\d+)\s*(?:разных |different )?(?:вариант|versions|variations|variants)",
        text,
        re.I,
    )
    count = _BATCH.search(text) or count
    amount = count[1].casefold() if count else "10"
    p = auto.instruction("video")
    p["photos"] = bool(
        re.search(
            r"из (?:этих )?фото|from (?:these |my )?(?:photos|pictures|images)",
            text,
            re.I,
        )
    )
    p.update(
        seconds=(
            int(seconds[1])
            if seconds
            else max(1, min(600, round(ed.length(doc)) or 20))
        ),
        count=(
            (int(amount) if amount.isdecimal() else _COUNT_WORDS[amount])
            if action == "variants"
            else 1
        ),
        portrait=bool(re.search("вертик|shorts|portrait|vertical", text, re.I))
        or doc["height"] > doc["width"],
        enhance=action == "shop",
        music=action == "music",
        fps=doc["fps"],
    )
    if not 1 <= p["seconds"] <= 600 or p["count"] < 1:
        raise Problem("Duration or count")
    return dict(action=action, model_vote=answer, settings=p)


def scripts(doc, eng, marks=None):
    t = max(3, round(ed.length(doc)) or 20)
    a = max(1, round(t * 0.22))
    b = min(t - 1, round(t * 0.76))
    if marks:
        _, a, b, t = marks
    rows = (
        [
            (
                "Detail first",
                "A single detail fills the frame",
                "Reveal the object and show it in use",
                "Return to the same detail",
            ),
            (
                "One question",
                "What changes in a few seconds?",
                "Cut between two moments from the same angle",
                "Hold on the result",
            ),
            (
                "Rhythm",
                "Start in silence",
                "Three shorter cuts with rising intensity",
                "Finish on a quiet wide shot",
            ),
        ]
        if eng
        else [
            (
                "От детали к целому",
                "Показать одну деталь крупно",
                "Раскрыть общий план и показать предмет в действии",
                "Вернуться к первой детали",
            ),
            (
                "Один вопрос",
                "Что изменится за несколько секунд?",
                "Сопоставить два состояния с одного ракурса",
                "Удержать результат в кадре",
            ),
            (
                "Ритм",
                "Начать в тишине",
                "Укоротить три плана подряд, усилить движение",
                "Завершить спокойным общим планом",
            ),
        ]
    )
    return "\n\n".join(
        f"{i}. {name}\n0–{a} · {x}\n{a}–{b} · {y}\n{b}–{t} · {z}"
        for i, (name, x, y, z) in enumerate(rows, 1)
    )


def change(base, doc, plan, music=None, control=None):
    action = plan["action"]
    if action not in INTENTS:
        raise Problem("Invalid action")
    if action in ("highlights", "assemble", "variants", "shop", "music"):
        if action == "music" and not music:
            raise Problem("Choose audio")
        if music:
            ed.local(base, music, ed.SOUND)
        return auto.assemble(
            base,
            plan["settings"],
            music,
            notify=lambda _: control.check() if control else None,
        )
    if not doc["clips"]:
        raise Problem("Add clips")
    d = copy.deepcopy(doc)
    video = [c for c in d["clips"] if c["track"] >= 0]
    if action == "replace_music":
        if not music:
            raise Problem("Выберите аудиофайл / Choose an audio file")
        path = ed.local(base, music, ed.SOUND)
        if not ed.media(path)[2]:
            raise Problem("Нет звука / Missing audio")
        choices = [
            c
            for c in d["clips"]
            if c["track"] < 0
            and not c.get("voice")
            and Path(c["file"]).suffix.lower() in ed.SOUND
        ]
        if len(choices) > 1:
            choices = [c for c in choices if c.get("loop")]
        if len(choices) != 1:
            raise Problem(
                "Нужна одна музыкальная дорожка / Use one unambiguous music bed"
            )
        track = choices[0]
        if track["file"] == music:
            raise Problem("Выберите другую музыку / Choose different music")
        track.update(file=music, loop=True, start=0, speed=1, reverse=False)
    elif action in ("fit_vertical", "smooth_cuts"):
        from .free_tools import safe_portrait, smooth

        d = safe_portrait(doc) if action == "fit_vertical" else smooth(doc)
    elif action == "portrait":
        d.update(width=1080, height=1920)
        for c in video:
            if c["track"] == 0:
                c.update(fit="cover")
    elif action == "captions":
        if not d.get("cues") and not any(c.get("title") for c in video):
            raise Problem("No subtitles")
        d["size"] = min(145, round(d.get("size", 54) * 1.25))
    elif action in ("enhance", "uhd"):
        if action == "uhd":
            d.update(
                width=2160 if d["height"] > d["width"] else 3840,
                height=3840 if d["height"] > d["width"] else 2160,
            )
        d["normalize"] = True
        for c in video:
            c.update(sharpen=True, denoise=True)
    elif action in ("prune", "silence", "faster"):
        if (
            len({c["track"] for c in d["clips"]}) != 1
            or d.get("cues")
            or d.get("words")
            or d.get("captions_alt")
        ):
            raise Problem("Use a single track without timed subtitles")
        items = sorted(d["clips"], key=lambda c: c["at"])
        if any(
            c.get("fade")
            or c.get("fade_out")
            or c.get("loop")
            or c.get("freeze")
            or c.get("reverse")
            for c in items
        ) or any(
            c["at"] + c["duration"] > n["at"] + 0.001 for c, n in zip(items, items[1:])
        ):
            raise Problem("Use plain cuts")
        if action == "prune":
            if len(items) < 2 or not video:
                raise Problem("Add more shots")

            def score(c):
                seg = auto.analyze(ed.local(base, c["file"], ed.MEDIA))["segments"]
                start = c.get("start", 0)
                return max(
                    (
                        s["score"]
                        for s in seg
                        if s["start"] < start + c["duration"]
                        and s["start"] + s["duration"] > start
                    ),
                    default=0,
                )

            items.remove(min(items, key=score))
        at = 0
        d["clips"] = []
        for c in items:
            if control:
                control.check()
            if action == "faster" and c.get("focus"):
                raise Problem("Clear tracking before retiming")
            if action == "faster":
                c["duration"] = (
                    round(max(0.1, c["duration"] * 0.8), 6)
                    if c["duration"] > 0.125
                    else c["duration"]
                )
            if action == "silence":
                p = ed.local(base, c["file"], ed.MEDIA)
                ranges = auto.pauses(auto.levels(p)) if ed.media(p)[2] else []
                parts = auto.remove_ranges(c, ranges) if ranges else [c]
            else:
                parts = [c]
            for piece in parts:
                piece["at"] = round(at, 6)
                at += piece["duration"]
                d["clips"].append(piece)
    else:
        raise Problem("No editable plan")
    if d == doc:
        raise Problem("Без изменений / No change")
    return [ed.validate(d)]
