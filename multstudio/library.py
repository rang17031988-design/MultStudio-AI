"""Opt-in local model copies. Only exact, application-owned copies are removable."""

from pathlib import Path
import hashlib, json, shutil, tempfile
from .enrollment import inspect_files, local_stamp
from .model_sizes import MODELS, total
from .project import Problem


def slot(key):
    return "matte" if key == "PP-HumanSeg" else key


def checked_path(profile, key):
    if key not in MODELS:
        raise Problem("Unknown model")
    root = Path(profile)
    if (
        not root.is_absolute()
        or str(root).startswith(("\\\\", "//"))
        or ".." in root.parts
    ):
        raise Problem("Choose a local profile")
    folder = root / "models" / MODELS[key].files[0].sha
    for p in (folder, *folder.parents):
        if p.is_symlink() or (
            p.exists()
            and (not p.is_dir() or getattr(p.lstat(), "st_file_attributes", 0) & 1024)
        ):
            raise Problem("Linked model folder")
    return folder


def _digest(file, control):
    stamp = local_stamp(file)
    h = hashlib.sha256()
    with file.open("rb") as src:
        for data in iter(lambda: src.read(1024**2), b""):
            control.check()
            h.update(data)
    if local_stamp(file) != stamp:
        raise Problem("File changed while verifying")
    return h.hexdigest()


def manifest(key):
    return json.dumps(
        {
            "format": "MultStudio model copy 1",
            "slot": key,
            "files": [[item.name, item.sha] for item in MODELS[key].files],
        },
        sort_keys=True,
    ).encode("utf8")


def path_for(profile, key):
    return checked_path(profile, key) / MODELS[key].files[0].name


def verified_copy(profile, key, control):
    path = checked_path(profile, key)
    stamp = path / "origin.json"
    files = MODELS[key].files
    if not path.is_dir() or {p.name for p in path.iterdir()} != {
        "origin.json",
        *(item.name for item in files),
    }:
        raise Problem("Неизвестный состав папки / Unexpected model folder contents")
    proof = manifest(key)
    if local_stamp(stamp)[2] != len(proof) or stamp.read_bytes() != proof:
        raise Problem("No verified model receipt")
    out = {}
    for part in files:
        p = path / part.name
        st = local_stamp(p)
        if (
            st[2] != part.size
            or _digest(p, control) != part.sha
            or local_stamp(p) != st
        ):
            raise Problem("Model SHA-256 mismatch")
        out[p] = st
    out[stamp] = local_stamp(stamp)
    return out


def copy_model(profile, key, folder, exe, control, progress):
    """No executable is copied, fetched or run. Existing directories are never replaced."""
    dest = checked_path(profile, key)
    model = MODELS[key]
    if bool(model.runtime) != bool(exe):
        raise Problem("Check local engine")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        verified_copy(profile, key, control)
        return inspect_files(
            slot(key), str(path_for(profile, key)), exe, control, progress
        )
    required = total(model.files)
    if not required or shutil.disk_usage(dest.parent).free < required + 64 * 2**20:
        raise Problem("Мало места для копии / Insufficient disk space")
    done = 0
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".preparing-") as tmp:
        stage = Path(tmp) / "weights"
        stage.mkdir()
        for part in model.files:
            control.check()
            source = Path(folder) / part.name
            stamp = local_stamp(source)
            if stamp[2] != part.size:
                raise Problem("Unexpected model size")
            h = hashlib.sha256()
            with source.open("rb") as src, (stage / part.name).open("xb") as dst:
                for data in iter(lambda: src.read(1024**2), b""):
                    control.check()
                    h.update(data)
                    dst.write(data)
                    done += len(data)
                    progress(0.7 * done / required)
            if h.hexdigest() != part.sha or local_stamp(source) != stamp:
                raise Problem("Model SHA-256 mismatch")
        (stage / "origin.json").write_bytes(manifest(key))
        candidate = inspect_files(
            slot(key),
            str(stage / model.files[0].name),
            exe,
            control,
            lambda p: progress(0.7 + 0.3 * p),
        )
        if candidate.hashes[0] != model.files[0].sha:
            raise Problem("Model SHA-256 mismatch")
        if (
            len(model.files) > 1
            and _digest(stage / model.files[1].name, control) != model.files[1].sha
        ):
            raise Problem("Model sidecar changed")
        control.check()
        if checked_path(profile, key).exists():
            raise Problem("Copy exists")
        stage.rename(dest)
        paths = tuple(
            dest / p.name if p.parent == stage else p for p in candidate.files
        )
        return type(candidate)(paths, candidate.stamps, candidate.hashes)


def remove_copy(profile, key, config, control):
    """Strictly bounded to a receipt and its known bytes. No recursive deletion."""
    path = checked_path(profile, key)
    for name in MODELS:
        config_row = config.get(slot(name), [])
        for f in config_row[:2]:
            if isinstance(f, str) and Path(f).is_relative_to(path):
                raise Problem("Сначала отключите модель / Disconnect this copy first")
    files = verified_copy(profile, key, control)
    control.check()
    for f, stamp in files.items():
        if checked_path(profile, key) != f.parent or local_stamp(f) != stamp:
            raise Problem("Changed during confirmation")
        f.unlink()
    path.rmdir()
    return len(files) - 1
