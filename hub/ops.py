"""Operations: selftest, backup, restore, upgrade guard, rollback, retention, diagnostics (O-xx, docs/plan.md M8).

Why one module: the `chub` command (bundle/linux/bin/chub) and the Admin page both call these functions, so the
teacher gets the same behaviour from the terminal, from `selftest.bat` and from the web page.

Rules kept here:
* Nothing in this module starts or stops services. The `chub` wrapper stops the hub before restore/rollback;
  these functions only *check* (they refuse when the hub still holds data/hub.lock).
* Selftest fails closed (O-08): "limits not enforced" means sandbox_ok=false, never a warning.
* Reports are plain text keys-and-sentences for a non-programmer; `--json` gives the same data to scripts.
* No secrets in anything this module writes outside the data folder (diagnostics, status, reports).

Install layout (bundle/linux/install.sh): $CHUB_HOME (default /opt/challenge-hub) holds releases/<version>/,
current -> release, previous -> release, state.json, backups/, engine.env. The data folder is $CHUB_HOME/data.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import io
import json
import os
import platform
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import zipfile
from pathlib import Path

from . import VERSION, clock, config, db

FORMAT = 1
BACKUP_SUFFIX = ".chubbak"
IMAGE_TAR_NAME = "chub-sandbox-1.tar"
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
SECRET_KEY = re.compile(r"token|secret|password|passwd|hash|key|cookie|session|code", re.I)
SECRET_VALUE = re.compile(r"(token|password|secret)(\s*[=:]\s*)\"?[^\s\",]+", re.I)
MIN_FREE_GB_FAIL, MIN_FREE_GB_WARN = 5, 20          # O-35: below 5 GB uploads and evals stop
RETENTION_PRED_DAYS, RETENTION_REJECTED_DAYS = 180, 30   # O-47
FALLBACK_BUILD_EPOCH = 1796083200                    # 2026-12-01; used when VERSION has no BUILD_EPOCH
PER_IP_SETTING_ALLOWED = {"per_ip_limits": bool}      # `chub set-setting` accepts only these (S-02)


class OpsError(Exception):
    """A problem the teacher can fix. The message is shown as is (plain English, no traceback)."""


# ------------------------------------------------------------------------------------------------ install paths
def home() -> Path:
    return Path(os.environ.get("CHUB_HOME") or "/opt/challenge-hub")


def state_path() -> Path:
    return home() / "state.json"


def read_state() -> dict:
    try:
        return json.loads(state_path().read_text())
    except (OSError, ValueError):
        return {}


def write_state(d: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    config.atomic_write(p, json.dumps(d, indent=1, sort_keys=True))


def release_dir() -> Path | None:
    cur = home() / "current"
    return cur.resolve() if cur.exists() else None


def build_epoch() -> int:
    """Seconds since 1970 when the installed bundle was built (clock sanity, O-16)."""
    rd = release_dir()
    if rd and (rd / "VERSION").exists():
        for line in (rd / "VERSION").read_text().splitlines():
            if line.startswith("BUILD_EPOCH="):
                with contextlib.suppress(ValueError):
                    return int(line.split("=", 1)[1])
    return FALLBACK_BUILD_EPOCH


def _chown_like(path: Path, ref: Path) -> None:
    """When run as root (upgrade, rollback), give files back to the owner of the data folder."""
    if os.geteuid() != 0 or not ref.exists():
        return
    st = ref.stat()
    for p in [path, *(path.rglob("*") if path.is_dir() else [])]:
        with contextlib.suppress(OSError):
            os.lchown(p, st.st_uid, st.st_gid)


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _open_db(cfg: config.Config) -> None:
    try:
        db.init(cfg.db_path)
    except db.SchemaTooNew as e:
        raise OpsError(f"{e}. Use the matching (newer) Challenge Hub version.")


def _hub_running(cfg: config.Config) -> bool:
    """True if a hub process holds data/hub.lock (O-20)."""
    lock = cfg.path("hub.lock")
    if not lock.exists():
        return False
    f = open(lock, "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        f.close()
    return False


# ============================================================================================== selftest (O-08, O-54)
PROBE_MINER = r'''
import os, socket, threading
def _read(p):
    try:
        with open(p) as f: return f.read().strip()
    except Exception as e: return "ERR:" + type(e).__name__
def _status():
    out = {}
    for line in _read("/proc/self/status").splitlines():
        if ":" in line:
            k, v = line.split(":", 1); out[k] = v.strip()
    return out
class Miner:
    def __init__(self, path): pass
    def predict_batch(self, batch_images, offset, n_keypoints):
        st = _status(); p = {}
        p["uid"] = os.getuid(); p["cap_eff"] = st.get("CapEff"); p["no_new_privs"] = st.get("NoNewPrivs")
        p["affinity"] = sorted(os.sched_getaffinity(0))
        p["mem_max"] = _read("/sys/fs/cgroup/memory.max")
        if p["mem_max"].startswith("ERR"): p["mem_max"] = _read("/sys/fs/cgroup/memory/memory.limit_in_bytes")
        p["swap_max"] = _read("/sys/fs/cgroup/memory.swap.max")
        p["pids_max"] = _read("/sys/fs/cgroup/pids.max")
        if p["pids_max"].startswith("ERR"): p["pids_max"] = _read("/sys/fs/cgroup/pids/pids.max")
        p["net_dev"] = [l.split(":")[0].strip() for l in _read("/proc/net/dev").splitlines()[2:]]
        try:
            socket.create_connection(("1.1.1.1", 53), 2).close(); p["net_connect"] = "ALLOWED"
        except OSError as e: p["net_connect"] = type(e).__name__
        for name, path in (("write_root", "/probe_write"), ("write_submission", "/submission/probe_write")):
            try:
                open(path, "w").close(); p[name] = "ALLOWED"
            except OSError as e: p[name] = "denied"
        started, stop = 0, threading.Event()
        try:
            for _ in range(200):
                threading.Thread(target=stop.wait, daemon=True).start(); started += 1
        except RuntimeError: pass
        stop.set(); p["threads_started"] = started
        return [{"frame_id": offset, "boxes": [], "probe": p}]
'''

HOG_MINER = r'''
class Miner:
    def __init__(self, path): self.keep = []
    def predict_batch(self, batch_images, offset, n_keypoints):
        for _ in range(60):
            self.keep.append(bytearray(b"x" * (16 * 1024 * 1024)))
        return [{"frame_id": offset, "boxes": []}]
'''

# Finds the one red rectangle that make_selftest_images() draws and returns it as a box (needs only numpy).
TINY_MINER = r'''
import numpy as np
class Miner:
    def __init__(self, path): pass
    def predict_batch(self, batch_images, offset, n_keypoints):
        out = []
        for i, img in enumerate(batch_images):
            b, g, r = img[..., 0].astype(int), img[..., 1].astype(int), img[..., 2].astype(int)
            ys, xs = np.nonzero((r > 180) & (g < 90) & (b < 90))
            boxes = []
            if len(xs):
                boxes.append({"x1": int(xs.min()), "y1": int(ys.min()), "x2": int(xs.max()) + 1, "y2": int(ys.max()) + 1,
                              "cls_id": 0, "conf": 0.9})
            out.append({"frame_id": offset + i, "boxes": boxes})
        return out
'''


def make_selftest_images(n: int = 8):
    """(images, gts): grey noise-free pictures with one red rectangle each; the same every time."""
    from PIL import Image, ImageDraw
    from .sandbox import ImageIn
    from .scoring.types import GtBox, GtImage
    imgs, gts = [], []
    for i in range(n):
        w, h = 320, 240
        im = Image.new("RGB", (w, h), (120 + 4 * i, 130, 140))
        x1, y1, x2, y2 = 30 + 9 * i, 40 + 5 * i, 130 + 9 * i, 130 + 5 * i
        ImageDraw.Draw(im).rectangle([x1, y1, x2 - 1, y2 - 1], fill=(220, 30, 30))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=95)
        ref = f"self{i:02d}"
        imgs.append(ImageIn(ref, buf.getvalue()))
        gts.append(GtImage(ref, w, h, [GtBox(x1, y1, x2, y2, 0)]))
    return imgs, gts


def _check(name: str, ok: bool, detail: str = "", fix: str = "", level: str | None = None) -> dict:
    return {"name": name, "ok": bool(ok), "level": level or ("pass" if ok else "fail"), "detail": detail, "fix": fix}


def find_image_tar() -> Path | None:
    for c in (os.environ.get("CHUB_IMAGE_TAR"), home() / "current" / "images" / IMAGE_TAR_NAME,
              config.ROOT / "bundle" / "out" / IMAGE_TAR_NAME):
        if c and Path(c).is_file():
            return Path(c)
    return None


def _expected_image_id(tar: Path | None) -> str | None:
    if tar is None:
        return None
    idf = tar.with_suffix(".id")
    return idf.read_text().strip() if idf.exists() else None


def _cgroup_info() -> str:
    try:
        fs = subprocess.run(["stat", "-fc", "%T", "/sys/fs/cgroup"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return "v2" if fs == "cgroup2fs" else ("v1" if fs else "unknown")


def _limit_checks(res, cores: int, mem_mb: int, pids: int, cpuset: str) -> list[dict]:
    """Turn one probe run into pass/fail checks. Anything missing counts as failed (fail closed)."""
    if res.outcome != "ok" or not res.images or not isinstance(res.images[0].frame, dict):
        return [_check("limits_probe", False, f"The probe container did not run ({res.category}: {res.message}).",
                       "Check `chub logs engine`. On a machine with AppArmor or SELinux try `sudo chub use-crun`.")]
    p = res.images[0].frame.get("probe") or {}
    want_cpus = sorted(int(c) for c in cpuset.split(",") if c.isdigit())
    mem_ok = False
    with contextlib.suppress(ValueError):
        mem_ok = int(p.get("mem_max", "x")) == mem_mb * 1024 * 1024
    swap = str(p.get("swap_max", ""))
    checks = [
        _check("limit_network", p.get("net_dev") in (["lo"], []) and p.get("net_connect") != "ALLOWED",
               "The container has no network." if p.get("net_connect") != "ALLOWED" else "The container reached the network!",
               "Network isolation failed: do not run student code on this machine."),
        _check("limit_read_only", p.get("write_root") == "denied" and p.get("write_submission") == "denied",
               "The container cannot write to its file system.", "Read-only root failed: do not run student code here."),
        _check("limit_user_caps", p.get("uid") == 65534 and int(p.get("cap_eff") or "1", 16) == 0 and p.get("no_new_privs") == "1",
               "Runs as a nobody user with no privileges.", "Privilege drop failed: do not run student code here."),
        _check("limit_memory", mem_ok and (swap == "0" or swap.startswith("ERR")),
               f"Memory limit is {mem_mb} MB." if mem_ok else f"Memory limit not enforced (saw {p.get('mem_max')}).",
               "Memory limits need cgroup memory control. Enable it (Linux: boot option cgroup_enable=memory swapaccount=1) or use Windows/WSL."),
        _check("limit_pids", str(p.get("pids_max")) == str(pids) and 0 < int(p.get("threads_started", 999)) < pids,
               f"Process limit is {pids}; a thread storm stopped at {p.get('threads_started')}.",
               "The process limit is not enforced: the machine is open to fork bombs."),
        _check("limit_cpuset", p.get("affinity") == want_cpus, f"The container is pinned to core(s) {cpuset}.",
               "CPU pinning failed: timing would be unfair."),
    ]
    return checks


def selftest(cfg: config.Config, *, reload_image: bool = True, calibrate: bool = False, log=None) -> dict:
    """Prove this machine can run student code safely, then store the result in the DB settings.

    Returns {"ok", "checks": [{name, ok, level, detail, fix}], "echo_baseline_ms", "sandbox_ok", "image_id"}.
    Sets `sandbox_ok`; stores `echo_baseline_ms` when the tiny run worked; with calibrate=True also clears
    `needs_calibration` (the Admin calibrate button does that itself).
    """
    from . import runslots
    from .sandbox import Engine, Limits, run_snapshot
    from .scoring import parse, sn44

    say = log or (lambda s: None)
    checks: list[dict] = []
    add = checks.append
    info = {"cgroup": _cgroup_info(), "kernel": platform.release(), "python": platform.python_version(), "version": VERSION}

    # clock and disk (cheap, first)
    now = clock.ts()
    be = build_epoch()
    add(_check("clock", be - 86400 <= now <= be + 20 * 365 * 86400,
               f"The computer clock reads {clock.iso(now)[:16]} UTC.",
               "Set the date and time of this computer first (the bundle was built on "
               f"{clock.iso(be)[:10]}), then run the selftest again."))
    free_gb = shutil.disk_usage(cfg.data_dir).free / 1e9
    add(_check("disk", free_gb >= MIN_FREE_GB_FAIL, f"{free_gb:.0f} GB free in the data folder.",
               "Free some disk space: below 5 GB the hub stops uploads and evaluations (O-35).",
               level="pass" if free_gb >= MIN_FREE_GB_WARN else ("warn" if free_gb >= MIN_FREE_GB_FAIL else "fail")))

    engine = Engine(docker_bin=cfg.docker, docker_host=cfg.engine_host or None, image=cfg.sandbox_image)
    ping = engine.ping()
    add(_check("engine", ping, "The private container engine answers." if ping else "The container engine does not answer.",
               "Run `sudo chub start`, then `chub logs engine`."))
    image_id = None
    if ping:
        tar = find_image_tar()
        expected = _expected_image_id(tar)
        image_id = engine.image_id()
        reloaded = ""
        if (image_id is None or (expected and image_id != expected)) and reload_image and tar is not None:
            say(f"loading the sandbox image from {tar} ...")
            try:
                engine.load_image(tar)
                reloaded = " (reloaded from the bundled file)"
                image_id = engine.image_id()
            except Exception as e:                                  # EngineError, timeouts
                reloaded = f" (reload failed: {str(e)[:120]})"
        ok_img = image_id is not None and (not expected or image_id == expected)
        add(_check("sandbox_image", ok_img, (f"Image {cfg.sandbox_image} is present{reloaded}." if ok_img else
                                             f"Image {cfg.sandbox_image} is missing or different{reloaded}."),
                   "Run `sudo chub selftest` again, or load it by hand: docker -H unix:///run/chub-engine.sock load -i "
                   "/opt/challenge-hub/current/images/chub-sandbox-1.tar"))
    ok_engine = ping and checks[-1]["ok"]
    echo_ms = None
    sandbox_ok = False
    if ok_engine:
        per_run = max(1, min(int(db.get_setting("default_cores_per_run", 2)), len(runslots.allocator().cores)))
        tmp_root = Path(tempfile.mkdtemp(prefix="selftest-", dir=cfg.path("tmp")))
        try:
            with runslots.allocator().take(per_run, timeout=60, kind="selftest") as cpuset:
                mem_mb, pids = 256, 32
                lim = dict(cpuset=cpuset, memory_mb=mem_mb, pids=pids, tmpfs_mb=16, init_timeout_s=40, image_timeout_s=15)
                imgs, gts = make_selftest_images(8)
                say("probing the container limits ...")
                probe = _stage(tmp_root, "probe", PROBE_MINER)
                checks.extend(_limit_checks(run_snapshot(engine, probe, imgs[:1], Limits(**lim), run_label="selftest-probe"),
                                            per_run, mem_mb, pids, cpuset))
                say("checking that a memory hog is killed ...")
                hog = _stage(tmp_root, "hog", HOG_MINER)
                r = run_snapshot(engine, hog, imgs[:1], Limits(**{**lim, "memory_mb": 128}), run_label="selftest-hog")
                add(_check("limit_memory_enforced", r.outcome == "own_fail" and r.category == "oom",
                           "A program that eats too much memory is stopped." if r.category == "oom"
                           else f"A memory hog was not stopped (outcome {r.outcome}/{r.category}).",
                           "Memory limits are not enforced: do not run student code on this machine."))
                say("running a tiny sample miner and scoring it ...")
                tiny = _stage(tmp_root, "tiny", TINY_MINER)
                echoes, scored = [], None
                for i in range(3):
                    r = run_snapshot(engine, tiny, imgs, Limits(**lim), run_label=f"selftest-tiny{i}")
                    if r.outcome != "ok":
                        scored = f"run {i + 1} failed: {r.category} {r.message}"
                        break
                    if r.echo_ms is not None:
                        echoes.append(r.echo_ms)
                    if i == 0:
                        preds = {}
                        for im, g in zip(r.images, gts):
                            pf = parse.parse_frame(im.frame, g.w, g.h, 1, 100)
                            preds[g.ref] = [] if pf.structural_error else pf.boxes
                        pill = sn44.pillars(gts, preds, 1)
                        m = float(pill.get("map50", 0))
                        scored = None if m >= 95 else f"the sample miner scored only {m} of 100"
                ok_tiny = scored is None
                add(_check("sample_miner", ok_tiny, "A sample miner ran in the sandbox and scored correctly." if ok_tiny
                           else (scored or "failed"), "Check `chub logs engine` and run `chub selftest` again."))
                if ok_tiny and echoes:
                    echo_ms = round(statistics.median(echoes), 2)
        except TimeoutError:
            add(_check("limits_probe", False, "No free CPU core for the probe (an evaluation is running?).",
                       "Wait until the running evaluation finishes, then run the selftest again."))
        except Exception as e:                                       # engine died, docker error ... never raise to the caller
            add(_check("limits_probe", False, f"The probe stopped with an error: {type(e).__name__}: {str(e)[:160]}",
                       "Run `chub logs engine` and try again."))
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)
    core = [c for c in checks if c["level"] != "warn"]
    sandbox_ok = all(c["ok"] for c in core if c["name"] not in ("clock", "disk")) and ok_engine and echo_ms is not None
    ok = all(c["ok"] for c in core)
    result = {"ok": ok, "sandbox_ok": sandbox_ok, "checks": checks, "echo_baseline_ms": echo_ms, "image_id": image_id, "info": info,
              "at": clock.iso()}
    # store (O-08: a failed probe closes the sandbox)
    db.set_setting("sandbox_ok", bool(sandbox_ok))
    if echo_ms is not None and sandbox_ok:
        db.set_setting("echo_baseline_ms", echo_ms)
    if image_id:
        db.set_setting("sandbox_image_id", image_id)
    if calibrate and ok:
        db.set_setting("needs_calibration", False)
    db.set_setting("selftest_last", {"at": result["at"], "ok": ok, "failed": [c["name"] for c in checks if not c["ok"]]})
    return result


def _stage(root: Path, name: str, source: str) -> Path:
    d = root / name
    d.mkdir()
    (d / "miner.py").write_text(source)
    return d


def format_report(result: dict) -> str:
    mark = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}
    lines = []
    for c in result["checks"]:
        lines.append(f"  {mark[c['level']]}  {c['name']}: {c['detail']}")
        if not c["ok"] and c.get("fix"):
            lines.append(f"        What to do: {c['fix']}")
    lines.append("")
    lines.append("RESULT: " + ("PASS - this computer can run Challenge Hub safely."
                               if result["ok"] else "FAIL - student code will NOT be run until this is fixed."))
    if result.get("echo_baseline_ms") is not None:
        lines.append(f"Echo baseline: {result['echo_baseline_ms']} ms (saved).")
    return "\n".join(lines)


# ====================================================================================== backup / restore (O-39..O-43)
def _scan_digests(c: sqlite3.Connection) -> set[str]:
    """Every 64-hex string in a text column of any table: the blobs the database refers to."""
    found: set[str] = set()
    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        cols = [r[1] for r in c.execute(f'PRAGMA table_info("{t}")') if (r[2] or "").upper() in ("TEXT", "", "BLOB")]
        for col in cols:
            sel = f'SELECT "{col}" FROM "{t}" WHERE typeof("{col}")=\'text\' AND length("{col}")>=64'
            for (v,) in c.execute(sel):
                found.update(HEX64.findall(v))
    return found


def default_backup_dir(cfg: config.Config) -> Path:
    d = db.get_setting("backup_dir") if _db_ready() else None
    if d:
        return Path(d)
    h = home() / "backups"
    return h if h.parent.exists() and os.access(h.parent, os.W_OK) else cfg.path("backups")


def _db_ready() -> bool:
    try:
        db.conn()
        return True
    except RuntimeError:
        return False


def _same_disk(a: Path, b: Path) -> bool:
    with contextlib.suppress(OSError):
        return a.stat().st_dev == b.stat().st_dev
    return False


def backup(cfg: config.Config, dest: str | Path | None = None, *, tag: str = "manual", actor: dict | None = None,
           passphrase: str | None = None) -> dict:
    """Online backup into ONE file (.chubbak = tar): consistent DB copy, referenced blobs, config, hash manifest.

    O-41: with a passphrase (given, or `[backup] passphrase` in config.toml) the finished file is encrypted
    (hub/backup_crypt.py) and checked by decrypting it once before it gets its final name.

    `dest` is a folder (name is generated) or a file name. The file is written as .tmp, verified, then renamed,
    so a half backup never looks finished (O-39). Warns if the target is on the same disk as the data (O-40)."""
    _open_db(cfg)
    dest_p = Path(dest) if dest else default_backup_dir(cfg)
    if dest_p.suffix == BACKUP_SUFFIX:
        out_dir, out = dest_p.parent, dest_p
    else:
        out_dir = dest_p
        stamp = clock.now().strftime("%Y%m%d-%H%M%S")
        out = out_dir / f"chub-backup-{stamp}-{tag}{BACKUP_SUFFIX}"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise OpsError(f"Cannot use the backup folder {out_dir}: {e.strerror}. Is the USB stick plugged in?")
    if not os.access(out_dir, os.W_OK):
        raise OpsError(f"The backup folder {out_dir} is not writable. Is the USB stick plugged in and not read-only?")
    warnings = []
    if _same_disk(out_dir, cfg.data_dir):
        warnings.append("same_disk: this backup is on the same disk as the data. Copy it to a USB stick as well.")
    tmpdb = Path(tempfile.mkdtemp(prefix="bk-", dir=cfg.path("tmp")))
    tmp_out = out.with_name(out.name + ".tmp")
    try:
        db_copy = tmpdb / "hub.sqlite"
        db.backup_to(db_copy)                                       # integrity_check inside (O-39)
        s = sqlite3.connect(str(db_copy))
        try:
            schema = int(s.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0])
            digests = _scan_digests(s)
            machine = (s.execute("SELECT value FROM meta WHERE key='machine_id'").fetchone() or [""])[0]
        finally:
            s.close()
        blob_root = cfg.path("blobs")
        present = {}
        for d in digests:
            p = blob_root / d[:2] / d[2:]
            if p.is_file():
                present[d] = p
        all_blobs = sum(1 for _ in blob_root.glob("??/*") if _.is_file())
        need = db_copy.stat().st_size + sum(p.stat().st_size for p in present.values())
        if passphrase is None:
            passphrase = cfg.backup_passphrase or None
        if shutil.disk_usage(out_dir).free < need * (2.1 if passphrase else 1.05) + (50 << 20):
            raise OpsError(f"Not enough free space in {out_dir} for this backup (needs about {need >> 20} MB).")
        files: dict[str, dict] = {}

        def add(tar: tarfile.TarFile, src: Path, arc: str) -> None:
            files[arc] = {"sha256": _sha256_file(src), "size": src.stat().st_size}
            ti = tar.gettarinfo(str(src), arcname=arc)
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            ti.mode = 0o600
            with open(src, "rb") as f:
                tar.addfile(ti, f)

        with tarfile.open(tmp_out, "w") as tar:
            add(tar, db_copy, "db/hub.sqlite")
            if cfg.path("config.toml").exists():
                add(tar, cfg.path("config.toml"), "config/config.toml")
            for cert in sorted(cfg.path("certs").glob("*.pem")) if cfg.path("certs").exists() else []:
                add(tar, cert, f"certs/{cert.name}")
            for d, p in sorted(present.items()):
                add(tar, p, f"blobs/{d[:2]}/{d[2:]}")
            man = {"format": FORMAT, "app_version": VERSION, "schema_version": schema, "created_at": clock.iso(),
                   "machine_id": machine, "tag": tag, "blobs": len(present), "blobs_skipped_unreferenced": all_blobs - len(present),
                   "blobs_missing": len(digests) - len(present), "files": files}
            raw = json.dumps(man, indent=1, sort_keys=True).encode()
            ti = tarfile.TarInfo("manifest.json")
            ti.size, ti.mtime, ti.mode = len(raw), int(clock.ts()), 0o600
            tar.addfile(ti, io.BytesIO(raw))
        with open(tmp_out, "rb") as f:
            os.fsync(f.fileno())
        v = verify_backup(tmp_out)
        if not v["ok"]:
            raise OpsError("The new backup failed its own check: " + "; ".join(v["problems"][:3]))
        if passphrase:                                              # O-41: encrypt, then prove it decrypts
            from . import backup_crypt
            enc = out.with_name(out.name + ".enc.tmp")
            try:
                backup_crypt.encrypt_file(tmp_out, enc, passphrase)
                backup_crypt.verify_passphrase_and_integrity(enc, passphrase)
            except backup_crypt.BackupCryptError as e:
                with contextlib.suppress(OSError):
                    enc.unlink()
                raise OpsError(str(e))
            os.replace(enc, tmp_out)
        os.replace(tmp_out, out)
        os.chmod(out, 0o600)                                        # it holds the Gogs token and hidden labels (O-41)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_out.unlink()
        raise
    finally:
        shutil.rmtree(tmpdb, ignore_errors=True)
    size = out.stat().st_size
    from . import audit                                             # O-41 / A-07: every backup is audited
    audit.log("ops.backup", actor=actor, object_kind="backup", object_id=out.name,
              after={"path": str(out), "bytes": size, "tag": tag, "blobs": len(present), "encrypted": bool(passphrase)})
    return {"path": str(out), "bytes": size, "schema_version": schema, "blobs": len(present),
            "warnings": warnings, "at": clock.iso(), "encrypted": bool(passphrase)}


def verify_backup(path: str | Path, passphrase: str | None = None, tmp_dir: str | Path | None = None) -> dict:
    """Check every file against the manifest and run PRAGMA integrity_check on the contained database.
    An encrypted backup (O-41) is decrypted to a temporary file first; without the passphrase it cannot be checked."""
    from . import backup_crypt
    if backup_crypt.is_encrypted(path):
        if not passphrase:
            return {"ok": False, "encrypted": True, "manifest": {},
                    "problems": ["this backup is encrypted: give its passphrase to check it"]}
        td = Path(tempfile.mkdtemp(prefix="verify-", dir=str(tmp_dir) if tmp_dir else None))
        try:
            plain = td / "plain.chubbak"
            try:
                backup_crypt.decrypt_file(path, plain, passphrase)
            except backup_crypt.BackupCryptError as e:
                return {"ok": False, "encrypted": True, "manifest": {}, "problems": [str(e)],
                        "wrong_passphrase": isinstance(e, backup_crypt.WrongPassphrase)}
            return {**verify_backup(plain), "encrypted": True}
        finally:
            shutil.rmtree(td, ignore_errors=True)
    problems: list[str] = []
    man: dict = {}
    try:
        with tarfile.open(path, "r") as tar:
            m = tar.extractfile("manifest.json")
            man = json.loads(m.read()) if m else {}
            want = man.get("files", {})
            seen = set()
            for ti in tar:
                if ti.name == "manifest.json" or not ti.isfile():
                    continue
                seen.add(ti.name)
                h = hashlib.sha256()
                f = tar.extractfile(ti)
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
                if ti.name not in want:
                    problems.append(f"unexpected file {ti.name}")
                elif want[ti.name]["sha256"] != h.hexdigest():
                    problems.append(f"damaged file {ti.name}")
            for name in want:
                if name not in seen:
                    problems.append(f"missing file {name}")
            if "db/hub.sqlite" in seen:
                with tempfile.TemporaryDirectory() as td:
                    dbp = Path(td) / "hub.sqlite"
                    src = tar.extractfile("db/hub.sqlite")
                    with open(dbp, "wb") as out:
                        shutil.copyfileobj(src, out)
                    c = sqlite3.connect(str(dbp))
                    try:
                        r = c.execute("PRAGMA integrity_check").fetchone()[0]
                    finally:
                        c.close()
                    if r != "ok":
                        problems.append(f"database integrity check: {r}")
    except (OSError, tarfile.TarError, KeyError, ValueError) as e:
        problems.append(f"cannot read the backup: {type(e).__name__}: {e}")
    return {"ok": not problems, "problems": problems, "manifest": man}


def latest_backup(cfg: config.Config | None = None, dirs: list[Path] | None = None) -> Path | None:
    cands: list[Path] = []
    for d in dirs or [home() / "backups", *( [cfg.path("backups")] if cfg else [] )]:
        if d.is_dir():
            cands += [p for p in d.glob("*" + BACKUP_SUFFIX) if p.is_file()]
    return max(cands, key=lambda p: p.stat().st_mtime, default=None)


def _newest_schema() -> int:
    m = db.migrations()
    return m[-1][0] if m else 0


def restore(cfg: config.Config, src: str | Path, *, keep_machine: bool = False, migrate: bool = True,
            passphrase: str | None = None) -> dict:
    """O-41: an encrypted backup is first decrypted into data/tmp (never moved aside by the restore, and removed
    afterwards); the passphrase is the given one, else this machine's `[backup] passphrase`."""
    from . import backup_crypt
    src = Path(src)
    if not src.is_file():
        raise OpsError(f"Backup file not found: {src}")
    if not backup_crypt.is_encrypted(src):
        return _restore_plain(cfg, src, src, keep_machine=keep_machine, migrate=migrate)
    pw = passphrase or cfg.backup_passphrase
    if not pw:
        raise OpsError("This backup is encrypted. Run:  chub restore FILE --passphrase   (it asks for the passphrase).")
    td = Path(tempfile.mkdtemp(prefix="restore-", dir=str(cfg.path("tmp"))))
    try:
        plain = td / src.name
        try:
            backup_crypt.decrypt_file(src, plain, pw)
        except backup_crypt.WrongPassphrase:
            raise OpsError("Wrong passphrase for this backup. Nothing was changed.")
        except backup_crypt.BackupCryptError as e:
            raise OpsError(f"{e} Nothing was changed.")
        return _restore_plain(cfg, plain, src, keep_machine=keep_machine, migrate=migrate)
    finally:
        shutil.rmtree(td, ignore_errors=True)


def _restore_plain(cfg: config.Config, src: Path, shown: Path, *, keep_machine: bool, migrate: bool) -> dict:
    """Put a (plain) backup back (hub must be stopped). Refuses a backup from a newer version (O-43), migrates an older one.

    The current data is moved to data/before-restore-<time>/, never deleted. A different machine means: sessions are
    reset and `needs_calibration` is set, so evals wait for the teacher's calibration (O-42).
    migrate=False (used by rollback) leaves the database at the backup's own version: the OLDER program that is
    being brought back must be able to open it, and this (newer) code would migrate it forward again."""
    lock = open(cfg.path("hub.lock"), "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        raise OpsError("Challenge Hub is running. Stop it first (chub stop), then restore.")
    try:
        v = verify_backup(src)
        if not v["ok"]:
            raise OpsError("This backup file is damaged: " + "; ".join(v["problems"][:3]))
        man = v["manifest"]
        if man.get("format") != FORMAT:
            raise OpsError("This backup has an unknown format. Use the Challenge Hub version that made it.")
        if int(man["schema_version"]) > _newest_schema():
            raise OpsError(f"This backup is from a newer Challenge Hub (database version {man['schema_version']}, this program "
                           f"knows {_newest_schema()}). Install the newer version first.")
        stamp = clock.now().strftime("%Y%m%d-%H%M%S")
        stage = cfg.data_dir / f".restore-{stamp}"
        old = cfg.data_dir / f"before-restore-{stamp}"
        try:
            stage.mkdir()
            with tarfile.open(src, "r") as tar:
                for ti in tar:
                    if not ti.isfile() or ti.name == "manifest.json":
                        continue
                    parts = Path(ti.name).parts
                    if ".." in parts or ti.name.startswith("/"):
                        raise OpsError("The backup contains an unsafe path.")
                    dst = stage / ti.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with open(dst, "wb") as f:
                        shutil.copyfileobj(tar.extractfile(ti), f)
            cur_cfg = _current_engine_settings(cfg)
            old.mkdir()
            for name in ("hub.sqlite", "hub.sqlite-wal", "hub.sqlite-shm", "blobs", "config.toml"):
                p = cfg.data_dir / name
                if p.exists():
                    os.rename(p, old / name)
            os.rename(stage / "db" / "hub.sqlite", cfg.db_path)
            if (stage / "config" / "config.toml").exists():
                os.rename(stage / "config" / "config.toml", cfg.path("config.toml"))
                with contextlib.suppress(OSError):
                    os.chmod(cfg.path("config.toml"), 0o600)
            (cfg.path("blobs")).mkdir(exist_ok=True)
            if (stage / "blobs").exists():
                for sub in (stage / "blobs").iterdir():
                    os.rename(sub, cfg.path("blobs") / sub.name)
            if (stage / "certs").exists():
                cfg.path("certs").mkdir(exist_ok=True)
                for pem in (stage / "certs").iterdir():
                    os.replace(pem, cfg.path("certs") / pem.name)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        # the engine and port belong to THIS machine, not to the backup
        c2 = config.load(cfg.data_dir)
        for (sec, key), val in cur_cfg.items():
            config.set_value(c2, sec, key, val)
        if not migrate:
            c = sqlite3.connect(str(cfg.db_path), timeout=30)
            try:
                if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise OpsError("The restored database failed its check.")
                for t in ("sessions", "throttle"):
                    c.execute(f"DELETE FROM {t}")
                c.commit()
            finally:
                c.close()
            moved = False
        else:
            db.init(cfg.db_path)                                    # applies newer migrations to an older backup
            q = db.one("PRAGMA quick_check")[0]
            if q != "ok":
                raise OpsError(f"The restored database failed its check: {q}")
            from . import audit, machine
            moved = False
            with db.tx():
                db.run("DELETE FROM sessions")                      # O-42: sessions reset
                db.run("DELETE FROM throttle")
                r = db.one("SELECT value FROM meta WHERE key='machine_id'")
                if not keep_machine and (r is None or r["value"] != machine.fingerprint()):
                    moved = True
                    db.set_setting("needs_calibration", True)
                    db.set_setting("sandbox_ok", False)
                audit.log("ops.restore", object_kind="backup", object_id=shown.name,
                          after={"schema": man["schema_version"], "from_version": man["app_version"], "new_machine": moved})
        _chown_like(cfg.data_dir, cfg.data_dir)
        return {"restored_from": str(shown), "schema_version": man["schema_version"], "app_version": man["app_version"],
                "new_machine": moved, "old_data_moved_to": str(old),
                "next": "Start the hub, sign in as teacher and run Admin > Health > Calibrate before evaluations resume."
                if moved else "Start the hub (chub start)."}
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def _current_engine_settings(cfg: config.Config) -> dict:
    out = {}
    f = cfg.path("config.toml")
    if f.exists():
        with contextlib.suppress(Exception):
            d = tomllib.loads(f.read_text(encoding="utf-8-sig"))
            for sec, key in (("engine", "docker"), ("engine", "host"), ("engine", "sandbox_image"), ("engine", "eval_cores"),
                             ("server", "port"), ("server", "host")):
                if key in d.get(sec, {}):
                    out[(sec, key)] = d[sec][key]
    return out


def prune_backups(dir_: Path, daily: int = 7, weekly: int = 4) -> list[str]:
    """Keep the newest `daily` days and, beyond them, one backup per week for `weekly` weeks (O-40)."""
    files = sorted((p for p in dir_.glob("*" + BACKUP_SUFFIX)), key=lambda p: p.stat().st_mtime, reverse=True)
    keep, days, weeks = set(), {}, {}
    for p in files:
        t = time.gmtime(p.stat().st_mtime)
        day = (t.tm_year, t.tm_yday)
        week = (t.tm_year, t.tm_yday // 7)
        if len(days) < daily and day not in days:
            days[day] = p
            keep.add(p)
        elif day not in days and len(weeks) < weekly and week not in weeks and week not in {(d[0], d[1] // 7) for d in days}:
            weeks[week] = p
            keep.add(p)
    gone = []
    for p in files:
        if p not in keep and "pre-upgrade" not in p.name:
            with contextlib.suppress(OSError):
                p.unlink()
                gone.append(p.name)
    return gone


def nightly(cfg: config.Config) -> dict:
    """What the nightly timer runs: backup, prune, remember the outcome for the Admin banner (O-40)."""
    _open_db(cfg)
    try:
        r = backup(cfg, tag="nightly")                              # uses [backup] passphrase when set (O-41)
        gone = prune_backups(Path(r["path"]).parent)
        try:
            retention(cfg)                                           # O-47 runs with the nightly job
        except Exception:                                            # a retention problem must not hide a good backup
            pass
        db.set_setting("backup_status", {"ok": True, "at": r["at"], "path": r["path"], "warnings": r["warnings"], "pruned": len(gone)})
        return r
    except (OpsError, OSError) as e:
        db.set_setting("backup_status", {"ok": False, "at": clock.iso(), "error": str(e)[:300]})
        raise OpsError(f"Nightly backup failed: {e}")


# ====================================================================================== upgrade, rollback (O-44)
def idle_check(cfg: config.Config) -> list[str]:
    """What is running right now that an upgrade must not interrupt. Empty list = safe."""
    if not cfg.db_path.exists():
        return []
    _open_db(cfg)
    busy = []
    # An eval whose deadline passed and that has no live job left is stuck after a crash, not running: it must not
    # block the upgrade that brings the fix (found in the offline rehearsal); the hub closes it as "server restart".
    now = clock.iso()
    n = db.scalar("SELECT count(*) FROM evals e WHERE e.state='rescoring' OR (e.state='running' AND ("
                  " e.deadline_at IS NULL OR e.deadline_at > ? OR EXISTS (SELECT 1 FROM jobs j JOIN eval_results r"
                  " ON j.idem_key = 'eval_run:' || r.id WHERE r.eval_id = e.id AND (j.state = 'queued' OR"
                  " (j.state = 'running' AND j.lease_until > ?)))))", (now, now), default=0)
    if n:
        busy.append(f"{n} evaluation(s) are running")
    n = db.scalar("SELECT count(*) FROM challenges WHERE state IN ('ending','final_running')", default=0)
    if n:
        busy.append(f"{n} challenge(s) are in the final evaluation")
    return busy


def upgrade_guard(cfg: config.Config, *, force: bool = False) -> dict:
    """Run before files are replaced: refuse during an eval or the final, then take a backup (O-44)."""
    busy = idle_check(cfg)
    if busy and not force:
        raise OpsError("Not now: " + "; ".join(busy) + ". Wait until they finish (or pause the challenge), then try again."
                       " If the board shows an eval running much longer than usual, restart the hub first"
                       " (chub stop, then chub start): that closes an eval left behind by a crash.")
    out = {"backup": None}
    if cfg.db_path.exists():
        bdir = home() / "backups"
        bdir = bdir if bdir.parent.exists() else cfg.path("backups")
        out["backup"] = backup(cfg, bdir, tag="pre-upgrade")["path"]
        rec = {"path": out["backup"], "schema_version": db.schema_version(), "at": clock.iso()}
        (bdir / "pre-upgrade.json").write_text(json.dumps(rec))     # the hub user can write here; state.json is root-only
    return out


def verify_manifest(root: str | Path, prefix: str = "", manifest: str = "MANIFEST.sha256") -> list[str]:
    """Names of damaged or missing files (O-01). Only lines whose path starts with `prefix` are checked."""
    root = Path(root)
    mf = root / manifest
    if not mf.exists():
        return [f"{manifest} (the list of checksums is missing)"]
    bad = []
    for line in mf.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, name = line.partition("  ")
        name = name.lstrip("*")
        if not name.startswith(prefix):
            continue
        p = root / name
        if not p.is_file():
            bad.append(f"{name} (missing)")
        elif _sha256_file(p) != digest:
            bad.append(f"{name} (damaged)")
    return bad


def upgrade(cfg: config.Config, bundle: str | Path, *, force: bool = False) -> dict:
    """Upgrade from a newer USB folder: verify it, guard (idle + backup), then let its install.sh swap the files."""
    b = Path(bundle)
    sh = b / "linux" / "install.sh"
    if not sh.exists():
        raise OpsError(f"{b} is not a Challenge Hub bundle folder (linux/install.sh not found).")
    bad = verify_manifest(b, "linux/")
    if bad:
        raise OpsError("The USB copy is damaged. Copy the folder again. Bad files:\n  " + "\n  ".join(bad[:10]))
    guard = upgrade_guard(cfg, force=force)
    cp = subprocess.run(["bash", str(sh), "--yes", "--prepared"], check=False)
    if cp.returncode != 0:
        raise OpsError(f"The installer stopped with code {cp.returncode}. Your data is safe; a backup is at {guard['backup']}.")
    return {"ok": True, "backup": guard["backup"]}


def _max_migration(release: Path) -> int:
    nums = [int(p.name.split("_", 1)[0]) for p in (release / "app" / "hub" / "migrations").glob("*.sql")]
    return max(nums, default=0)


def rollback(cfg: config.Config) -> dict:
    """Go back to the previous release (hub must be stopped). If the database was migrated by the newer version,
    the automatic backup taken before the upgrade is restored: changes made since then are lost (said clearly)."""
    h = home()
    prev, cur = h / "previous", h / "current"
    if not prev.exists():
        raise OpsError("There is no previous version to go back to.")
    if _hub_running(cfg):
        raise OpsError("Challenge Hub is running. Stop it first (chub stop).")
    prev_r, cur_r = prev.resolve(), cur.resolve()
    st = read_state()
    note = "No data was changed."
    db_schema = 0
    if cfg.db_path.exists():
        c = sqlite3.connect(str(cfg.db_path))
        try:
            r = c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            db_schema = int(r[0]) if r else 0
        finally:
            c.close()
    restored = None
    if db_schema > _max_migration(prev_r):
        bk = None
        for rec_file in (h / "backups" / "pre-upgrade.json", cfg.path("backups") / "pre-upgrade.json"):
            with contextlib.suppress(OSError, ValueError, KeyError):
                bk = json.loads(rec_file.read_text())["path"]
                break
        bk = bk or st.get("pre_upgrade_backup")
        if not bk or not Path(bk).is_file():
            raise OpsError("The old version cannot read the current database and the automatic backup from before the "
                           "upgrade is missing. Do not roll back; ask for help.")
        restored = restore(cfg, bk, keep_machine=True, migrate=False)
        note = f"The database was restored from the backup made before the upgrade ({bk}). Work done after the upgrade is lost."
    for link, target in ((cur, prev_r), (prev, cur_r)):
        tmp = link.with_name(link.name + ".new")
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        os.symlink(target, tmp)
        os.replace(tmp, link)
    st.update({"current": prev_r.name, "previous": cur_r.name})
    write_state(st)
    return {"now": prev_r.name, "was": cur_r.name, "note": note, "restored": bool(restored)}


# ====================================================================================== retention (O-47)
def retention(cfg: config.Config) -> dict:
    """Predictions 180 days after finalize, rejected inbox 30 days; audit and summaries are kept forever."""
    _open_db(cfg)
    from . import audit
    from .blobs import BlobStore
    from .gt import store
    out = {"predictions_cleared": 0, "blobs_deleted": 0, "rejected_purged": 0, "quarantine_purged": 0}
    cutoff = clock.iso(clock.ts() - RETENTION_PRED_DAYS * 86400)
    rows = db.all("SELECT r.id, r.preds_blob FROM eval_results r JOIN evals e ON e.id=r.eval_id "
                  "JOIN challenges c ON c.id=e.challenge_id WHERE c.state IN ('finalized','archived') "
                  "AND c.finalized_at IS NOT NULL AND c.finalized_at<=? AND r.preds_blob IS NOT NULL", (cutoff,))
    cand = {r["preds_blob"] for r in rows}
    if rows:
        with db.tx():
            db.run(f"UPDATE eval_results SET preds_blob=NULL WHERE id IN ({','.join('?' * len(rows))})", tuple(r["id"] for r in rows))
            audit.log("ops.retention", object_kind="eval_results", object_id="preds", after={"cleared": len(rows)})
        out["predictions_cleared"] = len(rows)
        keep = _scan_digests(db.conn())
        blobs = BlobStore(cfg.path("blobs"))
        for d in cand - keep:
            if blobs.has(d):
                blobs.delete(d)
                out["blobs_deleted"] += 1
    blobs = BlobStore(cfg.path("blobs"))
    rcut = clock.iso(clock.ts() - RETENTION_REJECTED_DAYS * 86400)
    for r in db.all("SELECT DISTINCT i.id FROM images i JOIN contributions c ON c.image_id=i.id WHERE i.status='rejected' "
                    "AND c.state='rejected' AND c.decided_at IS NOT NULL AND c.decided_at<=?", (rcut,)):
        try:
            store.purge(blobs, r["id"], None, "rejected inbox expired (O-47)")
            out["rejected_purged"] += 1
        except Exception:
            pass                                                    # still referenced: keep it
    out["quarantine_purged"] = len(store.purge_expired(blobs)["purged"])
    return out


# ====================================================================================== status, diagnostics, small helpers
def status(cfg: config.Config) -> dict:
    out = {"version": VERSION, "data_dir": str(cfg.data_dir), "port": cfg.port, "hub_running": _hub_running(cfg),
           "release": read_state().get("current"), "previous": read_state().get("previous")}
    if cfg.db_path.exists():
        _open_db(cfg)
        out.update({"schema_version": db.schema_version(), "sandbox_ok": bool(db.get_setting("sandbox_ok", False)),
                    "needs_calibration": bool(db.get_setting("needs_calibration", False)),
                    "echo_baseline_ms": db.get_setting("echo_baseline_ms"), "per_ip_limits": bool(db.get_setting("per_ip_limits", True)),
                    "selftest_last": db.get_setting("selftest_last"), "backup_status": db.get_setting("backup_status"),
                    "challenges_running": db.scalar("SELECT count(*) FROM challenges WHERE state IN ('open','paused','ending','final_running')", default=0)})
    du = shutil.disk_usage(cfg.data_dir)
    out["disk_free_gb"] = round(du.free / 1e9, 1)
    lb = latest_backup(cfg)
    out["latest_backup"] = {"path": str(lb), "age_h": round((time.time() - lb.stat().st_mtime) / 3600, 1)} if lb else None
    return out


def https_off(cfg: config.Config) -> dict:
    """Switch HTTPS off after a bad certificate (O-29): certificates are moved aside, never deleted."""
    moved = []
    certs = cfg.path("certs")
    stamp = clock.now().strftime("%Y%m%d-%H%M%S")
    for name in ("cert.pem", "key.pem"):
        p = certs / name
        if p.exists():
            dst = certs / f"disabled-{stamp}"
            dst.mkdir(exist_ok=True)
            os.rename(p, dst / name)
            moved.append(name)
    for key in ("https_cert", "https_key"):
        config.set_value(cfg, "server", key, "")
    return {"moved": moved, "next": "Restart the hub (chub restart). It now serves plain HTTP."}


def set_setting_cli(cfg: config.Config, key: str, value: str) -> dict:
    """Only settings that the Windows selftest or the teacher need to change from outside (S-02)."""
    if key not in PER_IP_SETTING_ALLOWED:
        raise OpsError(f"Setting '{key}' cannot be changed from the command line. Allowed: {', '.join(PER_IP_SETTING_ALLOWED)}")
    _open_db(cfg)
    v = value.lower() in ("1", "true", "yes", "on")
    db.set_setting(key, v)
    return {key: v}


def diagnostics(cfg: config.Config, dest: str | Path | None = None) -> dict:
    """A zip the teacher can send for help. No tokens, passwords, hashes, session data or images (O-57)."""
    _open_db(cfg)
    stamp = clock.now().strftime("%Y%m%d-%H%M%S")
    d = Path(dest) if dest else cfg.path("backups")
    if d.suffix == ".zip":
        d.parent.mkdir(parents=True, exist_ok=True)
        out = d
    else:
        d.mkdir(parents=True, exist_ok=True)
        out = d / f"chub-diagnostics-{stamp}.zip"
    from .logsafe import hide
    scrub = lambda s: hide(SECRET_VALUE.sub(r"\1\2<hidden>", s))      # also ?k= / &token= in old log lines

    def run(cmd, t=10):
        try:
            cp = subprocess.run(cmd, capture_output=True, text=True, timeout=t)
            return scrub((cp.stdout + cp.stderr)[-6000:])
        except (OSError, subprocess.SubprocessError) as e:
            return f"({type(e).__name__})"

    settings = {r["key"]: ("<hidden>" if SECRET_KEY.search(r["key"]) else db.loads(r["value"]))
                for r in db.all("SELECT key, value FROM settings")}
    counts = {}
    for (t,) in db.conn().execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        if t not in ("sessions", "throttle", "verify_codes"):
            counts[t] = db.scalar(f'SELECT count(*) FROM "{t}"', default=0)
    from . import audit
    cfg_text = scrub(cfg.path("config.toml").read_text(encoding="utf-8-sig")) if cfg.path("config.toml").exists() else ""
    cfg_text = re.sub(r'(?m)^(bot_token\s*=\s*).*$', r'\1"<hidden>"', cfg_text)
    cfg_text = re.sub(r'(?m)^(passphrase\s*=\s*).*$', r'\1"<hidden>"', cfg_text)       # O-41
    parts = {
        "README.txt": "Challenge Hub diagnostics. No passwords, tokens, session data, hashes or student files are inside.\n",
        "status.json": json.dumps(status(cfg), indent=1, default=str),
        "settings.json": json.dumps(settings, indent=1, default=str),
        "table_counts.json": json.dumps(counts, indent=1),
        "config.toml": cfg_text,
        "audit_chain.txt": "intact" if audit.verify_chain()[0] else f"BROKEN at row {audit.verify_chain()[1]}",
        "system.txt": "\n".join([platform.platform(), f"cpus={os.cpu_count()}", f"cgroup={_cgroup_info()}",
                                 run(["uname", "-a"]), run(["df", "-h", str(cfg.data_dir)]), run(["free", "-m"]),
                                 run(["cat", "/etc/os-release"])]),
        "engine.txt": run([cfg.docker, "version"]) + run([cfg.docker, "info", "--format", "{{.Driver}} {{.CgroupVersion}} {{.CgroupDriver}} {{.SecurityOptions}}"]),
        "selftest_last.json": json.dumps(db.get_setting("selftest_last"), default=str),
    }
    logs = cfg.path("logs")
    for name in ("hub.log", "engine.log"):
        for p in (logs / name, home() / "logs" / name):
            if p.exists():
                parts[f"logs/{name}"] = scrub("\n".join(p.read_text(errors="replace").splitlines()[-1500:]))
                break
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    os.chmod(out, 0o600)
    return {"path": str(out), "bytes": out.stat().st_size}


# ====================================================================================== command line (register in cli.py)
def _cfg_db(args) -> config.Config:
    return config.load_or_exit(args.data)


def _fail(e: Exception) -> int:
    print(f"Problem: {e}", file=sys.stderr)
    return 1


def _run(fn):
    def wrapper(args) -> int:
        try:
            return fn(args) or 0
        except OpsError as e:
            return _fail(e)
    return wrapper


def register(sub: argparse._SubParsersAction) -> None:
    """Add the operations commands to the `python -m hub` parser (called once from hub/cli.py main())."""
    def add(name, fn, *a, help=None):
        p = sub.add_parser(name, help=help)
        for args_, kw in a:
            p.add_argument(*args_, **kw)
        p.set_defaults(fn=_run(fn))
        return p

    def c_selftest(args):
        cfg = _cfg_db(args)
        _open_db(cfg)
        res = selftest(cfg, reload_image=not args.no_reload, calibrate=args.calibrate, log=None if args.json else print)
        print(json.dumps(res, indent=1) if args.json else format_report(res))
        return 0 if res["ok"] else 1

    add("selftest", c_selftest, (("--json",), {"action": "store_true"}), (("--no-reload",), {"action": "store_true"}),
        (("--calibrate",), {"action": "store_true", "help": "also clear needs_calibration on success"}),
        help="check this machine: engine, sandbox limits, sample miner")

    def _ask(prompt: str, twice: bool) -> str:
        import getpass
        p1 = getpass.getpass(prompt)
        if twice and getpass.getpass("Again: ") != p1:
            raise OpsError("The two passphrases differ. Nothing was written.")
        return p1

    def _passphrase(args, *, twice: bool) -> str | None:
        """O-41: --passphrase VALUE, --passphrase (asks, no echo), or CHUB_BACKUP_PASSPHRASE; None = config default."""
        v = getattr(args, "passphrase", None)
        if v == "ASK":
            v = _ask("Backup passphrase: ", twice)
        v = v or os.environ.get("CHUB_BACKUP_PASSPHRASE") or None
        if v:
            from . import backup_crypt
            try:
                backup_crypt.check_passphrase(v)
            except backup_crypt.BackupCryptError as e:
                raise OpsError(str(e))
        return v

    def c_backup(args):
        cfg = _cfg_db(args)
        r = nightly(cfg) if args.nightly else backup(cfg, args.dest, tag=args.tag, passphrase=_passphrase(args, twice=True))
        print(f"Backup written: {r['path']} ({r['bytes'] >> 20} MB, database version {r['schema_version']}, {r['blobs']} files"
              f"{', encrypted' if r.get('encrypted') else ''})")
        for w in r["warnings"]:
            print("Warning:", w)
        return 0

    add("backup", c_backup, (("dest",), {"nargs": "?", "help": "folder or file.chubbak (default: backups folder)"}),
        (("--tag",), {"default": "manual"}), (("--nightly",), {"action": "store_true"}),
        (("--passphrase",), {"nargs": "?", "const": "ASK", "help": "encrypt with a passphrase (asks if no value; "
                             "default: [backup] passphrase from config.toml)"}),
        help="online backup, safe while running")

    def c_restore(args):
        cfg = _cfg_db(args)
        src = args.src or (str(latest_backup(cfg)) if args.latest else None)
        if not src or src == "None":
            raise OpsError("Say which backup: chub restore FILE.chubbak   or   chub restore --latest")
        from . import backup_crypt
        pw = _passphrase(args, twice=False)
        if not pw and backup_crypt.is_encrypted(src) and not cfg.backup_passphrase and sys.stdin.isatty():
            pw = _ask("This backup is encrypted. Passphrase: ", False)
        r = restore(cfg, src, passphrase=pw)
        print(f"Restored {r['restored_from']}.\nThe old data was kept in {r['old_data_moved_to']}.\n{r['next']}")
        return 0

    add("restore", c_restore, (("src",), {"nargs": "?"}), (("--latest",), {"action": "store_true"}),
        (("--passphrase",), {"nargs": "?", "const": "ASK", "help": "for an encrypted backup (asks if no value)"}),
        help="restore a backup (hub stopped)")

    def c_upgrade(args):
        r = upgrade(_cfg_db(args), args.bundle, force=args.force)
        print("Upgrade finished. Backup before the upgrade:", r["backup"])

    add("upgrade", c_upgrade, (("bundle",), {}), (("--force",), {"action": "store_true"}), help="upgrade from a USB folder")

    def c_guard(args):
        r = upgrade_guard(_cfg_db(args), force=args.force)
        print("Backup before upgrade:", r["backup"] or "(no database yet)")

    add("upgrade-guard", c_guard, (("--force",), {"action": "store_true"}), help="used by install.sh: idle check + backup")

    def c_rollback(args):
        r = rollback(_cfg_db(args))
        print(f"Rolled back: now {r['now']} (was {r['was']}). {r['note']}")

    add("rollback", c_rollback, help="go back to the previous version")

    def c_retention(args):
        print(json.dumps(retention(_cfg_db(args))))

    add("retention", c_retention, help="delete old data per the retention rules")

    def c_diag(args):
        r = diagnostics(_cfg_db(args), args.dest)
        print(f"Diagnostics written: {r['path']} ({r['bytes'] >> 10} KB). It has no passwords or tokens.")

    add("diagnostics", c_diag, (("dest",), {"nargs": "?"}), help="zip for getting help")

    def c_status(args):
        r = status(_cfg_db(args))
        print(json.dumps(r, indent=1, default=str) if args.json else "\n".join(f"{k}: {v}" for k, v in r.items()))

    add("status", c_status, (("--json",), {"action": "store_true"}))

    def c_https(args):
        r = https_off(_cfg_db(args))
        print("HTTPS switched off.", r["next"])

    add("https-off", c_https, help="serve plain HTTP again")

    def c_set(args):
        print(json.dumps(set_setting_cli(_cfg_db(args), args.key, args.value)))

    add("set-setting", c_set, (("key",), {}), (("value",), {}), help="per_ip_limits true|false")

    def c_idle(args):
        busy = idle_check(_cfg_db(args))
        print("; ".join(busy) if busy else "idle")
        return 1 if busy else 0

    add("idle-check", c_idle)

    def c_cfgset(args):
        cfg = _cfg_db(args)
        val = json.loads(args.value) if args.json else args.value
        config.set_value(cfg, args.section, args.key, val)

    add("config-set", c_cfgset, (("section",), {}), (("key",), {}), (("value",), {}), (("--json",), {"action": "store_true"}),
        help="used by install.sh to write config.toml")


def main(argv: list[str] | None = None) -> int:
    """`python -m hub.ops <command>`: the same commands as `python -m hub <command>` once register() is called from
    hub/cli.py. The installed `chub` script uses this entry point, so it works with or without that registration."""
    p = argparse.ArgumentParser(prog="python -m hub.ops", description=f"Challenge Hub {VERSION} operations")
    p.add_argument("--data", help="data folder (default: ./data or $CHUB_DATA)")
    register(p.add_subparsers(dest="cmd", required=True))
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
