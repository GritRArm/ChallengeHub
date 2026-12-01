"""Normalize uploaded images (D-01…D-14).

`normalize(bytes)` runs the untrusted decode in a helper process (`python -I hub/images_worker.py`) with a
20 s timeout, then returns the stored form: JPEG q95, sRGB, long side ≤ 1920, no metadata (D-12), two WebP
thumbnails, a 64-bit pHash, and two hashes: `sha` of the stored bytes (the image's identity) and `orig_sha`
of the uploaded bytes. A normalized image is never re-normalized later.

pHash helpers: pHash values are 64-bit; SQLite INTEGER is signed, so `to_signed`/`to_unsigned` convert.
Near-duplicates (Hamming ≤ 8) form clusters (D-14); clustering itself lives in hub/gt/store.py.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .images_worker import MAX_BYTES, MAX_PIXELS, detect_format, hamming  # noqa: F401 - re-exported
from .webutil import ApiError

WORKER = Path(__file__).with_name("images_worker.py")
TIMEOUT_S = 20.0                      # D-01
NEAR_DUP_DISTANCE = 8                 # D-14
_slots = threading.BoundedSemaphore(max(1, min(4, (os.cpu_count() or 2) // 2)))


class ImageError(ApiError):
    """Upload refused. `code` is a text key (errors.<code>); nothing was stored (D-01)."""

    def __init__(self, code: str, **extra):
        super().__init__(code, 422, **extra)


@dataclass
class Normalized:
    jpeg: bytes
    thumb_s: bytes
    thumb_m: bytes
    w: int
    h: int
    sha: str
    orig_sha: str
    phash: int                         # unsigned 64-bit
    warnings: list[str] = field(default_factory=list)
    exif_orientation: int = 1
    fmt: str = ""
    orig_w: int = 0
    orig_h: int = 0


def to_signed(u: int) -> int:
    return u - (1 << 64) if u >= (1 << 63) else u


def to_unsigned(s: int) -> int:
    return s + (1 << 64) if s < 0 else s


def distance(a: int, b: int) -> int:
    """Hamming distance between two pHashes (signed or unsigned both work)."""
    return hamming(a, b)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(data: bytes, *, timeout: float = TIMEOUT_S, heif: bool = True,
              tmp_dir: str | Path | None = None) -> Normalized:
    """Decode and normalize in a helper process. Raises ImageError(code) with nothing stored.

    Codes: image_unsupported, image_incomplete, image_too_large, image_too_small, image_heic_unavailable,
    image_timeout, image_worker_failed."""
    if len(data) > MAX_BYTES:
        raise ImageError("image_too_large", reason="bytes")                        # D-02, before any decode
    if detect_format(data[:64]) is None:
        raise ImageError("image_unsupported")
    orig_sha = sha256(data)
    import json
    with tempfile.TemporaryDirectory(dir=str(tmp_dir) if tmp_dir else None, prefix="img-") as d:
        src = os.path.join(d, "in.bin")
        with open(src, "wb") as f:
            f.write(data)
        cmd = [sys.executable, "-I", str(WORKER), src, d] + ([] if heif else ["--no-heif"])
        env = {"PATH": os.environ.get("PATH", ""), "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
               "LC_ALL": "C.UTF-8"}
        with _slots:
            try:
                subprocess.run(cmd, cwd=d, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=timeout, check=False)
            except subprocess.TimeoutExpired:
                raise ImageError("image_timeout")
        try:
            res = json.loads(Path(d, "result.json").read_text())
        except (OSError, ValueError):
            raise ImageError("image_worker_failed")                                # crashed or was killed
        if not res.get("ok"):
            extra = {k: v for k, v in res.items() if k in ("reason", "w", "h")}
            raise ImageError(res.get("error", "image_incomplete"), **extra)
        try:
            jpeg = Path(d, "image.jpg").read_bytes()
            ts = Path(d, "t320.webp").read_bytes()
            tm = Path(d, "t640.webp").read_bytes()
        except OSError:
            raise ImageError("image_worker_failed")
    return Normalized(jpeg=jpeg, thumb_s=ts, thumb_m=tm, w=res["w"], h=res["h"], sha=sha256(jpeg),
                      orig_sha=orig_sha, phash=int(res["phash"]), warnings=list(res["warnings"]),
                      exif_orientation=int(res["exif_orientation"]), fmt=res["fmt"],
                      orig_w=res["orig_w"], orig_h=res["orig_h"])


def clusters(items: list[tuple[int, int]], threshold: int = NEAR_DUP_DISTANCE) -> list[list[int]]:
    """Pure helper: group (id, phash) pairs into connected components with Hamming ≤ threshold (D-14)."""
    parent = {i: i for i, _ in items}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            if hamming(items[a][1], items[b][1]) <= threshold:
                parent[find(items[a][0])] = find(items[b][0])
    groups: dict[int, list[int]] = {}
    for i, _ in items:
        groups.setdefault(find(i), []).append(i)
    return [sorted(g) for g in groups.values()]
