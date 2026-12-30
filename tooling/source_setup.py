"""Install the Windows source checkout. No binary release is required."""

from argparse import ArgumentParser
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("portable", nargs="?", type=Path,
                        help="Optional trusted extracted RC4 folder for pinned vision files")
    parser.add_argument("--offline", type=Path,
                        help="Local directory containing the four locked wheels (no downloads)")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    dest = root / ".venv"
    if sys.platform != "win32" or sys.version_info[:2] != (3, 14) or sys.maxsize < 2**32:
        sys.exit("Use Windows x64 with CPython 3.14 x64.")
    if os.path.lexists(dest):
        sys.exit("Existing .venv preserved. Open Start.cmd or use a fresh checkout.")
    if shutil.disk_usage(root).free < 2 * 1024**3:
        sys.exit("Leave 2 GiB free before installation.")
    for tool in ("ffmpeg.exe", "ffprobe.exe"):
        if not shutil.which(tool):
            sys.exit("Missing " + tool + " on PATH. See docs/INSTALL.md.")
    if args.portable and not (args.portable / "_internal/cv2.pyd").is_file():
        sys.exit("Expected an extracted verified RC4 package, or omit this argument.")
    if args.offline:
        if not args.offline.is_dir():
            sys.exit("Missing local wheel directory.")
        source = ["--no-index", "--find-links", str(args.offline.resolve())]
    else:
        print("Local editor setup. A new .venv will be created here.")
        print("Downloads from PyPI: PySide6 Essentials, Addons, Shiboken and NumPy.")
        print("Review the terms in DEPENDENCIES.md first. No accounts or project files are sent.")
        try:
            accept = input("Download these packages? [y/N] ")
        except EOFError:
            return 1
        if accept.strip().lower() not in ("y", "yes"):
            return 1
        source = ["--index-url", "https://pypi.org/simple"]
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull)
    py = dest / "Scripts/python.exe"

    def run(*cmd):
        sp.run(cmd, check=True, env=env, cwd=root)

    run(sys.executable, "-I", "-B", "-m", "venv", dest)
    run(py, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check",
        "--no-cache-dir", "install", *source, "--only-binary=:all:", "--no-deps",
        "--require-hashes", "-r", root / "requirements-windows-314.lock")
    run(py, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check", "check")
    if args.portable:
        run(py, "-I", "-B", root / "packaging/install_binding.py", args.portable.resolve())
        run(py, "-I", "-B", "-c", "import cv2")
    else:
        print("Core editor only. For OpenCV tools follow docs/BUILD-RC4.md.")
    run(py, "-I", "-B", "-c", "import numpy,PySide6.QtWidgets,PySide6.QtMultimedia,shiboken6")
    run(py, "-s", "-B", "-m", "multstudio", "doctor")
    print("Ready. Open Start.cmd.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, sp.CalledProcessError) as error:
        print("Setup failed. Check prerequisites before using a new folder.",
              type(error).__name__, file=sys.stderr)
        sys.exit(2)
