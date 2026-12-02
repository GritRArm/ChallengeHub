"""Teacher administration: site settings, audit log (list / CSV / revert), health, grade export, adjustments,
latency-exclusion clear (A-01…A-13, O-50, GR-25, GR-27, T-12)."""
from __future__ import annotations

import csv
import io
import shutil

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from .. import VERSION, audit, board, challenges, clock, db, entrants, security
from ..webutil import ApiError, api, body, fields, not_found, ok, path_int, require_password
from .challenges import load

SITE_SETTINGS = {
    "site_name": (str, "Challenge Hub"),
    "signup_open": (bool, True),
    "default_theme": (str, "midnight"),
    "hidden_themes": (list, []),
    "nickname_scripts": (list, ["LATIN"]),
    "allowed_hosts": (list, []),
    "per_ip_limits": (bool, True),
    "verify_repo_default": (str, "tv-verify"),
}


def csv_cell(v) -> str:
    """O-50: formula-injection guard for spreadsheet apps."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(v)                                    # numbers stay numbers (-5.0 is not a formula)
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def csv_response(rows: list[list], filename: str) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    for r in rows:
        w.writerow([csv_cell(x) for x in r])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@api(auth="teacher")
def site_settings(request: Request):
    if request.method == "GET":
        return ok({k: db.get_setting(k, d) for k, (_, d) in SITE_SETTINGS.items()})
    data = body(request)
    batch = audit.new_batch()
    for k, v in data.items():
        if k not in SITE_SETTINGS:
            raise ApiError("unknown_fields", 400, fields=[k])
        typ = SITE_SETTINGS[k][0]
        if not isinstance(v, typ) or (typ is list and not all(isinstance(x, str) for x in v)):
            raise ApiError("setting_type", 400, key=k)
        before = db.get_setting(k, SITE_SETTINGS[k][1])
        if before != v:
            db.set_setting(k, v)
            audit.log("site.setting", actor=request.state.user, object_kind="site", object_id=k,
                      before={k: before}, after={k: v}, batch_id=batch, revertable=True)
    return ok({k: db.get_setting(k, d) for k, (_, d) in SITE_SETTINGS.items()})


@api(auth="teacher")
def audit_list(request: Request):
    q, args = "SELECT * FROM audit WHERE 1=1", []
    for key, col in (("challenge", "challenge_id"), ("actor", "actor_id")):
        v = request.query_params.get(key)
        if v and v.isdigit():
            q += f" AND {col}=?"
            args.append(int(v))
    act = request.query_params.get("action")
    if act:
        q += " AND action LIKE ?"
        args.append(act[:40] + "%")
    before = request.query_params.get("before")
    if before and before.isdigit():
        q += " AND id<?"
        args.append(int(before))
    rows = db.all(q + " ORDER BY id DESC LIMIT 200", tuple(args))
    if request.url.path.endswith(".csv"):
        audit.log("audit.export", actor=request.state.user, object_kind="audit")          # A-07
        out = [["id", "at (UTC)", "actor", "role", "ip", "action", "object", "challenge", "before", "after", "reason"]]
        for r in db.all(q + " ORDER BY id", tuple(args)):
            out.append([r["id"], r["at"], r["actor_name"], r["actor_role"], r["ip"], r["action"],
                        f"{r['object_kind']}:{r['object_id']}", r["challenge_id"], r["before"], r["after"], r["reason"]])
        return csv_response(out, "audit.csv")
    return ok({"rows": [dict(r) for r in rows], "chain_ok": audit.verify_chain()[0]})


@api(auth="teacher")
def audit_revert(request: Request):
    """A-03: restore a settings batch's before-values if no later change touched the same keys."""
    data = fields(body(request), ("batch_id", "password"), ("batch_id", "password"))
    require_password(request.state.user, data["password"])                            # S-13
    rows = [dict(r) for r in db.all("SELECT * FROM audit WHERE batch_id=? AND revertable=1 ORDER BY id",
                                    (str(data["batch_id"]),))]
    if not rows:
        if db.scalar("SELECT count(*) FROM audit WHERE batch_id=?", (str(data["batch_id"]),), 0):
            raise ApiError("audit_irreversible", 409)                                # A-06
        raise not_found()
    conflicts = []
    for r in rows:
        key = next(iter(db.loads(r["after"], {})), None)
        later = db.one("SELECT id FROM audit WHERE id>? AND object_kind=? AND object_id=? AND revertable=1 AND "
                       "after LIKE ? AND (batch_id IS NULL OR batch_id<>?)",
                       (r["id"], r["object_kind"], r["object_id"], f'%"{key}"%', r["batch_id"]))
        if later:
            conflicts.append({"key": key, "changed_again_in": later["id"]})
    if conflicts:
        raise ApiError("revert_conflict", 409, conflicts=conflicts)
    u = request.state.user
    by_challenge: dict = {}
    for r in rows:
        before = db.loads(r["before"], {})
        if r["object_kind"] == "challenge":
            by_challenge.setdefault(int(r["object_id"]), {}).update(before)
        elif r["object_kind"] == "site":
            for k, v in before.items():
                db.set_setting(k, v)
    for cid, before in by_challenge.items():
        ch = challenges.get(cid)
        cols = {k: v for k, v in before.items() if k in challenges.COLUMN_FIELDS}
        sets = {k: v for k, v in before.items() if k in challenges.SETTINGS}
        changes = dict(cols)
        if sets:
            changes["settings"] = sets
        challenges.update(u, cid, changes, row_version=ch["row_version"])
    audit.log("audit.revert", actor=u, object_kind="audit", object_id=data["batch_id"])
    return ok({"reverted": len(rows)})


@api(auth="teacher")
def health(request: Request):
    cfg = request.app.state.cfg
    du = shutil.disk_usage(cfg.data_dir)
    try:
        from ..app_state import engine
        engine_ok = engine().ping()
    except Exception:
        engine_ok = False
    queue = {r["lane"]: r["n"] for r in db.all("SELECT lane, count(*) n FROM jobs WHERE state IN ('queued','running') "
                                                "GROUP BY lane")}
    return ok({"version": VERSION, "server_now": clock.iso(), "timezone": request.app.state.site_tz,
               "sandbox_ok": bool(db.get_setting("sandbox_ok", False)), "engine_ok": engine_ok,
               "gogs": db.get_setting("gogs.health", {"state": "unknown"}),
               "clock_jump": db.get_setting("clock_jump"),
               "needs_calibration": bool(db.get_setting("needs_calibration", False)),
               "backup": db.get_setting("backup_status"),
               "disk": {"free_gb": round(du.free / 1e9, 1), "total_gb": round(du.total / 1e9, 1)},
               "engine_disk": db.get_setting("engine_disk", None),                         # O-36
               "queue": queue, "audit_chain_ok": audit.verify_chain()[0]})


@api(auth="user")
def adjustments(request: Request):
    """GR-25: per-member adjustment in final review (group mode). The teacher lists and sets them; a student
    sees only their OWN row (never a team-mate's); validators see none."""
    ch = load(request)
    u = request.state.user
    if request.method == "GET":
        if u["role"] == "teacher":
            rows = db.all("SELECT a.*, u.nickname, g.name AS group_name FROM adjustments a JOIN users u ON "
                          "u.id=a.user_id JOIN groups g ON g.id=a.group_id WHERE a.challenge_id=? ORDER BY g.name, "
                          "u.nickname", (ch["id"],))
            return ok({"adjustments": [dict(r) for r in rows]})
        if u["role"] != "student":
            raise not_found()
        rows = db.all("SELECT a.user_id, a.points, a.note, a.at, g.name AS group_name FROM adjustments a JOIN groups g "
                      "ON g.id=a.group_id WHERE a.challenge_id=? AND a.user_id=?", (ch["id"], u["id"]))
        return ok({"adjustments": [dict(r) for r in rows]})
    if u["role"] != "teacher":
        raise ApiError("forbidden", 403)
    if ch["mode"] != "group":
        raise ApiError("not_group_mode", 409)
    if ch["state"] not in ("final_review", "finalized"):
        raise ApiError("only_in_final_review", 409)
    data = fields(body(request), ("user_id", "points", "note"), ("user_id", "points", "note"))
    try:
        pts = float(data["points"])
    except (TypeError, ValueError):
        raise ApiError("adjustment_invalid")
    if not -100 <= pts <= 100 or not str(data["note"]).strip():
        raise ApiError("adjustment_invalid")
    g = db.one("SELECT g.id FROM groups g JOIN group_members gm ON gm.group_id=g.id WHERE g.challenge_id=? AND "
               "gm.user_id=? ORDER BY gm.id DESC LIMIT 1", (ch["id"], int(data["user_id"])))
    if g is None:
        raise not_found()
    db.run("INSERT INTO adjustments(challenge_id, group_id, user_id, points, note, actor_id, at) VALUES(?,?,?,?,?,?,?) "
           "ON CONFLICT(challenge_id, user_id) DO UPDATE SET points=excluded.points, note=excluded.note, "
           "actor_id=excluded.actor_id, at=excluded.at",
           (ch["id"], g["id"], int(data["user_id"]), pts, str(data["note"])[:500], request.state.user["id"],
            clock.iso()))
    audit.log("grade.adjust", actor=request.state.user, object_kind="user", object_id=data["user_id"],
              challenge_id=ch["id"], after={"points": pts}, reason=str(data["note"])[:200])
    return ok()


@api(auth="teacher")
def export_grades(request: Request):
    """GR-27: one row per student (group mode: per member with periods + adjustment). Uses the same final
    ranking as the board (F-16), so the file always matches the screen."""
    ch = load(request)
    snap = board.build(ch["id"])
    final = {r["entrant_id"]: r for r in (snap.get("final") or {}).get("rows", [])}
    window = {r["entrant_id"]: r for r in snap["rows"]}
    order = [r["entrant_id"] for r in (snap.get("final") or {}).get("rows", [])] or [r["entrant_id"] for r in snap["rows"]]
    rows = [["final_rank", "window_rank", "entrant", "kind", "student_login", "student_name", "nickname", "member_from",
             "member_to", "window_official", "window_provisional", "final_eval_score", "final_state", "final_score",
             "adjustment", "adjustment_note", "grade"]]
    for eid in order:
        e = entrants.get(eid)
        w = window.get(eid, {})
        f = final.get(eid, {})
        if e is None or e["kind"] == "baseline" or e["status"] == "test":
            continue
        base = f.get("score")
        common = [f.get("rank"), w.get("rank")]
        tail = [w.get("official"), w.get("provisional"), f.get("final"), f.get("state"), base]
        if e["kind"] == "user":
            u = db.one("SELECT username, name, nickname FROM users WHERE id=?", (e["user_id"],))
            rows.append(common + [u["nickname"], "user", u["username"], u["name"], u["nickname"], "", ""] + tail
                        + ["", "", base])
        else:
            g = db.one("SELECT * FROM groups WHERE id=?", (e["group_id"],))
            for m in db.all("SELECT gm.*, u.username, u.name, u.nickname FROM group_members gm JOIN users u ON "
                            "u.id=gm.user_id WHERE gm.group_id=? AND gm.state IN ('active','left') ORDER BY gm.id",
                            (g["id"],)):
                adj = db.one("SELECT * FROM adjustments WHERE challenge_id=? AND user_id=?", (ch["id"], m["user_id"]))
                grade = None if base is None else base + (adj["points"] if adj else 0.0)
                rows.append(common + [g["name"], "group", m["username"], m["name"], m["nickname"], m["joined_at"],
                                      m["left_at"]] + tail + [adj["points"] if adj else "",
                                                             adj["note"] if adj else "", grade])
    audit.log("grades.export", actor=request.state.user, object_kind="challenge", object_id=ch["id"],
              challenge_id=ch["id"])
    return csv_response(rows, f"{ch['slug']}-results.csv")


@api(auth="teacher")
def clear_latency(request: Request):
    """T-12: teacher clears a settled latency exclusion; streak → 0, audited and announced."""
    e = entrants.get(path_int(request, "eid"))
    if e is None:
        raise not_found()
    data = fields(body(request), ("reason",), ("reason",))
    with db.tx():
        db.run("UPDATE streaks SET count=0, settled=0, updated_at=? WHERE entrant_id=?", (clock.iso(), e["id"]))
        audit.log("latency.clear", actor=request.state.user, object_kind="entrant", object_id=e["id"],
                  challenge_id=e["challenge_id"], reason=data["reason"], revertable=False)
    _announce_latency_cleared(e, data["reason"])
    board.build(e["challenge_id"])
    return ok()


def _announce_latency_cleared(e: dict, reason: str) -> None:
    """T-12: a system message in the challenge channel and a notice to the entrant's members. Never blocks the clear."""
    try:
        from .. import channel, notify
        ch = challenges.get(e["challenge_id"])
        name = entrants.display(e, None, "nickname")["name"]
        cid = channel.challenge_channel_id(ch["id"])
        if cid is not None:
            channel.post_system(cid, "challenge.latency_cleared", {"challenge": ch["slug"], "title": ch["title"],
                                                                    "entrant": name})
        for uid in entrants.member_ids(e):
            notify.notify(uid, "latency_cleared", {"challenge": ch["slug"], "title": ch["title"], "reason": reason[:200]},
                          coalesce_key=f"latency_cleared:{ch['slug']}")
    except Exception:
        import logging
        logging.getLogger("chub.admin").exception("announce latency clear")


@api(auth="teacher")
def calibrate(request: Request):
    """O-42/T-11/O-56: run the sandbox selftest on this machine (limits probe, echo baseline, tiny miner run).
    On success: sandbox_ok, echo_baseline_ms stored, needs_calibration cleared, live evals resume."""
    try:
        from .. import ops
        result = ops.selftest(request.app.state.cfg)
    except ImportError:
        from ..app_state import engine
        eng = engine()
        result = {"ok": bool(eng.ping() and eng.image_present()), "checks": [{"name": "engine", "ok": eng.ping()}]}
    if result.get("ok"):
        db.set_setting("sandbox_ok", True)
        db.set_setting("needs_calibration", False)
    audit.log("machine.calibrate", actor=request.state.user, object_kind="machine", object_id="selftest",
              after={"ok": bool(result.get("ok"))})
    return ok(result)


@api(auth="staff")
def home(request: Request):
    """Teacher Home "Needs you" queue (§6d): counts + small lists with one-click targets."""
    u = request.state.user
    out: dict = {"server_now": clock.iso()}
    if u["role"] == "teacher":
        out["signups"] = [dict(r) for r in db.all(
            "SELECT id, username, nickname, name, requested_role, gogs_state, created_at FROM users WHERE "
            "status='pending' ORDER BY created_at LIMIT 50")]
        out["group_proposals"] = [dict(r) for r in db.all(
            "SELECT g.id, g.name, c.slug FROM groups g JOIN challenges c ON c.id=g.challenge_id WHERE g.status='pending'"
            " ORDER BY g.id LIMIT 50")]
        out["gt_inbox"] = db.scalar("SELECT count(*) FROM contributions WHERE state='pending'", (), 0)
        out["finals_waiting"] = [dict(r) for r in db.all(
            "SELECT slug, title FROM challenges WHERE state='final_review' ORDER BY id")]
        out["alerts"] = [a for a in (
            None if db.get_setting("sandbox_ok", False) else {"kind": "sandbox_not_ready"},
            {"kind": "needs_calibration"} if db.get_setting("needs_calibration", False) else None,
            {"kind": "gogs", **db.get_setting("gogs.health", {})}
            if db.get_setting("gogs.health", {}).get("state") not in (None, "ok", "unknown") else None,
            {"kind": "clock_jump", **db.get_setting("clock_jump", {})} if db.get_setting("clock_jump") else None,
        ) if a]
        bs = db.get_setting("backup_status")                                          # O-40
        if bs and not bs.get("ok"):
            out["alerts"].append({"kind": "backup_failed", "at": bs.get("at"), "error": bs.get("error", "")})
        elif bs and bs.get("warnings"):
            out["alerts"].append({"kind": "backup_warning", "at": bs.get("at"), "warnings": bs.get("warnings")})
        elif bs is None and db.scalar("SELECT count(*) FROM challenges WHERE state IN ('open','paused')", (), 0):
            out["alerts"].append({"kind": "no_backup_yet"})
        du = shutil.disk_usage(request.app.state.cfg.data_dir)
        if du.free < 5e9:
            out["alerts"].append({"kind": "disk_low", "free_gb": round(du.free / 1e9, 1),
                                  "read_only": du.free < 1e9})                           # O-35
        ed = db.get_setting("engine_disk", None) or {}
        if ed.get("state") in ("low", "full"):                                           # O-36
            out["alerts"].append({"kind": "engine_disk_low", "free_gb": ed.get("free_gb"), "paused": ed["state"] == "full"})
        sr = db.get_setting("signup_refused") or {}                                      # P-17 / S-02
        if sr.get("last_at", "") >= clock.iso(clock.ts() - 3600) and security.per_ip_enabled():
            out["alerts"].append({"kind": "signup_refused", "n": sr.get("n", 1)})
        ids_reset = db.get_setting("gogs.ids_reset")                                     # Gogs user ids changed (watch.py)
        if ids_reset:
            out["alerts"].append({"kind": "gogs_ids_reset", **ids_reset})
        from .. import machine
        drift = machine.drift_alert()                                                    # O-56
        if drift:
            out["alerts"].append(drift)
    out["flags"] = [dict(r) for r in db.all(
        "SELECT f.id, f.kind, f.created_at, c.slug FROM flags f LEFT JOIN challenges c ON c.id=f.challenge_id WHERE "
        "f.state='open' ORDER BY f.id DESC LIMIT 50")]
    return ok(out)


@api(auth="teacher")
def gogs_relink_all(request: Request):
    """G-31: POST /api/admin/gogs/relink-all {password} — new Gogs ids for every linked name (after a reinstall)."""
    from .. import commits
    data = fields(body(request), ("password",), ("password",))
    require_password(request.state.user, data.get("password"))
    return ok(commits.relink_all(request.state.user))


@api(auth="teacher")
def backup_passphrase(request: Request):
    """O-41: GET → {set: bool}; PUT {password, passphrase} sets it ("" clears it). Stored in config.toml (0600) for
    the nightly / manual / pre-upgrade backups; never returned, never logged."""
    from .. import backup_crypt, config
    cfg = request.app.state.cfg
    if request.method == "GET":
        return ok({"set": bool(cfg.backup_passphrase)})
    data = fields(body(request), ("password", "passphrase"), ("password",))
    require_password(request.state.user, data.get("password"))
    value = str(data.get("passphrase") or "")                                  # "" or missing = remove it
    if value:
        try:
            backup_crypt.check_passphrase(value)
        except backup_crypt.BackupCryptError:
            raise ApiError("backup_passphrase_invalid", 400)
    config.set_value(cfg, "backup", "passphrase", value)
    cfg.backup_passphrase = value
    audit.log("ops.backup_passphrase_" + ("set" if value else "cleared"), actor=request.state.user,
              object_kind="site", object_id="backup")
    return ok({"set": bool(value)})


routes = [
    Route("/api/admin/backup-passphrase", backup_passphrase, methods=["GET", "PUT"]),
    Route("/api/admin/gogs/relink-all", gogs_relink_all, methods=["POST"]),
    Route("/api/home", home, methods=["GET"]),
    Route("/api/admin/calibrate", calibrate, methods=["POST"]),
    Route("/api/admin/settings", site_settings, methods=["GET", "PATCH"]),
    Route("/api/admin/audit", audit_list, methods=["GET"]),
    Route("/api/admin/audit.csv", audit_list, methods=["GET"]),
    Route("/api/admin/audit/revert", audit_revert, methods=["POST"]),
    Route("/api/admin/health", health, methods=["GET"]),
    Route("/api/challenges/{slug}/adjustments", adjustments, methods=["GET", "POST"]),
    Route("/api/challenges/{slug}/export.csv", export_grades, methods=["GET"]),
    Route("/api/entrants/{eid:int}/clear-latency", clear_latency, methods=["POST"]),
]
