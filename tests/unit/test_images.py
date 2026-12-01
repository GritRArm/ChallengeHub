"""Image normalization (D-01…D-14): decoding happens in a helper process, the stored form is fixed."""
from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image, ImageCms

from hub import images
from hub.images import ImageError, normalize


def enc(img: Image.Image, fmt: str = "PNG", **kw) -> bytes:
    b = io.BytesIO()
    img.save(b, fmt, **kw)
    return b.getvalue()


def gradient(w=400, h=300) -> Image.Image:
    a = np.add.outer(np.arange(h), np.arange(w)) % 256
    return Image.fromarray(np.stack([a, (a * 3) % 256, 255 - a], -1).astype("uint8"), "RGB")


def quad(w=96, h=64) -> Image.Image:
    """Four solid quadrants (red, green / blue, yellow): easy to test rotations on, JPEG-safe."""
    im = Image.new("RGB", (w, h))
    for (x, y), c in (((0, 0), (255, 0, 0)), ((w // 2, 0), (0, 255, 0)), ((0, h // 2), (0, 0, 255)), ((w // 2, h // 2), (255, 255, 0))):
        im.paste(c, (x, y, x + w // 2, y + h // 2))
    return im


def near(px, want, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(px, want))


def out_img(n) -> Image.Image:
    return Image.open(io.BytesIO(n.jpeg))


# ---------------------------------------------------------------------------------------------- D-01
def test_D01_format_from_magic_bytes_not_extension():
    n = normalize(enc(gradient(), "PNG"))          # a PNG called ".jpg" by the user is fine: bytes decide
    assert n.fmt == "png" and n.w == 400


def test_D01_garbage_is_unsupported():
    with pytest.raises(ImageError) as e:
        normalize(b"hello, I am not an image" * 10)
    assert e.value.code == "image_unsupported"


def test_D01_truncated_jpeg_is_incomplete():
    data = enc(gradient(800, 600), "JPEG", quality=90)
    with pytest.raises(ImageError) as e:
        normalize(data[: len(data) // 2])
    assert e.value.code == "image_incomplete"


def test_D01_helper_timeout_kills_the_worker():
    with pytest.raises(ImageError) as e:
        normalize(enc(gradient()), timeout=0.001)
    assert e.value.code == "image_timeout"


# ---------------------------------------------------------------------------------------------- D-02
def test_D02_over_40mb_refused_before_decode():
    with pytest.raises(ImageError) as e:
        normalize(b"\xff\xd8\xff" + b"0" * (41 * 1024 * 1024))
    assert e.value.code == "image_too_large"


def test_D02_over_100_megapixels_refused_from_header():
    big = enc(Image.new("1", (10001, 10001)), "PNG")      # 100.02 MP, a few hundred KB on disk
    assert len(big) < 5_000_000
    with pytest.raises(ImageError) as e:
        normalize(big)
    assert e.value.code == "image_too_large"


# ---------------------------------------------------------------------------------------------- D-03
def test_D03_tiny_refused_and_small_warned():
    with pytest.raises(ImageError) as e:
        normalize(enc(Image.new("RGB", (31, 200))))
    assert e.value.code == "image_too_small"
    n = normalize(enc(Image.new("RGB", (40, 200), (9, 9, 9))))
    assert "tiny_image" in n.warnings


def test_D03_extreme_aspect_warned():
    n = normalize(enc(Image.new("RGB", (800, 90), (9, 9, 9))))
    assert n.warnings == ["extreme_aspect"]
    assert normalize(enc(Image.new("RGB", (800, 100), (9, 9, 9)))).warnings == []     # exactly 8:1 is fine


# ---------------------------------------------------------------------------------------------- D-04
def test_D04_heic_and_avif_decode():
    pillow_heif = pytest.importorskip("pillow_heif")
    pillow_heif.register_heif_opener()
    for fmt, name in (("HEIF", "heic"), ("AVIF", "avif")):
        try:
            data = enc(quad(), fmt, quality=90)
        except Exception:
            pytest.skip(f"no {fmt} encoder")
        n = normalize(data)
        assert n.fmt == name and (n.w, n.h) == (96, 64)
        assert near(out_img(n).getpixel((10, 10)), (255, 0, 0))


def test_D04_without_heif_says_save_as_jpeg():
    pillow_heif = pytest.importorskip("pillow_heif")
    pillow_heif.register_heif_opener()
    data = enc(quad(), "HEIF")
    with pytest.raises(ImageError) as e:
        normalize(data, heif=False)
    assert e.value.code == "image_heic_unavailable"


# ---------------------------------------------------------------------------------------------- D-05
def test_D05_animated_uses_first_frame_with_warning():
    frames = [Image.new("RGB", (64, 64), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
    gif = enc(frames[0], "GIF", save_all=True, append_images=frames[1:], duration=50, loop=0)
    n = normalize(gif)
    assert "multi_frame" in n.warnings
    assert near(out_img(n).getpixel((30, 30)), (255, 0, 0))


# ---------------------------------------------------------------------------------------------- D-06
def test_D06_sixteen_bit_is_scaled_not_clipped():
    a = np.tile(np.linspace(0, 65535, 128).astype("uint16"), (64, 1))
    n = normalize(enc(Image.fromarray(a), "PNG"))          # mode I;16
    o = np.asarray(out_img(n))[:, :, 0].astype(int)
    assert o[:, 0].max() <= 3 and o[:, -1].min() >= 252             # black stays black, white stays white
    assert 110 <= o[0, 64] <= 146                                   # the middle stays in the middle (clipping would give 255)
    assert np.all(np.diff(o[0]) >= -2)                              # monotonic ramp


def test_D06_gray_and_palette_become_rgb():
    g = normalize(enc(Image.new("L", (64, 64), 100)))
    assert out_img(g).mode == "RGB" and near(out_img(g).getpixel((5, 5)), (100, 100, 100), 3)
    p = Image.new("P", (64, 64), 1)
    p.putpalette([0, 0, 0, 200, 10, 10] + [0] * 762)
    n = normalize(enc(p, "PNG"))
    assert near(out_img(n).getpixel((5, 5)), (200, 10, 10), 6)


# ---------------------------------------------------------------------------------------------- D-07
def test_D07_cmyk_converted_to_rgb():
    n = normalize(enc(Image.new("CMYK", (64, 64), (0, 255, 255, 0)), "JPEG"))   # CMYK red-ish
    px = out_img(n).getpixel((10, 10))
    assert out_img(n).mode == "RGB" and px[0] > 150 and px[1] < 100


def test_D07_icc_profile_is_stripped():
    prof = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    data = enc(gradient(), "JPEG", icc_profile=prof)
    assert b"ICC_PROFILE" in data
    n = normalize(data)
    assert b"ICC_PROFILE" not in n.jpeg and "icc_profile" not in out_img(n).info


def test_D07_srgb_profile_recognised_and_pixels_kept():
    """An sRGB profile is recognised and leaves the pixels alone (no needless re-rounding)."""
    lin = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    desc = ImageCms.getProfileDescription(lin)
    assert "srgb" in desc.lower()                       # the built-in one is recognised and left alone
    flat = enc(Image.new("RGB", (64, 64), (120, 60, 30)), "PNG", icc_profile=lin.tobytes())
    px = out_img(normalize(flat)).getpixel((5, 5))
    assert near(px, (120, 60, 30), 4)


# ---------------------------------------------------------------------------------------------- D-08
def test_D08_alpha_flattened_on_white_with_warning():
    im = Image.new("RGBA", (64, 64), (255, 0, 0, 255))
    im.paste((0, 0, 0, 0), (32, 0, 64, 64))
    n = normalize(enc(im))
    assert "alpha_flattened" in n.warnings
    assert near(out_img(n).getpixel((50, 30)), (255, 255, 255), 4)
    assert near(out_img(n).getpixel((10, 30)), (255, 0, 0), 12)


def test_D08_opaque_alpha_channel_needs_no_warning():
    assert normalize(enc(Image.new("RGBA", (64, 64), (1, 2, 3, 255)))).warnings == []


# ---------------------------------------------------------------------------------------------- D-09
INVERSE = {1: None, 2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
           5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_90, 7: Image.Transpose.TRANSVERSE, 8: Image.Transpose.ROTATE_270}


@pytest.mark.parametrize("orientation", range(1, 9))
def test_D09_exif_orientation_is_applied_once(orientation):
    base = quad()
    raw = base if INVERSE[orientation] is None else base.transpose(INVERSE[orientation])
    ex = Image.Exif()
    ex[0x0112] = orientation
    n = normalize(enc(raw, "JPEG", quality=95, exif=ex.tobytes()))
    assert n.exif_orientation == orientation
    assert (n.w, n.h) == (96, 64)
    o = out_img(n)
    for (x, y), want in (((10, 10), (255, 0, 0)), ((80, 10), (0, 255, 0)), ((10, 54), (0, 0, 255)), ((80, 54), (255, 255, 0))):
        assert near(o.getpixel((x, y)), want), (orientation, x, y)
    assert not out_img(n).getexif().get(0x0112)                      # the tag is gone: never transposed twice


# ---------------------------------------------------------------------------------------------- D-11
def test_D11_gps_and_all_metadata_removed():
    ex = Image.Exif()
    ex[0x010F] = "SecretCam"
    ex[0x8825] = {1: "N", 2: (35.0, 41.0, 1.0), 3: "E", 4: (139.0, 41.0, 1.0)}      # GPS IFD
    data = enc(gradient(), "JPEG", exif=ex.tobytes())
    assert b"SecretCam" in data
    n = normalize(data)
    assert b"SecretCam" not in n.jpeg and b"Exif" not in n.jpeg and b"http://ns.adobe.com" not in n.jpeg
    assert len(out_img(n).getexif()) == 0


# ---------------------------------------------------------------------------------------------- D-12
def test_D12_stored_format_and_hashes():
    src = enc(gradient(4000, 3000), "PNG")
    n = normalize(src)
    assert (n.w, n.h) == (1920, 1440) and n.fmt == "png"
    assert n.jpeg[:3] == b"\xff\xd8\xff" and out_img(n).format == "JPEG" and out_img(n).mode == "RGB"
    assert out_img(n).quantization[0][0] <= 2                         # quality 95 table
    assert n.sha == images.sha256(n.jpeg) and n.orig_sha == images.sha256(src) and n.sha != n.orig_sha
    for t, size in ((n.thumb_s, 320), (n.thumb_m, 640)):
        im = Image.open(io.BytesIO(t))
        assert im.format == "WEBP" and max(im.size) == size


def test_D12_small_image_not_upscaled_and_thumbs_not_enlarged():
    n = normalize(enc(gradient(200, 150)))
    assert (n.w, n.h) == (200, 150)
    assert Image.open(io.BytesIO(n.thumb_m)).size == (200, 150)


def test_D12_golden_hash_output_is_stable():
    """If this fails, normalization changed: every stored image's identity would change. Do not "fix" the constant
    without a migration plan (D-12: never re-normalized later)."""
    n = normalize(enc(gradient(), "PNG"))
    assert n.sha == GOLDEN_SHA
    assert hex(n.phash) == GOLDEN_PHASH
    assert normalize(enc(gradient(), "PNG")).sha == n.sha            # deterministic


GOLDEN_SHA = "f94835fbeaa8e7e796557d062217c4e20481bd0f0ba8761591dbf99bd38532b4"
GOLDEN_PHASH = "0x55d91f7a70a773"


# ---------------------------------------------------------------------------------------------- D-14
def test_D14_phash_close_for_edits_far_for_different_images():
    rng = np.random.default_rng(1)
    a = Image.fromarray(rng.integers(0, 255, (240, 320, 3), dtype="uint8")).resize((640, 480), Image.Resampling.BICUBIC)
    a = a.filter(__import__("PIL.ImageFilter", fromlist=["x"]).GaussianBlur(6))
    edited = a.resize((320, 240))
    bright = Image.eval(a, lambda v: min(255, v + 12))
    b = Image.fromarray(np.random.default_rng(2).integers(0, 255, (480, 640, 3), dtype="uint8")).filter(
        __import__("PIL.ImageFilter", fromlist=["x"]).GaussianBlur(6))
    pa, pe, pb, pbr = (normalize(enc(x)).phash for x in (a, edited, b, bright))
    assert images.distance(pa, pe) <= 8 and images.distance(pa, pbr) <= 8
    assert images.distance(pa, pb) > 8
    assert images.distance(images.to_signed(pa), pe) == images.distance(pa, pe)         # signed or unsigned
    assert images.to_unsigned(images.to_signed(pa)) == pa


def test_D14_clusters_are_transitive():
    items = [(1, 0), (2, 0b111), (3, 0b111111), (4, (1 << 64) - 1)]       # 1-2 distance 3, 2-3 distance 3, 1-3 distance 6
    groups = images.clusters(items, threshold=3)
    assert sorted(groups) == [[1, 2, 3], [4]]
