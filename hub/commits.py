"""Commits: pin a Gogs SHA as the entrant's active model (C-01…C-41, Appendix B "Commit").

Flow of one commit (job "commit_fetch", lane "check"):
  requested → fetching (dulwich, owner/repo ids checked before and after, C-17) → checking (file rules)
  → load_test (sandbox: Miner init + 2 public sample images, C-33) → active (previous active → superseded)
  Failures end as rejected(reason) or fetch_failed (retryable); neither is counted (C-08).
The eval roster is frozen at eval start, so a commit never changes a running eval (C-10, R-33).

Also here: Gogs account / org verification (G-06…G-11, GR-17), preflight "Check repo", teacher zip upload
(C-39), re-activation of an old snapshot (C-07), invalidation (C-40).
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from . import audit, challenges, clock, db, entrants, jobs
from .schedule import tz
from .webutil import ApiError

log = logging.getLogger("chub.commits")
INFLIGHT = ("requested", "fetching", "checking", "load_test")
VERIFY_DAYS = 7


# ------------------------------------------------------------------------------------------- Gogs client
def client():
    from . import gogs
    from .app_state import cfg
    c = cfg()
    if not c.gogs_base_url or not c.gogs_bot_token:
        raise ApiError("gogs_not_configured", 503)
    return gogs.GogsClient(c.gogs_base_url, c.gogs_bot_token)


def _gogs_health_blocks() -> None:
    h = db.get_setting("gogs.health", {"state": "ok"})
    if h.get("state") in ("unreachable", "token_rejected", "forbidden"):
        raise ApiError(f"gogs_{h['state']}", 503, since=h.get("since"))           # G-24…G-26, O-30


# ------------------------------------------------------------------------------------------- verification
def start_link(subject_kind: str, subject: dict, url_text: str) -> dict:
    """Resolve the Gogs owner from a URL and issue a code (G-01…G-06, GR-16)."""
    from . import gogs
    from .app_state import cfg
    c = cfg()
    try:
        parsed = gogs.parse_gogs_url(url_text, c.gogs_base_url, c.gogs_aliases)
    except gogs.GogsUrlError as e:
        raise ApiError(f"gogs_url_{e.code}")
    cl = client()
    try:
        owner = cl.resolve_owner(parsed.owner)                                      # Owner(kind, id, name)
        if subject_kind == "user" and owner.kind == "org":
            raise ApiError("gogs_is_org")                                           # G-04
        if subject_kind == "group" and owner.kind != "org":
            raise ApiError("gogs_is_user")                                          # GR-16
    except gogs.NotFound:
        raise ApiError("gogs_user_not_found", 404, name=parsed.owner)               # G-03
    except gogs.GogsError as e:
        raise ApiError("gogs_unreachable", 503, detail=type(e).__name__)
    if subject_kind == "user":
        other = db.one("SELECT id FROM users WHERE gogs_uid=? AND id<>?", (owner.id, subject["id"]))
        if other:
            raise ApiError("gogs_uid_taken", 409)                                   # G-05
    else:
        other = db.one("SELECT id FROM groups WHERE org_uid=? AND challenge_id=? AND id<>?",
                       (owner.id, subject["challenge_id"], subject["id"]))
        if other:
            raise ApiError("org_taken", 409)                                        # GR-19
    code = gogs.generate_code()
    now = clock.ts()
    with db.tx():
        db.run("UPDATE verify_codes SET state='replaced' WHERE subject_kind=? AND subject_id=? AND state='active'",
               (subject_kind, subject["id"]))
        db.insert("INSERT INTO verify_codes(subject_kind, subject_id, gogs_id, gogs_name, code, issued_at, expires_at,"
                  " state) VALUES(?,?,?,?,?,?,?,'active')",
                  (subject_kind, subject["id"], owner.id, owner.name, code, clock.iso(now),
                   clock.iso(now + VERIFY_DAYS * 86400)))
        if subject_kind == "user":
            db.run("UPDATE users SET gogs_state='code_issued', gogs_user=?, gogs_url_given=? WHERE id=? AND "
                   "gogs_state<>'verified'", (owner.name, url_text[:300], subject["id"]))
        else:
            db.run("UPDATE groups SET org_state='code_issued', org_name=? WHERE id=? AND org_state<>'verified'",
                   (owner.name, subject["id"]))
    return {"code": code, "owner": owner.name, "verify_repo": _verify_repo(subject_kind, subject),
            "expires_at": clock.iso(now + VERIFY_DAYS * 86400)}


def _verify_repo(subject_kind: str, subject: dict) -> str:
    if subject_kind == "group":
        ch = challenges.get(subject["challenge_id"])
        return ch["repo_name"]                                                     # GR-17: the org's challenge repo
    return db.get_setting("verify_repo_default", "tv-verify")


def check_link(subject_kind: str, subject: dict) -> dict:
    """Read `.verify` with the bot and finish the link (G-06…G-11, GR-17)."""
    from . import gogs
    row = db.one("SELECT * FROM verify_codes WHERE subject_kind=? AND subject_id=? AND state='active' "
                 "ORDER BY id DESC LIMIT 1", (subject_kind, subject["id"]))
    if row is None:
        raise ApiError("verify_no_code", 409)
    if clock.ts() > clock.to_ts(row["expires_at"]):
        db.run("UPDATE verify_codes SET state='expired' WHERE id=?", (row["id"],))
        if subject_kind == "user":
            db.run("UPDATE users SET gogs_state='expired' WHERE id=? AND gogs_state='code_issued'", (subject["id"],))
        raise ApiError("verify_expired", 409)                                       # G-08
    repo = _verify_repo(subject_kind, subject)
    res = gogs.check_verify_file(client(), row["gogs_name"], repo, expected_code=row["code"],
                                 claimed_id=row["gogs_id"])
    if not res.ok:
        raise ApiError(res.key.replace(".", "_"), 409, verify_code=row["code"], params=res.params,
                       hints=[{"key": k, "params": p} for k, p in res.hints])
    with db.tx():
        db.run("UPDATE verify_codes SET state='used' WHERE id=?", (row["id"],))
        if subject_kind == "user":
            if db.one("SELECT 1 FROM users WHERE gogs_uid=? AND id<>?", (row["gogs_id"], subject["id"])):
                raise ApiError("gogs_uid_taken", 409)                               # G-05: another account won the race
            db.run("UPDATE users SET gogs_state='verified', gogs_uid=?, gogs_user=? WHERE id=?",
                   (row["gogs_id"], row["gogs_name"], subject["id"]))
            db.run("UPDATE entrants SET repo_owner_id=?, repo_owner_name=? WHERE user_id=? AND kind='user'",
                   (row["gogs_id"], row["gogs_name"], subject["id"]))
        else:
            if db.one("SELECT 1 FROM groups WHERE org_uid=? AND challenge_id=? AND id<>?",
                      (row["gogs_id"], subject["challenge_id"], subject["id"])):
                raise ApiError("org_taken", 409)                                    # GR-19: another group won the race
            db.run("UPDATE groups SET org_state='verified', org_uid=?, org_name=? WHERE id=?",
                   (row["gogs_id"], row["gogs_name"], subject["id"]))
            db.run("UPDATE entrants SET repo_owner_id=?, repo_owner_name=? WHERE group_id=?",
                   (row["gogs_id"], row["gogs_name"], subject["id"]))
        audit.log(f"gogs.verified_{subject_kind}", object_kind=subject_kind, object_id=subject["id"],
                  after={"gogs_id": row["gogs_id"], "name": row["gogs_name"]})
    return {"verified": True, "owner": row["gogs_name"]}


# ------------------------------------------------------------------------------------------- preconditions
def _local_day(ch: dict) -> str:
    from .app import site_timezone
    from .app_state import cfg
    import datetime as dt
    return dt.datetime.fromtimestamp(clock.ts(), tz(site_timezone(cfg()))).strftime("%Y-%m-%d")


def not_enrolled_error(ch: dict) -> ApiError:
    """GR-04: in a group-mode challenge a student without a group is told to ask the teacher."""
    return ApiError("not_in_group" if ch["mode"] == "group" else "not_enrolled", 403)


def can_commit(user: dict, ch: dict) -> dict:
    """C-01 + GR-12: returns the entrant or raises the specific reason."""
    if user["status"] != "active" or user["role"] not in ("student", "teacher"):
        raise ApiError("students_only", 403)
    e = entrants.for_user(ch["id"], user["id"])
    if e is None:
        raise not_enrolled_error(ch)
    if e["status"] not in ("active", "test"):
        raise ApiError(f"entrant_{e['status']}", 403)
    s = challenges.settings_of(ch)
    if ch["state"] == "paused" and s["pause_blocks_commits"]:
        raise ApiError("paused_commits_closed", 409)                               # C-12
    if ch["state"] not in ("open", "paused", "scheduled"):
        raise ApiError("challenge_not_open", 409, state=ch["state"])               # C-13
    if ch["end_at"] and clock.ts() >= clock.to_ts(ch["end_at"]):
        raise ApiError("challenge_ended", 409)
    if e["kind"] == "group":
        g = db.one("SELECT * FROM groups WHERE id=?", (e["group_id"],))
        if g["leader_user_id"] is None:
            raise ApiError("group_no_leader", 409)                                 # GR-11
        if g["leader_user_id"] != user["id"]:
            raise ApiError("leader_only", 403, leader=g["leader_user_id"])         # GR-12
        if g["org_state"] != "verified":
            raise ApiError("org_not_verified", 409)
    elif user["gogs_state"] != "verified":
        raise ApiError("gogs_not_verified", 409)
    _gogs_health_blocks()
    return e


def repo_status(ch: dict, e: dict) -> dict:
    """Branch heads + visibility check for the commit dialog (C-02, G-17, G-18, G-21)."""
    from . import gogs
    cl = client()
    owner, name = e["repo_owner_name"], e["repo_name"] or ch["repo_name"]
    try:
        info = cl.get_repo(owner, name)
    except gogs.NotFound:
        raise ApiError("repo_not_found", 404, repo=f"{owner}/{name}")              # G-10
    except gogs.GogsError as ex:
        raise ApiError("gogs_unreachable", 503, detail=type(ex).__name__)
    if info.owner_id != e["repo_owner_id"]:
        raise ApiError("repo_owner_changed", 409)                                  # G-14, G-15
    if info.mirror:
        raise ApiError("mirror_repo", 409)                                         # G-19
    if info.empty:
        raise ApiError("repo_empty", 409)                                          # G-17
    vis_problem = None
    if ch["visibility"] == "public" and info.private:
        vis_problem = "make_repo_public"                                           # G-21 (blocking)
    elif ch["visibility"] == "private" and not info.private:
        vis_problem = "repo_is_public_warning"
    heads = cl.heads(owner, name, info)
    if e["repo_id"] is None or e["repo_id"] != info.id:
        db.run("UPDATE entrants SET repo_id=?, repo_private=?, default_branch=?, repo_state='ok' WHERE id=?",
               (info.id, int(info.private), info.default_branch, e["id"]))
    return {"repo": f"{owner}/{name}", "private": info.private, "default_branch": info.default_branch,
            "fork": bool(info.fork), "visibility_problem": vis_problem,
            "branches": [{"name": b.name, "sha": b.sha, "message": (b.message or "")[:200]} for b in heads]}


def daily_used(e: dict, ch: dict) -> int:
    return db.scalar("SELECT count(*) FROM commits WHERE entrant_id=? AND counted=1 AND local_day=?",
                     (e["id"], _local_day(ch)), 0)


def request_commit(user: dict, ch: dict, sha: str, idem: str) -> dict:
    """C-02…C-09, C-41. Returns the commit row (state requested) — the job does the rest."""
    from . import security
    e = can_commit(user, ch)
    s = challenges.settings_of(ch)
    sha = (sha or "").strip().lower()
    if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise ApiError("sha_invalid")
    active = db.one("SELECT * FROM commits WHERE entrant_id=? AND state='active'", (e["id"],))
    if active and active["sha"] == sha:
        raise ApiError("already_active", 409)                                      # C-05
    if daily_used(e, ch) >= s["commits_per_day"]:
        raise ApiError("daily_limit", 429, limit=s["commits_per_day"])            # C-08
    if security.rate_limited(f"commitfail:{e['id']}", 20, 86400, record=False):
        raise ApiError("too_many_failures", 429)                                   # C-09
    last_fail = db.one("SELECT requested_at FROM commits WHERE entrant_id=? AND state IN ('rejected','fetch_failed')"
                       " ORDER BY id DESC LIMIT 1", (e["id"],))
    if last_fail and clock.ts() - clock.to_ts(last_fail["requested_at"]) < 60:
        raise ApiError("cooldown", 429, seconds=60)
    idem = f"commit:{e['id']}:{(idem or '')[:64]}"
    existing = db.one("SELECT * FROM commits WHERE idem_key=?", (idem,))
    if existing:
        return dict(existing)                                                      # C-04 double click
    try:
        with db.tx():
            cid = db.insert("INSERT INTO commits(challenge_id, entrant_id, repo_id, sha, state, source, pressed_by,"
                            " requested_at, idem_key) VALUES(?,?,?,?,?,?,?,?,?)",
                            (ch["id"], e["id"], e["repo_id"], sha, "requested", "gogs", user["id"], clock.iso(), idem))
            audit.log("commit.request", actor=user, object_kind="commit", object_id=cid, challenge_id=ch["id"],
                      after={"sha": sha})
    except Exception as ex:
        if "UNIQUE" in str(ex) and "entrant_id" in str(ex) or "commits_one_inflight" in str(ex):
            raise ApiError("commit_in_progress", 409)                              # C-04 two tabs
        raise
    jobs.enqueue("commit_fetch", f"commit_fetch:{cid}", {"commit_id": cid}, lane="check", priority=40)
    return dict(db.one("SELECT * FROM commits WHERE id=?", (cid,)))


def _set(cid: int, **kw) -> None:
    sets = ", ".join(f"{k}=?" for k in kw)
    db.run(f"UPDATE commits SET {sets} WHERE id=?", (*kw.values(), cid))


@jobs.handler("commit_fetch", lane="check")
def commit_job(payload: dict, job: jobs.Job) -> dict:
    from . import fetch, gogs
    from .app_state import blobs, cfg
    cid = payload["commit_id"]
    c = db.one("SELECT * FROM commits WHERE id=?", (cid,))
    if c is None or c["state"] not in INFLIGHT:
        return {"skipped": True}
    e = entrants.get(c["entrant_id"])
    ch = challenges.get(c["challenge_id"])
    s = challenges.settings_of(ch)
    if e["status"] not in ("active", "test"):
        _set(cid, state="withdrawn", reason_code=f"entrant_{e['status']}")         # C-16
        return {"withdrawn": True}
    _set(cid, state="fetching")
    lim = fetch.Limits(max_total_bytes=s["max_model_mb"] * 1024 * 1024, max_file_bytes=s["max_model_mb"] * 1024 * 1024) \
        if "max_total_bytes" in fetch.Limits.__dataclass_fields__ else fetch.Limits()
    try:
        res = fetch.fetch_snapshot(client(), e["repo_owner_name"], e["repo_name"] or ch["repo_name"], c["sha"],
                                   expected_owner_id=e["repo_owner_id"], expected_repo_id=e["repo_id"],
                                   blobs=blobs(), snapshots_dir=cfg().path("snapshots"), commit_id=cid, limits=lim,
                                   tmp_dir=cfg().path("tmp"))
    except fetch.FetchError as ex:
        code = getattr(ex, "code", "fetch_failed")
        # transport trouble (Gogs down, the hub's own token refused) is not the student's doing: "fetch failed",
        # try again; everything else is a real repo problem and rejects (found while writing CHUB-SDD)
        retry = code in ("gogs_unreachable", "fetch_failed", "unauthorized", "unreachable", "timeout")
        _set(cid, state="fetch_failed" if retry else "rejected", reason_code=code, reason_detail=str(ex)[:500],
             ended_at=clock.iso())
        return {"rejected": code}
    except gogs.GogsError as ex:
        _set(cid, state="fetch_failed", reason_code="gogs_unreachable", reason_detail=type(ex).__name__,
             ended_at=clock.iso())
        return {"rejected": "gogs"}
    if not res.ok:
        rej = res.rejection
        _set(cid, state="rejected", reason_code=rej.reason_code, reason_detail=f"{rej.path}: {rej.detail}"[:500],
             ended_at=clock.iso())
        return {"rejected": rej.reason_code}
    if ch["visibility"] == "public" and res.repo is not None and res.repo.private:
        # G-21: the public track shows everyone's code, so a private repo cannot be committed (fresh info from the fetch)
        _set(cid, state="rejected", reason_code="repo_must_be_public", reason_detail="", ended_at=clock.iso())
        return {"rejected": "repo_must_be_public"}
    _set(cid, state="checking", files=db.dumps(res.files), model_hash=res.model_hash, content_hash=res.content_hash,
         message=getattr(res, "message", "") or "")
    if res.flags and "fork" in res.flags:
        db.insert("INSERT INTO flags(challenge_id, entrant_id, commit_id, kind, detail, created_at) VALUES(?,?,?,?,?,?)",
                  (ch["id"], e["id"], cid, "fork", "repo is a fork", clock.iso()))               # G-19
    _flag_seen_elsewhere(e, c, res.model_hash, ch)
    _set(cid, state="load_test")
    problem = load_test(ch, res.snapshot_dir)
    if problem:
        _set(cid, state="rejected", reason_code=problem[0], reason_detail=problem[1][:500], ended_at=clock.iso())
        return {"rejected": problem[0]}
    activate(cid, counted=True)
    return {"active": True}


def _flag_seen_elsewhere(e: dict, c: dict, model_hash: str | None, ch: dict) -> None:
    """C-38: the SHA (or its model) was first seen in ANOTHER entrant's repo before it showed up in this one.
    The commit stays allowed; the teacher gets a flag."""
    rows = db.all("SELECT m.seq, m.repo_id, m.sha, m.model_hash FROM model_first_seen m WHERE m.repo_id IS NOT ? AND "
                  "(m.sha=? OR (? IS NOT NULL AND m.model_hash=?)) AND EXISTS (SELECT 1 FROM entrants x WHERE "
                  "x.repo_id=m.repo_id AND x.id<>? AND x.kind<>'baseline' AND x.status<>'test') ORDER BY m.seq",
                  (e["repo_id"], c["sha"], model_hash, model_hash, e["id"]))
    if not rows:
        return
    own = db.scalar("SELECT min(seq) FROM model_first_seen WHERE repo_id=? AND (sha=? OR model_hash=?)",
                    (e["repo_id"], c["sha"], model_hash or "")) if e["repo_id"] else None
    if own is not None and own < rows[0]["seq"]:
        return                                                                       # this entrant showed it first
    first = rows[0]
    other = db.one("SELECT id FROM entrants WHERE repo_id=? AND id<>? AND kind<>'baseline' AND status<>'test' "
                   "ORDER BY id LIMIT 1", (first["repo_id"], e["id"]))
    db.insert("INSERT INTO flags(challenge_id, entrant_id, commit_id, kind, detail, created_at) VALUES(?,?,?,?,?,?)",
              (ch["id"], e["id"], c["id"], "seen_elsewhere",
               db.dumps({"sha": c["sha"], "model_hash": model_hash, "first_seen_repo_id": first["repo_id"],
                         "first_seen_entrant_id": other["id"] if other else None}), clock.iso()))


def load_test(ch: dict, snapshot_dir: Path) -> tuple[str, str] | None:
    """C-33: init + up to 2 public sample images in the sandbox. Returns (code, message) on failure."""
    from . import runslots
    from .app_state import blobs, engine
    from .gt import store as gt_store
    from .sandbox.driver import ImageIn, Limits, run_snapshot
    s = challenges.settings_of(ch)
    sample = [p["id"] for p in gt_store.usable_pool(ch["id"], "sample")][:2]
    imgs = [ImageIn(ref=str(i), data=blobs().read(db.scalar("SELECT sha FROM images WHERE id=?", (i,))))
            for i in sample]
    with runslots.allocator().take(s["cores"], kind="commit") as cpuset:
        r = run_snapshot(engine(), snapshot_dir, imgs,
                         Limits(cpuset=cpuset, memory_mb=s["memory_mb"], init_timeout_s=float(s["load_timeout_s"]),
                                image_timeout_s=float(s["image_timeout_s"]) * 3), run_label="loadtest")
    if r.outcome == "ok":
        return None
    if r.outcome == "grey":
        raise RuntimeError(f"sandbox server problem during load test: {r.message}")   # retried by the job queue
    if r.category == "import_error":
        mod = _missing_module(r.log_tail)
        if mod:
            return ("load_import_error", f"module={mod}")                            # C-31: the UI names the package
    return (f"load_{r.category}", r.message)


def _missing_module(log_tail: str) -> str | None:
    """C-31: 'No module named 'ultralytics.utils'' -> 'ultralytics' (top-level package only, plain word)."""
    import re
    m = re.search(r"No module named ['\"]([A-Za-z0-9_.]{1,64})['\"]", log_tail or "")
    return m.group(1).split(".")[0] if m else None


def activate(cid: int, *, counted: bool) -> dict:
    c = db.one("SELECT * FROM commits WHERE id=?", (cid,))
    ch = challenges.get(c["challenge_id"])
    now = clock.iso()
    with db.tx():
        db.run("UPDATE commits SET state='superseded', ended_at=? WHERE entrant_id=? AND state='active'",
               (now, c["entrant_id"]))
        db.run("UPDATE commits SET state='active', activated_at=?, counted=?, local_day=? WHERE id=?",
               (now, 1 if counted else 0, _local_day(ch), cid))
        e = entrants.get(c["entrant_id"])
        if e["repo_id"] and c["model_hash"] and e["status"] != "test":
            seq_exists = db.one("SELECT 1 FROM model_first_seen WHERE model_hash=? AND repo_id=?",
                                (c["model_hash"], e["repo_id"]))
            if not seq_exists:                                                      # watch may not have polled yet
                db.insert("INSERT INTO model_first_seen(model_hash, repo_id, sha, branch, seen_at, source) "
                          "VALUES(?,?,?,?,?,?)", (c["model_hash"], e["repo_id"], c["sha"], "", now,
                                                  "teacher_upload" if c["source"] == "teacher_upload" else "commit"))
        audit.log("commit.active", object_kind="commit", object_id=cid, challenge_id=ch["id"],
                  after={"sha": c["sha"], "model_hash": c["model_hash"], "counted": counted})
        for uid in entrants.member_ids(e):                                          # group members are told
            db.insert("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
                      (uid, "commit_active", db.dumps({"challenge": ch["slug"], "sha7": c["sha"][:7],
                                                        "pressed_by": c["pressed_by"]}), now))
    s = challenges.settings_of(ch)
    if s["quick_check"] and ch["state"] == "open":
        try:
            from . import evals
            evals.create_eval(ch, "quick", created_by="commit", only_entrant=c["entrant_id"])
        except Exception:
            log.exception("quick check")
    return dict(db.one("SELECT * FROM commits WHERE id=?", (cid,)))


def reactivate(user: dict, ch: dict, old_id: int) -> dict:
    """C-07: re-activate an earlier snapshot without Gogs. New row, counted."""
    from .app_state import cfg
    e = can_commit(user, ch)
    old = db.one("SELECT * FROM commits WHERE id=? AND entrant_id=?", (old_id, e["id"]))
    if old is None or old["state"] not in ("superseded", "active") or not old["content_hash"]:
        raise ApiError("not_found", 404)
    if old["state"] == "active":
        raise ApiError("already_active", 409)
    s = challenges.settings_of(ch)
    if daily_used(e, ch) >= s["commits_per_day"]:
        raise ApiError("daily_limit", 429, limit=s["commits_per_day"])
    with db.tx():
        cid = db.insert("INSERT INTO commits(challenge_id, entrant_id, repo_id, sha, branch, message, files, model_hash,"
                        " content_hash, state, source, pressed_by, requested_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ch["id"], e["id"], old["repo_id"], old["sha"], old["branch"], old["message"], old["files"],
                         old["model_hash"], old["content_hash"], "checking", "reactivation", user["id"], clock.iso()))
    src, dst = cfg().path("snapshots", str(old_id)), cfg().path("snapshots", str(cid))
    shutil.copytree(src, dst, copy_function=lambda a, b: _link_or_copy(a, b))
    return activate(cid, counted=True)


def _link_or_copy(a, b):
    import os
    try:
        os.link(a, b)
    except OSError:
        shutil.copy2(a, b)


def teacher_upload(actor: dict, ch: dict, e: dict, zip_bytes: bytes, reason: str) -> dict:
    """C-39: teacher uploads a zip for an entrant (Gogs down, etc.). Not counted; first-seen = upload time (B-12)."""
    import io

    from . import fetch
    from .app_state import blobs, cfg
    if not (reason or "").strip():
        raise ApiError("reason_required")
    with db.tx():
        cid = db.insert("INSERT INTO commits(challenge_id, entrant_id, repo_id, sha, state, source, pressed_by,"
                        " requested_at, reason_detail) VALUES(?,?,?,?,?,?,?,?,?)",
                        (ch["id"], e["id"], e["repo_id"], "0" * 40, "checking", "teacher_upload", actor["id"],
                         clock.iso(), reason[:300]))
        audit.log("commit.teacher_upload", actor=actor, object_kind="commit", object_id=cid, challenge_id=ch["id"],
                  reason=reason)
    res = fetch.snapshot_from_zip(io.BytesIO(zip_bytes), blobs=blobs(), snapshots_dir=cfg().path("snapshots"),
                                  commit_id=cid)
    if not res.ok:
        _set(cid, state="rejected", reason_code=res.rejection.reason_code, reason_detail=res.rejection.detail[:500])
        raise ApiError(f"fetch_{res.rejection.reason_code}", 409, path=res.rejection.path)
    _set(cid, files=db.dumps(res.files), model_hash=res.model_hash, content_hash=res.content_hash, state="load_test")
    problem = load_test(ch, res.snapshot_dir)
    if problem:
        _set(cid, state="rejected", reason_code=problem[0], reason_detail=problem[1][:500])
        raise ApiError(problem[0], 409)
    return activate(cid, counted=False)


def invalidate(actor: dict, cid: int, reason: str, policy: str) -> dict:
    """C-40: teacher invalidates a commit; its evals are flagged; policy 'zero' (cheating) or 'exclude'."""
    if policy not in ("zero", "exclude"):
        raise ApiError("bad_request")
    if not (reason or "").strip():
        raise ApiError("reason_required")
    c = db.one("SELECT * FROM commits WHERE id=?", (cid,))
    if c is None:
        raise ApiError("not_found", 404)
    with db.tx():
        db.run("UPDATE commits SET state='invalidated', invalid_policy=?, reason_detail=?, ended_at=? WHERE id=?",
               (policy, reason[:300], clock.iso(), cid))
        if policy == "exclude":
            db.run("UPDATE eval_results SET excluded='invalidated' WHERE commit_id=?", (cid,))
        else:
            for r in db.all("SELECT id FROM eval_results WHERE commit_id=? AND state='ok'", (cid,)):
                db.run("UPDATE eval_scores SET current=0 WHERE result_id=? AND current=1", (r["id"],))
                db.insert("INSERT INTO eval_scores(result_id, score_config_version, pillars, raw, after, current, "
                          "created_at) VALUES(?,?,?,?,?,1,?)", (r["id"], 0, "{}", 0.0, 0.0, clock.iso()))
        audit.log("commit.invalidate", actor=actor, object_kind="commit", object_id=cid,
                  challenge_id=c["challenge_id"], reason=reason, after={"policy": policy})
    from . import board, notify
    board.build(c["challenge_id"])
    e = entrants.get(c["entrant_id"])
    ch = challenges.get(c["challenge_id"])
    for uid in entrants.member_ids(e) if e else []:                                # C-40: tell the entrant why
        notify.notify(uid, "commit_invalidated", {"challenge": ch["slug"], "title": ch["title"],
                                                  "sha7": c["sha"][:7], "policy": policy, "reason": reason[:200]})
    return dict(db.one("SELECT * FROM commits WHERE id=?", (cid,)))


def relink_all(actor: dict) -> dict:
    """G-31 "Re-link all": after Gogs was reinstalled every numeric id changed. Look every linked account, group
    organization and entrant repo up again BY NAME and store the new ids. The teacher decides (password re-entry)
    that the same name still belongs to the same person. Names that no longer exist are listed, never guessed."""
    from . import gogs
    cl = client()
    out = {"users": {"ok": 0, "missing": []}, "groups": {"ok": 0, "missing": []}, "repos": {"ok": 0, "missing": []}}
    try:
        for u in db.all("SELECT id, gogs_user FROM users WHERE gogs_state IN ('verified','broken') AND gogs_user<>''"):
            try:
                o = cl.resolve_owner(u["gogs_user"])
                if o.kind != "user":
                    raise gogs.NotFound(u["gogs_user"])
                db.run("UPDATE users SET gogs_uid=NULL WHERE gogs_uid=? AND id<>?", (o.id, u["id"]))   # unique: free a stale holder
                db.run("UPDATE users SET gogs_uid=?, gogs_user=?, gogs_state='verified' WHERE id=?", (o.id, o.name, u["id"]))
                out["users"]["ok"] += 1
            except gogs.NotFound:
                out["users"]["missing"].append(u["gogs_user"])
        for g in db.all("SELECT id, org_name FROM groups WHERE org_state IN ('verified','broken') AND org_name<>''"):
            try:
                o = cl.resolve_owner(g["org_name"])
                if o.kind != "org":
                    raise gogs.NotFound(g["org_name"])
                db.run("UPDATE groups SET org_uid=?, org_name=?, org_state='verified' WHERE id=?", (o.id, o.name, g["id"]))
                out["groups"]["ok"] += 1
            except gogs.NotFound:
                out["groups"]["missing"].append(g["org_name"])
        for e in db.all("SELECT e.id, e.repo_owner_name, COALESCE(NULLIF(e.repo_name,''), c.repo_name) AS repo "
                        "FROM entrants e JOIN challenges c ON c.id=e.challenge_id WHERE e.repo_owner_name<>'' AND "
                        "e.status IN ('active','test') AND c.state NOT IN ('finalized','archived')"):
            try:
                info = cl.get_repo(e["repo_owner_name"], e["repo"])
                db.run("UPDATE entrants SET repo_id=?, repo_owner_id=?, repo_private=?, repo_state='ok' WHERE id=?",
                       (info.id, info.owner_id, int(info.private), e["id"]))
                out["repos"]["ok"] += 1
            except gogs.NotFound:
                out["repos"]["missing"].append(f"{e['repo_owner_name']}/{e['repo']}")
    except gogs.GogsError as ex:
        raise ApiError("gogs_unreachable", 503, detail=type(ex).__name__)
    db.set_setting("gogs.ids_reset", None)
    audit.log("gogs.relink_all", actor=actor, object_kind="site", after={k: {"ok": v["ok"], "missing": len(v["missing"])}
                                                                        for k, v in out.items()})
    return out


def preflight(user: dict, ch: dict, sha: str) -> int:
    """'Check repo': fetch + rules + sandbox on the public sample images; never counted (T-08)."""
    from . import security
    e = entrants.for_user(ch["id"], user["id"])
    if e is None:
        raise not_enrolled_error(ch)
    if security.rate_limited(f"preflight:{e['id']}", 1, 60, record=False):
        raise ApiError("cooldown", 429, seconds=60)
    security.hit(f"preflight:{e['id']}")
    key = f"preflight:{e['id']}:{clock.ts():.0f}"
    return jobs.enqueue("preflight", key, {"entrant_id": e["id"], "sha": sha.lower(), "user_id": user["id"]},
                        lane="quick", priority=70, max_attempts=1)


@jobs.handler("preflight", lane="quick")
def preflight_job(payload: dict, job: jobs.Job) -> dict:
    from . import fetch, runslots
    from .app_state import blobs, cfg, engine
    from .gt import store as gt_store
    from .sandbox.driver import ImageIn, Limits, run_snapshot
    from .scoring import parse
    e = entrants.get(payload["entrant_id"])
    ch = challenges.get(e["challenge_id"])
    s = challenges.settings_of(ch)
    tmp_snap = cfg().path("tmp", "preflight")
    try:
        res = fetch.fetch_snapshot(client(), e["repo_owner_name"], e["repo_name"] or ch["repo_name"], payload["sha"],
                                   expected_owner_id=e["repo_owner_id"], expected_repo_id=e["repo_id"], blobs=blobs(),
                                   snapshots_dir=tmp_snap, commit_id=f"p{job.id}", tmp_dir=cfg().path("tmp"))
    except fetch.FetchError as ex:
        return {"ok": False, "stage": "fetch", "code": getattr(ex, "code", "fetch_failed"), "detail": str(ex)[:300]}
    if not res.ok:
        return {"ok": False, "stage": "files", "code": res.rejection.reason_code, "path": res.rejection.path,
                "detail": res.rejection.detail, "warnings": [w.__dict__ for w in res.warnings]}
    sample = gt_store.usable_pool(ch["id"], "sample")
    gts = gt_store.eval_gt(ch["id"], [p["id"] for p in sample],
                           gt_store.label_versions_for(ch["id"], [p["id"] for p in sample]))
    imgs = [ImageIn(ref=str(p["id"]), data=blobs().read(db.scalar("SELECT sha FROM images WHERE id=?", (p["id"],))))
            for p in sample]
    try:
        with runslots.allocator().take(s["cores"], kind="preflight") as cpuset:
            r = run_snapshot(engine(), res.snapshot_dir, imgs,
                             Limits(cpuset=cpuset, memory_mb=s["memory_mb"], init_timeout_s=float(s["load_timeout_s"]),
                                    image_timeout_s=float(s["image_timeout_s"]) * 3), run_label=f"pf{job.id}")
    finally:
        shutil.rmtree(res.snapshot_dir, ignore_errors=True)
    n_classes = len(db.loads(ch["classes"], []))
    images = []
    for im in r.images:
        g = gts.get(int(im.ref))
        parsed = parse.parse_frame(im.frame, g.w, g.h, n_classes, s["max_boxes"]) if im.frame and g else None
        images.append({"idx": len(images), "ms": im.ms, "error": im.error,
                       "structural_error": parsed.structural_error if parsed else None,
                       "boxes": [list(b) for b in parsed.boxes] if parsed and not parsed.structural_error else [],
                       "gt": [list(b) for b in g.boxes] if g else [],
                       "conf_missing": parsed.conf_missing if parsed else 0,
                       "url": f"/api/sample-image/{ch['slug']}/{len(images)}"})
    return {"ok": r.outcome == "ok", "stage": "run", "outcome": r.outcome, "category": r.category,
            "message": r.message, "module": _missing_module(r.log_tail) if r.category == "import_error" else None,
            "log": r.log_tail[-20000:], "init_ms": r.init_ms, "images": images,
            "warnings": [w.__dict__ for w in res.warnings], "model_hash": res.model_hash}
