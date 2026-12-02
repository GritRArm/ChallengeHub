"""Fetch a commit of a student repo with dulwich and turn it into an immutable snapshot (C-17…C-34, C-39).

The pipeline for a Gogs commit (`fetch_snapshot`):

    owner/repo checked (C-17, G-16, G-19) -> shallow fetch of the one SHA into a temp bare repo
    -> pack pre-scan: abort when the declared sizes exceed 3x the cap (G-29, also vs. decompression bombs)
    -> tree walk at the SHA (never a checkout by name) -> file rules -> owner checked again (C-17)
    -> accepted files into the BlobStore -> data/snapshots/<commit_id>/ built from hard links.

Nothing here imports, executes or loads student files: `ast.parse` only parses text; the ONNX bytes are
only hashed (CLAUDE.md "Security first").

Results are values, not exceptions: a rule violation is a `Rejection(reason_code, detail, path)`;
transport problems raise `FetchError(code)`. Texts for the codes live in static/texts (errors.fetch.<code>).

Hashes:
    file sha256        of the raw bytes
    model_hash         sha256 of the sorted .onnx file sha256 hex strings joined by "\\n" (file names ignored)
    content_hash       sha256 of  miner_sha256 + "\\n" + model_hash   (optional files do not count, C-06)
"""
from __future__ import annotations

import ast
import hashlib
import io
import os
import re
import shutil
import stat as stat_mod
import tempfile
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

from . import clock
from .blobs import BlobStore
from . import gogs as gogs_mod

MB = 1024 * 1024


# ============================================================================================ limits
@dataclass
class Limits:
    """Teacher-tunable caps (C-25, C-28, G-29). Defaults are the plan's."""
    max_file_bytes: int = 50 * MB
    max_total_bytes: int = 50 * MB
    max_files: int = 200
    max_depth: int = 4
    max_path_bytes: int = 200
    max_miner_bytes: int = 256 * 1024
    history_factor: int = 3                  # G-29: abort when the fetched history exceeds factor x cap
    fetch_deadline_s: float = 180.0

    @property
    def max_history_bytes(self) -> int:
        return self.history_factor * max(self.max_total_bytes, self.max_file_bytes)


# ======================================================================================= file rules
OPTIONAL_EXT = {".md", ".json", ".yaml", ".yml", ".txt", ".labels", ".csv"}
IGNORED_NAMES = {".gitignore", ".gitattributes", ".gitkeep", ".editorconfig", ".verify", ".ds_store"}
IGNORED_PREFIXES = ("license", "licence", "copying")           # LICENSE, LICENSE.txt, COPYING …
BANNED_EXT = {".pt", ".pth", ".bin", ".safetensors", ".ckpt", ".h5", ".keras", ".pb", ".tflite", ".gguf", ".so",
              ".dll", ".exe", ".pyc", ".pyo", ".pyd", ".dylib", ".npy", ".npz", ".pkl", ".pickle", ".joblib",
              ".sh", ".bat", ".cmd", ".ps1", ".jar", ".zip", ".tar", ".gz", ".7z", ".rar", ".whl"}
EXTERNAL_DATA_SUFFIXES = (".onnx.data", ".onnx_data", ".onnx.weights", ".onnx.external")
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
LFS_MAGIC = b"version https://git-lfs.github.com/spec/v1"
BAD_CHARS = set('<>:"|?*\\')
BIDI_CHARS = set("‪‫‬‭‮⁦⁧⁨⁩‎‏؜")
INVISIBLE_CHARS = {"​", "‌", "‍", "⁠", "﻿", "­", "᠎", " ", " "}

# Rejection priority: structure first, content last. The first problem found in this order is the one shown.
PRIORITY = ["symlink", "submodule", "lfs", "bad_name", "name_clash", "too_many_files", "too_deep",
            "path_too_long", "zip_unsafe", "banned_ext", "pycache", "onnx_external_data", "file_type_not_allowed",
            "miner_missing", "other_py", "no_onnx", "file_too_large", "total_too_large", "empty_file",
            "miner_too_large", "miner_not_utf8", "syntax_error", "miner_too_complex"]


@dataclass
class Problem:
    code: str
    path: str = ""
    detail: str = ""


@dataclass
class Rejection:
    reason_code: str
    detail: str = ""
    path: str = ""
    problems: list[Problem] = field(default_factory=list)       # everything found, for the validator view

    def as_dict(self) -> dict:
        return {"reason_code": self.reason_code, "detail": self.detail, "path": self.path,
                "problems": [p.__dict__ for p in self.problems]}


@dataclass
class Warning_:
    code: str
    detail: str = ""
    path: str = ""
    line: int | None = None


@dataclass
class SnapshotResult:
    ok: bool
    files: list[dict] = field(default_factory=list)             # [{"path","size","sha256"}] stored files
    model_hash: str = ""
    content_hash: str = ""
    warnings: list[Warning_] = field(default_factory=list)
    rejection: Rejection | None = None
    ignored: list[str] = field(default_factory=list)
    snapshot_dir: Path | None = None
    commit_sha: str = ""
    repo: gogs_mod.RepoInfo | None = None
    flags: list[str] = field(default_factory=list)              # e.g. "fork" (G-19)
    onnx_hashes: list[str] = field(default_factory=list)


class FetchError(Exception):
    """Transport/ownership failure (not a file-rule failure). `code` is the reason_code."""

    def __init__(self, code: str, detail: str = ""):
        self.code, self.detail = code, detail
        super().__init__(f"{code}: {detail}" if detail else code)


@dataclass
class Entry:
    """One path of a snapshot candidate, source-agnostic (git tree or zip)."""
    path: bytes                                  # '/'-separated, raw bytes (git paths may not be UTF-8)
    kind: str                                    # "file" | "symlink" | "gitlink"
    read: Callable[[], bytes] | None = None      # loads the content; only called for files we may keep
    size: int | None = None                      # declared size when known (zip)


@dataclass
class Checked:
    accepted: dict[str, bytes] = field(default_factory=dict)
    warnings: list[Warning_] = field(default_factory=list)
    rejection: Rejection | None = None
    ignored: list[str] = field(default_factory=list)


def _fold(s: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", s).casefold())


def _name_problem(comp: str) -> str:
    """Why a path component is unacceptable ('' = fine). C-26."""
    if comp in ("", ".", ".."):
        return "dot_component"
    low = comp.lower()
    if low.rstrip(" .") == ".git" or re.fullmatch(r"git~\d+", low):
        return "dot_git"
    if comp != comp.strip(" ") or comp.endswith("."):
        return "trailing_dot_or_space"
    if low.split(".", 1)[0].rstrip(" ") in WINDOWS_RESERVED:
        return "windows_reserved"
    for ch in comp:
        o = ord(ch)
        if o < 32 or o == 127:
            return "control_char"
        if ch in BAD_CHARS:
            return "illegal_char"
        if ch in BIDI_CHARS or ch in INVISIBLE_CHARS or unicodedata.category(ch) in ("Cf", "Co", "Cs", "Cn", "Zl", "Zp"):
            return "invisible_char"
    return ""


def _is_ignored(name: str) -> bool:
    low = name.lower()
    return low in IGNORED_NAMES or low in ("thumbs.db", "desktop.ini") or low.startswith(IGNORED_PREFIXES)


def _ext(name: str) -> str:
    return PurePosixPath(name).suffix.lower()


def check_entries(entries: Iterable[Entry], limits: Limits | None = None) -> Checked:
    """Apply C-18…C-29 to a list of entries and return the accepted bytes, warnings, or a Rejection."""
    lim = limits or Limits()
    out = Checked()
    problems: list[Problem] = []
    ents = list(entries)
    if len(ents) > lim.max_files:
        problems.append(Problem("too_many_files", "", f"{len(ents)} > {lim.max_files}"))
        return _reject(out, problems)

    seen: dict[str, str] = {}
    keep: list[tuple[str, Entry, str]] = []         # (path, entry, role)
    names_root: list[str] = []
    for e in ents:
        try:
            path = e.path.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(Problem("bad_name", e.path.decode("utf-8", "backslashreplace"), "non_utf8"))
            continue
        comps = path.split("/")
        if len(comps) == 1:
            names_root.append(path)
        bad = next((p for p in (_name_problem(c) for c in comps) if p), "")
        if bad:
            problems.append(Problem("bad_name", path, bad))
            continue
        if e.kind == "symlink":
            problems.append(Problem("symlink", path))
            continue
        if e.kind == "gitlink":
            problems.append(Problem("submodule", path))
            continue
        key = _fold(path)
        if key in seen:
            problems.append(Problem("name_clash", path, f"clashes with {seen[key]}"))
            continue
        seen[key] = path
        if len(e.path) > lim.max_path_bytes:
            problems.append(Problem("path_too_long", path, f"{len(e.path)} bytes"))
        if len(comps) - 1 > lim.max_depth:
            problems.append(Problem("too_deep", path, f"depth {len(comps) - 1}"))
        name = comps[-1]
        low = name.lower()
        if "__pycache__" in (c.lower() for c in comps[:-1]):
            problems.append(Problem("pycache", path))
            continue
        if _is_ignored(name):
            if low == ".gitattributes" and e.read is not None:
                try:
                    if re.search(rb"filter\s*=\s*lfs", e.read()):
                        problems.append(Problem("lfs", path, ".gitattributes uses the lfs filter"))
                except Exception:               # an unreadable ignored file is not our problem
                    pass
            out.ignored.append(path)
            continue
        if low.endswith(EXTERNAL_DATA_SUFFIXES):
            problems.append(Problem("onnx_external_data", path))
            continue
        ext = _ext(name)
        if ext in BANNED_EXT:
            problems.append(Problem("banned_ext", path, ext))
            continue
        if ext == ".py":
            keep.append((path, e, "py"))
        elif ext == ".onnx":
            keep.append((path, e, "onnx"))
        elif ext in OPTIONAL_EXT or low.startswith("readme"):
            keep.append((path, e, "optional"))
        else:
            problems.append(Problem("file_type_not_allowed", path, ext or "no extension"))

    pys = [p for p, _e, r in keep if r == "py"]
    if "miner.py" not in pys:
        found = sorted(names_root)[:12]
        problems.append(Problem("miner_missing", "", "found: " + (", ".join(found) if found else "(nothing)")))
    for p in pys:
        if p != "miner.py":
            problems.append(Problem("other_py", p, f"found {p}"))
    if not any(r == "onnx" for _p, _e, r in keep):
        problems.append(Problem("no_onnx"))
    if problems:
        return _reject(out, problems)           # structural problems: do not read any content

    total = 0
    data: dict[str, bytes] = {}
    for path, e, role in keep:
        if role == "py" and path != "miner.py":
            continue
        if e.size is not None and e.size > lim.max_file_bytes:
            problems.append(Problem("file_too_large", path, f"{e.size} bytes"))
            continue
        if e.size is not None and total + e.size > lim.max_total_bytes:
            problems.append(Problem("total_too_large", path, f"over {lim.max_total_bytes} bytes"))
            continue
        try:
            b = e.read() if e.read else b""
        except _TooBig:
            problems.append(Problem("file_too_large", path, "over the limit while reading"))
            continue
        if len(b) > lim.max_file_bytes:
            problems.append(Problem("file_too_large", path, f"{len(b)} bytes"))
            continue
        total += len(b)
        if total > lim.max_total_bytes:
            problems.append(Problem("total_too_large", path, f"over {lim.max_total_bytes} bytes"))
            continue
        if len(b) < 1024 and b.startswith(LFS_MAGIC):
            problems.append(Problem("lfs", path, "Git LFS pointer"))
            continue
        if len(b) == 0 and role in ("py", "onnx"):
            problems.append(Problem("empty_file", path))
            continue
        data[path] = b
    if "miner.py" in data:
        _check_miner(data["miner.py"], problems, out.warnings, lim)
    if problems:
        return _reject(out, problems)
    out.accepted = data
    return out


class _TooBig(Exception):
    pass


def _worst(problems: list[Problem]) -> tuple[str, Problem] | None:
    best = None
    for p in problems:
        i = PRIORITY.index(p.code) if p.code in PRIORITY else len(PRIORITY)
        if best is None or i < best[0]:
            best = (i, p)
    return (best[1].code, best[1]) if best else None


def _reject(out: Checked, problems: list[Problem]) -> Checked:
    code, p = _worst(problems)
    out.rejection = Rejection(code, p.detail, p.path, list(problems))
    return out


def _check_miner(raw: bytes, problems: list[Problem], warnings: list[Warning_], lim: Limits) -> None:
    """C-27 (empty), C-28 (UTF-8, size), C-29 (syntax), C-30 (contract warning), C-32 (invisible chars)."""
    if len(raw) > lim.max_miner_bytes:
        problems.append(Problem("miner_too_large", "miner.py", f"{len(raw)} > {lim.max_miner_bytes} bytes"))
        return
    if not raw.strip():
        problems.append(Problem("empty_file", "miner.py"))
        return
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        line = raw[: e.start].count(b"\n") + 1
        problems.append(Problem("miner_not_utf8", "miner.py", f"line {line}"))
        return
    if "\x00" in text:
        problems.append(Problem("syntax_error", "miner.py", "null byte in the source"))
        return
    try:
        tree = ast.parse(text, filename="miner.py")
    except SyntaxError as e:
        problems.append(Problem("syntax_error", "miner.py", f"line {e.lineno or 1}: {e.msg}"))
        return
    except (RecursionError, MemoryError):
        problems.append(Problem("miner_too_complex", "miner.py", "too deeply nested to parse"))
        return
    except ValueError as e:                     # e.g. source contains null bytes on some versions
        problems.append(Problem("syntax_error", "miner.py", str(e)[:100]))
        return
    warnings.extend(contract_warnings(tree))
    warnings.extend(invisible_char_warnings(text))


def contract_warnings(tree: ast.AST) -> list[Warning_]:
    """C-30: a static look for `class Miner` with `predict_batch(batch_images, offset, n_keypoints)`.
    Only warnings: the load test decides."""
    out: list[Warning_] = []
    cls = next((n for n in getattr(tree, "body", []) if isinstance(n, ast.ClassDef) and n.name == "Miner"), None)
    if cls is None:
        return [Warning_("contract_no_miner_class", "no top-level class Miner", "miner.py")]
    fn = next((n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and n.name == "predict_batch"), None)
    if fn is None:
        return [Warning_("contract_no_predict_batch", "class Miner has no predict_batch", "miner.py", cls.lineno)]
    a = fn.args
    if a.kwarg is None:
        have = {x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs]}
        missing = [n for n in ("batch_images", "offset", "n_keypoints") if n not in have]
        if missing and a.vararg is None:
            out.append(Warning_("contract_predict_batch_args", "missing parameters: " + ", ".join(missing),
                                "miner.py", fn.lineno))
    return out


def invisible_char_warnings(text: str, limit: int = 20) -> list[Warning_]:
    """C-32: bidi controls and zero-width characters, with line numbers, for the validator code view."""
    out: list[Warning_] = []
    for ln, line in enumerate(text.split("\n"), 1):
        for ch in line:
            if ch in BIDI_CHARS or ch in INVISIBLE_CHARS or (unicodedata.category(ch) == "Cf" and ch != "﻿"):
                out.append(Warning_("invisible_char", f"U+{ord(ch):04X}", "miner.py", ln))
                if len(out) >= limit:
                    return out
    return out


# ======================================================================================== hashing
def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def model_hash_of(onnx_hashes: Iterable[str]) -> str:
    return sha256("\n".join(sorted(onnx_hashes)).encode())


def content_hash_of(miner_sha: str, model_hash: str) -> str:
    return sha256(f"{miner_sha}\n{model_hash}".encode())


def hashes_of(accepted: dict[str, bytes]) -> tuple[list[dict], list[str], str, str]:
    files = [{"path": p, "size": len(b), "sha256": sha256(b)} for p, b in sorted(accepted.items())]
    onnx = [f["sha256"] for f in files if f["path"].lower().endswith(".onnx")]
    miner = next(f["sha256"] for f in files if f["path"] == "miner.py")
    mh = model_hash_of(onnx)
    return files, onnx, mh, content_hash_of(miner, mh)


def finalize(checked: Checked, blobs: BlobStore | None, snapshots_dir: Path | None, commit_id: int | str | None,
             *, commit_sha: str = "") -> SnapshotResult:
    """Accepted files -> BlobStore -> `snapshots_dir/<commit_id>/` (hard links), built beside and renamed in."""
    if checked.rejection is not None:
        return SnapshotResult(False, rejection=checked.rejection, warnings=checked.warnings,
                              ignored=checked.ignored, commit_sha=commit_sha)
    files, onnx, mh, ch = hashes_of(checked.accepted)
    res = SnapshotResult(True, files, mh, ch, checked.warnings, None, checked.ignored, None, commit_sha,
                         onnx_hashes=onnx)
    if blobs is not None and snapshots_dir is not None and commit_id is not None:
        res.snapshot_dir = materialize(checked.accepted, files, blobs, Path(snapshots_dir), str(commit_id))
    return res


def snapshot_ok(final: Path, files: list[dict], blobs: BlobStore) -> bool:
    """C-34/O-42: an existing snapshot folder is reused only when it holds exactly the commit's files, each the same
    stored blob (hard link, or the same bytes when the disk could not link)."""
    try:
        want = {f["path"]: f for f in files}
        have = {p.relative_to(final).as_posix() for p in final.rglob("*") if p.is_file()}
        if have != set(want):
            return False
        for path, f in want.items():
            st, bp = (final / path).stat(), blobs.path(f["sha256"])
            if st.st_size != f["size"]:
                return False
            if bp.exists() and (st.st_ino, st.st_dev) == (bp.stat().st_ino, bp.stat().st_dev):
                continue
            if sha256((final / path).read_bytes()) != f["sha256"]:
                return False
        return True
    except OSError:
        return False


def rebuild_snapshot(files: list[dict], blobs: BlobStore, snapshots_dir: Path, commit_id: str) -> Path | None:
    """O-42: a snapshot folder is not in a backup, but every file is (blobs referenced by commits.files). After a
    restore - on this PC or a new one - the folder is rebuilt from the stored files. None when a blob is missing."""
    if not files or not all(blobs.path(f["sha256"]).exists() for f in files):
        return None
    final = snapshots_dir / commit_id
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    if final.exists():
        if snapshot_ok(final, files, blobs):
            return final
        shutil.rmtree(final, ignore_errors=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".tmp-{commit_id}-", dir=snapshots_dir))
    try:
        for f in files:
            dest = tmp / f["path"]
            blobs.link_into(f["sha256"], dest)
            if dest.stat().st_size != f["size"]:
                raise OSError("snapshot size mismatch")
        os.replace(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final


def materialize(accepted: dict[str, bytes], files: list[dict], blobs: BlobStore, snapshots_dir: Path,
                commit_id: str) -> Path:
    """C-34: temp folder, size/hash check, then one rename. An existing folder is kept only when it holds exactly
    these files: commit numbers are reused after a restore, and a folder left from before it must never run."""
    final = snapshots_dir / commit_id
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    if final.exists():
        if snapshot_ok(final, files, blobs):
            return final
        shutil.rmtree(final, ignore_errors=True)                    # stale: another commit's files
    tmp = Path(tempfile.mkdtemp(prefix=f".tmp-{commit_id}-", dir=snapshots_dir))
    try:
        for f in files:
            digest = blobs.put_bytes(accepted[f["path"]])
            if digest != f["sha256"]:
                raise OSError("blob hash mismatch")
            dest = tmp / f["path"]
            blobs.link_into(digest, dest)
            if dest.stat().st_size != f["size"]:
                raise OSError("snapshot size mismatch")
        os.replace(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final


# =========================================================================================== git
def entries_from_tree(repo, tree_sha: bytes, limits: Limits) -> list[Entry]:
    """Walk a tree object (any depth, bounded by limits) into entries. Never touches the disk."""
    out: list[Entry] = []
    store = repo.object_store
    limit = limits.max_files + 1

    def walk(sha: bytes, prefix: bytes, depth: int) -> None:
        for item in store[sha].iteritems():
            if len(out) >= limit:
                return
            name, mode, child = item.path, item.mode, item.sha
            path = prefix + name
            if stat_mod.S_ISDIR(mode):
                if depth + 1 > limits.max_depth + 1:
                    out.append(Entry(path + b"/deeper", "file"))   # too_deep without walking a hostile tree
                    continue
                walk(child, path + b"/", depth + 1)
            elif stat_mod.S_ISLNK(mode):
                out.append(Entry(path, "symlink"))
            elif mode == 0o160000:
                out.append(Entry(path, "gitlink"))
            else:
                out.append(Entry(path, "file", (lambda s=child: store[s].data)))

    walk(tree_sha, b"", 0)
    return out


def snapshot_from_repo(repo, commit_sha: str, limits: Limits | None = None, *, blobs: BlobStore | None = None,
                       snapshots_dir: Path | None = None, commit_id: int | str | None = None) -> SnapshotResult:
    """Rules + storage for a commit that is already in a local dulwich repo (used by tests and by fetch)."""
    lim = limits or Limits()
    commit = repo[commit_sha.encode()]
    entries = entries_from_tree(repo, commit.tree, lim)
    return finalize(check_entries(entries, lim), blobs, snapshots_dir, commit_id, commit_sha=commit_sha)


# ------------------------------------------------------------------------- pack pre-scan (G-29)
class PackTooLarge(Exception):
    pass


class _Rd:
    def __init__(self, f):
        self.f, self.buf = f, b""

    def read(self, n: int) -> bytes:
        if self.buf:
            b, self.buf = self.buf[:n], self.buf[n:]
            return b
        return self.f.read(n)

    def read_exact(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            b = self.read(n - len(out))
            if not b:
                raise ValueError("truncated pack")
            out += b
        return out

    def unread(self, b: bytes) -> None:
        self.buf = b + self.buf


def scan_pack(f, *, max_object: int, max_total: int) -> tuple[int, int]:
    """Walk a git pack stream WITHOUT keeping what it inflates, to refuse bombs before dulwich unpacks them.

    Rejects (PackTooLarge) when one object (for a delta: its resulting size) exceeds `max_object`, or the
    sum of all declared result sizes exceeds `max_total`. Returns (objects, total_bytes)."""
    r = _Rd(f)
    head = r.read_exact(12)
    if head[:4] != b"PACK" or int.from_bytes(head[4:8], "big") not in (2, 3):
        raise ValueError("not a pack")
    count = int.from_bytes(head[8:12], "big")
    total = 0
    for _ in range(count):
        b = r.read_exact(1)[0]
        typ, size, shift = (b >> 4) & 7, b & 15, 4
        while b & 0x80:
            b = r.read_exact(1)[0]
            size |= (b & 0x7F) << shift
            shift += 7
        if typ == 6:
            b = r.read_exact(1)[0]
            while b & 0x80:
                b = r.read_exact(1)[0]
        elif typ == 7:
            r.read_exact(20)
        elif typ not in (1, 2, 3, 4):
            raise ValueError("bad object type")
        if size > max_object:
            raise PackTooLarge(f"object of {size} bytes")
        d = zlib.decompressobj()
        produced, head_bytes = 0, b""
        while not d.eof:
            chunk = r.read(65536)
            if not chunk:
                raise ValueError("truncated pack")
            data = chunk
            while data and not d.eof:
                out = d.decompress(data, 1 << 20)
                produced += len(out)
                if typ in (6, 7) and len(head_bytes) < 32:
                    head_bytes += out[: 32 - len(head_bytes)]
                if produced > size:
                    raise ValueError("pack object larger than declared")
                data = d.unconsumed_tail
        r.unread(d.unused_data)
        result_size = size
        if typ in (6, 7):
            _src, i = _varint(head_bytes, 0)
            result_size, _i = _varint(head_bytes, i)
            if result_size > max_object:
                raise PackTooLarge(f"delta result of {result_size} bytes")
        total += result_size
        if total > max_total:
            raise PackTooLarge(f"history of more than {max_total} bytes")
    return count, total


def _varint(b: bytes, i: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        if i >= len(b):
            raise ValueError("bad delta header")
        c = b[i]
        i += 1
        n |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return n, i


# ------------------------------------------------------------------------------- transport
def _pool(read_timeout: float = gogs_mod.READ_TIMEOUT):
    import urllib3
    # a plain PoolManager: no env proxies (O-17), connect 3 s / read 20 s (G-24), no hidden retries
    return urllib3.PoolManager(timeout=urllib3.Timeout(connect=gogs_mod.CONNECT_TIMEOUT, read=read_timeout),
                               retries=False)


def git_fetch(client: gogs_mod.GogsClient, owner: str, repo: str, target, wants: list[str] | Callable,
              *, depth: int | None, limits: Limits, bot_user: str | None = None) -> dict[bytes, bytes]:
    """Fetch `wants` (40-hex SHAs, or a callable(refs)->shas) of owner/repo into the dulwich repo `target`.

    The incoming pack is spooled, pre-scanned (G-29) and then added to the repo. Returns the remote refs.
    Raises FetchError(code): sha_unreachable, history_too_large, unauthorized, gogs_unreachable, fetch_failed."""
    from dulwich.client import get_transport_and_path
    from dulwich.errors import GitProtocolError, HangupException, NotGitRepository
    url = f"{client.base_url}/{owner}/{repo}.git"
    user = bot_user or client.whoami().name
    c, path = get_transport_and_path(url, username=user, password=client.token, pool_manager=_pool(),
                                     thin_packs=True)
    deadline = clock.monotonic() + limits.fetch_deadline_s
    spool = tempfile.SpooledTemporaryFile(max_size=8 * MB, prefix="chub-pack-")
    got = [0]
    cap = limits.max_history_bytes

    def write(b: bytes) -> int:
        got[0] += len(b)
        if got[0] > cap:
            raise PackTooLarge("incoming pack over the cap")
        if clock.monotonic() > deadline:
            raise TimeoutError("fetch deadline")
        return spool.write(b)

    def want(refs, *_a, **_k):
        if callable(wants):
            return wants(refs)
        return [w.encode() if isinstance(w, str) else w for w in wants]

    try:
        res = c.fetch_pack(path, want, target.get_graph_walker(), write, depth=depth)
        spool.seek(0)
        if got[0]:
            scan_pack(spool, max_object=limits.max_file_bytes, max_total=cap)
            spool.seek(0)
            target.object_store.add_thin_pack(spool.read, None)
        return dict(getattr(res, "refs", {}) or {})
    except PackTooLarge as e:
        raise FetchError("history_too_large", str(e)) from None
    except GitProtocolError as e:
        msg = gogs_mod.redact(str(e), client.token)
        if "not our ref" in msg or "Not our ref" in msg or "no such" in msg.lower():
            raise FetchError("sha_unreachable", msg[:200]) from None
        raise FetchError("fetch_failed", msg[:200]) from None
    except HangupException as e:
        raise FetchError("sha_unreachable" if "closed the connection" in str(e) else "fetch_failed",
                         "remote closed the connection") from None
    except NotGitRepository:
        raise FetchError("repo_gone", "not a git repository") from None
    except (TimeoutError, OSError) as e:
        raise FetchError("gogs_unreachable", gogs_mod.redact(str(e), client.token)[:200]) from None
    except Exception as e:
        name = type(e).__name__
        msg = gogs_mod.redact(str(e), client.token)[:200]
        if "Unauthorized" in name:
            raise FetchError("unauthorized", msg) from None
        if "Forbidden" in name:
            raise FetchError("forbidden", msg) from None
        if "MaxRetry" in name or "Timeout" in name or "Connection" in name or "NewConnection" in name:
            raise FetchError("gogs_unreachable", msg) from None
        if isinstance(e, ValueError):
            raise FetchError("fetch_failed", f"bad pack: {msg}") from None
        raise FetchError("fetch_failed", f"{name}: {msg}") from None
    finally:
        spool.close()


def _check_repo_identity(client: gogs_mod.GogsClient, owner: str, repo: str, expected_owner_id: int,
                         expected_repo_id: int | None) -> gogs_mod.RepoInfo:
    try:
        info = client.get_repo(owner, repo)
    except gogs_mod.NotFound:
        raise FetchError("repo_gone", "not found (deleted, renamed, or the bot has no access)") from None
    except gogs_mod.Unauthorized:
        raise FetchError("unauthorized") from None
    except gogs_mod.Forbidden:
        raise FetchError("forbidden") from None
    except gogs_mod.Unreachable as e:
        raise FetchError("gogs_unreachable", e.detail) from None
    except gogs_mod.GogsError as e:
        raise FetchError("fetch_failed", e.detail) from None
    if info.owner_id != expected_owner_id:                      # C-17, G-14, G-15
        raise FetchError("owner_changed", f"owner id {info.owner_id}, expected {expected_owner_id}")
    if expected_repo_id is not None and info.id != expected_repo_id:   # G-16: deleted and recreated
        raise FetchError("repo_replaced", f"repo id {info.id}, expected {expected_repo_id}")
    return info


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def fetch_snapshot(client: gogs_mod.GogsClient, owner: str, repo: str, sha: str, *, expected_owner_id: int,
                   expected_repo_id: int | None = None, blobs: BlobStore | None = None,
                   snapshots_dir: Path | None = None, commit_id: int | str | None = None,
                   limits: Limits | None = None, tmp_dir: Path | None = None) -> SnapshotResult:
    """Fetch exactly `sha` of owner/repo and snapshot it. Raises FetchError for transport/ownership problems;
    file-rule failures come back as `result.rejection`."""
    from dulwich.repo import Repo
    lim = limits or Limits()
    sha = sha.lower()
    if not _SHA_RE.match(sha):
        raise FetchError("bad_sha", "a full 40-character SHA is required")
    before = _check_repo_identity(client, owner, repo, expected_owner_id, expected_repo_id)
    if before.mirror:
        raise FetchError("mirror_repo", "mirror repositories are not accepted")        # G-19
    work = Path(tempfile.mkdtemp(prefix="chub-fetch-", dir=tmp_dir))
    try:
        target = Repo.init_bare(str(work / "r.git"), mkdir=True)
        try:
            try:
                git_fetch(client, owner, repo, target, [sha], depth=1, limits=lim)
            except FetchError as e:
                if e.code != "fetch_failed":
                    raise
                git_fetch(client, owner, repo, target, [sha], depth=None, limits=lim)   # server refused shallow
            if sha.encode() not in target.object_store:
                raise FetchError("sha_unreachable", "the server did not send that commit")
            res = snapshot_from_repo(target, sha, lim, blobs=blobs, snapshots_dir=snapshots_dir,
                                     commit_id=commit_id)
        finally:
            target.close()
        after = _check_repo_identity(client, owner, repo, expected_owner_id, before.id)    # C-17: again
        res.repo = after
        res.commit_sha = sha
        if after.fork or before.fork:
            res.flags.append("fork")                                                        # G-19
        return res
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ============================================================================================= zip
class ZipRejected(Exception):
    pass


def _zip_entries(zf: zipfile.ZipFile, limits: Limits) -> tuple[list[Entry], list[Problem]]:
    infos = zf.infolist()
    problems: list[Problem] = []
    if len(infos) > limits.max_files * 5 + 50:
        problems.append(Problem("too_many_files", "", f"{len(infos)} entries"))
        return [], problems
    declared = sum(i.file_size for i in infos)
    if declared > limits.max_history_bytes + limits.max_total_bytes:
        problems.append(Problem("zip_unsafe", "", "zip bomb: too much data after unpacking"))
        return [], problems
    items: list[tuple[str, zipfile.ZipInfo]] = []
    for i in infos:
        raw = i.filename
        name = raw.replace("\\", "/") if "\\" in raw and "/" not in raw else raw
        parts = [p for p in name.split("/") if p not in ("", ".")]
        if not parts:
            continue
        if parts[0] == "__MACOSX" or parts[-1].startswith("._") or parts[-1] in (".DS_Store", "Thumbs.db"):
            continue
        if raw.startswith("/") or ".." in parts or re.match(r"^[A-Za-z]:", parts[0]) or "\\" in raw:
            problems.append(Problem("zip_unsafe", raw, "zip-slip: path leaves the folder"))
            continue
        if i.flag_bits & 0x1:
            problems.append(Problem("zip_unsafe", raw, "encrypted entry"))
            continue
        mode = (i.external_attr >> 16) & 0xFFFF
        if stat_mod.S_ISLNK(mode):
            problems.append(Problem("symlink", raw))
            continue
        if i.is_dir():
            continue
        if i.compress_size and i.file_size / max(i.compress_size, 1) > 200 and i.file_size > 10 * MB:
            problems.append(Problem("zip_unsafe", raw, "compression ratio looks like a bomb"))
            continue
        items.append(("/".join(parts), i))
    # strip one common top folder ("model-v2/miner.py")
    if items and all("/" in n for n, _ in items):
        firsts = {n.split("/", 1)[0] for n, _ in items}
        if len(firsts) == 1:
            items = [(n.split("/", 1)[1], i) for n, i in items]
    entries = []
    for n, i in items:
        def rd(i=i):
            with zf.open(i) as fh:
                data = fh.read(limits.max_file_bytes + 1)
            if len(data) > limits.max_file_bytes:
                raise _TooBig()
            return data
        entries.append(Entry(n.encode("utf-8"), "file", rd, size=i.file_size))
    return entries, problems


def snapshot_from_zip(src, limits: Limits | None = None, *, blobs: BlobStore | None = None,
                      snapshots_dir: Path | None = None, commit_id: int | str | None = None) -> SnapshotResult:
    """C-39: the teacher's zip upload. `src` is a path or a binary file object. Same file rules as git."""
    lim = limits or Limits()
    try:
        zf = zipfile.ZipFile(src if not isinstance(src, (str, os.PathLike)) else str(src))
    except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError) as e:
        rej = Rejection("zip_unsafe", f"not a readable zip: {type(e).__name__}", "",
                        [Problem("zip_unsafe", "", "not a readable zip")])
        return SnapshotResult(False, rejection=rej)
    with zf:
        entries, zprobs = _zip_entries(zf, lim)
        if zprobs and any(p.code in ("zip_unsafe", "too_many_files") for p in zprobs):
            c = Checked()
            return finalize(_reject(c, zprobs), None, None, None)
        try:
            checked = check_entries(entries, lim)
        except zipfile.BadZipFile as e:
            c = Checked()
            return finalize(_reject(c, [Problem("zip_unsafe", "", f"corrupt entry: {e}")]), None, None, None)
        except (zlib.error, EOFError, RuntimeError, NotImplementedError) as e:
            c = Checked()
            return finalize(_reject(c, [Problem("zip_unsafe", "", f"unreadable entry: {type(e).__name__}")]),
                            None, None, None)
        if zprobs:
            probs = zprobs + (checked.rejection.problems if checked.rejection else [])
            checked.rejection = None
            _reject(checked, probs)
        return finalize(checked, blobs, snapshots_dir, commit_id)
