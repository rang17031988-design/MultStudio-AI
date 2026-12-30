"""Independent, project-relative brand presets. Styles bake into ordinary v2 clips."""

from dataclasses import dataclass, asdict
from pathlib import Path
import copy
import json
import re

from . import edit
from .project import Problem, local, STILL, VIDEO, SOUND


@dataclass(frozen=True)
class Kit:
    font: str = "Arial"
    color: str = "FFFFFF"
    accent: str = "E4FC80"
    style: str = "clean"
    size: int = 68
    intro: str = ""
    outro: str = ""
    logo: str = ""
    watermark: str = ""
    cta: str = ""
    music: str = ""
    # The same two layouts are available for standalone covers.
    layout: str = "footer"

    def __post_init__(self):
        if any(
            not isinstance(value, str)
            or len(value) > 180
            or any(ord(c) < 32 for c in value)
            for k, value in asdict(self).items()
            if k != "size"
        ):
            raise Problem("Use single-line profile fields up to 180 characters")
        if not re.fullmatch(r"[A-Fa-f0-9]{6}", self.accent) or self.layout not in (
            "footer",
            "header",
        ):
            raise Problem("Check accent (RRGGBB) and layout")
        if type(self.size) is not int:
            raise Problem("Use an integer for caption size")
        edit.validate(
            dict(
                edit.new(),
                font=self.font,
                color=self.color,
                style=self.style,
                size=self.size,
            )
        )

    def paths(self, folder):
        for name, types in (
            (self.logo, STILL),
            (self.watermark, STILL),
            (self.intro, VIDEO | STILL),
            (self.outro, VIDEO | STILL),
            (self.music, SOUND),
        ):
            if name:
                local(folder, name, types)

    def save(self, path):
        path = Path(path)
        if path.suffix.casefold() != ".json" or path.is_symlink() or path.exists():
            raise Problem("Choose a new .json profile name")
        # Save-as never mutates a kit used by an earlier project.
        with path.open("x", encoding="utf-8") as f:
            json.dump(
                {"brand": 1, "values": asdict(self)}, f, ensure_ascii=False, indent=2
            )

    @classmethod
    def load(cls, path):
        path = Path(path)
        if path.suffix.lower() != ".json" or path.stat().st_size > 32768:
            raise Problem("Expected a small .json preset")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if (
            not isinstance(data, dict)
            or data.get("brand") != 1
            or not isinstance(data.get("values"), dict)
        ):
            raise Problem("Not a brand profile")
        return cls(**data["values"])


def apply(folder, doc, kit, *, line=""):
    """Build a fresh project or a single undoable history entry. Never change doc."""
    folder = Path(folder).resolve()
    kit.paths(folder)
    result = copy.deepcopy(edit.validate(doc))
    duration = edit.length(doc)
    if not duration:
        raise Problem("Empty timeline")
    result.update(font=kit.font, color=kit.color, style=kit.style, size=kit.size)
    clips = result["clips"]
    result.setdefault("cues", [])

    def card(path, at):
        seconds = (
            2
            if Path(path).suffix.lower() in STILL
            else edit.media(local(folder, path, VIDEO))[0]
        )
        if seconds > 30:
            raise Problem("Trim intro/outro to at most 30 seconds")
        return edit.clip(path, at, seconds, fit="contain")

    offset = 0
    if kit.intro:
        opening = card(kit.intro, 0)
        offset = opening["duration"]
        for c in clips:
            c["at"] = round(c["at"] + offset, 6)
        for layer in (result, result.get("captions_alt", {})):
            for key in ("cues", "words"):
                if key in layer:
                    layer[key] = [
                        [round(a + offset, 6), round(b + offset, 6), text]
                        for a, b, text in layer[key]
                    ]
        if result.get("tones"):
            result["tones"] = [
                [round(a + offset, 6), round(b + offset, 6)] for a, b in result["tones"]
            ]
        clips.append(opening)
    if kit.outro:
        clips.append(card(kit.outro, offset + duration))
    end = edit.length(result)
    if kit.logo:
        clips.append(
            edit.clip(kit.logo, 0, end, 7, x=0.08, y=0.065, scale=0.18, gain=0)
        )
    if kit.watermark:
        clips.append(
            edit.clip(
                kit.watermark,
                0,
                end,
                7,
                x=0.91,
                y=0.08,
                scale=0.12,
                gain=0,
                opacity=0.56,
            )
        )
    if kit.music:
        clips.append(
            edit.clip(
                kit.music, 0, end, -2, loop=True, gain=0.21, fade_out=min(1.0, end / 4)
            )
        )
        result.update(duck=True)
    closing = "  ·  ".join(s for s in (kit.cta, line) if s)
    if closing:
        at = offset + duration if kit.outro else offset + max(0, duration - 3)
        if any(a < end and b > at for a, b, _ in result["cues"]) or any(
            c.get("title") and c["at"] < end and c["at"] + c["duration"] > at
            for c in clips
        ):
            raise Problem(
                "Closing line overlaps a caption. Add an outro card or free the last 3 seconds"
            )
        result["cues"].append([at, end, closing])
    return edit.validate(result)
