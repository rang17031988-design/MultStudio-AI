"""Small, declarative presets. No scripts, paths or executable plug-ins."""

import copy, json
from pathlib import Path
from .edit import validate, Problem, new, LOOKS, TRANSITIONS

_NAMES = [
    "YouTube Shorts",
    "Reels",
    "TikTok",
    "VK Clips",
    "YouTube",
    "Product ad",
    "Fashion",
    "Storefront",
    "Slideshow",
    "Family",
    "Travel",
    "Greetings",
    "Lesson",
    "Podcast",
    "Captions",
    "Review",
    "Before / After",
    "Music",
]
# Display-only labels, never persisted in a timeline or used as a style ID.
MENU_RU = {
    "YouTube Shorts": "Короткое видео YouTube",
    "Reels": "Ролик Reels",
    "TikTok": "Видео TikTok",
    "VK Clips": "Клипы ВК",
    "YouTube": "Видео YouTube",
    "Product ad": "Реклама товара",
    "Fashion": "Мода",
    "Storefront": "Витрина",
    "Slideshow": "Слайд-шоу",
    "Family": "Семейный альбом",
    "Travel": "Путешествие",
    "Greetings": "Поздравление",
    "Lesson": "Урок",
    "Podcast": "Подкаст",
    "Captions": "Субтитры",
    "Review": "Обзор",
    "Before / After": "До и после",
    "Music": "Музыка",
}

BUILTINS = {
    name: dict(
        width=w,
        height=h,
        style=style,
        look=look,
        transition=fx,
        font="Arial",
        color=color,
        size=60,
        align=2,
        normalize=True,
        duck=True,
    )
    for name, (w, h, style, look, fx, color) in zip(
        _NAMES,
        [
            (1080, 1920, "pop", "auto", "slideleft", "FFFFAC"),
            (1080, 1920, "pop", "cinema", "fade", "FFFFFF"),
            (1080, 1920, "karaoke", "auto", "zoom", "FFE579"),
            (1080, 1920, "clean", "cool", "wipeleft", "FAFAFA"),
            (1920, 1080, "clean", "auto", "fade", "FFFFFF"),
            (1080, 1920, "pop", "cinema", "zoom", "FFF7ED"),
            (1080, 1920, "clean", "warm", "fade", "FFF2EE"),
            (1080, 1080, "pop", "neutral", "slideleft", "EEFFFF"),
            (1920, 1080, "clean", "neutral", "circleopen", "FAFAFA"),
            (1920, 1080, "clean", "warm", "fade", "FFF0CC"),
            (1920, 1080, "pop", "cinema", "slideright", "FAFEFF"),
            (1080, 1920, "pop", "warm", "white", "FFEFA8"),
            (1920, 1080, "clean", "neutral", "cut", "FFFFFF"),
            (1920, 1080, "karaoke", "warm", "cut", "FFFFFF"),
            (1080, 1920, "karaoke", "auto", "fade", "FFFFA0"),
            (1920, 1080, "clean", "auto", "wipeleft", "F3FFE6"),
            (1920, 1080, "clean", "neutral", "wipeleft", "FFFFFF"),
            (1920, 1080, "pop", "cool", "black", "F5FDFF"),
        ],
    )
}


def apply(d, preset):
    p = preset.copy()
    if not set(p) <= set(BUILTINS["Podcast"]):
        raise Problem("Unsupported template fields")
    look = p.pop("look", "neutral")
    fx = p.pop("transition", "cut")
    if look not in LOOKS or fx not in TRANSITIONS:
        raise Problem("Unknown preset")
    result = copy.deepcopy(d)
    result.update(p)
    for c in result["clips"]:
        if c["track"] >= 0:
            c.update(look=look)
            if c["at"] > 0:
                c.update(
                    transition=fx,
                    fade=min(0.3, c["duration"] / 3) if fx != "cut" else 0,
                )
    return validate(result)


def load(path):
    path = Path(path)
    if path.stat().st_size > 64000:
        raise Problem("Oversized preset")
    p = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(p, dict):
        raise Problem("Invalid template")
    apply(new(), p)
    return p


def preset(d, index=0):
    c = d["clips"][index] if d["clips"] else {}
    defaults=dict(new(),look="neutral",transition="cut")
    return {
        k: d.get(k, c.get(k, defaults.get(k,v))) for k, v in BUILTINS["Podcast"].items()
    }
