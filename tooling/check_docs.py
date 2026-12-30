"""Check local Markdown links and image references without network access."""

from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"""\]\(([^ )]+)|<(?:img|a)\b[^>]*?\b(?:src|href)=["']([^"']+)""",re.I)


def check():
    files = sorted(ROOT.glob("*.md"))
    for rel in ("docs", "examples", ".github"):
        files.extend(sorted((ROOT / rel).rglob("*.md")))
    bad = count = 0
    for p in files:
        for match in LINK.finditer(p.read_text(encoding="utf-8-sig")):
            href = match[1] or match[2]
            parts = urlsplit(href)
            if parts.scheme in ("https", "http", "mailto") or not parts.path:
                continue
            count += 1
            q = (p.parent / unquote(parts.path)).resolve()
            if parts.scheme or parts.netloc or ROOT not in q.parents or not q.is_file():
                print(p.relative_to(ROOT), "invalid reference", href)
                bad += 1
    print(len(files), "documents,", count, "local links,", bad, "invalid")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(check())
