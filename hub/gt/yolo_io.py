"""YOLO label parsing, zip import (two phases) and export (D-15…D-32, V-03).

Import is `analyze` then `commit`:
  * `analyze_zip(path, classes)` reads the zip *by index* (entry names are only labels, never file paths),
    refuses bombs / encrypted / corrupt zips for the whole import, and returns a report with a proposed class
    mapping. Nothing is stored.
  * `start_import(...)` stores the report in `gt_imports` (idempotent by the zip's sha256, D-30) and `commit(...)`
    ingests the images and labels. Each image is its own transaction, so a restart simply runs commit again and
    the images already ingested are skipped.
Export streams a YOLO zip with `data.yaml` in the challenge's class order (D-32).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import zipfile
import zlib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from .. import audit, clock, db, images
from ..blobs import BlobStore
from ..webutil import ApiError
from . import boxes as bx
from . import store

log = logging.getLogger("chub.gt.import")

MAX_ENTRIES = 50_000                  # D-17
MAX_TOTAL = 4 << 30                   # D-17
MAX_RATIO = 100                       # D-17
RATIO_MIN_SIZE = 1024                 # tiny members can have silly ratios; bombs are big
MAX_LABEL_BYTES = 2 << 20
MAX_IMAGE_BYTES = images.MAX_BYTES
IMAGE_EXT = {".jpg", ".jpeg", ".jpe", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff", ".heic", ".heif", ".avif"}
YAML_NAMES = {"data.yaml", "data.yml", "dataset.yaml", "dataset.yml"}
CLASS_FILES = {"classes.txt", "obj.names", "names.txt", "classes.names"}
JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}
SUBSETS = {"train": "train", "training": "train", "val": "val", "valid": "val", "validation": "val", "test": "test"}
LIST_CAP = 100


class ZipRefused(ApiError):
    """The whole import stops and nothing is committed (D-17)."""

    def __init__(self, code: str, **extra):
        super().__init__(code, 422, **extra)


# ------------------------------------------------------------------------------------------------ label lines
@dataclass
class LabelParse:
    boxes: list = field(default_factory=list)       # (class_id, x1, y1, x2, y2) normalized
    problems: list = field(default_factory=list)    # {"line", "code", "dropped": True}
    warnings: list = field(default_factory=list)    # {"line", "code"}
    lines: int = 0

    @property
    def needs_review(self) -> bool:
        return any(p.get("dropped") for p in self.problems)

    @property
    def empty(self) -> bool:
        return self.lines == 0


_INT = re.compile(r"[+-]?\d+")
_FLOAT = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")
CLIP_TOL = 0.01                                    # D-26


def decode_label_bytes(b: bytes) -> str:
    """BOM and CRLF are accepted (D-28); odd encodings fall back to latin-1 (digits are ASCII anyway)."""
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def _number(tok: str) -> tuple[float | None, str | None]:
    if not _FLOAT.fullmatch(tok):
        low = tok.lower().lstrip("+-")
        return None, ("non_finite" if low in ("nan", "inf", "infinity") else "bad_number")
    try:
        v = float(tok)
    except (ValueError, OverflowError):
        return None, "bad_number"
    if not math.isfinite(v):
        return None, "non_finite"
    return v, None


def parse_label_text(text: str, *, valid_ids: set[int] | None = None, size: tuple[int, int] | None = None) -> LabelParse:
    """Parse one YOLO label file (D-22…D-28). `valid_ids` = class ids that exist in the source dataset (None = any
    non-negative id); `size` = (w, h) of the stored image for the "< 2 px" rule (D-27). Bad lines are dropped and
    reported with their line numbers; a drop makes the image "needs review" (D-23)."""
    out = LabelParse()
    if text.startswith("﻿"):
        text = text[1:]
    seen_warn: set[tuple] = set()

    def warn(ln: int, code: str):
        if (ln, code) not in seen_warn:
            seen_warn.add((ln, code))
            out.warnings.append({"line": ln, "code": code})

    for ln, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s:
            continue
        out.lines += 1
        t = s.split()

        def drop(code: str):
            out.problems.append({"line": ln, "code": code, "dropped": True})
        n = len(t)
        if n == 5:
            kind = "box"
        elif n == 6:
            kind = "box"
            warn(ln, "confidence_dropped")                                   # D-25
        elif n >= 7 and n % 2 == 1:
            kind = "seg"
        else:
            drop("bad_columns")
            continue
        if not _INT.fullmatch(t[0]):
            drop("bad_class")
            continue
        cls = int(t[0])
        if cls < 0 or (valid_ids is not None and cls not in valid_ids):
            drop("bad_class")                                                # D-23
            continue
        vals, err = [], None
        for tok in t[1:5] if kind == "box" else t[1:]:
            v, e = _number(tok)
            if e:
                err = e
                break
            if v < 0 or v > 1:
                if -CLIP_TOL <= v < 0 or 1 < v <= 1 + CLIP_TOL:
                    warn(ln, "value_clipped")
                    v = min(1.0, max(0.0, v))
                else:
                    err = "out_of_range"                                     # D-26
                    break
            vals.append(v)
        if err:
            drop(err)
            continue
        if kind == "box":
            cx, cy, w, h = vals
            x1, y1, x2, y2 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
        else:
            xs, ys = vals[0::2], vals[1::2]
            x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
            warn(ln, "segmentation_to_bbox")                                 # D-24
        if x1 < 0 or y1 < 0 or x2 > 1 or y2 > 1:
            warn(ln, "box_clipped")                                          # D-43
            x1, y1, x2, y2 = max(0.0, x1), max(0.0, y1), min(1.0, x2), min(1.0, y2)
        if x2 - x1 <= 0 or y2 - y1 <= 0:
            drop("zero_size")                                                # D-27
            continue
        if size and ((x2 - x1) * size[0] < bx.MIN_PX or (y2 - y1) * size[1] < bx.MIN_PX):
            drop("too_small")                                                # D-27
            continue
        out.boxes.append((cls, round(x1, 6), round(y1, 6), round(x2, 6), round(y2, 6)))
    return out


# ------------------------------------------------------------------------------------------------ names / classes
def _unquote(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    return s


def _split_flow(s: str) -> list[str]:
    parts, cur, q = [], "", ""
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = ""
        elif ch in "'\"":
            q = ch
            cur += ch
        elif ch == ",":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def parse_yaml_names(text: str) -> list[str] | None:
    """The `names:` entry of a YOLO data.yaml, without a YAML library (list, dict and block forms). None if absent."""
    lines = [ln.rstrip() for ln in text.lstrip("﻿").splitlines()]
    for i, ln in enumerate(lines):
        m = re.match(r"^names\s*:\s*(.*)$", ln)
        if not m:
            continue
        rest = re.sub(r"\s+#.*$", "", m.group(1)).strip()
        items: list[tuple[int | None, str]] = []
        if rest.startswith(("[", "{")):
            buf, j = rest, i
            while (buf.count("[") + buf.count("{")) > (buf.count("]") + buf.count("}")) and j + 1 < len(lines):
                j += 1
                buf += " " + lines[j].strip()
            inner = buf.strip()[1:-1]
            for p in _split_flow(inner):
                if rest.startswith("{") or re.match(r"^\d+\s*:", p):
                    k, _, v = p.partition(":")
                    items.append((int(k.strip()) if k.strip().isdigit() else None, _unquote(v)))
                else:
                    items.append((None, _unquote(p)))
        else:
            for ln2 in lines[i + 1:]:
                if not ln2.strip() or ln2.lstrip().startswith("#"):
                    continue
                if not ln2.startswith((" ", "\t", "-")):
                    break
                body = re.sub(r"\s+#.*$", "", ln2.strip())
                if body.startswith("- "):
                    items.append((None, _unquote(body[2:])))
                elif body == "-":
                    items.append((None, ""))
                else:
                    k, _, v = body.partition(":")
                    items.append((int(k.strip()) if k.strip().isdigit() else None, _unquote(v)))
        if not items:
            return None
        if all(k is not None for k, _ in items):
            top = max(k for k, _ in items)
            if top > 10_000:
                return None
            names = [""] * (top + 1)
            for k, v in items:
                names[k] = v
            return names
        return [v for _, v in items][:10_000]
    return None


def propose_mapping(source_names: list[str] | None, used: dict[int, int], classes: list[dict]) -> dict[int, str | None]:
    """D-29: map source class ids to challenge class keys by name (case-insensitive, `_`/`-` ignored)."""
    def norm(s: str) -> str:
        return re.sub(r"[\s_\-]+", " ", s.strip().casefold())
    by = {}
    for c in classes:
        by.setdefault(norm(c["key"]), c["key"])
        by.setdefault(norm(c.get("name", c["key"])), c["key"])
    ids = sorted(set(used) | (set(range(len(source_names))) if source_names else set()))
    return {i: (by.get(norm(source_names[i])) if source_names and i < len(source_names) else None) for i in ids}


def normalize_mapping(mapping, classes: list[dict]) -> dict[int, str | None]:
    """Accept {"0": "apple", "1": null} or ["apple", null, …]; keys must be class keys of the challenge."""
    keys = {c["key"] for c in classes}
    if isinstance(mapping, list):
        mapping = {str(i): v for i, v in enumerate(mapping)}
    if not isinstance(mapping, dict):
        raise ApiError("bad_mapping", 400)
    out: dict[int, str | None] = {}
    for k, v in mapping.items():
        if not str(k).isdigit() or not (v is None or (isinstance(v, str) and v in keys)):
            raise ApiError("bad_mapping", 400, key=str(k))
        out[int(k)] = v
    return out


# ------------------------------------------------------------------------------------------------ zip reading
@dataclass
class Entry:
    idx: int
    name: str                 # decoded, normalized with "/" and without leading "./"
    key: str                  # lower-case name for matching
    size: int
    kind: str                 # image | label | yaml | classes | other
    info: zipfile.ZipInfo = field(repr=False, default=None)

    @property
    def dir(self) -> str:
        return self.key.rsplit("/", 1)[0] if "/" in self.key else ""

    @property
    def base(self) -> str:
        return self.key.rsplit("/", 1)[-1]

    @property
    def stem(self) -> str:
        return self.base.rsplit(".", 1)[0] if "." in self.base else self.base

    @property
    def ext(self) -> str:
        return "." + self.base.rsplit(".", 1)[1] if "." in self.base else ""


def decode_name(info: zipfile.ZipInfo) -> str:
    """D-20: UTF-8 flag → as is. Otherwise Python gave us cp437; recover the raw bytes and try UTF-8, then cp949
    (Korean Windows), keeping cp437 when neither fits (cp437 never fails, so it is the last resort)."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        raw = info.filename.encode("cp437")
    except UnicodeEncodeError:
        return info.filename
    if raw.isascii():
        return info.filename
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return info.filename


def safe_name(name: str) -> tuple[str | None, str | None]:
    """(clean name, None) or (None, reason). D-16: absolute paths, `..`, drive letters, NUL are refused."""
    n = name.replace("\\", "/")
    if "\x00" in n:
        return None, "bad_name"
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n):
        return None, "absolute_path"
    parts = n.split("/")
    if any(p == ".." for p in parts):
        return None, "path_traversal"
    parts = [p for p in parts if p not in ("", ".")]
    if not parts or len("/".join(parts)) > 1024:
        return None, "bad_name"
    return "/".join(parts), None


def _is_junk(path: str) -> bool:
    parts = path.split("/")
    base = parts[-1].lower()
    return "__macosx" in [p.lower() for p in parts] or base.startswith("._") or base in JUNK_NAMES


def open_zip(path: str | Path) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, UnicodeDecodeError, OSError, zlib.error, EOFError):
        raise ZipRefused("zip_corrupt")
    return zf


def guard_zip(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """D-17: whole-zip refusals before reading any content."""
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ZipRefused("zip_too_many_entries", limit=MAX_ENTRIES)
    total = 0
    for i in infos:
        if i.flag_bits & 0x1:
            raise ZipRefused("zip_encrypted")
        total += i.file_size
        if total > MAX_TOTAL:
            raise ZipRefused("zip_too_big", limit=MAX_TOTAL)
        if i.file_size >= RATIO_MIN_SIZE and i.compress_size > 0 and i.file_size / i.compress_size > MAX_RATIO:
            raise ZipRefused("zip_bomb")
        if i.file_size >= RATIO_MIN_SIZE and i.compress_size == 0 and i.compress_type != zipfile.ZIP_STORED:
            raise ZipRefused("zip_bomb")
    return infos


def scan(zf: zipfile.ZipFile) -> tuple[list[Entry], list[dict], int]:
    """Entries worth looking at, skipped entries with reasons (D-16), and the number of ignored junk files (D-19)."""
    entries, skipped, junk = [], [], 0
    for idx, info in enumerate(guard_zip(zf)):
        if info.is_dir():
            continue
        shown = decode_name(info)
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            skipped.append({"name": shown[:200], "reason": "symlink"})
            continue
        name, why = safe_name(shown)
        if name is None:
            skipped.append({"name": shown[:200], "reason": why})
            continue
        if _is_junk(name):
            junk += 1
            continue
        key = name.lower()
        base = key.rsplit("/", 1)[-1]
        ext = "." + base.rsplit(".", 1)[1] if "." in base else ""
        if ext in IMAGE_EXT:
            kind = "image"
        elif base in YAML_NAMES:
            kind = "yaml"
        elif base in CLASS_FILES:
            kind = "classes"
        elif ext == ".txt":
            kind = "label"
        else:
            kind = "other"
        entries.append(Entry(idx, name, key, info.file_size, kind, info))
    return entries, skipped, junk


def read_member(zf: zipfile.ZipFile, e: Entry, cap: int) -> bytes:
    """Read one entry by index into memory with a hard cap; CRC and format errors stop the import (D-17)."""
    if e.size > cap:
        raise ApiError("member_too_large", 413)
    try:
        with zf.open(e.info) as f:
            data = f.read(cap + 1)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError):
        raise ZipRefused("zip_crc", name=e.name[:200])
    if len(data) > cap:
        raise ZipRefused("zip_bomb")
    return data


def hash_member(zf: zipfile.ZipFile, e: Entry) -> str:
    """Stream an entry through sha256 (CRC is verified at its end); never holds more than one chunk."""
    h, n = hashlib.sha256(), 0
    try:
        with zf.open(e.info) as f:
            while chunk := f.read(1 << 20):
                n += len(chunk)
                if n > e.size + 1:
                    raise ZipRefused("zip_bomb")
                h.update(chunk)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError):
        raise ZipRefused("zip_crc", name=e.name[:200])
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------ pairing
def subset_tag(e: Entry) -> str | None:
    for part in e.dir.split("/"):
        if part in SUBSETS:
            return SUBSETS[part]
    return None


def pair_entries(entries: list[Entry]) -> dict:
    """D-18: pair images with labels by `images/ ↔ labels/` substitution, else the same folder and stem, else a
    stem that is unique in the whole zip. Ambiguous → unpaired. Returns {pairs: {image idx: label Entry},
    ambiguous: [image names], unlabeled: [Entry], orphans: [label Entry]}."""
    imgs = [e for e in entries if e.kind == "image"]
    labs = [e for e in entries if e.kind == "label"]
    by_path, by_dir_stem, by_stem = defaultdict(list), defaultdict(list), defaultdict(list)
    for l in labs:
        by_path[l.key].append(l)
        by_dir_stem[(l.dir, l.stem)].append(l)
        by_stem[l.stem].append(l)
    img_dir_stem, img_stem = defaultdict(int), defaultdict(int)
    for e in imgs:
        img_dir_stem[(e.dir, e.stem)] += 1
        img_stem[e.stem] += 1
    proposal: dict[int, Entry | str | None] = {}
    for e in imgs:
        comps = e.dir.split("/") if e.dir else []
        swapped = None
        for k in range(len(comps) - 1, -1, -1):
            if comps[k] == "images":
                swapped = "/".join(comps[:k] + ["labels"] + comps[k + 1:] + [e.stem + ".txt"])
                break
        cand, amb = by_path.get(swapped) if swapped else None, False
        if not cand:                                                  # same folder, same stem
            same = by_dir_stem.get((e.dir, e.stem))
            if same:
                cand, amb = (same, False) if img_dir_stem[(e.dir, e.stem)] == 1 else (None, True)
        if not cand and not amb:                                      # a stem that is unique in the whole zip
            anywhere = by_stem.get(e.stem)
            if anywhere:
                cand, amb = (anywhere, False) if img_stem[e.stem] == 1 else (None, True)
        if amb or (cand and len(cand) > 1):
            proposal[e.idx] = "ambiguous"
        else:
            proposal[e.idx] = cand[0] if cand else None
    claims = defaultdict(list)
    for idx, p in proposal.items():
        if isinstance(p, Entry):
            claims[p.idx].append(idx)
    pairs, ambiguous, unlabeled, used = {}, [], [], set()
    for e in imgs:
        p = proposal[e.idx]
        if isinstance(p, Entry) and len(claims[p.idx]) == 1:
            pairs[e.idx] = p
            used.add(p.idx)
        elif p is None:
            unlabeled.append(e)
        else:
            ambiguous.append(e)
    orphans = [l for l in labs if l.idx not in used]
    return {"pairs": pairs, "ambiguous": ambiguous, "unlabeled": unlabeled, "orphans": orphans}


def _cap(items: list, n: int = LIST_CAP) -> dict:
    return {"items": items[:n], "total": len(items)}


def read_names(zf: zipfile.ZipFile, entries: list[Entry]) -> tuple[str | None, list[str] | None]:
    """Class names from data.yaml (preferred) or classes.txt; the shallowest file wins."""
    for kind in ("yaml", "classes"):
        cands = sorted((e for e in entries if e.kind == kind), key=lambda e: (e.key.count("/"), e.key))
        for e in cands:
            if e.size > 1 << 20:
                continue
            text = decode_label_bytes(read_member(zf, e, 1 << 20))
            names = parse_yaml_names(text) if kind == "yaml" else [ln.strip() for ln in text.splitlines() if ln.strip()]
            if names:
                return e.name, names
    return None, None


# ------------------------------------------------------------------------------------------------ analyze
def analyze_zip(path: str | Path, classes: list[dict] | None = None) -> dict:
    """Phase 1 (D-29). Reads every member once (CRC check, content hashes for D-15) and builds the report."""
    classes = classes or []
    zf = open_zip(path)
    with zf:
        entries, skipped, junk = scan(zf)
        pairing = pair_entries(entries)
        src, names = read_names(zf, entries)
        valid_ids = set(range(len(names))) if names else None
        # hash images: exact duplicates inside the zip count once (D-15); oversize images are listed
        seen: dict[str, list[str]] = {}
        oversize = []
        unique = 0
        for e in sorted((e for e in entries if e.kind == "image"), key=lambda e: e.key):
            if e.size > MAX_IMAGE_BYTES:
                oversize.append(e.name)
                continue
            seen.setdefault(hash_member(zf, e), []).append(e.name)
        unique = len(seen)
        dups = [v for v in seen.values() if len(v) > 1]
        used: dict[int, int] = defaultdict(int)
        label_counts: dict[str, int] = defaultdict(int)
        samples, files_bad, empties, seg_files = [], 0, 0, 0
        for l in sorted(pairing["pairs"].values(), key=lambda e: e.key):
            lp = parse_label_text(decode_label_bytes(read_member(zf, l, MAX_LABEL_BYTES)), valid_ids=valid_ids)
            if lp.empty:
                empties += 1
            for b in lp.boxes:
                used[b[0]] += 1
            for p in lp.problems:
                label_counts[p["code"]] += 1
            for w in lp.warnings:
                label_counts["w:" + w["code"]] += 1
            if lp.problems:
                files_bad += 1
                if len(samples) < 20:
                    samples.append({"label": l.name, "lines": lp.problems[:10]})
        tags: dict[str, int] = defaultdict(int)
        for e in entries:
            if e.kind == "image":
                t = subset_tag(e)
                if t:
                    tags[t] += 1
        mapping = propose_mapping(names, used, classes)
        unmatched_names = [names[i] for i in sorted(mapping) if names and i < len(names) and mapping[i] is None]
        needs_mapping = names is None or any(mapping.get(i) is None for i in used)
    return {
        "entries": len(entries), "junk_ignored": junk, "skipped": _cap(skipped),
        "images": {"total": sum(1 for e in entries if e.kind == "image"), "unique": unique, "paired": len(pairing["pairs"]),
                   "unlabeled": len(pairing["unlabeled"]), "ambiguous": _cap([e.name for e in pairing["ambiguous"]]),
                   "duplicates_in_zip": _cap(dups), "oversize": _cap(oversize)},
        "orphan_labels": _cap([e.name for e in pairing["orphans"]]),
        "empty_labels": empties, "tags": dict(tags),
        "label_problems": {"files": files_bad, "counts": dict(label_counts), "samples": samples},
        "classes": {"source": src, "names": names, "used": {str(k): v for k, v in sorted(used.items())},
                    "proposal": {str(k): v for k, v in mapping.items()}, "unmatched_names": unmatched_names,
                    "challenge": classes, "needs_mapping": needs_mapping, "names_known": names is not None},
    }


# ------------------------------------------------------------------------------------------------ import (db)
def imports_dir(cfg) -> Path:
    d = cfg.path("tmp", "imports")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _import_public(r) -> dict:
    d = dict(r)
    for k in ("report", "mapping", "result"):
        d[k] = db.loads(d[k], {})
    d.pop("zip_path", None)
    return d


def get_import(import_id: int) -> dict:
    r = db.one("SELECT * FROM gt_imports WHERE id=?", (import_id,))
    if r is None:
        raise ApiError("not_found", 404)
    return _import_public(r)


def start_import(cfg, tmp_zip: str | Path, sha: str, *, name: str, challenge_id: int | None, actor: dict | None) -> dict:
    """Phase 1 entry point. `tmp_zip` is the uploaded file (already streamed to data/tmp, D-31); it is moved into
    data/tmp/imports/<sha>.zip. Idempotent by sha (D-30): the same zip returns the existing import."""
    classes = []
    if challenge_id is not None:
        ch = db.one("SELECT classes FROM challenges WHERE id=?", (challenge_id,))
        if ch is None:
            raise ApiError("not_found", 404)
        classes = db.loads(ch["classes"], [])
    ex = db.one("SELECT * FROM gt_imports WHERE zip_sha=?", (sha,))
    if ex is not None and ex["status"] in ("done", "committing"):
        os.unlink(tmp_zip)
        return _import_public(ex)
    dest = imports_dir(cfg) / f"{sha}.zip"
    os.replace(tmp_zip, dest)
    try:
        report = analyze_zip(dest, classes)
    except ZipRefused as e:
        _upsert_import(sha, name, dest.stat().st_size, challenge_id, "refused", {}, e.code, actor, "")
        os.unlink(dest)
        raise
    iid = _upsert_import(sha, name, dest.stat().st_size, challenge_id, "ready", report, "", actor, str(dest))
    return get_import(iid)


def _upsert_import(sha, name, size, challenge_id, status, report, error, actor, zip_path) -> int:
    with db.tx() as c:
        r = c.execute("SELECT id FROM gt_imports WHERE zip_sha=?", (sha,)).fetchone()
        if r:
            c.execute("UPDATE gt_imports SET name=?, size=?, challenge_id=?, status=?, report=?, error=?, zip_path=?,"
                      " progress=0, total=0 WHERE id=?",
                      (name[:200], size, challenge_id, status, db.dumps(report), error, zip_path, r["id"]))
            return r["id"]
        return c.execute("INSERT INTO gt_imports(zip_sha, name, size, challenge_id, status, report, error, zip_path,"
                         " created_by, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (sha, name[:200], size, challenge_id, status, db.dumps(report), error, zip_path,
                          (actor or {}).get("id"), clock.iso())).lastrowid


def cancel_import(cfg, import_id: int) -> None:
    r = db.one("SELECT * FROM gt_imports WHERE id=?", (import_id,))
    if r is None:
        raise ApiError("not_found", 404)
    if r["status"] == "committing":
        raise ApiError("import_running", 409)
    if r["zip_path"] and os.path.exists(r["zip_path"]):
        os.unlink(r["zip_path"])
    db.run("UPDATE gt_imports SET status='cancelled', zip_path='' WHERE id=?", (import_id,))


def stuck_imports() -> list[int]:
    """Imports that were `committing` when the process stopped (D-30); the job runner calls commit() again."""
    return [r["id"] for r in db.all("SELECT id FROM gt_imports WHERE status='committing'")]


def prepare_commit(import_id: int, mapping) -> dict:
    """Validate the mapping and mark the import `committing` (the API calls this synchronously, then runs
    `run_commit` in the background so a bad mapping is reported to the teacher at once)."""
    row = db.one("SELECT * FROM gt_imports WHERE id=?", (import_id,))
    if row is None:
        raise ApiError("not_found", 404)
    if row["status"] == "done":
        return {"done": True}
    if row["status"] not in ("ready", "committing", "failed"):
        raise ApiError("bad_transition", 409, current=row["status"])
    report = db.loads(row["report"], {})
    classes = (db.loads(db.scalar("SELECT classes FROM challenges WHERE id=?", (row["challenge_id"],), "[]"), [])
               if row["challenge_id"] else [])
    cinfo = report.get("classes", {})
    names_known = cinfo.get("names_known", False)
    stored = db.loads(row["mapping"], {})
    if mapping is None:
        mapping = stored or {int(k): v for k, v in cinfo.get("proposal", {}).items()}
        if not stored and cinfo.get("needs_mapping"):
            raise ApiError("mapping_required", 409, used=cinfo.get("used", {}), names=cinfo.get("names"))
    cmap = normalize_mapping(mapping, classes)
    used_ids = {int(k) for k in cinfo.get("used", {})}
    if not names_known and not cmap:
        raise ApiError("mapping_required", 409, used=cinfo.get("used", {}))
    missing = sorted(i for i in used_ids if i not in cmap)
    if missing:
        raise ApiError("mapping_incomplete", 409, missing=missing)
    path = row["zip_path"]
    if not path or not os.path.exists(path):
        raise ApiError("import_zip_missing", 409)
    db.run("UPDATE gt_imports SET status='committing', mapping=?, error='' WHERE id=?",
           (db.dumps({str(k): v for k, v in cmap.items()}), import_id))
    valid_ids = set(range(len(cinfo["names"]))) if names_known else set(cmap)
    return {"done": False, "cmap": cmap, "valid_ids": valid_ids, "path": path, "challenge_id": row["challenge_id"]}


def commit(import_id: int, mapping, *, cfg, blobs: BlobStore, actor: dict | None, fail_after: int | None = None) -> dict:
    """prepare + run in the calling thread."""
    ctx = prepare_commit(import_id, mapping)
    if ctx["done"]:
        return get_import(import_id)
    return run_commit(import_id, ctx, cfg=cfg, blobs=blobs, actor=actor, fail_after=fail_after)


def run_commit(import_id: int, ctx: dict, *, cfg, blobs: BlobStore, actor: dict | None,
               fail_after: int | None = None) -> dict:
    """Phase 2: ingest images and labels. Safe to run again after a crash (D-30): images already in the store are
    skipped and each image is committed on its own. `fail_after` is a test hook that simulates a crash."""
    cmap, valid_ids, path = ctx["cmap"], ctx["valid_ids"], ctx["path"]
    res = {"ingested": 0, "duplicates": 0, "labeled": 0, "negatives": 0, "unlabeled": 0, "failed": [], "needs_review": [],
           "exif_oriented": [], "label_warnings": 0, "dropped_lines": 0, "ignored_class_boxes": 0}
    try:
        with open_zip(path) as zf:
            entries, _, _ = scan(zf)
            pairing = pair_entries(entries)
            imgs = sorted((e for e in entries if e.kind == "image"), key=lambda e: e.key)
            db.run("UPDATE gt_imports SET total=? WHERE id=?", (len(imgs), import_id))
            for n, e in enumerate(imgs, 1):
                if fail_after is not None and n > fail_after:
                    raise RuntimeError("simulated crash")
                db.run("UPDATE gt_imports SET progress=? WHERE id=?", (n, import_id))
                if e.size > MAX_IMAGE_BYTES:
                    res["failed"].append({"name": e.name, "code": "image_too_large"})
                    continue
                data = read_member(zf, e, MAX_IMAGE_BYTES)
                tags = ["import"] + ([t] if (t := subset_tag(e)) else [])
                try:
                    ing = store.ingest_image(blobs, data, source="import", actor_id=(actor or {}).get("id"),
                                             orig_name=e.name.rsplit("/", 1)[-1], tags=tags, tmp_dir=cfg.path("tmp"))
                except ApiError as ex:
                    res["failed"].append({"name": e.name, "code": ex.code})
                    continue
                dup_row = None if ing.created else store.get_image_row(ing.image_id)
                # a duplicate left unlabeled by an interrupted earlier run still gets its labels (D-30)
                fresh = ing.created or (dup_row["source"] == "import" and dup_row["status"] == "inbox")
                if ing.created:
                    res["ingested"] += 1
                    if ing.exif_orientation != 1:                                       # D-10
                        res["exif_oriented"].append({"image_id": ing.image_id, "name": e.name,
                                                     "orientation": ing.exif_orientation})
                else:
                    res["duplicates"] += 1
                lab = pairing["pairs"].get(e.idx)
                if lab is None:
                    res["unlabeled"] += 1 if ing.created else 0
                    continue
                if not fresh or store._head(ing.image_id) is not None:
                    continue
                lp = parse_label_text(decode_label_bytes(read_member(zf, lab, MAX_LABEL_BYTES)), valid_ids=valid_ids,
                                      size=(store.get_image_row(ing.image_id)["w"], store.get_image_row(ing.image_id)["h"]))
                boxes_, ignored = [], 0
                for cls, x1, y1, x2, y2 in lp.boxes:
                    key = cmap.get(cls)
                    if key is None:
                        ignored += 1                                                    # explicitly mapped to "ignore"
                        continue
                    boxes_.append({"k": key, "x1": x1, "y1": y1, "x2": x2, "y2": y2})
                warns = [dict(w, source="import") for w in lp.warnings]
                if ignored:
                    warns.append({"code": "ignored_class_boxes", "n": ignored})
                    res["ignored_class_boxes"] += ignored
                store.add_import_labels(ing.image_id, boxes_, actor=actor, problems=lp.problems, warnings=warns)
                res["labeled"] += 1
                res["negatives"] += 1 if lp.empty else 0
                res["label_warnings"] += len(lp.warnings)
                res["dropped_lines"] += len(lp.problems)
                if lp.needs_review:
                    res["needs_review"].append({"image_id": ing.image_id, "name": e.name,
                                                "lines": [{"line": p["line"], "code": p["code"]} for p in lp.problems][:20]})
    except ZipRefused as e:
        db.run("UPDATE gt_imports SET status='failed', error=? WHERE id=?", (e.code, import_id))
        raise
    except Exception as e:
        db.run("UPDATE gt_imports SET status='failed', error=?, result=? WHERE id=?",
               (type(e).__name__ + ": " + str(e)[:200], db.dumps(res), import_id))
        raise
    for k in ("failed", "needs_review", "exif_oriented"):
        res[k] = res[k][:LIST_CAP * 5]
    db.run("UPDATE gt_imports SET status='done', result=?, committed_at=?, zip_path='' WHERE id=?",
           (db.dumps(res), clock.iso(), import_id))
    try:
        os.unlink(path)
    except OSError:
        pass
    audit.log("gt.import_commit", actor=actor, object_kind="import", object_id=import_id,
              challenge_id=ctx["challenge_id"], after={k: (v if isinstance(v, int) else len(v)) for k, v in res.items()})
    return get_import(import_id)


# ------------------------------------------------------------------------------------------------ export
class _Sink:
    """Write-only, unseekable target for ZipFile: chunks are handed to the HTTP response as they appear."""

    def __init__(self):
        self.parts: list[bytes] = []

    def write(self, b) -> int:
        self.parts.append(bytes(b))
        return len(b)

    def flush(self) -> None:
        pass

    def drain(self) -> bytes:
        d = b"".join(self.parts)
        self.parts = []
        return d


def _yaml_quote(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def export_plan(challenge_id: int, split: str, version, blobs: BlobStore | None = None) -> tuple[list[tuple[int, int]], dict]:
    """Which (image, label version) pairs an export contains. version: 'reviewed' (default), 'head', or an int."""
    if split not in store.SPLITS:
        raise ApiError("bad_split", 400)
    ids = [r["image_id"] for r in db.all(
        "SELECT ci.image_id FROM challenge_images ci JOIN images i ON i.id=ci.image_id WHERE ci.challenge_id=? AND ci.split=?"
        " AND ci.removed_at IS NULL AND i.status='accepted' ORDER BY ci.image_id", (challenge_id, split))]
    plan, skipped = [], 0
    if version == "reviewed":
        lv = store.label_versions_for(challenge_id, ids)
    elif version == "head":
        lv = {r["image_id"]: r["v"] for r in db.all(
            "SELECT image_id, MAX(version) v FROM labels WHERE image_id IN (%s) GROUP BY image_id" % ",".join("?" * len(ids)),
            tuple(ids))} if ids else {}
    elif isinstance(version, int) and not isinstance(version, bool):
        lv = {r["image_id"]: version for r in db.all(
            "SELECT image_id FROM labels WHERE version=? AND image_id IN (%s)" % ",".join("?" * len(ids)),
            (version, *ids))} if ids else {}
    else:
        raise ApiError("bad_version", 400)
    for i in ids:
        if i in lv:
            if blobs is not None and not blobs.has(db.scalar("SELECT sha FROM images WHERE id=?", (i,))):
                raise ApiError("blob_missing", 500, image_id=i)               # fail before streaming a broken zip
            plan.append((i, lv[i]))
        else:
            skipped += 1
    return plan, {"images": len(plan), "skipped_without_label": skipped}


def export_stream(challenge_id: int, split: str, version, blobs: BlobStore, plan: list[tuple[int, int]]) -> Iterator[bytes]:
    """Streaming YOLO zip (D-32). Layout: images/<split>/img_000123.jpg, labels/<split>/img_000123.txt, data.yaml with
    names in the challenge's class order."""
    classes = db.loads(db.scalar("SELECT classes FROM challenges WHERE id=?", (challenge_id,), "[]"), [])
    idx = {c["key"]: i for i, c in enumerate(classes)}
    sink = _Sink()
    zf = zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED)
    stamp = (2026, 1, 1, 0, 0, 0)

    def put(name: str, data: bytes, deflate: bool = False):
        zi = zipfile.ZipInfo(name, stamp)
        zi.compress_type = zipfile.ZIP_DEFLATED if deflate else zipfile.ZIP_STORED
        zi.external_attr = 0o644 << 16
        zf.writestr(zi, data)
    for iid, ver in plan:
        img = db.one("SELECT sha FROM images WHERE id=?", (iid,))
        lab = db.one("SELECT boxes FROM labels WHERE image_id=? AND version=?", (iid, ver))
        if img is None or lab is None:
            continue
        stem = f"img_{iid:06d}"
        put(f"images/{split}/{stem}.jpg", blobs.read(img["sha"]))
        lines = []
        for b in db.loads(lab["boxes"], []):
            ci = idx.get(b["k"])
            if ci is None:
                continue
            lines.append(f"{ci} {(b['x1'] + b['x2']) / 2:.6f} {(b['y1'] + b['y2']) / 2:.6f} "
                         f"{b['x2'] - b['x1']:.6f} {b['y2'] - b['y1']:.6f}")
        put(f"labels/{split}/{stem}.txt", ("\n".join(lines) + ("\n" if lines else "")).encode(), deflate=True)
        yield sink.drain()
    yml = ["path: .", f"train: images/{split}", f"val: images/{split}", f"nc: {len(classes)}", "names:"]
    yml += [f"  {i}: {_yaml_quote(c.get('name') or c['key'])}" for i, c in enumerate(classes)]
    put("data.yaml", ("\n".join(yml) + "\n").encode(), deflate=True)
    zf.close()
    yield sink.drain()
