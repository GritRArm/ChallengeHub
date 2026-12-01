"""Theme check: every theme has the full token set, valid theme.json, bundled fonts, WCAG AA contrast for text and
status pairs (for the default accent and every accent variant), and only cheap (transform/opacity) animations.

Run: python3 tests/ui/theme_check.py   (exit code 1 on any failure; colour-blind simulation prints advisory lines)
Pure standard library on purpose, so it runs anywhere.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THEMES = ROOT / "static/themes"
FONTS = ROOT / "static/fonts"

TOKENS = """
--s0 --s1 --s2 --s3 --t1 --t2 --t3 --border --border-strong
--accent-1 --accent-2 --accent-3 --accent-4 --accent-5 --accent-ink --accent
--ok --top --fault --grey --wait --ok-bg --top-bg --fault-bg --grey-bg --wait-bg --lat-1 --lat-2 --glow-top
--glass --glass-strong --radius-sm --radius-md --radius-lg --radius-pill --blur --shadow-1 --shadow-2
--font-ui --font-heading --font-mono --font-numbers --num-feat --head-weight --head-tracking
--text-s --text-m --text-l --border-w --bg-image --bg-type
""".split()
STATUS = ["--ok", "--top", "--fault", "--grey", "--wait"]
JSON_KEYS = ["id", "name", "description", "mode", "preview", "fonts", "background", "accents", "default_accent"]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(rgb):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = lum(hex_rgb(a)), lum(hex_rgb(b))
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def block_vars(css, selector_re):
    """Collect custom properties from every rule whose selector matches."""
    out = {}
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(selector_re, m.group(1)):
            for k, v in re.findall(r"(--[\w-]+|color-scheme)\s*:\s*([^;]+);?", m.group(2)):
                out[k] = v.strip()
    return out


def resolve(tokens, name):
    v = tokens.get(name, "")
    m = re.fullmatch(r"var\((--[\w-]+)\)", v)
    return resolve(tokens, m.group(1)) if m else v


# Machado et al. 2009 (severity 1.0) matrices on linear RGB.
CB = {
    "deuteranopia": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    "protanopia": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
}


def to_lab(rgb, m=None):
    lin = [((c / 255) / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4) for c in rgb]
    if m:
        lin = [max(0, min(1, sum(m[i][j] * lin[j] for j in range(3)))) for i in range(3)]
    r, g, b = lin
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def check_theme(d, errors, advice):
    tid = d.name
    css_path, json_path = d / "theme.css", d / "theme.json"
    if not css_path.exists() or not json_path.exists():
        errors.append(f"{tid}: theme.css or theme.json missing")
        return
    css, meta = css_path.read_text(), json.loads(json_path.read_text())
    for k in JSON_KEYS:
        if k not in meta:
            errors.append(f"{tid}: theme.json missing '{k}'")
    if meta.get("id") != tid:
        errors.append(f"{tid}: theme.json id mismatch")
    base = block_vars(css, rf'data-theme="{tid}"\]\)\s*$|data-theme="{tid}"\]\)\s*$')
    # Base rule: selector is :is(:root[data-theme="x"],[data-theme-scope="x"]) with no accent attribute.
    base = {}
    variants = {}
    for m in re.finditer(r"(:is\(:root\[data-theme=\"%s\"\],\[data-theme-scope=\"%s\"\]\))(\[data-accent=\"([\w-]+)\"\])?\{([^{}]*)\}" % (tid, tid), css):
        vars_ = dict(re.findall(r"(--[\w-]+|color-scheme)\s*:\s*([^;]+?)\s*(?:;|$)", m.group(4)))
        if m.group(3):
            variants[m.group(3)] = vars_
        else:
            base.update(vars_)
    for t in TOKENS:
        if t not in base:
            errors.append(f"{tid}: token {t} missing")
    if errors and any(e.startswith(f"{tid}: token") for e in errors):
        return
    # fonts: declared once in static/fonts/fonts.css, never in a theme; the first family of each variable must be declared there
    if "@font-face" in css:
        errors.append(f"{tid}: @font-face must live in static/fonts/fonts.css, not in theme.css")
    for var in ("--font-ui", "--font-heading", "--font-numbers"):
        first = re.match(r'\s*"([^"]+)"|\s*([\w-]+)', base[var])
        fam = first.group(1) or first.group(2) if first else ""
        if fam not in DECLARED_FAMILIES and fam not in GENERIC:
            errors.append(f"{tid}: {var} starts with '{fam}', not declared in fonts.css")
    for var in ("--text-s", "--text-m", "--text-l"):
        if not re.fullmatch(r"\d+(\.\d+)?px", base[var].strip()):
            errors.append(f"{tid}: {var} must be a px value (got {base[var]})")
    if "@import" in css or "http://" in css or "https://" in css:
        errors.append(f"{tid}: external URL or @import in theme.css (offline rule)")
    # animations: keyframes must only touch transform/opacity
    for name, body in re.findall(r"@keyframes\s+([\w-]+)\s*\{(.*?\})\s*\}", css, re.S):
        props = set(re.findall(r"([\w-]+)\s*:", body))
        bad = props - {"transform", "opacity"}
        if bad:
            errors.append(f"{tid}: keyframes {name} animate {sorted(bad)} (only transform/opacity allowed)")
    if meta.get("accents") and meta["default_accent"] not in [a["id"] for a in meta["accents"]]:
        errors.append(f"{tid}: default_accent not in accents")
    n_acc = len(meta.get("accents", []))
    if not 3 <= n_acc <= 5:
        errors.append(f"{tid}: {n_acc} accent variants (need 3-5)")
    for a in meta.get("accents", [])[1:]:
        if a["id"] not in variants:
            errors.append(f"{tid}: accent {a['id']} has no CSS rule")

    surfaces = {k: resolve(base, k) for k in ("--s0", "--s1", "--s2", "--s3")}
    for k, v in surfaces.items():
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
            errors.append(f"{tid}: {k} must be a 6-digit hex (got {v})")
            return

    def need(fg, bg, min_ratio, label):
        r = ratio(fg, bg)
        if r < min_ratio:
            errors.append(f"{tid}: {label} contrast {r:.2f} < {min_ratio} ({fg} on {bg})")

    for t in ("--t1", "--t2", "--t3"):
        for s in ("--s0", "--s1", "--s2", "--s3"):
            need(resolve(base, t), surfaces[s], 4.5, f"{t} on {s}")
    for t in STATUS:
        for s in ("--s0", "--s1", "--s2"):
            need(resolve(base, t), surfaces[s], 4.5, f"status {t} on {s}")
    for t in ("--lat-1", "--lat-2"):
        need(resolve(base, t), surfaces["--s1"], 3.0, f"{t} on --s1 (graphic)")
    for aid, extra in [("default", {})] + list(variants.items()):
        v = {**base, **extra}
        a3, a5, ink = resolve(v, "--accent-3"), resolve(v, "--accent-5"), resolve(v, "--accent-ink")
        need(ink, a3, 4.5, f"accent[{aid}] ink on fill")
        for s in ("--s0", "--s1", "--s2"):
            need(a5, surfaces[s], 4.5, f"accent[{aid}] text on {s}")
        need(a3, surfaces["--s1"], 3.0, f"accent[{aid}] fill on --s1 (graphic)")
    # Status must stay distinguishable without colour alone: advisory colour-blind simulation (deltaE76 >= 15).
    for name, m in CB.items():
        labs = {t: to_lab(hex_rgb(resolve(base, t)), m) for t in STATUS}
        for i, a in enumerate(STATUS):
            for b in STATUS[i + 1:]:
                de = sum((x - y) ** 2 for x, y in zip(labs[a], labs[b])) ** 0.5
                if de < 15:
                    advice.append(f"{tid}: {a} vs {b} close under {name} (dE {de:.0f}); UI also uses icons and line styles")


GENERIC = {"system-ui", "ui-monospace", "sans-serif", "serif", "monospace"}
DECLARED_FAMILIES: set = set()


def check_fonts_css(errors):
    css = (FONTS / "fonts.css").read_text()
    DECLARED_FAMILIES.update(re.findall(r'font-family:\s*"([^"]+)"', css))
    for f in re.findall(r'url\("/static/fonts/([^"]+)"\)', css):
        if not (FONTS / f).exists():
            errors.append(f"fonts.css: file {f} missing")


def main():
    errors, advice = [], []
    check_fonts_css(errors)
    index = json.loads((THEMES / "index.json").read_text())
    dirs = sorted(p for p in THEMES.iterdir() if p.is_dir())
    if sorted(index["themes"]) != [d.name for d in dirs]:
        errors.append("themes/index.json does not match theme folders")
    if len(dirs) != 9:
        errors.append(f"expected 9 themes, found {len(dirs)}")
    for d in dirs:
        check_theme(d, errors, advice)
    for a in sorted(set(advice)):
        print("note:", a)
    if errors:
        print("\n".join("FAIL " + e for e in errors))
        sys.exit(1)
    print(f"theme check OK: {len(dirs)} themes, {len(TOKENS)} tokens each, AA contrast for text, status and accents")


if __name__ == "__main__":
    main()
