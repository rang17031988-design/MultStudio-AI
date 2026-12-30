"""Human-readable recovery steps. The persisted record never contains exception text."""

import json
import re
import subprocess
import time
from pathlib import Path

from .bootstrap import memory_failure


# Keep IDs independent of language and of any file name or supplied document.
RULES = (
    (
        "PAUSE_TRACK",
        r"^no audio to trim$",
        "В клипе нет звуковой дорожки. Выберите клип с записью речи.",
        "This clip has no audio track. Select a clip with speech.",
    ),
    (
        "CUT_POSITION",
        r"^place playhead inside the clip$",
        "Поставьте курсор между началом и концом выделенного клипа и повторите разрез.",
        "Move the playhead inside the selected clip, away from either edge, and split again.",
    ),
    (
        "JOIN",
        r"^select the first half$|^join adjacent pieces of the same source$|^source discontinuity$",
        "Выберите первый из двух соседних фрагментов с непрерывным временем исходника.",
        "Select the first of two adjacent parts with continuous source timing.",
    ),
    (
        "NEED_PROJECT",
        r"^open a project folder first$",
        "Сначала откройте папку проекта или импортируйте исходные файлы.",
        "Open a project folder or import your files first.",
    ),
    (
        "ASR_LANG",
        r"whisper multilingual model required",
        "Для выбранного языка подключите многоязычную модель Whisper без суффикса .en.",
        "Select multilingual Whisper weights without the .en suffix for this language.",
    ),
    (
        "RIFE",
        r"rife|variable frame rate",
        "Проверьте комплект RIFE 20221029, память и Vulkan. Нужен прямой фрагмент с постоянной частотой до 60 кадр/с.",
        "Check the RIFE 20221029 files, memory and Vulkan. Select a forward clip with constant rate up to 60 fps.",
    ),
    (
        "LIMIT",
        r"encoder memory guard",
        "Windows не смогла применить лимит кодера. Проверьте профиль ресурсов. Готовые файлы сохранены.",
        "Windows could not attach the encoder memory limit. Check the resource profile. Completed files were kept.",
    ),
    (
        "COLLECTED",
        r"mediaindex\.json|project\.json|size mismatch: media/|checksum mismatch: media/|expected a file in media|filename mismatch: media/|truncated file: media/",
        "Откройте Project.json вместе с исходной папкой Media и файлом MediaIndex.json. Если копия изменилась, соберите её заново из оригиналов.",
        "Select Project.json next to the original Media folder and MediaIndex.json. Collect another copy from the original project if files changed.",
    ),
    (
        "CHANGED",
        r"source changed|output changed|file changed:",
        "Файл изменился в ходе проверки. Завершите его запись, проверьте содержимое и возобновите экспорт в той же папке.",
        "A file changed during verification. Finish writing it, inspect it and resume in the same folder.",
    ),
    (
        "BRUSH",
        r"painted matte|brush reveal|brush size|brush point|mask feather|reveal duration|paint an area first",
        "Проверьте размер кисти и время перехода. Разрез возможен после раскрытия маски.",
        "Check brush size and reveal duration. Split the clip after the reveal ends.",
    ),
    (
        "BUSY_OUTPUT",
        r"output name conflict|job in progress: another writer",
        "В эту папку уже идёт запись. Выберите другую папку или завершите первый экспорт.",
        "A writer is already using this folder. Choose another folder or finish the first export.",
    ),
    (
        "DOC_SIZE",
        r"oversized document",
        "Файл проекта должен помещаться в 4 МБ. Разделите варианты на несколько проектов.",
        "The project file must fit within 4 MB. Split variants into separate projects.",
    ),
    (
        "SHIFT",
        r"outside timeline|offset exceeds maximum|no captions",
        "Добавьте титры. При сдвиге все фразы и слова должны остаться в пределах видео.",
        "Add captions. Shift all cues and words within the timeline boundaries.",
    ),
    (
        "TRACK",
        r"invalid effect or clip|select a video clip|select an applied effect|copy an effect first",
        "Скопируйте применённый эффект. Для цвета выберите видеодорожку.",
        "Copy an applied effect. For a color adjustment choose a video track.",
    ),
    (
        "SYNC_SELECT",
        r"sync selection",
        "Выберите отдельный звук на нижней дорожке и видео с камерным звуком.",
        "Select a separate audio clip on a lower track and a video with camera sound.",
    ),
    (
        "SYNC_SPEED",
        r"sync speed|sync sample too short",
        "Нужны обе записи от одной секунды на скорости 1× без повтора, стоп-кадра и реверса.",
        "Use two clips of at least one second at 1x without loop, freeze or reverse.",
    ),
    (
        "SYNC_PEAK",
        r"sync uncertain",
        "Нет однозначного совпадения. Выберите отрезки с общей речью или хлопком.",
        "No clear match. Choose sections with shared speech or a clap.",
    ),
    (
        "SUB_OVERLAP",
        r"caption overlap",
        "Титры перекрываются. Передвиньте границы соседних реплик.",
        "Captions overlap. Adjust the boundaries of adjacent lines.",
    ),
    (
        "SUB_TEXT",
        r"empty translation|text and valid time range required",
        "Заполните текст каждой строки. Начало должно быть раньше конца.",
        "Enter text for every line. The start must be earlier than the end.",
    ),
    (
        "ASR_CLIP",
        r"select a forward clip|split clips longer than 60 minutes",
        "Разбейте запись на части до 60 минут. Отключите реверс, стоп-кадр и повтор.",
        "Split into sections up to 60 minutes. Disable reverse, freeze and loop.",
    ),
    (
        "NO_SPEECH",
        r"no speech in range|^no speech$",
        "Речь не обнаружена. Проверьте звуковую дорожку, язык и выделенный фрагмент.",
        "No speech detected. Check the audio track, language and selection.",
    ),
    (
        "WORDS",
        r"word timing mismatch",
        "Слова не совпадают с титрами или метки пересекаются. Проверьте язык, порядок слов и длительность проекта.",
        "Words differ from captions or timestamps overlap. Check the language, word order and project length.",
    ),
    (
        "RANGES",
        r"invalid clip range|select the whole unaligned phrase|split project|non-empty ranges",
        "Проверьте границы в секундах, например 0-5; 8-12. Не дублируйте отрезки. Неразмеченную фразу захватите целиком.",
        "Check seconds, for example 0-5; 8-12. Avoid duplicate ranges. Include whole phrases without word timings.",
    ),
    (
        "BATCH",
        r"batch output limit|invalid batch size|video formats for paired sizes|empty or invalid queue",
        "Проверьте размер и список отрезков. Для пары размеров укажите только видеоформаты.",
        "Check the frame size and range list. Paired sizes require video formats only.",
    ),
    (
        "RECOVERY",
        r"no recovery snapshots|invalid recovery file|recovery file exceeds",
        "Нет подходящей копии. Откройте сохранённый проект или проверьте его резервный файл .backup.",
        "No usable copy. Open the saved project or check its .backup file.",
    ),
    (
        "FOLDER",
        r"relative files inside|local filename is required|root media folder",
        "Сложите исходники в папку проекта или её подпапки. Сохраняйте проект в корневой папке.",
        "Keep media in the project folder or its subfolders. Save the project in the root folder.",
    ),
    (
        "CONFLICT",
        r"project changed on disk",
        "Файл изменён или перемещён. Сохраните правки под другим именем и сравните версии.",
        "The project changed or moved. Use Save As to keep your edits and compare versions.",
    ),
    (
        "RECEIPT",
        r"invalid job receipt",
        "Повреждён журнал экспорта. Сохраните результаты и выберите другую папку.",
        "The export log is invalid. Keep existing results and choose a different folder.",
    ),
    (
        "SPACE",
        r"disk space|no space left|свободного места",
        "Недостаточно места. Выберите диск с большим запасом или сократите диапазон.",
        "Choose a drive with more free space or export a shorter range.",
    ),
    (
        "VRAM",
        r"vram|gpu memory|cuda_error_out_of_memory",
        "Не хватает видеопамяти. Уменьшите блок, выберите CPU или экономичный профиль.",
        "Reduce block size, use the CPU or try the Economy profile to fit video memory.",
    ),
    (
        "RAM",
        r"insufficient (?:memory|ram\b)|out of memory|cannot allocate memory|low ram|^ram(?:$| ·| \d+ <)|not enough.*\bram\b",
        "Не хватает оперативной памяти. Закройте ненужные приложения и повторите попытку.",
        "Memory is low. Close unused apps and try again.",
    ),
    (
        "WORKER",
        r"^can't start new thread$",
        "Не удалось запустить фоновую задачу. Закройте ненужные приложения и повторите попытку.",
        "Could not start a background task. Close unused apps and try again.",
    ),
    (
        "ENGINE",
        r"missing ff(mpeg|probe)|ff(mpeg|probe).*not found",
        "Проверьте FFmpeg и FFprobe в PATH, затем перезапустите редактор. См. docs/INSTALL.md.",
        "Check FFmpeg and FFprobe on PATH and restart the editor. See docs/INSTALL.md.",
    ),
    (
        "UNTRUSTED",
        r"sha-?256|hash mismatch|executable changed|file changed|expected original|links and junctions",
        "Файл изменён или не прошёл проверку. Сверьте источник и контрольную сумму перед подключением.",
        "File verification failed. Check the source and checksum before connecting again.",
    ),
    (
        "MISS",
        r"missing or unsupported|no such file|search limit exceeded|file not found|relink manually",
        "Проверьте формат и расположение исходника. Если его перенесли, укажите новый путь.",
        "Check the format and the source location. Relink the file if it moved.",
    ),
    (
        "LOCK",
        r"permission denied|access denied|sharing violation",
        "Проверьте права на папку и не занят ли файл. Выберите другую папку для сохранения.",
        "Check folder permissions and whether the file is in use. Try another destination.",
    ),
    (
        "DUP",
        r"already exists|would overwrite|overwrite|destination exists",
        "Уже существует файл с таким именем. Укажите другое имя или выберите новую папку.",
        "A file already exists. Choose another name or an empty folder.",
    ),
    (
        "BUSY",
        r"job in progress|already running|accelerator.*busy|gpu.*busy",
        "Идёт другое задание. Завершите его или отмените через панель задач редактора.",
        "Another job is active. Complete or cancel it in the editor.",
    ),
    (
        "EMPTY",
        r"empty timeline|no picture|select a clip|no clips|no selection",
        "Добавьте материал на шкалу и выберите нужный фрагмент.",
        "Add media to the timeline and select a clip.",
    ),
    (
        "AUDIO",
        r"no audio|choose audio|missing audio|use audio track|audio shorter",
        "Проверьте звуковую дорожку, её длительность и границы выбранного фрагмента.",
        "Check the audio track, its length and the selected range.",
    ),
    (
        "DURATION",
        r"trim exceeds|range exceeds|shorten the transition|start at zero|duration or count|3–600 seconds",
        "Проверьте начало и конец фрагмента, длительность и число вариантов.",
        "Check in and out points, duration and the number of variants.",
    ),
    (
        "FORMAT",
        r"unsupported timeline|project version|invalid recovery|expected a json|invalid clip settings",
        "Проверьте версию и формат проекта. При необходимости откройте последнюю резервную копию.",
        "Check the project format and version. If needed, open the last backup.",
    ),
    (
        "VERIFY",
        r"mismatch|failed frame count|output dimensions|expected 17 generated",
        "Проверка результата не пройдена. Сверьте формат, число кадров и длительность звука.",
        "Output verification failed. Check the format, frame count and audio duration.",
    ),
    (
        "AI",
        r"unsupported instruction|unsupported request|invalid model response|invalid action",
        "Опишите одно действие без команд оболочки и ссылок или выберите пример в помощнике.",
        "Describe one edit without shell commands or links, or choose an assistant example.",
    ),
    (
        "MODEL",
        r"connect a model|missing engine|select.*checkpoint|use gguf|model required",
        "Подключите подходящую локальную модель в меню «Речь и текст» и проверьте формат весов.",
        "Connect a compatible local model under Speech & text and check the weights format.",
    ),
    (
        "TIME",
        r"timeout|timed out",
        "Превышено время обработки. Попробуйте короткий фрагмент и проверьте доступную память.",
        "Processing timed out. Try a short range and check available memory.",
    ),
    (
        "OTHER",
        r"",
        "Не удалось выполнить действие. Проверьте параметры. Подробности доступны в этом окне.",
        "The operation failed. Check the settings and open the details in this window.",
    ),
)


def explain(exc, eng=False):
    from .transport import Refused
    if isinstance(exc, Refused):
        return "CONNECTION", str(exc).split(" / ")[-1 if eng else 0]
    from .dub import TranslationStop

    if isinstance(exc, TranslationStop):
        pos = f"{exc.line}/{exc.total}"
        return "TRANSLATION", (
            f"Review caption {pos} and the local model. Retry the same language to reuse completed lines in this session."
            if eng
            else f"Проверьте фразу {pos} и локальную модель. Повторите перевод на тот же язык. Готовые строки сохраняются до закрытия проекта."
        )
    message = str(exc)[:2048]
    if getattr(exc, "errno", None) == 28:
        message = "disk space"
    elif isinstance(exc, PermissionError):
        message = "permission denied"
    elif isinstance(exc, FileNotFoundError):
        message = "file not found"
    elif isinstance(exc, FileExistsError):
        message = "already exists"
    elif memory_failure(exc):
        message = "out of memory"
    elif isinstance(exc, subprocess.TimeoutExpired):
        message = "timeout"
    elif isinstance(exc, json.JSONDecodeError):
        message = "expected a json"
    if message.startswith(("Low RAM ·", "RAM ·")):
        return "RAM", (
            "Memory is low. Close unused apps. For exports, split the timeline or use lower resolution video."
            if eng
            else "Не хватает оперативной памяти. Закройте ненужные приложения. Для экспорта разделите монтаж на части или уменьшите разрешение видео."
        )
    for code, pattern, ru, en in RULES:
        if re.search(pattern, message, re.I):
            return code, en if eng else ru


_EDITOR_ERRORS_RU = {
    "No audio to trim": "Для удаления пауз нужна звуковая дорожка.",
    "Place playhead inside the clip": "Курсор вне выбранного клипа или на его границе.",
    "Select the first half": "Выберите первый фрагмент.",
    "Join adjacent pieces of the same source": "Нужны соседние части одного исходника.",
    "Source discontinuity": "Между исходными фрагментами есть разрыв.",
    "Split before applying animated zoom": "Сделайте разрез до настройки анимированного приближения.",
    "Select a clip": "Сначала выделите клип.",
    "Select a video clip": "Выберите видеоклип.",
    "No recovery snapshots": "Снимки для восстановления не найдены.",
    "No audio": "Нет звуковой дорожки.",
    "No picture": "Нет изображения.",
    "Insufficient RAM for ASR": "Не хватает оперативной памяти для распознавания речи.",
    "No speech in range": "На выбранном участке нет речи.",
    "Not enough disk space": "Недостаточно места на диске.",
    "Project changed on disk": "Файл проекта изменился после открытия.",
    "Open a project folder first": "Откройте папку проекта.",
    "Whisper multilingual model required": "Нужна многоязычная модель Whisper.",
    "Executable changed": "Исполняемый файл изменился.",
    "Unsupported timeline version": "Эта версия проекта не поддерживается.",
    "Empty timeline": "На монтажной шкале нет клипов.",
    "Job in progress": "Выполняется другое задание.",
}


def details(exc, eng=False):
    """Translate only known editor errors. Keep diagnostics from external tools intact."""
    from .project import Problem

    text = str(exc)[:2048]
    if not eng and isinstance(exc, Problem):
        return _EDITOR_ERRORS_RU.get(text, text)
    return text


def log_error(folder, exc, eng=False):
    code, summary = explain(exc, eng)
    try:
        path = Path(folder) / "errors.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_symlink() and (not path.exists() or path.is_file()):
            mode = "w" if path.exists() and path.stat().st_size > 500000 else "a"
            with path.open(mode, encoding="utf-8") as log:
                log.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + code + "\n")
    except (OSError, MemoryError):
        pass
    return code, summary
