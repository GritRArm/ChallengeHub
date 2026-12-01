"""Image normalization worker (D-01…D-12). Runs as `python -I hub/images_worker.py <in> <outdir> [--no-heif]`.

Why a separate process: image bytes are untrusted. A decoder bug, a decompression bomb or a hang must never
take the web server with it. The parent (hub/images.py) enforces a 20 s timeout and kills this process.

This file must stay self-contained: with `-I` the hub package is not importable, and the module-level
imports are stdlib only so the parent can import the small pure helpers (`detect_format`, `hamming`).
PIL and numpy are imported inside `run()`.

Pipeline: magic bytes → header checks (size, pixels) → first frame → decode → 16-bit/gray/palette → RGB →
ICC/CMYK → sRGB → alpha onto white → EXIF transpose (once) → long side ≤ 1920 → JPEG q95 without metadata,
two WebP thumbnails, 64-bit DCT pHash.
"""
from __future__ import annotations

import io
import json
import os
import sys

MAX_PIXELS = 100_000_000          # D-02
MAX_BYTES = 40 * 1024 * 1024      # D-02
MIN_SIDE = 32                     # D-03
WARN_SIDE = 64                    # D-03
MAX_ASPECT = 8.0                  # D-03
LONG_SIDE = 1920                  # D-12
JPEG_QUALITY = 95                 # D-12
THUMB_SIZES = (320, 640)
ORIENT_OPS = {2: "FLIP_LEFT_RIGHT", 3: "ROTATE_180", 4: "FLIP_TOP_BOTTOM", 5: "TRANSPOSE", 6: "ROTATE_270",
              7: "TRANSVERSE", 8: "ROTATE_90"}                       # same table as the EXIF spec / Pillow


class Fail(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code, self.extra = code, extra


def detect_format(head: bytes) -> str | None:
    """Format from magic bytes only; the file name is never trusted (D-01)."""
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:2] == b"BM":
        return "bmp"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"avif", b"avis"):
            return "avif"
        if brand in (b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"):
            return "heic"
    return None


def hamming(a: int, b: int) -> int:
    return ((a ^ b) & 0xFFFFFFFFFFFFFFFF).bit_count()


def phash64(gray32) -> int:
    """64-bit DCT perceptual hash of a 32x32 grayscale array: 2-D DCT-II, keep the 8x8 low frequencies,
    bit i = coefficient i above the median (DC term excluded from the median)."""
    import numpy as np
    n = 32
    k = np.arange(n).reshape(-1, 1)
    j = np.arange(n).reshape(1, -1)
    c = np.sqrt(2.0 / n) * np.cos(np.pi * (2 * j + 1) * k / (2 * n))
    c[0, :] = np.sqrt(1.0 / n)
    d = c @ np.asarray(gray32, dtype=np.float64) @ c.T
    low = d[:8, :8].reshape(-1)
    med = float(np.median(low[1:]))
    v = 0
    for i, x in enumerate(low):
        if x > med:
            v |= 1 << i
    return v


def _to_8bit_gray(img, np, Image):
    """16-bit / int / float grayscale → 8-bit by scaling (never clipping) (D-06)."""
    arr = np.asarray(img)
    if img.mode.startswith("I;16"):
        a = arr.astype(np.float32) * (255.0 / 65535.0)
    elif img.mode == "I":
        mx = float(arr.max()) if arr.size else 0.0
        a = arr.astype(np.float32) if mx <= 255 else arr.astype(np.float32) * (255.0 / (65535.0 if mx <= 65535 else mx))
    else:  # "F"
        a = arr.astype(np.float32)
        lo, hi = float(a.min()), float(a.max())
        if lo >= 0.0 and hi <= 1.0:
            a = a * 255.0
        elif hi > lo:
            a = (a - lo) * (255.0 / (hi - lo))
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "L")


def run(in_path: str, out_dir: str, heif: bool = True) -> dict:
    import numpy as np
    from PIL import Image, ImageCms

    Image.MAX_IMAGE_PIXELS = None                    # we enforce our own limit from the header
    with open(in_path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Fail("image_too_large", reason="bytes")
    fmt = detect_format(data[:64])
    if fmt is None:
        raise Fail("image_unsupported")
    formats = {"jpeg": ["JPEG", "MPO"], "png": ["PNG"], "gif": ["GIF"], "webp": ["WEBP"], "bmp": ["BMP"],
               "tiff": ["TIFF"], "heic": ["HEIF"], "avif": ["AVIF", "HEIF"]}[fmt]
    if fmt in ("heic", "avif"):
        try:
            if not heif:
                raise ImportError
            import pillow_heif
            pillow_heif.register_heif_opener()
            if hasattr(pillow_heif, "register_avif_opener"):
                pillow_heif.register_avif_opener()
        except Exception:
            raise Fail("image_heic_unavailable")
    warnings: list[str] = []
    try:
        img = Image.open(io.BytesIO(data), formats=formats)
        w0, h0 = img.size                              # header only, nothing decoded yet (D-02)
    except Exception:
        raise Fail("image_incomplete")
    if w0 * h0 > MAX_PIXELS:
        raise Fail("image_too_large", reason="pixels", w=w0, h=h0)
    if min(w0, h0) < MIN_SIDE:
        raise Fail("image_too_small", w=w0, h=h0)
    if min(w0, h0) < WARN_SIDE:
        warnings.append("tiny_image")
    if max(w0, h0) / min(w0, h0) > MAX_ASPECT:
        warnings.append("extreme_aspect")
    try:
        if getattr(img, "n_frames", 1) > 1:
            warnings.append("multi_frame")
            img.seek(0)
        exif_o = 1
        try:
            exif_o = int(img.getexif().get(0x0112, 1) or 1)
        except Exception:
            exif_o = 1
        if exif_o not in ORIENT_OPS and exif_o != 1:
            exif_o = 1
        icc = img.info.get("icc_profile")
        trans = "transparency" in img.info
        img.load()
    except Fail:
        raise
    except Exception:
        raise Fail("image_incomplete")

    mode = img.mode
    if mode.startswith("I;16") or mode in ("I", "F"):
        img = _to_8bit_gray(img, np, Image).convert("RGB")
    elif mode == "1":
        img = img.convert("L").convert("RGB")
    elif mode in ("P", "PA"):
        img = img.convert("RGBA" if (trans or mode == "PA") else "RGB")
    elif mode in ("LA", "La", "RGBa"):
        img = img.convert("RGBA")
    elif mode == "L":
        img = img.convert("RGB")
    elif mode in ("RGB", "RGBA", "CMYK"):
        if icc:
            try:
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                desc = (ImageCms.getProfileDescription(src) or "").lower()
                if "srgb" not in desc or mode == "CMYK":
                    dst = ImageCms.createProfile("sRGB")
                    if mode == "RGBA":
                        rgb = ImageCms.profileToProfile(img.convert("RGB"), src, dst, outputMode="RGB")
                        rgb.putalpha(img.getchannel("A"))
                        img = rgb
                    else:
                        img = ImageCms.profileToProfile(img, src, dst, outputMode="RGB")
            except Exception:
                warnings.append("icc_failed")
        if img.mode == "CMYK":
            img = img.convert("RGB")
    else:
        img = img.convert("RGB")
    if img.mode == "RGBA":
        alpha = img.getchannel("A")
        if alpha.getextrema()[0] < 255:
            warnings.append("alpha_flattened")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=alpha)
            img = bg
        else:
            img = img.convert("RGB")
    elif img.mode != "RGB":
        img = img.convert("RGB")

    if exif_o in ORIENT_OPS:                                           # D-09: once, at ingest
        img = img.transpose(getattr(Image.Transpose, ORIENT_OPS[exif_o]))
    w, h = img.size
    if max(w, h) > LONG_SIDE:                                          # D-12
        s = LONG_SIDE / max(w, h)
        img = img.resize((max(1, round(w * s)), max(1, round(h * s))), Image.Resampling.LANCZOS)
        w, h = img.size
    img.info = {}                                                      # D-07, D-11: nothing carried over
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=JPEG_QUALITY, subsampling=0, optimize=False, progressive=False)
    with open(os.path.join(out_dir, "image.jpg"), "wb") as f:
        f.write(buf.getvalue())
    for size in THUMB_SIZES:
        t = img.copy()
        t.thumbnail((size, size), Image.Resampling.LANCZOS)
        tb = io.BytesIO()
        t.save(tb, "WEBP", quality=80, method=4)
        with open(os.path.join(out_dir, f"t{size}.webp"), "wb") as f:
            f.write(tb.getvalue())
    gray = img.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    return {"ok": True, "w": w, "h": h, "orig_w": w0, "orig_h": h0, "fmt": fmt, "exif_orientation": exif_o,
            "warnings": warnings, "phash": phash64(np.asarray(gray))}


def main(argv: list[str]) -> int:
    in_path, out_dir = argv[1], argv[2]
    heif = "--no-heif" not in argv
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (6 << 30, 6 << 30))      # a bomb cannot eat the machine
        resource.setrlimit(resource.RLIMIT_CPU, (40, 40))
    except Exception:
        pass
    try:
        res = run(in_path, out_dir, heif)
    except Fail as e:
        res = {"ok": False, "error": e.code, **e.extra}
    except MemoryError:
        res = {"ok": False, "error": "image_too_large", "reason": "memory"}
    except Exception as e:                                             # decoder surprise → "incomplete"
        res = {"ok": False, "error": "image_incomplete", "detail": type(e).__name__}
    with open(os.path.join(out_dir, "result.json"), "w") as f:
        json.dump(res, f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
