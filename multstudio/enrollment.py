"""Hash only user-picked, local model files. No executable is started on enrolment."""

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from .project import Problem

MATTE_SHA = "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24"


def identity(info):
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        raise Problem("Expected a non-empty local file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def local_stamp(file):
    if not file.is_absolute() or str(file).startswith(("\\\\", "//")):
        raise Problem("Select an absolute local path")
    if os.name == "nt" and ":" in str(file)[2:]:
        raise Problem("Invalid file path")
    for item in (file, *file.parents):
        if getattr(item.lstat(), "st_file_attributes", 0) & 1024 or item.is_symlink():
            raise Problem("Select files outside links and junctions")
    return identity(file.stat())


@dataclass(frozen=True)
class Candidate:
    files: tuple
    stamps: tuple
    hashes: tuple

    def record(self):
        if tuple(map(local_stamp, self.files)) != self.stamps:
            raise Problem("File changed during confirmation")
        if len(self.files) == 1:
            return [str(self.files[0]), self.hashes[0]]
        model, exe = self.files[:2]
        return [str(exe), str(model), *self.hashes]


def inspect_files(key, model, exe, control, progress):
    """Streaming checks, roughly 100 notifications even for multi-GB weights."""
    control.check()
    files = [Path(model)]
    if exe:
        if Path(exe).suffix.lower() != ".exe":
            raise Problem("Select an executable")
        files.append(Path(exe))
        if key.startswith("RealESRGAN"):
            files.append(files[0].with_suffix(".param"))
    elif key not in ("YuNet", "matte"):
        raise Problem("Missing engine")
    stamps = tuple(map(local_stamp, files))
    total = sum(st[2] for st in stamps)
    done, last, hashes = 0, -1, []
    for path, stamp in zip(files, stamps):
        h = hashlib.sha256()
        with path.open("rb") as src:
            if identity(os.fstat(src.fileno())) != stamp:
                raise Problem("File changed before verification")
            remaining = stamp[2]
            while remaining:
                control.check()
                data = src.read(min(1024 * 1024, remaining))
                if not data:
                    raise Problem("Incomplete file")
                h.update(data)
                remaining -= len(data)
                done += len(data)
                percent = done * 100 // total
                if percent != last:
                    progress(done / total)
                    last = percent
            if identity(os.fstat(src.fileno())) != stamp:
                raise Problem("File changed during verification")
        hashes.append(h.hexdigest())
    control.check()
    if key in ("YuNet", "matte"):
        from .vision import YUNET_SHA

        if exe or hashes[0] != (YUNET_SHA if key == "YuNet" else MATTE_SHA):
            raise Problem("Expected original " + key + " 2023mar ONNX")
    return Candidate(tuple(files), stamps, tuple(hashes))
