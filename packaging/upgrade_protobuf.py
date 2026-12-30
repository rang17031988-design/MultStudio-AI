"""Bring the trimmed OpenCV dependency to Protobuf 3.19.6 while retaining its vendor parser."""
from pathlib import Path
import hashlib, sys, json, tarfile

PIN = "9a301cf94a8ddcb380b901e7aac852780b826595075577bb967004050c835056"


def apply(root):
    package = root / "private/sources/protobuf-v3.19.6.tar.gz"
    if hashlib.sha256(package.read_bytes()).hexdigest() != PIN:
        raise ValueError("Check official Protobuf v3.19.6 source archive")
    dest = root / "build/source/opencv/3rdparty/protobuf"
    manifest = json.loads(Path(__file__).with_name("protobuf-delta.json").read_bytes())
    pending = {}
    checked = 0
    with tarfile.open(package, "r:gz") as archive:
        for path in (dest / "src").rglob("*"):
            if not path.is_file():
                continue
            name = path.relative_to(dest).as_posix()
            member = archive.getmember("protobuf-3.19.6/" + name)
            if path.is_symlink() or not member.isfile() or not 0 <= member.size <= 2**24:
                raise ValueError(name)
            raw = archive.extractfile(member).read()
            before = path.read_bytes()
            checked += 1
            if before == raw:
                continue
            if {"original": hashlib.sha256(before).hexdigest(),
                    "new": hashlib.sha256(raw).hexdigest()} != manifest.get(name):
                raise ValueError(name)
            # OpenCV carries custom parser changes here. Upstream changes in
            # this file between .1 and .6 are exclusively two comment typos.
            if name != "src/google/protobuf/text_format.cc":
                pending[path] = raw
    if len(pending) != 8 or checked < 50:
        raise ValueError("Expected the pinned, unmodified OpenCV dependency")
    for path, data in pending.items():
        path.write_bytes(data)
    print("Protobuf files checked", checked, "updated", len(pending))


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve())
