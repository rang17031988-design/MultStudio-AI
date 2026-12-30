"""Read numeric settings from a basic ComfyUI API-formatted graph as inert data."""

import json, re
from pathlib import Path
from .project import Problem


def parse(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 131072:
        raise Problem("Select a small local API-format JSON file")

    def unique(items):
        r = dict(items)
        if len(r) != len(items):
            raise Problem("Duplicate workflow key")
        return r

    try:
        g = json.loads(p.read_bytes().decode("utf-8-sig"), object_pairs_hook=unique)
        types = {
            "CheckpointLoaderSimple",
            "CLIPTextEncode",
            "EmptyLatentImage",
            "KSampler",
            "VAEDecode",
            "SaveImage",
        }
        if not isinstance(g, dict) or not 4 <= len(g) <= 8:
            raise Problem("Expected a simple ComfyUI API graph")
        for key, node in g.items():
            if (
                not key.isdecimal()
                or node["class_type"] not in types
                or not isinstance(node["inputs"], dict)
            ):
                raise Problem("Unsupported node")
        nodes = [n["inputs"] for n in g.values() if n["class_type"] == "KSampler"]
        if len(nodes) != 1:
            raise Problem("One KSampler required")
        s = nodes[0]

        def source(k, kind):
            pair = s[k]
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or pair[1] != 0
                or g[pair[0]]["class_type"] != kind
            ):
                raise Problem("Expected direct sampler input")
            return g[pair[0]]["inputs"]

        text = source("positive", "CLIPTextEncode")["text"]
        canvas = source("latent_image", "EmptyLatentImage")
        size = f"{canvas['width']}x{canvas['height']}"
        if size not in (
            "256x256",
            "384x384",
            "384x256",
            "512x320",
            "512x512",
            "640x384",
            "384x640",
            "768x448",
            "448x768",
            "832x480",
        ):
            raise Problem("Unsupported dimensions")
        if (
            not isinstance(text, str)
            or not 1 <= len(text.strip()) <= 500
            or re.search(r"[\x00-\x1f]|^\s*-", text)
        ):
            raise Problem("Expected one positive prompt")
        if (
            type(s["seed"]) != int
            or type(s["steps"]) != int
            or not 0 <= s["seed"] <= 2147483000
            or not 1 <= s["steps"] <= 60
        ):
            raise Problem("Seed / steps")
        return dict(prompt=text.strip(), seed=s["seed"], steps=s["steps"], size=size)
    except (
        KeyError,
        IndexError,
        TypeError,
        RecursionError,
        json.JSONDecodeError,
    ) as err:
        raise Problem("Invalid ComfyUI API graph") from err
