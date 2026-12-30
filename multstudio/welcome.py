"""First launch checks locally installed binaries without downloading tools."""

import os, platform
from .widgets import ask
from .render import encoder
from .project import binary, Problem
from .edit import atomic


def welcome(ui):
    text = [
        "MultStudio AI    /    2.0 RC 4",
        f"{platform.machine()}    •    {os.cpu_count()} CPU threads",
    ]
    from .resources import memory_free
    ram = memory_free()
    if ram is not None:
        text.append(f"RAM  •  {ram} MiB свободно / available")
    for key in ("ffmpeg", "ffprobe"):
        try:
            binary(key)
            text.append(key + "  ✓")
        except Problem:
            text.append(key + "  —  установите отдельно / see INSTALL.md")
    try:
        text.append("H.264   •   " + encoder("auto"))
    except Problem:
        pass
    text += [
        "",
        "Все функции бесплатны. Экспорт без регистрации и обязательных водяных знаков.",
        "All features free. No account or compulsory watermark.",
        "Откройте JSON или импортируйте медиа. Дважды нажмите на файл для добавления в монтаж. Дополнительные модели подключаются через меню «Речь и текст».",
        "",
        "Open a JSON project or import media. Double-click files to edit. Optional models under Speech & text.",
    ]
    text.extend(["Студия → Видео по сценарию. Проверьте копии моделей до установки.",
                 "Studio → Script to video. Check optional weights before copying."])
    p = ask(
        ui,
        "MultStudio AI",
        [
            ("lang", "Язык / Language", "Русский", ["Русский", "English"]),
            ("light", "Светлая тема / Light", False, None),
            ("simple", "Простой режим / Simple mode", True, None),
        ],
        "\n".join(text),
    )
    if not p:
        return
    ui.conf.update(
        onboard=True, simple=p["simple"], light=p["light"], eng=p["lang"] == "English"
    )
    atomic(ui.prefs, ui.conf)
