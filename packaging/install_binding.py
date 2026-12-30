"""Install only the verified RC 4 local vision files from an extracted Portable."""
import hashlib
from pathlib import Path
import sys


def main():
    if len(sys.argv) != 2 or sys.prefix == sys.base_prefix or sys.version_info[:2] != (3, 14):
        raise SystemExit("Expected a fresh Windows 3.14 x64 virtual environment and one folder.")
    src = Path(sys.argv[1]).resolve(strict=True) / "_internal"
    dst = Path(sys.prefix) / "Lib/site-packages"
    if (dst/"cv2").exists() or src.is_junction() or src.is_symlink():
        raise SystemExit("Check installation directories.")
    items = {
        "cv2.pyd": (17791488, "769506e01ef50f7230a4f595f8c833f9098db47a51010f92d8994bb533b7a6ca"),
        "haarcascade_frontalface_default.xml": (930127, "0f7d4527844eb514d4a4948e822da90fbb16a34a0bbbbc6adc6498747a5aafb0")
    }
    verified = {}
    for name, (size, sha) in items.items():
        p = src / name
        if not p.is_file() or p.is_symlink() or p.stat().st_size != size or (dst / name).exists():
            raise SystemExit("Expected a clean venv and matching RC 4 file: " + name)
        data = p.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit("Mismatched RC 4 file: " + name)
        verified[name] = data
    for name, blob in verified.items():
        with (dst / name).open("xb") as output:
            output.write(blob)


if __name__ == "__main__":
    main()
