"""Shared parts of the site-check tools: browser engine, page probe, problem list, environment passwords.

Why this exists: the normal UI tests run in Chromium only, on 127.0.0.1 (browsers call that a "secure context"), and on the
rich demo data. The school opens http://<LAN-IP>:8090 in whatever browser a PC has, on plain HTTP, and the first thing a
teacher sees is an empty hub. These tools look at the whole site the way that school does. They never commit or print a
password: sign-ins come from environment variables.

  CHUB_SITECHECK_TEACHER_PW   password of the demo teacher (msrivera)
  CHUB_SITECHECK_PW           password of every other demo account
  CHUB_SITECHECK_TV           TV path with its key, e.g. /tv/fruit-2026?k=...   (optional)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ("chromium", "firefox", "webkit")
KEYS = set(json.loads((ROOT / "static/texts/en.json").read_text())) | set(json.loads((ROOT / "static/texts/en.teacher.json").read_text()))
SKIP_KEYS = {"app.name"}
LOOPBACK = re.compile(r"^https?://(127\.\d+\.\d+\.\d+|localhost|\[::1\])([:/]|$)")


def env(name: str) -> str:
    v = os.environ.get(name, "")
    if not v:
        sys.exit(f"set {name} (see tests/sitecheck/README.md)")
    return v


def base_args(desc: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=desc)
    ap.add_argument("--base", required=True, help="hub URL on a NON-loopback address, e.g. http://172.17.0.1:8097")
    ap.add_argument("--engine", choices=ENGINES, default="chromium")
    ap.add_argument("--out", required=True, help="folder for results and screenshots")
    return ap


def check_base(base: str) -> str:
    base = base.rstrip("/")
    if LOOPBACK.match(base):
        sys.exit("refusing a loopback address: browsers treat it as a secure context and hide the plain-HTTP bugs "
                 "(use the machine's LAN or docker address, e.g. http://172.17.0.1:8097)")
    return base


def launch(pw, engine: str):
    return getattr(pw, engine).launch()


def assert_insecure(page, base: str) -> None:
    """The run is only worth something when the page really is a plain-HTTP, not-secure origin."""
    page.goto(base + "/signin", wait_until="networkidle")
    secure = page.evaluate("isSecureContext")
    assert secure is False, f"{base} is a secure context: the plain-HTTP checks would prove nothing"


# What the page looks like to a person: text, skeletons, sideways overflow, missing icons.
JS_PROBE = """() => {
  const se = document.scrollingElement;
  const text = document.body.innerText || '';
  const sk = [...document.querySelectorAll('.sk')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).length;
  const wide = [];
  if (se.scrollWidth > se.clientWidth + 1) {
    for (const el of document.querySelectorAll('body *')) {
      const r = el.getBoundingClientRect();
      if (r.right > se.clientWidth + 1 && r.width > 0 && getComputedStyle(el).position !== 'fixed') {
        let p = el.parentElement, clipped = false;
        while (p) { const o = getComputedStyle(p).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden') { clipped = true; break; } p = p.parentElement; }
        if (!clipped) wide.push((el.className && el.className.baseVal === undefined ? el.tagName + '.' + String(el.className).split(' ').slice(0,2).join('.') : el.tagName) + ' ' + Math.round(r.right));
        if (wide.length > 4) break;
      }
    }
  }
  const icons = [...new Set([...document.querySelectorAll('[data-missing-icon]')].map(e => e.getAttribute('data-missing-icon')))];
  const links = [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => /\\/c\\/\\/|\\/c\\/(undefined|null)\\b/.test(h));
  // text a person reads: without code-like spots (audit action codes, repo names ...) that show a code on purpose
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const parts = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!n.parentElement || n.parentElement.closest('code, pre, kbd, .t-mono, .mono, script, style')) continue;
    parts.push(n.nodeValue);
  }
  const keytext = parts.join('\\n');
  const h = document.querySelector('h1, h2, .title, header h1');
  return { keytext, icons, sw: se.scrollWidth, cw: se.clientWidth, text, sk, wide, links, h: h ? h.innerText.slice(0, 80) : '', url: location.pathname + location.search };
}"""

# Firefox cannot use the bundled bitmap (CBDT) Noto Color Emoji as a web font and says so in the console; the emoji then come
# from the computer's own emoji font (Segoe UI Emoji on Windows), so only the message is ignored.
EMOJI_FONT_NOISE = re.compile(r"downloadable font.*Noto Color Emoji")
BAD_TEXT = re.compile(r"\bundefined\b|\bNaN\b|\[object Object\]|\bInvalid Date\b|\{[a-z_]{1,20}\}")
KEY_RE = re.compile(r"\b[a-z][a-z0-9_]*(?:\.[a-z0-9_]+){1,4}\b")


def nav_noise(msg: str) -> bool:
    """WebKit (Playwright) reports EVERY fetch that a navigation cancels as a page error "<url> due to access control checks.",
    even when the page catches it (checked with a bare page: try { await fetch(...) } catch {}; Firefox and Chromium stay
    silent). The app cannot handle it, so it is not counted."""
    return msg.rstrip().endswith("due to access control checks.")


class Watch:
    """Collects JS errors, console errors and HTTP >= 400 answers of one page between two visits."""

    def __init__(self, page, base: str, min_status: int = 400):
        self.errs: list[str] = []
        self.cons: list[str] = []
        self.bad: list[str] = []
        self.base, self.min_status = base, min_status
        self.attach(page)

    def attach(self, page) -> None:
        page.on("pageerror", lambda e: None if nav_noise(str(e)) else self.errs.append(str(e)[:300]))
        page.on("console", lambda m: self.cons.append(m.text[:200]) if m.type == "error" else None)
        page.on("response", lambda r: self.bad.append(f"{r.status} {r.request.method} {r.url.replace(self.base, '')[:120]}")
                if r.status >= self.min_status else None)

    def clear(self) -> None:
        self.errs.clear(); self.cons.clear(); self.bad.clear()


def problems_of(info: dict, w: Watch, expect_status: set[int] = frozenset()) -> list[str]:
    """Turn a probe result plus the collected errors into a list of human-readable problems."""
    probs = [f"pageerror: {x}" for x in w.errs]
    probs += [f"console: {x}" for x in w.cons if "Failed to load resource" not in x and not EMOJI_FONT_NOISE.search(x)]
    probs += [f"http {x}" for x in w.bad if int(x.split()[0]) not in expect_status]
    if info["sw"] > info["cw"] + 1:
        probs.append(f"sideways scroll {info['sw']}>{info['cw']} {info['wide']}")
    if info.get("icons"):
        probs.append(f"missing icons {info['icons']}")
    if info.get("links"):
        probs.append(f"broken challenge links {info['links'][:3]}")
    if info["sk"]:
        probs.append(f"{info['sk']} skeletons still visible")
    for m in BAD_TEXT.finditer(info["text"]):
        ctx = info["text"][max(0, m.start() - 40): m.end() + 20].replace("\n", " ")
        probs.append(f"bad text '{m.group(0)}' in ...{ctx}...")
        break
    for m in KEY_RE.finditer(info.get("keytext", info["text"])):
        if m.group(0) in KEYS and m.group(0) not in SKIP_KEYS:
            probs.append(f"raw key '{m.group(0)}'")
            break
    if "Page not found" in info["text"]:
        probs.append("NOT-FOUND view")
    return probs


def visit(page, base: str, path: str, w: Watch, settle_ms: int = 500) -> dict:
    """Open one path, wait for it to settle, probe it. Returns the probe info (with 'problems' added)."""
    w.clear()
    try:
        page.goto(base + path, wait_until="networkidle", timeout=25000)
    except Exception as e:  # noqa: BLE001
        w.errs.append(f"goto: {e}"[:200])
    try:
        page.wait_for_timeout(settle_ms)
        info = page.evaluate(JS_PROBE)
    except Exception as e:  # noqa: BLE001
        info = {"sw": 0, "cw": 0, "text": "", "sk": 0, "wide": [], "links": [], "h": "", "url": "?"}
        w.errs.append(f"probe: {e}"[:200])
    info["problems"] = problems_of(info, w)
    if "/evals/" in path:                                      # "Eval #n is not available" is a friendly page on a 404 answer
        info["problems"] = [x for x in info["problems"] if not (x.startswith("http 404") and "/evals/" in x)]
    return info


def login(ctx, base: str, who: str, pwd: str):
    return ctx.request.post(base + "/api/login", data={"username": who, "password": pwd}, headers={"X-CHUB": "1"})


def fname(who: str, path: str, w: int) -> str:
    return f"{who}__{re.sub(r'[^a-zA-Z0-9]+', '_', path).strip('_') or 'root'}__{w}.png"


STAFF_PATHS = ("/control", "/data", "/groups", "/admin", "/validate", "/images", "/challenges/new")


def expected_refusal(role: str, path: str, known_slugs=None, draft_slugs=()) -> bool:
    """True when "Page not found" is the RIGHT answer: a student/validator opening a teacher page, a validator opening
    Control, a signed-out visitor opening a challenge, or a challenge that does not exist, a draft challenge for anybody but the teacher (hidden: 404 like S-05)."""
    p = path.split("?")[0]
    m = re.match(r"^/c/([^/]+)(/.*)?$", p)
    if m and known_slugs is not None and m.group(1) not in known_slugs:
        return True
    if m and m.group(1) in draft_slugs and role != "teacher":
        return True
    rest = m.group(2) or "" if m else p
    if p == "/nope":
        return True
    if role == "anon" and p.startswith("/tv/") and ("k=" not in path or "k=wrong" in path):
        return True                                                        # a TV link without its key is refused (401/404)
    if role == "anon":
        return p not in ("/", "/signin", "/signup", "/setup", "/pending") and not p.startswith("/tv/")
    if role == "teacher":
        return False
    if role == "pending":
        return p not in ("/", "/pending", "/settings/gogs")
    staff = [x for x in STAFF_PATHS if x != "/validate"] if role == "validator" else list(STAFF_PATHS)
    return any(rest == x or rest.startswith(x + "/") for x in staff) or p == "/challenges/new" or p.startswith("/images")
