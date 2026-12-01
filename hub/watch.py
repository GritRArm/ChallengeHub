"""Repo watch: poll the branch heads of every linked repo and record who showed a model first (C-35…C-37, B-09).

One poll (default every 5 min, `run_forever`):
  1. `whoami()` — token rejected (G-25/O-31) or Gogs unreachable (O-30, back-off G-24): the poll is recorded
     as failed in `watch_polls`, nothing else is touched, and the status is published for the banner.
  2. For each distinct linked repo (max 4 at a time, start jitter, G-28): repo info (owner id / repo id /
     visibility), branch heads (`repo_heads` = last seen). Unchanged -> nothing more.
  3. Changed heads: one fetch into a per-repo bare store (`<store_dir>/<repo_id>.git`, objects only, never a
     checkout) with the old heads as "haves"; every NEW commit on ALL branches (old..new, C-36) is walked
     parents-first (topological order, never git dates, G-32) and the sha256 of its .onnx files gives a
     model hash. A history bigger than 3x the cap (G-29) falls back to the branch tips only.
  4. One short transaction per repo: `model_first_seen` (UNIQUE(model_hash, repo_id): the first poll that saw
     a model keeps it, force-push never deletes rows, C-37), `repo_heads`, `gone_at` for SHAs that are no longer
     reachable (C-37), entrant repo state, and a `flags` row `first_seen_same_poll` when two repos showed the
     same model in the SAME poll (B-09, the teacher decides).

No DB transaction ever spans a network call: workers return plain outcome objects, the coordinating thread
writes them.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import audit, clock, db
from . import fetch as F
from . import gogs as G

MAX_CONCURRENT = 4
DEFAULT_INTERVAL_S = 300.0
DEFAULT_JITTER_S = 20.0
GONE_CHECK_MAX_COMMITS = 50_000
HEALTH_KEY = "gogs.health"


@dataclass
class LinkedRepo:
    repo_id: int
    owner_id: int
    owner_name: str
    repo_name: str
    entrants: list[tuple[int, int]]            # [(entrant_id, challenge_id)]
    last_private: int | None = None


@dataclass
class RepoOutcome:
    repo: LinkedRepo
    observed_at: str
    ok: bool = True
    state: str = "ok"                           # entrants.repo_state value
    error: str = ""                             # code when not ok
    info: G.RepoInfo | None = None
    heads: dict[str, str] = field(default_factory=dict)         # branch -> sha (None if not read)
    heads_read: bool = False
    changed: list[str] = field(default_factory=list)
    models: list[tuple[str, str, str]] = field(default_factory=list)      # (model_hash, sha, branch)
    reachable: set[str] | None = None           # commit SHAs reachable from the heads (None = unknown)
    notes: list[str] = field(default_factory=list)
    flag_kinds: list[tuple[str, dict]] = field(default_factory=list)
    skipped_fetch: bool = False


@dataclass
class PollResult:
    poll_id: int
    started_at: str
    ok: bool
    repos: int = 0
    errors: int = 0
    note: str = ""
    new_models: list[tuple[int, str, str]] = field(default_factory=list)     # (repo_id, model_hash, sha)
    outcomes: list[RepoOutcome] = field(default_factory=list)


# ---------------------------------------------------------------------------------------- queries
def linked_repos() -> list[LinkedRepo]:
    """Distinct repos linked to real entrants (test entries and baselines are ignored, E-10)."""
    rows = db.all(
        "SELECT id, challenge_id, repo_id, repo_owner_id, repo_owner_name, repo_name, repo_private FROM entrants "
        "WHERE repo_id IS NOT NULL AND repo_name != '' AND kind != 'baseline' AND status != 'test' "
        "ORDER BY repo_id, id")
    out: dict[int, LinkedRepo] = {}
    for r in rows:
        lr = out.get(r["repo_id"])
        if lr is None:
            lr = out[r["repo_id"]] = LinkedRepo(r["repo_id"], r["repo_owner_id"] or 0, r["repo_owner_name"],
                                                r["repo_name"], [], r["repo_private"])
        lr.entrants.append((r["id"], r["challenge_id"]))
    return list(out.values())


def _branch_key(name: str) -> bytes:
    return b"refs/chub/" + hashlib.sha1(name.encode()).hexdigest().encode()


def onnx_hash_of_tree(repo, tree_sha: bytes, blob_cache: dict[bytes, str], tree_cache: dict[bytes, str],
                      max_entries: int = 3000) -> str:
    """Model hash of a tree ('' when it has no usable .onnx). Reads only .onnx blobs; skips symlinks,
    empty files and LFS pointers (they are no model)."""
    if tree_sha in tree_cache:
        return tree_cache[tree_sha]
    import stat as st
    hashes: list[str] = []
    seen = [0]
    store = repo.object_store

    def walk(sha: bytes, depth: int) -> None:
        for it in store[sha].iteritems():
            seen[0] += 1
            if seen[0] > max_entries:
                return
            if st.S_ISDIR(it.mode):
                if depth < 8:
                    walk(it.sha, depth + 1)
            elif st.S_ISREG(it.mode) and it.path.lower().endswith(b".onnx"):
                h = blob_cache.get(it.sha)
                if h is None:
                    data = store[it.sha].data
                    h = "" if (not data or data.startswith(F.LFS_MAGIC)) else F.sha256(data)
                    blob_cache[it.sha] = h
                if h:
                    hashes.append(h)

    walk(tree_sha, 0)
    out = F.model_hash_of(hashes) if hashes else ""
    tree_cache[tree_sha] = out
    return out


# ------------------------------------------------------------------------------------------ the watcher
class Watcher:
    def __init__(self, client: G.GogsClient, store_dir: str | Path, *, limits: F.Limits | None = None,
                 interval_s: float = DEFAULT_INTERVAL_S, jitter_s: float = DEFAULT_JITTER_S,
                 max_workers: int = MAX_CONCURRENT, sleep: Callable[[float], None] = time.sleep,
                 rng: random.Random | None = None):
        self.client = client
        self.store_dir = Path(store_dir)
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.limits = limits or F.Limits()
        self.interval_s, self.jitter_s = interval_s, jitter_s
        self.max_workers = max(1, min(max_workers, MAX_CONCURRENT))
        self._sleep = sleep
        self._rng = rng or random.Random()
        self.failures = 0                       # consecutive polls where Gogs failed (back-off, G-24)
        self.status = {"state": "unknown", "since": clock.iso(), "failures": 0}
        self._active = 0
        self._tips_only: set[int] = set()       # repos whose history is over the cap (G-29): tips only
        self.max_seen_concurrent = 0
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- status for the banner (G-24…G-26)
    def _set_status(self, state: str, detail: str = "") -> None:
        if state != self.status.get("state"):
            self.status = {"state": state, "since": clock.iso(), "failures": self.failures, "detail": detail}
        else:
            self.status["failures"] = self.failures
        db.set_setting(HEALTH_KEY, self.status)

    def next_delay(self) -> float:
        """Seconds until the next poll: the normal interval, or the back-off after Gogs failures."""
        return max(self.interval_s, G.backoff_delay(self.failures)) + self._rng.uniform(0, self.jitter_s)

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.poll_once()
            except Exception:                   # a bug must not kill the watch thread; the next poll retries
                self.failures += 1
            stop.wait(self.next_delay())

    # ------------------------------------------------------------------------------------------- poll
    def poll_once(self, only_repo_ids: set[int] | None = None) -> PollResult:
        started = clock.iso()
        prev = db.one("SELECT finished_at FROM watch_polls WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1")
        poll_id = db.insert("INSERT INTO watch_polls(started_at) VALUES(?)", (started,))
        note = ""
        if prev is not None:
            gap = clock.to_ts(started) - clock.to_ts(prev["finished_at"])
            if gap > 2 * self.interval_s + 5:
                note = f"gap {int(gap)}s since the last poll"           # C-35: gaps are logged
        res = PollResult(poll_id, started, True, note=note)
        try:
            me = self.client.whoami()
        except G.Unauthorized:
            return self._fail(res, "token_rejected", "token_rejected")          # G-25, O-31
        except G.Forbidden:
            return self._fail(res, "bot_forbidden", "forbidden")                # G-26
        except (G.Unreachable, G.BadResponse) as e:
            return self._fail(res, "gogs_unreachable", "unreachable", e.detail)  # O-30
        self.failures = 0
        self._set_status("ok")
        repos = [r for r in linked_repos() if only_repo_ids is None or r.repo_id in only_repo_ids]
        res.repos = len(repos)
        with ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="watch") as ex:
            futs = {ex.submit(self._work, r, poll_id, me.name): r for r in repos}
            for fut in as_completed(futs):
                r = futs[fut]
                try:
                    out = fut.result()
                except Exception as e:           # never let one repo stop the poll
                    out = RepoOutcome(r, clock.iso(), ok=False, error=f"internal:{type(e).__name__}", state="")
                res.outcomes.append(out)
        self._mass_owner_check(res)                 # G-31: decide BEFORE anyone is marked broken
        for out in res.outcomes:
            try:
                self._apply(out, poll_id, res)
            except Exception as e:
                out.ok, out.error = False, f"db:{type(e).__name__}"
            if not out.ok:
                res.errors += 1
        gone_all = res.errors and res.errors == res.repos and res.repos > 0 and all(
            o.error in ("gogs_unreachable",) for o in res.outcomes)
        if gone_all:                              # every repo failed because Gogs went away mid-poll
            self.failures += 1
            self._set_status("unreachable")
            res.ok = False
        res.note = "; ".join(x for x in (res.note, "gogs_unreachable" if gone_all else "") if x)
        self._finish(res)
        return res

    MASS_MISMATCH = 0.2                             # G-31: more than 20 % of owner ids differ in one poll

    def _mass_owner_check(self, res: PollResult) -> None:
        """G-31: Gogs was probably reinstalled and its ids reset. When more than 20 % of the checked owners
        mismatch in one poll nobody is marked broken or flagged; one teacher alert is kept instead
        (setting `gogs.ids_reset` = {kind, at, mismatched, checked}). A clean poll clears it."""
        checked = [o for o in res.outcomes if o.info is not None and o.repo.owner_id]
        bad = [o for o in checked if o.error == "owner_changed"]
        if checked and len(bad) > self.MASS_MISMATCH * len(checked):
            for o in bad:
                o.error, o.state, o.flag_kinds = "owner_ids_reset", "", []
            first = db.get_setting("gogs.ids_reset") is None
            db.set_setting("gogs.ids_reset", {"kind": "gogs_ids_reset", "at": clock.iso(), "mismatched": len(bad),
                                              "checked": len(checked)})
            if first:
                audit.log("gogs.ids_reset", object_kind="config", object_id="gogs",
                          after={"mismatched": len(bad), "checked": len(checked)})
            res.note = "; ".join(x for x in (res.note, "owner_ids_reset") if x)
        elif not bad and db.get_setting("gogs.ids_reset") is not None:
            db.set_setting("gogs.ids_reset", None)

    def _fail(self, res: PollResult, note: str, state: str, detail: str = "") -> PollResult:
        self.failures += 1
        res.ok = False
        res.note = "; ".join(x for x in (res.note, note) if x)
        self._set_status(state, detail)
        self._finish(res)
        return res

    def _finish(self, res: PollResult) -> None:
        db.run("UPDATE watch_polls SET finished_at=?, ok=?, repos=?, errors=?, note=? WHERE id=?",
               (clock.iso(), 1 if res.ok else 0, res.repos, res.errors, res.note, res.poll_id))

    # ----------------------------------------------------------------------------- worker (network)
    def _work(self, lr: LinkedRepo, poll_id: int, bot_user: str) -> RepoOutcome:
        with self._lock:
            self._active += 1
            self.max_seen_concurrent = max(self.max_seen_concurrent, self._active)
        try:
            if self.jitter_s:
                self._sleep(self._rng.uniform(0, self.jitter_s))                # G-28 jitter
            return self._work_inner(lr, bot_user)
        finally:
            with self._lock:
                self._active -= 1

    def _work_inner(self, lr: LinkedRepo, bot_user: str) -> RepoOutcome:
        out = RepoOutcome(lr, clock.iso())
        c = self.client
        try:
            info = c.get_repo(lr.owner_name, lr.repo_name)
        except G.NotFound:
            out.ok, out.error, out.state = False, "repo_missing", "missing"      # G-16 / G-23 (404 either way)
            return out
        except (G.Unreachable, G.BadResponse, G.Unauthorized, G.Forbidden) as e:
            out.ok, out.error, out.state = False, "gogs_unreachable" if isinstance(e, (G.Unreachable,)) else e.code, ""
            return out
        out.info = info
        if lr.owner_id and info.owner_id != lr.owner_id:                         # G-14, G-15
            out.ok, out.error, out.state = False, "owner_changed", "broken"
            out.flag_kinds.append(("repo_owner_changed", {"owner_id": info.owner_id, "expected": lr.owner_id}))
            return out
        if info.id != lr.repo_id:                                                # G-16 recreated
            out.ok, out.error, out.state = False, "repo_recreated", "broken"
            out.flag_kinds.append(("repo_recreated", {"repo_id": info.id, "expected": lr.repo_id}))
            return out
        if lr.last_private is not None and bool(lr.last_private) != info.private:   # G-22
            out.flag_kinds.append(("visibility_changed", {"private": info.private}))
        try:
            branches = c.heads(lr.owner_name, lr.repo_name, info)
        except G.NotFound:
            out.ok, out.error, out.state = False, "repo_missing", "missing"
            return out
        except G.GogsError as e:
            out.ok, out.error = False, "gogs_unreachable" if isinstance(e, G.Unreachable) else e.code
            return out
        out.heads = {b.name: b.sha for b in branches}
        out.heads_read = True
        old = {r["branch"]: r["sha"] for r in db.all("SELECT branch, sha FROM repo_heads WHERE repo_id=?", (lr.repo_id,))}
        out.changed = sorted(b for b, s in out.heads.items() if old.get(b) != s)
        removed = sorted(set(old) - set(out.heads))
        if not out.changed and not removed:
            out.skipped_fetch = True                                             # G-28: fetch only on change
            return out
        store = self.store_dir / f"{lr.repo_id}.git"
        try:
            self._process(out, lr, bot_user, store, old)
        except F.FetchError as e:
            out.ok, out.error = False, e.code if e.code != "fetch_failed" else f"fetch_failed:{e.detail[:80]}"
            out.heads_read = False          # nothing recorded: the next poll retries this repo (C-35)
            out.state = ""
        return out

    def _process(self, out: RepoOutcome, lr: LinkedRepo, bot_user: str, store: Path, old: dict[str, str]) -> None:
        from dulwich.repo import Repo
        from dulwich.walk import ORDER_TOPO
        wants = sorted({out.heads[b] for b in out.changed})
        full = lr.repo_id not in self._tips_only
        repo = Repo(str(store)) if store.exists() else Repo.init_bare(str(store), mkdir=True)
        temp: Path | None = None
        try:
            missing = [w for w in wants if w.encode() not in repo.object_store]
            if missing and not full:
                shutil.rmtree(store, ignore_errors=True)
                repo.close()
                temp = self.store_dir / f"{lr.repo_id}.tmp"
                shutil.rmtree(temp, ignore_errors=True)
                repo = Repo.init_bare(str(temp), mkdir=True)
                missing = list(wants)
                F.git_fetch(self.client, lr.owner_name, lr.repo_name, repo, missing, depth=1,
                            limits=self.limits, bot_user=bot_user)
            elif missing:
                try:
                    F.git_fetch(self.client, lr.owner_name, lr.repo_name, repo, missing, depth=None,
                                limits=self.limits, bot_user=bot_user)
                except F.FetchError as e:
                    if e.code != "history_too_large":
                        raise
                    # G-29: history over 3x the cap -> branch tips only, in a throw-away store
                    full = False
                    self._tips_only.add(lr.repo_id)
                    out.notes.append("tips_only:history_too_large")
                    repo.close()
                    shutil.rmtree(store, ignore_errors=True)
                    temp = self.store_dir / f"{lr.repo_id}.tmp"
                    shutil.rmtree(temp, ignore_errors=True)
                    repo = Repo.init_bare(str(temp), mkdir=True)
                    try:
                        F.git_fetch(self.client, lr.owner_name, lr.repo_name, repo, missing, depth=1,
                                    limits=self.limits, bot_user=bot_user)
                    except F.FetchError as e2:
                        if e2.code != "history_too_large":
                            raise
                        out.notes.append("tip_too_large")                       # one object over the file cap
                        out.flag_kinds.append(("repo_too_large", {}))
                        return                                                  # heads recorded, nothing to hash
            blob_cache: dict[bytes, str] = {}
            tree_cache: dict[bytes, str] = {}
            first_branch: dict[str, str] = {}                                    # commit sha -> branch name
            order: list[str] = []
            if full:
                exclude = [s.encode() for s in old.values() if s.encode() in repo.object_store]
                include = [out.heads[b].encode() for b in out.changed]
                for entry in repo.get_walker(include=include, exclude=exclude, order=ORDER_TOPO):
                    order.append(entry.commit.id.decode())
                order.reverse()                                                  # parents first, never by date
                # which changed branch holds each new commit (first alphabetical)
                for b in out.changed:
                    for entry in repo.get_walker(include=[out.heads[b].encode()], exclude=exclude):
                        first_branch.setdefault(entry.commit.id.decode(), b)
            else:
                for b in out.changed:
                    sha = out.heads[b]
                    if sha not in first_branch and sha.encode() in repo.object_store:
                        first_branch[sha] = b
                        order.append(sha)
            seen_models: set[str] = set()
            for sha in order:
                commit = repo[sha.encode()]
                mh = onnx_hash_of_tree(repo, commit.tree, blob_cache, tree_cache)
                if mh and mh not in seen_models:
                    seen_models.add(mh)
                    out.models.append((mh, sha, first_branch.get(sha, "")))
            if full:
                # keep the 'haves' for the next poll and compute what is still reachable (C-37)
                refs = repo.refs
                for k in [k for k in refs.keys() if k.startswith(b"refs/chub/")]:
                    del refs[k]
                for b, sha in out.heads.items():
                    refs[_branch_key(b)] = sha.encode()
                reach: set[str] = set()
                for n, entry in enumerate(repo.get_walker(include=[s.encode() for s in out.heads.values()])):
                    reach.add(entry.commit.id.decode())
                    if n > GONE_CHECK_MAX_COMMITS:
                        reach = None  # type: ignore[assignment]
                        break
                out.reachable = reach
        finally:
            repo.close()
            if temp is not None:
                shutil.rmtree(temp, ignore_errors=True)

    # ------------------------------------------------------------------------------ DB (short writes)
    def _apply(self, out: RepoOutcome, poll_id: int, res: PollResult) -> None:
        lr = out.repo
        now = clock.iso()
        with db.tx() as c:
            if out.state:
                state = out.state
                if out.ok and out.info is not None:
                    vis = c.execute("SELECT visibility FROM challenges WHERE id=?", (lr.entrants[0][1],)).fetchone()
                    state = "wrong_visibility" if (vis and vis["visibility"] == "public" and out.info.private) else "ok"
                for eid, _ch in lr.entrants:
                    sets, args = ["repo_state=?"], [state]
                    if out.info is not None:
                        sets += ["repo_private=?", "default_branch=?"]
                        args += [1 if out.info.private else 0, out.info.default_branch]
                    c.execute(f"UPDATE entrants SET {', '.join(sets)} WHERE id=?", (*args, eid))
            for kind, detail in out.flag_kinds:
                for eid, ch in lr.entrants:
                    dup = c.execute("SELECT 1 FROM flags WHERE entrant_id=? AND kind=? AND state='open'",
                                    (eid, kind)).fetchone()
                    if not dup:
                        c.execute("INSERT INTO flags(challenge_id, entrant_id, kind, detail, created_at) "
                                  "VALUES(?,?,?,?,?)", (ch, eid, kind, db.dumps(detail), now))
            if not out.heads_read:
                return
            for mh, sha, branch in out.models:
                cur = c.execute(
                    "INSERT OR IGNORE INTO model_first_seen(model_hash, repo_id, sha, branch, poll_id, seen_at, source)"
                    " VALUES(?,?,?,?,?,?, 'poll')", (mh, lr.repo_id, sha, branch, poll_id, out.observed_at))
                if cur.rowcount:
                    res.new_models.append((lr.repo_id, mh, sha))
                    self._same_poll_flag(c, mh, poll_id, now)
            for b, sha in out.heads.items():
                c.execute("INSERT INTO repo_heads(repo_id, branch, sha, seen_at) VALUES(?,?,?,?) "
                          "ON CONFLICT(repo_id, branch) DO UPDATE SET sha=excluded.sha, seen_at=excluded.seen_at",
                          (lr.repo_id, b, sha, out.observed_at))
            if out.heads:
                c.execute(f"DELETE FROM repo_heads WHERE repo_id=? AND branch NOT IN ({','.join('?' * len(out.heads))})",
                          (lr.repo_id, *out.heads))
            else:
                c.execute("DELETE FROM repo_heads WHERE repo_id=?", (lr.repo_id,))
            if out.reachable is not None:
                for r in c.execute("SELECT seq, sha, gone_at FROM model_first_seen WHERE repo_id=?",
                                   (lr.repo_id,)).fetchall():
                    here = r["sha"] in out.reachable
                    if not here and r["gone_at"] is None:
                        c.execute("UPDATE model_first_seen SET gone_at=? WHERE seq=?", (now, r["seq"]))      # C-37
                    elif here and r["gone_at"] is not None:
                        c.execute("UPDATE model_first_seen SET gone_at=NULL WHERE seq=?", (r["seq"],))

    @staticmethod
    def _same_poll_flag(c, model_hash: str, poll_id: int, now: str) -> None:
        """B-09: the same model first seen in two repos during the SAME poll -> the teacher decides."""
        repos = [r["repo_id"] for r in c.execute(
            "SELECT DISTINCT repo_id FROM model_first_seen WHERE model_hash=? AND poll_id=? ORDER BY repo_id",
            (model_hash, poll_id)).fetchall()]
        if len(repos) < 2:
            return
        detail = db.dumps({"model_hash": model_hash, "poll_id": poll_id, "repo_ids": repos})
        for e in c.execute(f"SELECT id, challenge_id FROM entrants WHERE repo_id IN ({','.join('?' * len(repos))}) "
                           "AND kind != 'baseline' AND status != 'test'", repos).fetchall():
            dup = c.execute("SELECT 1 FROM flags WHERE entrant_id=? AND kind='first_seen_same_poll' AND detail=?",
                            (e["id"], detail)).fetchone()
            if not dup:
                c.execute("INSERT INTO flags(challenge_id, entrant_id, kind, detail, created_at) VALUES(?,?,?,?,?)",
                          (e["challenge_id"], e["id"], "first_seen_same_poll", detail, now))

    # ----------------------------------------------------------------------------------- housekeeping
    def prune_stores(self) -> int:
        """Delete stores of repos no longer linked (rebuildable at any time)."""
        keep = {f"{r.repo_id}.git" for r in linked_repos()}
        n = 0
        for p in self.store_dir.iterdir():
            if p.is_dir() and p.name not in keep:
                shutil.rmtree(p, ignore_errors=True)
                n += 1
        return n


def start(stop: threading.Event) -> list[threading.Thread]:
    """Started by hub/background.py: one daemon thread polling every linked repo (when Gogs is configured)."""
    from .app_state import cfg
    c = cfg()
    if not c.gogs_base_url or not c.gogs_bot_token:
        return []
    w = Watcher(G.GogsClient(c.gogs_base_url, c.gogs_bot_token), c.path("watch"))

    def loop():
        try:
            w.run_forever(stop)
        finally:
            db.close_thread()
    t = threading.Thread(target=loop, daemon=True, name="repo-watch")
    t.start()
    return [t]
