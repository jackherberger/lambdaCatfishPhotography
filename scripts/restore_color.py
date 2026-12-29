#!/usr/bin/env python3
"""Put colour profiles back on the web images Hugo generated.

Hugo drops the colour profile when it resizes, without converting the pixels,
so wide-gamut photos (Display P3, as iPhones and Macs save) look washed out.
This copies each original's profile into its WebP versions. The image data
itself is not touched. Runs in the deploy workflow after Hugo.

Usage: restore_color.py content public
"""
import re
import struct
import sys
import zlib
from pathlib import Path


def source_profile(path):
    data = path.read_bytes()
    if data.startswith(b"\xff\xd8"):
        parts, pos = {}, 2
        while pos + 4 <= len(data) and data[pos] == 0xFF and data[pos + 1] != 0xDA:
            size = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
            body = data[pos + 4 : pos + 2 + size]
            if data[pos + 1] == 0xE2 and body.startswith(b"ICC_PROFILE\0"):
                parts[body[12]] = body[14:]
            pos += 2 + size
        return b"".join(parts[k] for k in sorted(parts))
    if data.startswith(b"\x89PNG"):
        pos = 8
        while pos + 8 <= len(data):
            size, kind = struct.unpack(">I4s", data[pos : pos + 8])
            if kind == b"iCCP":
                body = data[pos + 8 : pos + 8 + size]
                return zlib.decompress(body[body.index(b"\0") + 2 :])
            if kind == b"IDAT":
                break
            pos += 12 + size
    return b""


def chunk(kind, body):
    return kind + struct.pack("<I", len(body)) + body + b"\0" * (len(body) % 2)


def with_profile(webp, icc):
    """Return the WebP with the profile added, or None if there's nothing to do."""
    if webp[:4] != b"RIFF" or webp[8:12] != b"WEBP":
        return None
    kind, rest = webp[12:16], webp[12:]
    if kind == b"VP8 " and webp[23:26] == b"\x9d\x01\x2a":
        w, h = (n & 0x3FFF for n in struct.unpack("<HH", webp[26:30]))
        size = struct.pack("<I", w - 1)[:3] + struct.pack("<I", h - 1)[:3]
        header = b"\x20\0\0\0" + size
    elif kind == b"VP8X" and not webp[20] & 0x20:
        header = bytes([webp[20] | 0x20]) + webp[21:30]
        rest = webp[30:]
    else:
        return None
    body = b"WEBP" + chunk(b"VP8X", header) + chunk(b"ICCP", icc) + rest
    return b"RIFF" + struct.pack("<I", len(body)) + body


def main(content, public):
    for index in sorted(content.glob("*/index.md")):
        url = re.search(r'^\s*"?url"?\s*:\s*"?([^"\s,]+)', index.read_text("utf-8"), re.M)
        out = public / (url.group(1).strip("/") if url else index.parent.name.lower())
        if not out.is_dir():
            continue
        outputs = {}
        for f in out.glob("*.webp"):
            outputs.setdefault(f.name.rsplit("_hu_", 1)[0], []).append(f)
        for photo in sorted(index.parent.iterdir()):
            if photo.stem not in outputs or photo.suffix == ".md":
                continue
            try:
                icc = source_profile(photo)
                # Only RGB profiles fit an RGB image; plain sRGB needs no tag.
                if icc[16:20] != b"RGB " or b"sRGB" in icc or b"s\0R\0G\0B" in icc:
                    continue
                done = 0
                for f in outputs[photo.stem]:
                    new = with_profile(f.read_bytes(), icc)
                    if new:
                        f.write_bytes(new)
                        done += 1
                print(f"{photo}: colour profile restored on {done} images")
            except (ValueError, IndexError, struct.error, zlib.error, OSError) as e:
                print(f"::warning::Could not restore colours for {photo}: {e}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
