# Challenge Hub — architecture and module contracts

This file fixes the interfaces between modules so they can be built in parallel. Rules live in
`docs/edge-cases.md`; the overall plan in `docs/plan.md`.

## Process layout

```
uvicorn (one process)
 ├─ Starlette app (hub/app.py): /api/*, SPA (static/index.html), /static/*, /tv/<slug>
 ├─ background threads (started in lifespan):
 │   scheduler (hub/scheduler.py)  – opens eval slots, ends challenges, starts finals
 │   job workers (hub/jobs.py)      – lease jobs: fetch, check, load_test, eval_run, prelabel, rescore, import
 │   repo watch (hub/watch.py)      – polls Gogs branch heads every 5 min (all branches)
 │   housekeeping                   – sessions, tmp files, retention, backups
 └─ SQLite (data/hub.sqlite, WAL, synchronous=FULL, busy_timeout=30000)
sandbox: docker CLI → engine (dev: system docker; prod: chub-engine on unix:///run/chub-engine.sock)
```

## Data folder (`data/`, never in git)

```
data/config.toml        settings that need a restart (host, port, gogs url/aliases, bot token, engine socket, cores…)
data/hub.sqlite         database
data/blobs/ab/cdef…     content-addressed files (sha256): normalized images, thumbnails, snapshot files, logs, preds
data/snapshots/<commit_id>/   immutable copy of a commit's files (hard links into blobs where possible)
data/tmp/               uploads in progress, staging (cleaned hourly)
data/backups/           local backups (nightly copy target is configurable)
data/SETUP_CODE.txt     one-time first-teacher code (deleted after setup)
```

## Python package `hub/`

| Module | Responsibility |
|---|---|
| `clock.py` | `now()` (UTC datetime), `ts()` (float epoch), `monotonic()`; `use_fake(clock)` for tests |
| `config.py` | load/validate `data/config.toml`; defaults; exit code 3 on bad config |
| `db.py` | per-thread connections, `tx()` context manager, migrations from `hub/migrations/*.sql`, helpers `one/all/run/insert` |
| `audit.py` | append-only audit log with `prev_hash` chain; `audit.log(actor, action, obj, before, after, reason, batch)` |
| `security.py` | scrypt passwords, sessions (hash only), throttling (per account; per IP when not behind portproxy), setup code |
| `webutil.py` | `@api(auth=…)` wrapper, `ApiError`, CSRF header `X-CHUB: 1`, JSON body, 404-for-forbidden helper |
| `api/*.py` | route modules: auth, me, users, challenges, entrants, groups, commits, evals, board, gt, channel, admin, tv |
| `gogs.py` | Gogs API v1 client (stdlib HTTP, header token, no env proxies, timeouts 3 s / 20 s) |
| `fetch.py` | dulwich fetch of a repo at a SHA, tree walk, file rules (C-18…C-29), snapshot into blobs |
| `watch.py` | repo watch poller, first-seen records (C-35…C-37) |
| `jobs.py` | durable job queue: idem_key, lease, heartbeat, attempts (Appendix B "Job") |
| `scheduler.py` | challenge state machine + eval slots (L-xx) |
| `evals.py` | create eval (freeze images/labels/seed/roster/config), run results, finish/partial/not_counted |
| `images.py` | normalize images (D-01…D-12), pHash, clusters, thumbnails |
| `gt/yolo_io.py` | YOLO zip import/export (D-16…D-32) |
| `sandbox/engine.py` | docker CLI wrapper (ping, image present/load, run, kill by label, prune) |
| `sandbox/driver.py` | host side of the harness protocol; per-image timing; returns `RunResult` |
| `scoring/*` | pure functions: parse, sn44, coco_map, compose, window, latency, similarity, bootstrap |
| `board.py` | builds the precomputed board snapshot JSON after each eval / rescore / settings change |
| `channel.py`, `notify.py` | Discord-lite channels, messages, mentions, reactions, read state, notifications |
| `cli.py` | `python -m hub <cmd>`: serve, reset-teacher, backup, restore, selftest, rollback, make-teacher |

## Sandbox contract (`hub/sandbox`)

```python
@dataclass
class Limits:
    cpuset: str            # e.g. "2,3"  (whole cores, assigned by the job worker)
    memory_mb: int = 4096  # memory == memory-swap
    pids: int = 512
    tmpfs_mb: int = 256
    init_timeout_s: float = 60
    image_timeout_s: float = 5.0   # hard per-image timeout (x3 for warm-up images)
    warmup: int = 3                # first N images excluded from latency
    early_stop_after: int = 20     # check p90 after this many images
    early_stop_factor: float = 2.0 # stop if p90 > factor * latency_limit_ms
    latency_limit_ms: float | None = None

@dataclass
class ImageIn:
    ref: str        # opaque id, never a file name
    data: bytes     # normalized JPEG bytes (8-bit sRGB, long side ≤ 1920)

@dataclass
class ImageOut:
    ref: str
    frame: dict | None   # the miner's raw result for this image (dict), or None if it failed
    ms: float | None     # host-measured round trip minus echo overhead
    error: str | None    # category for this image, if any

@dataclass
class RunResult:
    outcome: str          # "ok" | "own_fail" | "grey"
    category: str | None  # import_error, init_error, init_timeout, oom, crash, timeout, too_slow,
                          # bad_output, protocol, exited, server
    message: str          # safe short text (no student-controlled text for hidden runs; caller decides)
    failed_index: int | None
    images: list[ImageOut]
    init_ms: float | None
    echo_ms: float | None
    log_tail: str         # head+tail of stderr, ≤ 64 KB
    peak_mem_mb: float | None

def run_snapshot(engine, snapshot_dir: Path, images: Iterable[ImageIn], limits: Limits, *,
                 run_label: str, n_keypoints: int = 0, on_image=None) -> RunResult
```

Protocol (harness ⇄ driver) over the container's stdin/stdout: 4-byte big-endian length + payload frames.
Header frames are JSON; an image request is a JSON header frame followed by a raw bytes frame. Ops: `init`,
`echo`, `predict`, `bye`. The harness saves the real stdout fd for the protocol and `dup2`s fd 1 → fd 2 before
importing `miner.py`, so prints go to stderr. Images are sent one by one **after** init finishes. The miner is
called as `predict_batch(batch_images=[img], offset=0, n_keypoints=n_keypoints)` with `img` = BGR uint8 HxWx3.

## Scoring contract (`hub/scoring`)

All coordinates are pixels in the normalized image. Scores are 0–100 floats.

```python
PredBox = (x1, y1, x2, y2, cls:int, conf:float)
GtBox   = (x1, y1, x2, y2, cls:int)

@dataclass
class GtImage: ref: str; w: int; h: int; boxes: list[GtBox]

parse.parse_frame(raw: dict, w, h, n_classes, max_boxes) -> Parsed   # boxes, counts invalid/bad_class/truncated,
                                                                     # structural_error (→ RED bad_output) or None
sn44.pillars(gts: list[GtImage], preds: dict[str, list[PredBox]], n_classes) -> dict   # map50, fp, precision, recall, f1, per_class
coco_map.evaluate(gts, preds, n_classes) -> dict   # map50_95, map50, per_class (pycocotools-exact)
compose.score(pillars: dict, weights: dict, theta, beta, floor) -> (raw, after)
latency.percentile(ms: list[float], q=0.95, warmup=3) -> float | None
latency.update_streak(state, observation) -> state            # T-01…T-14
window.compute(points, *, k, min_evals, drop_zeros, warmup_zeros, mode, hours, now) -> WindowResult
similarity.compare(a_scores, b_scores, cfg) -> verdict        # B-02…B-04 (SN44 rule)
similarity.group(entrants, cfg) -> groups                     # anchored groups B-06…B-08
bootstrap.ci(per_image, b=1000, seed) -> (lo, hi) | None
```

## Board snapshot JSON (`GET /api/challenges/<slug>/board`)

```json
{
  "challenge": {"id": 1, "slug": "fruit-2026", "title": "Fruit Detect 2026", "state": "open",
    "mode": "individual", "visibility": "private", "interval_min": 15, "next_eval_at": "2026-12-03T05:45:00Z",
    "server_now": "…", "end_at": "…", "evals_total": 31, "min_evals": 30, "window_k": 30,
    "current_eval": {"number": 32, "state": "running", "done": 12, "total": 38},
    "preset": "sn44", "pillar_labels": ["mAP", "FP"]},
  "columns": [{"number": 31, "started_at": "…", "state": "done", "n_images": 50, "n_images_target": 50}],
  "rows": [{
    "rank": 1, "entrant": {"id": 7, "kind": "user", "name": "Minsu", "avatar": "/api/avatar/…",
      "repo": "minsu/tv-fruit", "members": []},
    "commit": {"sha7": "a1b2c3d", "at": "…"}, "evals_counted": 30, "official": 35.57, "provisional": 35.83,
    "chips": [{"kind": "same_as", "rank": 3}],
    "cards": {"31": {"raw": 85.0, "after": 48.75, "pillars": {"mAP": 75.0, "FP": 100.0}, "outcome": "ok",
              "top": true, "latency": "pass", "reason": null}}
  }],
  "unranked_from": 4
}
```
`outcome`: `ok | own_fail | grey | running | queued | empty`. `latency`: `pass | 1 | 2 | 3 | bad_output | not_measured`.

## Frontend (`web/` → `static/app/`)

Svelte 5 + Vite + TypeScript. Built files go to `static/app/` (hashed). Runtime-loaded, editable without rebuild:
`static/texts/<lang>.json`, `static/themes/<name>/{theme.css,theme.json}`, `static/fonts/*`. API client sends
`X-CHUB: 1` on every non-GET. A mock data layer (`web/src/lib/api/mock.ts`) implements the same JSON shapes for
the design preview and UI tests.
