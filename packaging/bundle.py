"""Produce a local, self-contained application package from an isolated freeze."""

from pathlib import Path
import sys, os, hashlib, zipfile, subprocess, shutil, tempfile, urllib.request
from importlib.metadata import distribution

root = Path(__file__).resolve().parents[1]
csc = (
    Path(os.environ["WINDIR"])
    / "Microsoft.NET"
    / "Framework64"
    / "v4.0.30319"
    / "csc.exe"
)


def build(path, name, data, remove=False):
    args = [
        csc,
        "/nologo",
        "/target:winexe",
        "/optimize+",
        "/platform:x64",
        "/reference:System.IO.Compression.dll",
        "/reference:System.Windows.Forms.dll",
        "/reference:Microsoft.CSharp.dll",
        "/win32icon:" + str(root / "docs/multstudio.ico"),
        "/out:" + str(path),
        "/resource:" + str(data) + "," + name,
    ]
    if remove:
        args.append("/define:REMOVE")
    with tempfile.TemporaryDirectory() as work:
        if not remove:
            checksum = Path(work) / "payload.sha256"
            checksum.write_text(digest(data), encoding="ascii")
            args.append("/resource:" + str(checksum) + ",payload.sha256")
        subprocess.run([*args, root / "packaging/Setup.cs"], check=True)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest().upper()


def native_notices(portable):
    from normalize_numpy import WHEEL, build_overlay, verify, NOTE
    import json
    internal = portable / "_internal"
    extra = portable / "notices"
    wheel = Path(os.environ["MS_NUMPY_WHEEL"])
    outputs, receipt = build_overlay(wheel)
    for name, blob in outputs.items():
        p = internal / name
        before = next(item["before"] for item in receipt["modified"] if item["path"] == name)
        if p.is_symlink() or p.stat().st_nlink != 1 or digest(p).lower() != before:
            raise ValueError(f"Unexpected frozen original: {name}")
        p.write_bytes(blob)
    verify(internal, outputs, receipt)
    (extra/"NUMPY-MODIFICATION.txt").write_text(NOTE, encoding="utf-8", newline="\n")
    (extra/"NUMPY-RELINK.json").write_text(json.dumps(receipt,indent=2)+"\n", encoding="utf-8", newline="\n")
    origin = root / "packaging" / "licenses"
    index = json.loads((origin/"index.json").read_text("utf-8"))
    for name, expected in index.items():
        p = origin / name
        if p.name != name or not name.endswith(".txt") or p.is_symlink() or digest(p).lower() != expected:
            raise ValueError(f"Check distribution notice: {name}")
        dest = extra / name
        if dest.exists():
            raise ValueError("Duplicate notice")
        shutil.copyfile(p,dest)
    for entry in ("PySide6/__init__.py", "shiboken6/__init__.py", "cv2.pyd",
                  "haarcascade_frontalface_default.xml", "PySide6/Qt6Widgets.dll"):
        if not (internal / entry).is_file():
            raise ValueError(f"Missing package file: {entry}")


def bundle(from_freeze, dest):
    portable = dest / "Portable" / "MultStudioAI"
    if portable.exists():
        raise FileExistsError(portable)
    skip = shutil.ignore_patterns(
        "opengl32sw.dll",
        "Qt6VirtualKeyboard.dll",
        "Qt6Quick.dll",
        "Qt6Qml*.dll",
        "Qt6OpenGL.dll",
        "Qt6Pdf.dll",
        "qpdf.dll",
        "qtvirtualkeyboardplugin.dll",
    )

    def selected(folder, names):
        # Use the platform media backend and only the single detector we load.
        omit = set(skip(folder, names))
        for name in names:
            low = name.lower()
            if (
                low.startswith(("api-ms-win-", "opencv_videoio_ffmpeg"))
                or low == "ucrtbase.dll"
                or (low.startswith(("msvcp140", "vcruntime140", "concrt140")) and low.endswith(".dll"))
                or low == "ffmpegmediaplugin.dll"
                or (
                    low.startswith(
                        ("avcodec-", "avformat-", "avutil-", "swresample-", "swscale-")
                    )
                    and low.endswith(".dll")
                )
                or (
                    low.startswith("haarcascade")
                    and low.endswith(".xml")
                    and low != "haarcascade_frontalface_default.xml"
                )
                or (
                    Path(folder).name.lower() == "plugins"
                    and low in ("networkinformation", "tls", "generic")
                )
            ):
                omit.add(name)
        return omit

    shutil.copytree(from_freeze, portable, ignore=selected)
    for a in (
        "LICENSE",
        "NOTICE",
        "docs/RC4.md",
        "docs/ARTWORK.md",
        "docs/RC3.md",
        "docs/BUILD-RC4.md",
        "docs/DISTRIBUTION.md",
        "COPYRIGHT.md",
        "PRIVACY.md",
        "DISCLAIMER.md",
        "SECURITY.md",
        "docs/USER_GUIDE.md",
        "docs/SIZES.md",
        "docs/RELEASE.md",
        "docs/ARCHITECTURE.md",
        "docs/DEVELOPMENT.md",
        "docs/API.md",
        "docs/PLUGINS.md",
        "docs/PROJECT.md",
        "ROADMAP.md",
        "docs/FAQ.md",
        "docs/RC1.md",
        "docs/RC2.md",
        "docs/CONNECTIONS.md",
        "THIRD_PARTY_NOTICES.md",
        "DEPENDENCIES.md",
        "MODEL_LICENSES.md",
        "LICENSE_AUDIT.md",
        "docs/ALPHA4.md",
        "docs/FREE.md",
        "docs/piper-win311.txt",
        "docs/ALPHA3.md",
        "docs/SPEECH.md",
        "docs/CATALOG.md",
        "docs/INSTALL.md",
        "docs/GUIDE.md",
        "docs/MODELS.md",
        "docs/ALPHA2.md",
    ):
        (portable / a).parent.mkdir(exist_ok=True)
        shutil.copyfile(root / a, portable / a)
    subprocess.run([sys.executable, root / "tooling/notices.py", portable], check=True)
    native_notices(portable)
    shutil.copyfile(
        Path(sys.base_prefix) / "LICENSE.txt", portable / "Python-LICENSE.txt"
    )
    for dist in ["numpy"]:
        notices = [
            x
            for x in distribution(dist).files
            if ".dist-info/" in str(x)
            and x.name.startswith("LICENSE")
            and x.name.endswith(".txt")
        ]
        if not notices:
            raise FileNotFoundError(dist + " licence")
        for x in notices:
            shutil.copyfile(x.locate(), portable / (dist + "-" + x.name))
    lic = distribution("pyinstaller")
    shutil.copyfile(
        next(x.locate() for x in lic.files if str(x).endswith("licenses/COPYING.txt")),
        portable / "PyInstaller-COPYING.txt",
    )
    for name in ("LGPL-2.1-only", "LGPL-3.0-only", "GPL-3.0-only"):
        cache = Path(tempfile.gettempdir()) / (name + ".txt")
        if not cache.exists():
            url = (
                "https://raw.githubusercontent.com/spdx/license-list-data/v3.25.0/text/"
                + name
                + ".txt"
            )
            with urllib.request.urlopen(url, timeout=25) as r:
                data = r.read(100000)
            if b"PUBLIC LICENSE" not in data or len(data) < 6000:
                raise ValueError(name)
            cache.write_bytes(data)
        expected = {
            "GPL-3.0-only": "FB981668C18A279E285FC4D83FBA1E836CC84DD4DAA73C9697D3CFD2D8ACA6E0",
            "LGPL-2.1-only": "5749785C8BDEFAFCB5D798270ED0A967036FE2CA63DCEDADE1627565DFEF81D2",
            "LGPL-3.0-only": "996AF0513DF21F7496288951C41428A03C174E9E4A9D63665C57D670F845CCB1",
        }
        if cache.is_symlink() or digest(cache) != expected[name]:
            raise ValueError(f"License integrity: {name}")
        shutil.copyfile(cache, portable / cache.name)
    with tempfile.TemporaryDirectory() as td:
        listing = Path(td) / "files.txt"
        listing.write_text(
            "\n".join(
                digest(p) + " " + p.relative_to(portable).as_posix()
                for p in sorted(portable.rglob("*"))
                if p.is_file()
            ),
            encoding="utf8",
        )
        build(portable / "Uninstall.exe", "files", listing, True)
    path = dest / "MultStudioAI-Portable.zip"
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for p in sorted(portable.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(portable).as_posix())
    build(dest / "MultStudioAI-Setup.exe", "payload", path)


if __name__ == "__main__":
    bundle(*map(Path, sys.argv[1:]))
