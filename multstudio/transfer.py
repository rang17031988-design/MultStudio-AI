"""Collect and verify editable projects without Qt or platform-specific bindings."""

import copy
import hashlib
import json
import os
import re
from pathlib import Path, PureWindowsPath
import shutil
import stat
import tempfile
import unicodedata
import uuid

from . import edit
from .project import Problem, reserved_component


def _identity(s):
    # Windows stat and fstat may report different meanings of ctime.
    # Birth time is stable across both. Still compare descriptor change times
    # before/after each read to catch changes with a restored write time.
    stamp = s.st_birthtime_ns if os.name == "nt" and hasattr(s, "st_birthtime_ns") else s.st_ctime_ns
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, stamp


def _opened(stream, before, name):
    current = os.fstat(stream.fileno())
    _unchanged(before, _identity(current), name)
    return current.st_ctime_ns


def _portable(name):
    """Reject drive paths, ADS and names unusable on Windows or Android."""
    if len(name.encode("utf-8")) >= 4096:
        raise Problem("Путь слишком длинный / Path too long")
    parts = name.split("/")
    for p in parts:
        if (
            not p
            or p.endswith((" ", "."))
            or re.search(r'[<>:"\\|?*\x00-\x1f]', p)
            or reserved_component(p)
            or len(p.encode("utf-8")) > 255
        ):
            raise Problem("Недопустимый путь / Invalid portable path")
    return parts


def _references(docs, *, collect=False):
    """Derive the allowlist from the timeline. Never open a path from the index."""
    refs, spellings = {}, {}
    for doc in docs:
        for clip in edit.validate(doc)["clips"]:
            for key, types in (("file", edit.MEDIA), ("lut", {".cube"})):
                if key not in clip:
                    continue
                name = clip[key]
                if collect:
                    name = name.replace("\\", "/")
                    name = "Media/" + name
                    clip[key] = name
                if name in refs and refs[name] == key:
                    continue
                parts = _portable(name)
                if parts[0] != "Media" or Path(name).suffix.lower() not in types:
                    raise Problem("Ожидается файл в Media / Expected a file in Media")
                # Include directory names and file/directory conflicts in the check.
                parent = 0
                for i, part in enumerate(parts):
                    identity = parent, unicodedata.normalize("NFC", part).casefold()
                    node = part, i == len(parts) - 1
                    known, parent = spellings.setdefault(
                        identity, (node, len(spellings) + 1)
                    )
                    if known != node:
                        raise Problem("Имена файлов совпадают / Ambiguous media names")
                refs[name] = key
    return refs


def _inspect(path, directory=False):
    try:
        info = path.lstat()
    except OSError:
        raise Problem(f"Файл недоступен / Cannot access: {path.name}") from None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
        raise Problem(f"Ссылка недопустима / Linked path: {path.name}")
    if not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode):
        raise Problem(f"Неверный тип файла / Invalid file type: {path.name}")
    return _identity(info)


def _folder(path):
    path = Path(path).absolute()
    if ".." in path.parts or path.anchor.startswith("\\\\"):
        raise Problem("Ожидается локальная папка / Expected a local folder")
    for parent in reversed(path.parents):
        _inspect(parent, True)
    _inspect(path, True)
    return path


def _member(root, name):
    """Name has already passed _portable, or is one of the two fixed names."""
    current = root
    for part in name.split("/")[:-1]:
        current /= part
        _inspect(current, True)
    return _inspect(root / name)


def _check_spelling(root, names, control):
    """NTFS may accept wrong case and DOS aliases that will fail after a move."""
    wanted = {}
    for name in names:
        folder = root
        for part in name.split("/"):
            wanted.setdefault(folder, set()).add(part)
            folder /= part
    for folder, missing in wanted.items():
        control.check()
        _inspect(folder, True)
        with os.scandir(folder) as listing:
            for entry in listing:
                control.check()
                missing.discard(entry.name)
                if not missing:
                    break
        if missing:
            raise Problem(f"Не совпадает имя / Filename mismatch: {min(missing)}")


def _unchanged(before, after, name):
    if before != after:
        raise Problem(f"Файл изменился / File changed: {name}")


def _hash(file, control, before, progress=lambda n: None, target=None):
    """Copy or check a bounded stream. Never consume a growing file indefinitely."""
    h = hashlib.sha256()
    left = before[2]
    control.check()
    with file.open("rb") as stream:
        changed = _opened(stream, before, file.name)
        while left:
            control.check()
            block = stream.read(min(left, 1024 * 1024))
            if not block:
                raise Problem(f"Неполный файл / Truncated file: {file.name}")
            h.update(block)
            if target is not None:
                target.write(block)
            left -= len(block)
            progress(len(block))
        control.check()
        _unchanged(changed, _opened(stream, before, file.name), file.name)
    return h.hexdigest()


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Problem("Повтор ключа / Duplicate JSON field")
    return result


def _read(root, name, snapshots, limit):
    before = snapshots[name] = _member(root, name)
    if before[2] > limit:
        raise Problem(f"Файл слишком большой / File too large: {name}")
    with (root / name).open("rb") as stream:
        changed = _opened(stream, before, name)
        data = stream.read(before[2])
        _unchanged(changed, _opened(stream, before, name), name)
    if len(data) != before[2]:
        raise Problem(f"Неполный файл / Truncated file: {name}")
    value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_object)
    if not isinstance(value, dict):
        raise Problem(f"Неверный формат / Invalid format: {name}")
    return value, hashlib.sha256(data).hexdigest()


def verify(project_file, control, progress=lambda n: None):
    """Check a collected v2 project and its media. This is not a signature check."""
    control.check()
    project_file = Path(project_file)
    if project_file.name != "Project.json":
        raise Problem("Выберите Project.json / Select Project.json")
    root = _folder(project_file.parent)
    snapshots = {}
    try:
        doc, digest = _read(root, "Project.json", snapshots, 4_000_000)
        index, _ = _read(root, "MediaIndex.json", snapshots, 32_000_000)
        if (
            set(index) != {"version", "project_sha256", "files"}
            or type(index["version"]) is not int
            or index["version"] != 1
            or not isinstance(index["files"], list)
        ):
            raise Problem("Неверный реестр / Invalid MediaIndex.json")
        if index["project_sha256"] != digest:
            raise Problem("Изменён проект / Project.json checksum mismatch")
        if (
            type(doc.get("version")) is not int
            or doc["version"] != 2
            or not doc.get("clips")
        ):
            raise Problem("Неверный проект / Invalid Project.json")
        variants = edit.validate_alternates(doc.pop("variants", []))
        refs = _references([doc, *variants])
        remaining = set(refs)
        expected = {}
        for row in index["files"]:
            control.check()
            if (
                not isinstance(row, dict)
                or set(row) != {"path", "bytes", "sha256"}
                or row["path"] not in remaining
                or type(row["bytes"]) is not int
                or row["bytes"] <= 0
                or not isinstance(row["sha256"], str)
                or not re.fullmatch("[0-9a-f]{64}", row["sha256"])
            ):
                raise Problem(
                    "Лишняя, неверная или повторная запись / Invalid MediaIndex.json entry"
                )
            remaining.remove(row["path"])
            expected[row["path"]] = row
        if remaining:
            raise Problem(
                f"Нет записи / Missing from MediaIndex.json: {min(remaining)}"
            )
        for name in refs:
            control.check()
            before = snapshots[name] = _member(root, name)
            if before[2] != expected[name]["bytes"]:
                raise Problem(f"Размер изменился / Size mismatch: {name}")
        _check_spelling(root, snapshots, control)
        total = sum(row["bytes"] for row in expected.values())
        done = 0

        def advance(size):
            nonlocal done
            done += size
            if done < total:
                progress(done / total)

        for name in refs:
            control.check()
            before = snapshots[name]
            _unchanged(before, _member(root, name), name)
            if _hash(root / name, control, before, advance) != expected[name]["sha256"]:
                raise Problem(f"Содержимое изменилось / Checksum mismatch: {name}")
        progress(1.0)
        control.check()
        _folder(root)
        for name, before in snapshots.items():
            control.check()
            _unchanged(before, _member(root, name), name)
        _check_spelling(root, snapshots, control)
        return dict(
            files=len(refs), bytes=total, variants=len(variants), project_sha256=digest
        )
    except Problem:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, OSError, OverflowError):
        raise Problem(
            "Не удалось проверить папку / Invalid project or media index"
        ) from None


def collect(base, docs, destination, control, progress=lambda n: None):
    """Only referenced media, LUTs, timeline and a content manifest. No settings."""
    control.check()
    base, parent = _folder(base), _folder(destination)
    if not docs or not docs[0].get("clips"):
        raise Problem("Empty timeline")
    docs = [
        dict(doc, clips=[copy.deepcopy(clip) for clip in doc["clips"]]) for doc in docs
    ]
    sources = {}
    for name in _references(docs, collect=True):
        control.check()
        before = _member(base, name.removeprefix("Media/"))
        if not before[2]:
            raise Problem(f"Пустой файл / Empty media: {name}")
        sources[name] = before
    total = sum(st[2] for st in sources.values())
    if shutil.disk_usage(parent).free < total + (256 << 20):
        raise Problem("Недостаточно места / Not enough disk space for project copy")
    final = parent / ("MultStudio-" + uuid.uuid4().hex[:12])
    with tempfile.TemporaryDirectory(dir=parent, prefix=".collect-") as folder:
        root = Path(folder)
        project = root / "Project.json"
        edit.save(project, docs[0], variants=docs[1:])
        files = []
        copied = 0

        def advance(size):
            nonlocal copied
            copied += size
            progress(copied / total)

        for name, before in sources.items():
            control.check()
            relative = name.removeprefix("Media/")
            _unchanged(before, _member(base, relative), relative)
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as target:
                digest = _hash(base / relative, control, before, advance, target)
            state = _member(root, name)
            if state[2] != before[2] or digest != _hash(dest, control, state):
                raise Problem(f"Ошибка копирования / Media copy mismatch: {name}")
            files.append(dict(path=name, bytes=before[2], sha256=digest))
        if edit.read_bundle(project) != (docs[0], docs[1:], False):
            raise Problem("Project copy mismatch")
        for name, before in sources.items():
            control.check()
            relative = name.removeprefix("Media/")
            _unchanged(before, _member(base, relative), relative)
        edit.atomic(
            root / "MediaIndex.json",
            dict(
                version=1,
                project_sha256=_hash(project, control, _inspect(project)),
                files=files,
            ),
        )
        control.check()
        if final.exists() or final.is_symlink():
            raise FileExistsError(final)
        root.rename(final)
    return final / "Project.json"
