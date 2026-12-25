#!/usr/bin/env python3
"""Get content/ ready for Hugo. Runs in the deploy workflow; commits nothing.

- A folder in content/ that has photos but no index.md becomes an album:
  it gets its own page and a menu link. Empty folders are ignored.
- Files that are not images Hugo can read are skipped with a warning, so one
  bad upload can't stop the whole site from deploying.

To customise an album (menu order, photoOrder, draft), commit an index.md
to its folder; this script never touches an existing one.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def readable(path):
    with path.open("rb") as f:
        head = f.read(12)
    return (
        head.startswith(b"\xff\xd8\xff")
        or head.startswith(b"\x89PNG\r\n\x1a\n")
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    )


def slugify(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def front_matter(name, slug):
    # JSON front matter, so any album name is quoted safely.
    return json.dumps(
        {
            "type": "_default",
            "layout": "single",
            "title": name,
            "url": f"/{slug}/",
            "menu": {"main": {"weight": 10, "identifier": name, "title": name}},
            "build": {"publishResources": False},
        },
        indent=2,
    ) + "\n"


def main(content):
    used = set()
    for folder in sorted(p for p in content.iterdir() if p.is_dir()):
        photos = 0
        for f in sorted(folder.iterdir()):
            if not f.is_file() or f.name.startswith(".") or f.suffix == ".md":
                continue
            if f.suffix.lower() in IMAGE_EXTS and readable(f):
                photos += 1
            else:
                print(f"::warning::Skipped {f}: not a JPEG, PNG or WebP image")
                f.unlink()
        slug = slugify(folder.name) or "album"
        if (folder / "index.md").exists():
            used.add(slug)
            continue
        if not photos:
            continue
        base, n = slug, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        (folder / "index.md").write_text(front_matter(folder.name, slug), "utf-8")
        print(f"New album: {folder.name} ({photos} photos) at /{slug}/")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "content"))
