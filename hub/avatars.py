"""Avatar uploads for users and groups (P-13, P-14, GR-09).

Accept PNG/JPEG/WebP/GIF by magic bytes (not extension), ≤ 5 MB and ≤ 25 MP (decompression-bomb guard).
Apply EXIF rotation, take the first frame, convert to sRGB 8-bit, centre-crop square, resize to 256 px,
re-encode as WebP (which drops all metadata incl. GPS), store in the blob store.
Initials avatars are drawn by the browser, so no file is needed for users without an avatar.
"""
from __future__ import annotations

import io

from PIL import Image, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000
SIZE = 256
MAGIC = {
    b"\x89PNG\r\n\x1a\n": "PNG",
    b"\xff\xd8\xff": "JPEG",
    b"GIF87a": "GIF",
    b"GIF89a": "GIF",
}


class AvatarError(ValueError):
    pass


def sniff(data: bytes) -> str | None:
    for sig, kind in MAGIC.items():
        if data.startswith(sig):
            return kind
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def process(data: bytes) -> bytes:
    """Return 256×256 WebP bytes or raise AvatarError(code)."""
    if len(data) > MAX_BYTES:
        raise AvatarError("avatar_too_large")
    kind = sniff(data)
    if kind is None:
        raise AvatarError("avatar_type")              # SVG, HEIC, TIFF, renamed files …
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        im = Image.open(io.BytesIO(data))
        if im.format not in ("PNG", "JPEG", "GIF", "WEBP"):
            raise AvatarError("avatar_type")
        if im.width * im.height > MAX_PIXELS:
            raise AvatarError("avatar_too_large")
        im.seek(0)                                    # first frame of animations
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P", "PA"):
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, im)
        im = im.convert("RGB")
        im = ImageOps.fit(im, (SIZE, SIZE), method=Image.Resampling.LANCZOS)
        out = io.BytesIO()
        im.save(out, "WEBP", quality=85, method=4)
        return out.getvalue()
    except AvatarError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise AvatarError("avatar_too_large")
    except Exception:
        raise AvatarError("avatar_broken")
