"""Generate synthetic "fruit on a table" scenes for the UI preview (no photos, no licences).

Writes web/public/mock/scene-NN.jpg and web/src/lib/api/scenes.json (GT boxes in pixels).
Run: .venv/bin/python tests/ui/make_mock_images.py
"""
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web/public/mock"
W, H = 640, 480
CLASSES = ["apple", "banana", "orange"]
BASE = {"apple": (196, 38, 46), "banana": (240, 205, 60), "orange": (243, 140, 30)}


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def background(rng, kind):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    palettes = [((120, 88, 60), (84, 58, 38)), ((196, 190, 178), (150, 144, 134)),
                ((70, 98, 112), (44, 66, 78)), ((205, 170, 130), (160, 124, 92))]
    top, bot = palettes[kind % len(palettes)]
    for y in range(H):
        d.line([(0, y), (W, y)], fill=lerp(top, bot, y / H))
    if kind % 4 == 0:  # wood grain
        for _ in range(60):
            y = rng.randint(0, H)
            d.line([(0, y), (W, y + rng.randint(-6, 6))], fill=lerp(top, bot, rng.random()), width=rng.randint(1, 3))
    if kind % 4 == 2:  # cloth check
        for x in range(0, W, 64):
            d.line([(x, 0), (x, H)], fill=lerp(top, (255, 255, 255), 0.12), width=10)
        for y in range(0, H, 64):
            d.line([(0, y), (W, y)], fill=lerp(top, (255, 255, 255), 0.12), width=10)
    return img.filter(ImageFilter.GaussianBlur(1.2))


def draw_fruit(img, cls, cx, cy, size, rng):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    base = BASE[cls]
    if cls == "banana":
        w, h = size * 1.7, size * 0.62
        box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
        sh = [box[0] + 6, box[1] + h * 0.7, box[2] + 6, box[3] + h * 0.45]
        d.ellipse(sh, fill=(0, 0, 0, 70))
        d.ellipse(box, fill=base + (255,))
        d.ellipse([box[0] + w * .1, box[1] + 3, box[2] - w * .1, box[1] + h * .45], fill=lerp(base, (255, 245, 170), .55) + (255,))
        d.ellipse([box[0] - 2, cy - 5, box[0] + 12, cy + 5], fill=(86, 62, 30, 255))
        d.ellipse([box[2] - 12, cy - 5, box[2] + 2, cy + 5], fill=(86, 62, 30, 255))
        gt = (box[0] - 2, box[1], box[2] + 2, box[3])
    else:
        r = size / 2
        gt = (cx - r, cy - r, cx + r, cy + r)
        d.ellipse([cx - r + 7, cy + r * .55, cx + r + 7, cy + r * 1.05], fill=(0, 0, 0, 70))
        d.ellipse(gt, fill=base + (255,))
        d.ellipse([cx - r * .55, cy - r * .7, cx - r * .05, cy - r * .25], fill=lerp(base, (255, 255, 255), .45) + (200,))
        if cls == "apple":
            d.line([(cx, cy - r * .85), (cx + 4, cy - r * 1.18)], fill=(80, 56, 28, 255), width=4)
            d.ellipse([cx + 4, cy - r * 1.15, cx + 26, cy - r * 1.0], fill=(70, 140, 60, 255))
        else:
            for _ in range(26):
                a, rr = rng.random() * math.tau, rng.random() * r * .85
                px, py = cx + math.cos(a) * rr, cy + math.sin(a) * rr
                d.point((px, py), fill=lerp(base, (150, 70, 0), .5) + (255,))
    img.paste(layer.filter(ImageFilter.GaussianBlur(.6)), (0, 0), layer.filter(ImageFilter.GaussianBlur(.6)))
    x1, y1, x2, y2 = (max(0, gt[0]), max(0, gt[1]), min(W, gt[2]), min(H, gt[3]))
    return [round(x1), round(y1), round(x2), round(y2), CLASSES.index(cls)]


def scene(i):
    rng = random.Random(4400 + i)
    img = background(rng, i)
    boxes, placed = [], []
    for _ in range(rng.randint(4, 8)):
        cls = rng.choice(CLASSES)
        size = rng.randint(70, 118)
        for _try in range(40):
            cx, cy = rng.randint(90, W - 90), rng.randint(100, H - 70)
            if all(math.hypot(cx - px, cy - py) > (size + ps) * .62 for px, py, ps in placed):
                placed.append((cx, cy, size))
                boxes.append(draw_fruit(img, cls, cx, cy, size, rng))
                break
    img = img.filter(ImageFilter.GaussianBlur(.4))
    return img, boxes


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"classes": CLASSES, "w": W, "h": H, "scenes": []}
    for i in range(12):
        img, boxes = scene(i)
        name = f"scene-{i:02d}.jpg"
        img.save(OUT / name, quality=78, optimize=True)
        meta["scenes"].append({"file": name, "boxes": boxes})
    (ROOT / "web/src/lib/api/scenes.json").write_text(json.dumps(meta))
    print("wrote", len(meta["scenes"]), "scenes")


if __name__ == "__main__":
    main()
