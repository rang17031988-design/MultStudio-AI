"""Lossless session cache for non-overlapping cuts with separate sound."""

import hashlib, json, tempfile, shutil
from pathlib import Path
from .filters import picture, sequential
from .edit import local, MEDIA
from .project import source_options, Problem
from .render import publish, ff


class Segments:
    """Receipts are in memory. An untrusted edit cannot select a cache path."""

    def __init__(self, parent, cap=1024**3):
        self.folder = Path(tempfile.mkdtemp(dir=parent, prefix="segments-"))
        self.rows = {}
        self.cap = cap
        self.bytes = self.hits = self.misses = 0

    def prepare(self, base, d, infos, pixels, control, threads):
        from .jobs import digest
        from .inference import invoke

        cuts = sequential(d, pixels)
        if len(cuts) < 2:
            return {}
        files = {}
        hashes = {}
        w, h, f = d["width"], d["height"], d["fps"]
        for i in cuts:
            control.check()
            c = d["clips"][i]
            if c.get("loop") or c.get("lut"):
                continue
            worst = w * h * 2 * round(c["duration"] * f) + 1048576
            if worst > self.cap:
                continue
            src = local(base, c["file"], MEDIA)
            if src not in hashes:
                hashes[src] = digest(src, control)
            graph, _ = picture(c, w, h, f, i, True)
            key = hashlib.sha256(json.dumps([hashes[src], graph]).encode()).hexdigest()
            if key in self.rows:
                p, hx = self.rows[key]
                if not p.is_symlink() and p.is_file() and digest(p, control) == hx:
                    self.hits += 1
                    files[i] = p
                    continue
                del self.rows[key]
            if (
                worst + self.bytes > self.cap
                or shutil.disk_usage(self.folder).free < worst + 268435456
            ):
                continue
            with tempfile.TemporaryDirectory(dir=self.folder) as raw:
                tmp = Path(raw)
                out = tmp / "piece.mkv"
                cmd = ff() + [
                    "-xerror",
                    "-threads",
                    min(threads, 2),
                    *source_options(src),
                    "-i",
                    src,
                    "-an",
                    "-map",
                    "0:v:0",
                    "-filter_threads",
                    min(threads, 3),
                    "-vf",
                    graph,
                    "-c:v",
                    "ffv1",
                    "-level",
                    3,
                    "-slicecrc",
                    1,
                    "-threads",
                    threads,
                    "-r",
                    f,
                    "-map_metadata",
                    "-1",
                    out.name,
                ]
                invoke(cmd, tmp, control, 1200)
                control.check()
                if self.bytes + out.stat().st_size > self.cap:
                    continue
                p = self.folder / (key + f"-{self.misses}.mkv")
                hx = digest(out, control)
                publish(out, p)
                self.bytes += p.stat().st_size
                self.misses += 1
                files[i] = p
                self.rows[key] = (p, hx)
        return files
