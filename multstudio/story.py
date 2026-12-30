"""Three time-coded alternatives for the assistant. Suggestions are display-only."""

import re
from . import edit
from .project import Problem


_SECONDS = re.compile(
    r"(?<![\d.,])(\d{1,4})[\s-]*(?:с(?:ек(?:унд[уы]?)?)?|s(?:ec(?:onds?)?)?)\b", re.I
)


def timing(doc, text):
    explicit = _SECONDS.search(text)
    duration = int(explicit[1]) if explicit else max(3, round(edit.length(doc)) or 20)
    if not 3 <= duration <= 600:
        raise Problem("Use 3–600 seconds for a three-shot script")
    return (
        0,
        max(1, round(duration * 0.22)),
        min(duration - 1, round(duration * 0.76)),
        duration,
    )


def parse(text, eng):
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) != 3:
        return None
    scenes = []
    for line in lines:
        cells = [s.strip() for s in line.split("|")]
        if len(cells) != 3:
            return None
        for cell in cells:
            if (
                len(cell) > 110
                or len(cell.split()) < 2
                or re.search(r"\b(\w+)(?:\s+\1){2,}\b", cell, re.I)
            ):
                return None
            if re.search(r"[<>{}\x00-\x1f]|://", cell) or not re.search(
                "[a-zA-Z]" if eng else "[а-яА-ЯёЁ]", cell
            ):
                return None
        scenes.extend(cells)
    normalized = [tuple(re.findall(r"\w+", s.casefold())) for s in scenes]
    if len(set(normalized)) != 9:
        return None
    for words in normalized:
        # A small GGUF can loop on a noun or verb even across other words.
        content = [word for word in words if len(word) >= 5]
        if len(content) != len(set(content)):
            return None
    return scenes


def topic(text):
    """Keep the supplied title, never a project path, subtitle, or model command."""
    quoted = re.search(r'["«“]([^"»”]{1,90})["»”]', text)
    if quoted:
        return " ".join(quoted[1].split())
    clean = re.sub(r"\s+", " ", text)
    clean = re.sub(
        r"(?:\b(?:на|for|in)\s+(?:a\s+)?)?" + _SECONDS.pattern, "", clean, flags=re.I
    )
    title = re.search(
        r"(?:\b(?:про|об?|обо|about|on|тема|topic)\b\s*:?\s+|:\s*)(.+)", clean, re.I
    )
    if not title:
        title = re.search(
            r"\b(?:для|for)\s+(?!video\b|a\s+video\b|видео\b|ролика\b)(.+)", clean, re.I
        )
    if not title:
        return ""
    value = " ".join(title[1].split()).strip(" .?!,-")[:90].rstrip()
    return "" if re.fullmatch(r"(?:a )?(?:video|видео|ролика)", value, re.I) else value


def _lost_item(text, subject, eng):
    """Reuse a short object in the same grammatical case as the request."""
    fallback = "missing item" if eng else "пропажу"
    if eng:
        item = re.sub(r"^(?:(?:a|the) )?(?:lost|missing) ", "", subject, flags=re.I)
    elif re.search(r"\bпро\s+потерянн", text, re.I):
        item = re.sub(r"^потерянн\w*\s+", "", subject, flags=re.I)
        item = re.sub(r"\s+(?:зимой|весной|летом|осенью)$", "", item, flags=re.I)
    else:
        return fallback
    return item if item and item != subject and len(item.split()) <= 3 else fallback


def _outline(text, subject, eng):
    """Editorial shot setups and safe fallback endings. Never invent shop or news facts."""
    if re.search(r"\b(?:новост|новинк[аи] дня|репортаж|news\b|report\b)", text, re.I):
        return (
            [
                (
                    "Show the scene and date",
                    "Compare it with an earlier shot",
                    "Label the change and cite its source",
                ),
                (
                    "Open with a question from a resident",
                    "Show the recorded response",
                    "Quote the verified answer on screen",
                ),
                (
                    "Point out the location on a map",
                    "Cut to a detail on site",
                    "End with the next verified date",
                ),
            ]
            if eng
            else [
                (
                    "Покажите место и дату события",
                    "Сравните с архивным планом того же места",
                    "Подпишите изменение и укажите источник",
                ),
                (
                    "Откройте сюжет вопросом жителя",
                    "Покажите запись ответа",
                    "Выведите проверенную цитату на экран",
                ),
                (
                    "Отметьте место на карте",
                    "Перейдите к детали на месте события",
                    "Завершите ближайшей подтверждённой датой",
                ),
            ]
        )
    if re.search(
        r"магазин|реклам|товар|\b(?:shop|store|product|ad|advert)\b", text, re.I
    ):
        return (
            [
                (
                    "Open on a detail of the product",
                    "Pull back to show its size in a hand",
                    "Hold the product name beside the full view",
                ),
                (
                    "Show the task before introducing the product",
                    "Demonstrate one use in a single shot",
                    "Compare the result from the same angle",
                ),
                (
                    "Lay out the contents of the box",
                    "Show which parts fit together",
                    "Return to the complete set from above",
                ),
            ]
            if eng
            else [
                (
                    "Начните с крупного плана детали",
                    "Покажите масштаб рядом с рукой",
                    "Выведите название рядом с общим видом",
                ),
                (
                    "Покажите задачу покупателя до знакомства с товаром",
                    "Продемонстрируйте применение одним планом",
                    "Сравните результат с того же ракурса",
                ),
                (
                    "Разложите содержимое упаковки",
                    "Покажите назначение каждой части",
                    "Вернитесь к полному комплекту сверху",
                ),
            ]
        )
    if re.search(r"потерян|пропавш|\b(?:lost|missing)\b", text, re.I):
        item = _lost_item(text, subject, eng)
        return (
            [
                (
                    "A child checks both pockets",
                    "Small footprints lead back to a bench",
                    f"The child spots the {item} under the bench",
                ),
                (
                    "A dog sniffs the lost item",
                    "It follows a familiar scent home",
                    "The owner opens the door and hugs the dog",
                ),
                (
                    "A passerby notices a lost item",
                    "She posts a photo on the noticeboard",
                    "Its owner returns with a handwritten thank-you",
                ),
            ]
            if eng
            else [
                (
                    "Девочка проверяет оба кармана",
                    "Следы ведут обратно к скамейке",
                    f"Девочка замечает {item} под скамейкой",
                ),
                (
                    "Пёс обнюхивает находку",
                    "Знакомый запах приводит пса к двери",
                    "Хозяйка открывает дверь и обнимает пса",
                ),
                (
                    "Прохожая находит потерянную вещь",
                    "На доске объявлений появляется снимок находки",
                    "На месте снимка хозяин оставляет записку с благодарностью",
                ),
            ]
        )
    return (
        [
            (
                "Begin with a shadow on the wall",
                "A moving lamp changes its shape",
                "Pull back to reveal the subject",
            ),
            (
                "Start with the subject in reflection",
                "A hand wipes the glass",
                "Cut to the same scene from the other side",
            ),
            (
                "Show the setting before the subject appears",
                "Follow the gaze of a bystander",
                "Reveal the subject at the edge of the frame",
            ),
        ]
        if eng
        else [
            (
                "Начните с тени на стене",
                "Движение лампы меняет очертания тени",
                "Отведите камеру и покажите источник тени",
            ),
            (
                "Начните с отражения в стекле",
                "Рука протирает стекло",
                "Покажите ту же сцену с другой стороны",
            ),
            (
                "Сначала покажите пустое место действия",
                "Проследите за взглядом прохожего",
                "Откройте главный объект на краю кадра",
            ),
        ]
    )


def _render(subject, scenes, marks, eng):
    heading = (
        (
            ("Subject · " + subject if eng else "Тема запроса · «" + subject + "»")
            + "\n\n"
        )
        if subject
        else ""
    )
    return heading + "\n\n".join(
        ("Script" if eng else "Сценарий")
        + f" {n+1}\n"
        + "\n".join(f"{marks[i]}–{marks[i+1]} · {scenes[n*3+i]}" for i in range(3))
        for n in range(3)
    )


def _endings(subject, rows, eng):
    instruction = (
        "Write the last shot of each of the three short films below. Use the same characters and subject. "
        "Reply with three different endings, one short English sentence per line. Only visible actions, no explanations. "
        "Example format:\n1. The child smiles\n2. The dog barks\n3. The light turns green"
        if eng
        else "Дополни каждую из трёх историй одним финальным кадром. Продолжи действие тех же героев. "
        "Напиши только три разные концовки на русском языке, по одному простому предложению на строке. "
        "Пример формы ответа:\n1. Ребёнок улыбается\n2. Собака лает\n3. Загорается зелёный свет"
    )
    command = (
        ("Subject: " if eng else "Тема: ")
        + subject
        + "\n"
        + "\n".join(f"{i}. {a}. {b}. …" for i, (a, b, _) in enumerate(rows, 1))
    )
    alphabet = "[a-zA-Z]" if eng else r"[\u0410-\u044f\u0401\u0451]"
    grammar = (
        'root ::= "1. " line "\\n2. " line "\\n3. " line\n'
        'line ::= word (" " word){1,9} "."?\n'
        "word ::= " + alphabet + "{1,18}"
    )
    return instruction, command, grammar


def _valid(raw, eng):
    if re.search(
        r"[<>{}\x00-\x09\x0b\x0c\x0e-\x1f&;$\\]|://|\b(?:powershell|cmd|delete file|удали файл|ы|ъ|ь)\b",
        raw,
        re.I,
    ):
        return False
    if re.search("[а-яё]" if eng else "[a-z]", raw, re.I):
        return False
    return True


def ideate(doc, text, eng, model, policy, control=None):
    """Ask the local model for scene notes only, never for a timeline or instructions."""
    from .copilot import language_model, scripts, intent

    intent(text)
    if re.search(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]", text):
        raise Problem("Unsupported instruction")
    marks = timing(doc, text)
    subject = topic(text)
    if subject:
        rows = _outline(text, subject, eng)
        shots = [shot for row in rows for shot in row]
        fallback = _render(subject, shots, marks, eng)
        if not model:
            return fallback, False
        system, command, grammar = _endings(subject, rows, eng)
        raw = language_model(
            model, system, command, doc, policy, control, grammar, limit=140
        )
        endings = [
            s.strip()
            for s in re.sub(r"(?m)^[123]\. ", "", raw).splitlines()
            if s.strip()
        ]
        if (
            len(endings) != 3
            or not _valid(raw, eng)
            or any(last.casefold().strip(". ") in system.casefold() for last in endings)
        ):
            return fallback, False
        lines = "\n".join(
            "|".join((a, b, last)) for (a, b, _), last in zip(rows, endings)
        )
        scenes = parse(lines, eng)
        if not scenes:
            return fallback, False
        return _render(subject, scenes, marks, eng), True

    builtin = scripts(doc, eng, marks=marks)
    if not model:
        return builtin, False
    instruction = (
        "Write three different short films in English. Each has three shots separated by |. "
        "Use different heroes and endings. Return three lines with visible action only."
        if eng
        else "Напиши по-русски три разных сюжета. В каждом три кадра через |. "
        "Дай три строки с разными героями и развязками. Только видимые действия."
    )
    alphabet = "[a-zA-Z]" if eng else r"[\u0410-\u044f\u0401\u0451]"
    grammar = (
        'root ::= "1. " scene "\\n2. " scene "\\n3. " scene\n'
        'scene ::= part "|" part "|" part\n'
        'part ::= word (" " word){1,6}\n'
        "word ::= " + alphabet + "{1,18}"
    )
    raw = language_model(
        model, instruction, text, doc, policy, control, grammar, limit=290
    )
    scenes = parse(re.sub(r"(?m)^[123]\. ", "", raw), eng)
    if not _valid(raw, eng) or not scenes:
        return builtin, False
    return _render("", scenes, marks, eng), True
