"""Copy local licence records into the freshly frozen, unpublished Windows tree.

Run after copying the frozen folder and before hashing the installer payload.
This is a build tool, not a feature of the runtime. No network or import of
the frozen application is required. Review LICENSE_AUDIT.md before shipping.
"""

import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path
import sys

from PyInstaller.archive.readers import CArchiveReader


def packages(executable):
    archive = CArchiveReader(str(executable))
    embedded = next(key for key in archive.toc if key.endswith(".pyz"))
    return {
        module.partition(".")[0]
        for module in archive.open_embedded_archive(embedded).toc
    } - sys.stdlib_module_names


def copy_notice(path, output):
    if output.exists():
        raise FileExistsError(output)
    payload = path.read_bytes()
    if not payload:
        raise ValueError(f"Empty licence in {path.name}")
    output.write_bytes(payload)


def collect(portable):
    internal = portable / "_internal"
    exe = portable / "MultStudioAI.exe"
    if not internal.is_dir() or not exe.is_file():
        raise FileNotFoundError("Expected an assembled application folder")
    extras = portable / "notices"
    extras.mkdir(exist_ok=False)
    present = packages(exe)
    wheels = ["PySide6_Essentials", "PySide6_Addons", "shiboken6",
              "numpy", "PyInstaller"]
    # PyInstaller can collect incidental optional imports on a developer machine.
    for module, name in [
        ("typing_extensions", "typing_extensions"),
        ("yaml", "PyYAML"),
        ("psutil", "psutil"),
        ("charset_normalizer", "charset-normalizer"),
        ("win32", "pywin32"),
    ]:
        if module in present or (internal / module).exists():
            wheels.append(name)
    records = []
    for name in wheels:
        dist = distribution(name)
        files = []
        for source in sorted(dist.files or (), key=str):
            key = source.name.upper()
            if ".dist-info/" not in str(source) and not (name == "numpy" and str(source) in {"numpy/ma/LICENSE","numpy/random/LICENSE.md","numpy/_core/include/numpy/random/LICENSE.txt"}):
                continue
            if not (key.startswith(("LICENSE", "COPYING", "NOTICE", "COPYRIGHT"))
                    or "_LICENSE" in key):
                continue
            if key.startswith("LICENSEREF-QT-COMMERCIAL"):
                # The build uses the open-source option. The GPL/LGPL texts
                # are already added by the packaging pipeline.
                continue
            dest = extras / f"{name}-{len(files) + 1:02d}-{source.name}.txt"
            copy_notice(Path(source.locate()), dest)
            files.append({"file": dest.name, "source": str(source).partition(".dist-info/")[2] or str(source),
                          "sha256": hashlib.sha256(dest.read_bytes()).hexdigest()})
        records.append({"distribution": name, "version": dist.version, "notices": files})
    # Apache-2.0 text for OpenSSL 3 and OpenCV, available in packaging itself.
    apache = next(x for x in distribution("packaging").files
                  if ".dist-info/" in str(x) and x.name == "LICENSE.APACHE")
    copy_notice(Path(apache.locate()), extras / "Apache-2.0.txt")
    haar = sorted(internal.glob("haarcascade*.xml"))
    if not any(f.name == "haarcascade_frontalface_default.xml" for f in haar):
        raise FileNotFoundError("Missing OpenCV cascade and embedded notice")
    # Keep each original notice in place and provide a readable index.
    inventory = {
        "python": sys.version.split()[0],
        "build_distributions": records,
        "non_stdlib_pyz_roots": sorted(present),
        "opencv_cascades_with_embedded_headers": [file.name for file in haar],
        "status": "Review required. See LICENSE_AUDIT.md for distribution gates.",
    }
    (extras / "inventory.json").write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the frozen application folder")
    collect(Path(sys.argv[1]).resolve())

