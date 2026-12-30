"""Capability-limited JSON recipes. No extension gets an interpreter or file/network API."""

import json, copy, math
from pathlib import Path
from .edit import validate, Problem, check_keys, new, clip
from .output import FORMATS, COMPAT

SCOPE = {
    "neural": "scale",
    "video": "look opacity brightness contrast saturation warmth denoise sharpen flicker stabilize flip rotate crop background scale end_scale",
    "audio": "voice gain fade fade_out",
    "transition": "transition fade",
    "export": "format mbps codec",
}


def read(path):
    p = Path(path)
    if p.stat().st_size > 16384:
        raise Problem("Recipe too large")
    x = json.loads(p.read_text(encoding="utf-8-sig"))
    check_keys(x, "api name permissions settings")
    if (
        x.get("api") != 1
        or not isinstance(x.get("name"), str)
        or not 1 <= len(x["name"]) <= 60
    ):
        raise Problem("Recipe header")
    check_keys(x.get("settings"), " ".join(SCOPE))
    if not x["settings"] or sorted(x["settings"]) != sorted(x.get("permissions", [])):
        raise Problem("Invalid permission list")
    for capability, row in x["settings"].items():
        check_keys(row, SCOPE[capability])
        if capability == "neural":
            neural_model(x, ["neural"])
        elif capability == "export":
            fmt = row.get("format", "mp4")
            rate = row.get("mbps", 8)
            codec = row.get("codec", "auto")
            if (
                fmt not in FORMATS
                or type(rate) not in [float, int]
                or not 0.1 <= rate <= 240
                or codec not in ["auto"] + COMPAT.get(fmt, [])
            ):
                raise Problem("Encoder settings")
        else:
            validate(dict(new(), clips=[clip("placeholder.mp4", **row)]))
    return x


def neural_model(recipe, grants):
    if (
        "neural" not in grants
        or recipe["permissions"] != ["neural"]
        or set(recipe["settings"]) != {"neural"}
    ):
        raise Problem("Neural presets require a separate confirmation")
    size = recipe["settings"]["neural"].get("scale")
    if type(size) is not int or size not in (2, 4):
        raise Problem("Choose 2× or 4×")
    return "RealESRGAN" if size == 2 else "RealESRGAN 4x"


def apply(doc, index, recipe, grants):
    if "neural" in recipe["permissions"]:
        raise Problem("Use neural_model")
    d = copy.deepcopy(doc)
    if not set(recipe["permissions"]) <= set(grants):
        raise Problem("Permission denied")
    for cap, row in recipe["settings"].items():
        if cap != "export":
            if not 0 <= index < len(d["clips"]):
                raise Problem("Select a clip first")
            d["clips"][index].update(row)
    return validate(d), recipe["settings"].get("export", {}).copy()


def cube(src, out):
    """Rebuild only a finite RGB lattice into a controlled temp name."""
    if src.stat().st_size > 16000000:
        raise Problem("Oversized .cube file")
    n = 0
    rows = []
    for line in src.read_text(encoding="utf-8-sig").splitlines():
        s = line.split("#")[0].strip()
        if not s or s.startswith("TITLE "):
            continue
        if s.startswith("LUT_3D_SIZE ") and not n:
            n = int(s.split()[1])
            if not 2 <= n <= 65:
                raise Problem("Use a 2–65 point 3D LUT")
            continue
        if s.startswith("DOMAIN_"):
            key, *nums = s.split()
            if (
                key not in ("DOMAIN_MAX", "DOMAIN_MIN")
                or list(map(float, nums)) != [float(key == "DOMAIN_MAX")] * 3
            ):
                raise Problem("LUT domain must be 0…1")
            continue
        rgb = list(map(float, s.split()))
        if len(rgb) != 3 or len(rows) >= n**3 or any(not -4 <= v <= 4 for v in rgb):
            raise Problem("RGB row")
        rows.append(" ".join(f"{v:.8f}" for v in rgb))
    if not n or len(rows) != n**3:
        raise Problem("Incomplete LUT")
    out.write_text(f"LUT_3D_SIZE {n}\n" + "\n".join(rows) + "\n", encoding="ascii")
