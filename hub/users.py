"""User accounts: sign-up, approval, roles, removal (P-01…P-29, Appendix B "User status/role").

All functions raise ApiError(code) on rule violations; callers (API, CLI) show the matching text.
Every change is audited.
"""
from __future__ import annotations

from typing import Any

from . import audit, clock, db, security
from .webutil import ApiError

STATUSES = ("pending", "active", "rejected", "disabled", "removed")
ROLES = ("student", "validator", "teacher")
MAX_REAPPLY = 3
MAX_PENDING = 200
OPEN_STATES = ("scheduled", "open", "paused", "ending", "final_running", "final_review")


def get(uid: int) -> dict | None:
    r = db.one("SELECT * FROM users WHERE id=?", (uid,))
    return dict(r) if r else None


def by_username(name: str) -> dict | None:
    r = db.one("SELECT * FROM users WHERE username=?", (name,))
    return dict(r) if r else None


def allowed_scripts() -> set[str]:
    return set(db.get_setting("nickname_scripts", ["LATIN"]))


def public(u: dict, viewer: dict | None = None) -> dict:
    """What the browser may see about a user. Real names and Gogs paths only for staff or self (D-09, D-14)."""
    me = viewer is not None and viewer.get("id") == u["id"]
    staff = viewer is not None and viewer.get("role") in ("teacher", "validator")
    if u["status"] == "removed":
        return {"id": u["id"], "nickname": f"Removed user #{u['id']}", "role": u["role"], "removed": True,
                "avatar": None}
    d = {"id": u["id"], "nickname": u["nickname"], "role": u["role"],
         "avatar": f"/api/blob/avatar/{u['avatar_blob']}" if u.get("avatar_blob") else None}
    if me or staff:
        d.update(name=u["name"], cohort=u["cohort"], class_id=u["class_id"], gogs_user=u["gogs_user"],
                 gogs_state=u["gogs_state"])
    if me or (viewer or {}).get("role") == "teacher":
        d.update(username=u["username"], status=u["status"], requested_role=u["requested_role"],
                 must_change=bool(u["must_change"]), created_at=u["created_at"], last_seen=u["last_seen"],
                 reject_reason=u["reject_reason"], reapply_count=u["reapply_count"],
                 prefs=db.loads(u["prefs"], {}), gogs_url_given=u["gogs_url_given"],
                 approved_at=u["approved_at"])
    return d


def _check_nickname(nick: str, exclude_uid: int | None = None) -> tuple[str, str]:
    p = security.nickname_problem(nick, allowed_scripts())
    if p:
        raise ApiError(p)
    import unicodedata
    nick = unicodedata.normalize("NFC", nick)
    skel = security.nickname_skeleton(nick)
    row = db.one("SELECT id FROM users WHERE nickname_skel=?", (skel,))
    if row and row["id"] != exclude_uid:
        raise ApiError("nickname_taken")
    return nick, skel


def _check_class(cohort: Any, class_id: Any) -> tuple[int | None, int | None]:
    c = None if cohort in (None, "") else cohort
    if c is not None:
        try:
            c = int(c)
        except (TypeError, ValueError):
            raise ApiError("cohort_invalid")
        if not 1990 <= c <= 2100:
            raise ApiError("cohort_invalid")
    k = None if class_id in (None, "") else class_id
    if k is not None:
        row = db.one("SELECT * FROM school_classes WHERE id=? AND active=1", (k,))
        if row is None:
            raise ApiError("class_invalid")
        if c is None:
            c = row["cohort"]
        elif c != row["cohort"]:
            raise ApiError("class_invalid")
    return c, k


def _teachers_active() -> int:
    return db.scalar("SELECT count(*) FROM users WHERE role='teacher' AND status='active'", (), 0)


def create_teacher(*, username: str, password: str, name: str, nickname: str, actor: dict | None = None) -> dict:
    """Setup (P-01) and CLI make-teacher (P-03)."""
    for p in (security.username_problem(username), security.password_problem(password, username, nickname)):
        if p:
            raise ApiError(p)
    try:
        name = security.clean_text(name, max_len=60)
    except ValueError as e:
        raise ApiError(f"name_{e}")
    nick, skel = _check_nickname(nickname)
    if by_username(username):
        raise ApiError("username_taken")
    now = clock.iso()
    with db.tx() as c:
        uid = c.execute(
            "INSERT INTO users(username, pw_hash, role, status, name, nickname, nickname_skel, requested_role, created_at,"
            " approved_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (username, security.hash_password(password), "teacher", "active", name, nick, skel, "teacher", now, now)
        ).lastrowid
        audit.log("user.create_teacher", actor=actor, object_kind="user", object_id=uid,
                  after={"username": username, "role": "teacher"})
    return get(uid)


def signup(data: dict) -> dict:
    """New account: always pending, role student or validator only (P-03, P-16, P-17)."""
    if not db.get_setting("signup_open", True):
        raise ApiError("signup_closed", 403)
    if db.scalar("SELECT count(*) FROM users WHERE status='pending'", (), 0) >= MAX_PENDING:
        raise ApiError("signup_full", 429)
    username = data.get("username", "")
    for p in (security.username_problem(username),
              security.password_problem(data.get("password", ""), username, data.get("nickname", ""))):
        if p:
            raise ApiError(p)
    if by_username(username):
        raise ApiError("username_taken")
    try:
        name = security.clean_text(data.get("name", ""), max_len=60)
    except ValueError as e:
        raise ApiError(f"name_{e}")
    nick, skel = _check_nickname(data.get("nickname", ""))
    role = data.get("role") if data.get("role") in ("student", "validator") else "student"
    cohort, class_id = _check_class(data.get("cohort"), data.get("class_id"))
    gogs_url = (data.get("gogs_url") or "").strip()[:300]
    if not gogs_url:
        raise ApiError("gogs_url_required")
    now = clock.iso()
    with db.tx() as c:
        uid = c.execute(
            "INSERT INTO users(username, pw_hash, role, status, name, nickname, nickname_skel, cohort, class_id,"
            " requested_role, gogs_url_given, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (username, security.hash_password(data["password"]), "student", "pending", name, nick, skel, cohort,
             class_id, role, gogs_url, now)).lastrowid
        audit.log("user.signup", actor={"id": uid, "nickname": nick, "role": "student"}, object_kind="user",
                  object_id=uid, after={"username": username, "requested_role": role})
    return get(uid)


def edit_signup(u: dict, data: dict) -> dict:
    """Pending or rejected users may fix their sign-up; a rejected one goes back to pending (P-19)."""
    if u["status"] not in ("pending", "rejected"):
        raise ApiError("not_allowed", 403)
    if u["status"] == "rejected" and u["reapply_count"] >= MAX_REAPPLY:
        raise ApiError("reapply_limit", 403)
    upd: dict[str, Any] = {}
    if "name" in data:
        try:
            upd["name"] = security.clean_text(data["name"], max_len=60)
        except ValueError as e:
            raise ApiError(f"name_{e}")
    if "nickname" in data:
        upd["nickname"], upd["nickname_skel"] = _check_nickname(data["nickname"], u["id"])
    if "cohort" in data or "class_id" in data:
        upd["cohort"], upd["class_id"] = _check_class(data.get("cohort", u["cohort"]), data.get("class_id", u["class_id"]))
    if "role" in data and data["role"] in ("student", "validator"):
        upd["requested_role"] = data["role"]
    if "gogs_url" in data:
        g = (data["gogs_url"] or "").strip()[:300]
        if not g:
            raise ApiError("gogs_url_required")
        upd["gogs_url_given"] = g
    if u["status"] == "rejected":
        upd.update(status="pending", reapply_count=u["reapply_count"] + 1, reject_reason="")
    if upd:
        sets = ", ".join(f"{k}=?" for k in upd)
        with db.tx():
            db.run(f"UPDATE users SET {sets} WHERE id=?", (*upd.values(), u["id"]))
            audit.log("user.edit_signup", actor=u, object_kind="user", object_id=u["id"],
                      before={k: u.get(k) for k in upd}, after=upd)
    return get(u["id"])


def _open_entries(uid: int) -> int:
    q = ",".join("?" * len(OPEN_STATES))
    return db.scalar(
        f"SELECT count(*) FROM entrants e JOIN challenges c ON c.id=e.challenge_id "
        f"LEFT JOIN group_members gm ON gm.group_id=e.group_id AND gm.state='active' "
        f"WHERE c.state IN ({q}) AND e.status IN ('active','test') AND (e.user_id=? OR gm.user_id=?)",
        (*OPEN_STATES, uid, uid), 0)


def approve(actor: dict, uid: int, *, role: str | None = None) -> dict:
    u = get(uid)
    if u is None or u["status"] != "pending":
        raise ApiError("not_pending", 409)
    if u["id"] == actor["id"]:
        raise ApiError("not_allowed", 403)
    role = role or u["requested_role"]
    if role not in ("student", "validator"):
        raise ApiError("role_invalid")
    now = clock.iso()
    with db.tx():
        db.run("UPDATE users SET status='active', role=?, approved_by=?, approved_at=?, validator_since=? WHERE id=?",
               (role, actor["id"], now, now if role == "validator" else None, uid))
        audit.log("user.approve", actor=actor, object_kind="user", object_id=uid,
                  before={"status": "pending"}, after={"status": "active", "role": role})
    return get(uid)


def reject(actor: dict, uid: int, reason: str) -> dict:
    u = get(uid)
    if u is None or u["status"] != "pending":
        raise ApiError("not_pending", 409)
    try:
        reason = security.clean_text(reason or "", max_len=300)
    except ValueError:
        raise ApiError("reason_required")
    with db.tx():
        db.run("UPDATE users SET status='rejected', reject_reason=? WHERE id=?", (reason, uid))
        audit.log("user.reject", actor=actor, object_kind="user", object_id=uid, reason=reason,
                  before={"status": "pending"}, after={"status": "rejected"})
    return get(uid)


def set_disabled(actor: dict, uid: int, disabled: bool) -> dict:
    u = get(uid)
    if u is None or u["status"] not in ("active", "disabled"):
        raise ApiError("not_allowed", 409)
    if disabled and u["role"] == "teacher":
        if uid == actor["id"] or _teachers_active() <= 1:
            raise ApiError("last_teacher", 409)
    new = "disabled" if disabled else "active"
    with db.tx():
        db.run("UPDATE users SET status=? WHERE id=?", (new, uid))
        if disabled:
            security.end_all_sessions(uid)
        audit.log("user.disable" if disabled else "user.enable", actor=actor, object_kind="user", object_id=uid,
                  before={"status": u["status"]}, after={"status": new})
    return get(uid)


def reset_password(actor: dict | None, uid: int) -> str:
    """Temporary password shown once; must change at next sign-in; all sessions end (P-05, P-06)."""
    u = get(uid)
    if u is None or u["status"] == "removed":
        raise ApiError("not_found", 404)
    pw = security.temp_password()
    with db.tx():
        db.run("UPDATE users SET pw_hash=?, must_change=1 WHERE id=?", (security.hash_password(pw), uid))
        security.end_all_sessions(uid)
        audit.log("user.reset_password", actor=actor, object_kind="user", object_id=uid)
    return pw


def change_password(u: dict, old: str, new: str, keep_token: str | None) -> None:
    if not security.verify_password(old or "", u["pw_hash"]):
        raise ApiError("password_wrong", 403)
    p = security.password_problem(new or "", u["username"], u["nickname"])
    if p:
        raise ApiError(p)
    with db.tx():
        db.run("UPDATE users SET pw_hash=?, must_change=0 WHERE id=?", (security.hash_password(new), u["id"]))
        security.end_all_sessions(u["id"], except_token=keep_token)
        audit.log("user.change_password", actor=u, object_kind="user", object_id=u["id"])


def change_role(actor: dict, uid: int, role: str) -> dict:
    """P-24, P-25, P-26, P-04 (Appendix B 'User role')."""
    u = get(uid)
    if u is None or u["status"] not in ("active", "disabled"):
        raise ApiError("not_found", 404)
    if role not in ROLES:
        raise ApiError("role_invalid")
    if role == u["role"]:
        return u
    if u["role"] == "teacher" and _teachers_active() <= 1:
        raise ApiError("last_teacher", 409)
    if u["role"] == "teacher" and uid == actor["id"]:
        raise ApiError("last_teacher", 409) if _teachers_active() <= 1 else ApiError("not_allowed", 403)
    if u["role"] == "student" and role == "validator" and _open_entries(uid):
        raise ApiError("has_open_entries", 409)
    upd = {"role": role}
    if role == "validator":
        upd["validator_since"] = clock.iso()
    with db.tx():
        db.run("UPDATE users SET " + ", ".join(f"{k}=?" for k in upd) + " WHERE id=?", (*upd.values(), uid))
        audit.log("user.role", actor=actor, object_kind="user", object_id=uid, before={"role": u["role"]},
                  after={"role": role})
    return get(uid)


def remove(actor: dict, uid: int) -> None:
    """Pending/rejected → hard delete; others → anonymized, history kept (P-27, P-28)."""
    u = get(uid)
    if u is None or u["status"] == "removed":
        raise ApiError("not_found", 404)
    if u["role"] == "teacher" and (_teachers_active() <= 1 or uid == actor["id"]):
        raise ApiError("last_teacher", 409)
    if _open_entries(uid):
        raise ApiError("has_open_entries", 409)
    with db.tx():
        if u["status"] in ("pending", "rejected") and not db.scalar(
                "SELECT count(*) FROM messages WHERE author_id=?", (uid,), 0):
            db.run("DELETE FROM sessions WHERE user_id=?", (uid,))
            db.run("DELETE FROM verify_codes WHERE subject_kind='user' AND subject_id=?", (uid,))
            db.run("DELETE FROM users WHERE id=?", (uid,))
            audit.log("user.delete", actor=actor, object_kind="user", object_id=uid,
                      before={"username": u["username"], "status": u["status"]})
            return
        anon = f"removed-{uid}"
        db.run("UPDATE users SET status='removed', username=?, name='', nickname=?, nickname_skel=?, avatar_blob=NULL,"
               " gogs_uid=NULL, gogs_user='', gogs_url_given='', gogs_state='unlinked', removed_at=?,"
               " pw_hash='!' WHERE id=?", (anon, f"Removed user #{uid}", f"#removed{uid}", clock.iso(), uid))
        security.end_all_sessions(uid)
        audit.log("user.remove", actor=actor, object_kind="user", object_id=uid,
                  before={"username": u["username"], "status": u["status"]}, after={"status": "removed"})


def set_avatar(actor: dict, uid: int, blob: str | None) -> None:
    with db.tx():
        db.run("UPDATE users SET avatar_blob=? WHERE id=?", (blob, uid))
        audit.log("user.avatar" if blob else "user.avatar_reset", actor=actor, object_kind="user", object_id=uid)


def unlink_gogs(actor: dict, uid: int) -> dict:
    """G-05: teacher clears a user's Gogs link; the uid can then be linked to another account.
    Pending codes are cancelled. Entrants keep their repo links until the person links again."""
    u = get(uid)
    if u is None or u["status"] == "removed":
        raise ApiError("not_found", 404)
    with db.tx():
        db.run("UPDATE users SET gogs_uid=NULL, gogs_user='', gogs_state='unlinked' WHERE id=?", (uid,))
        db.run("UPDATE verify_codes SET state='replaced' WHERE subject_kind='user' AND subject_id=? AND state='active'",
               (uid,))
        audit.log("user.gogs_unlink", actor=actor, object_kind="user", object_id=uid,
                  before={"gogs_uid": u["gogs_uid"], "gogs_user": u["gogs_user"], "gogs_state": u["gogs_state"]},
                  after={"gogs_state": "unlinked"})
    return get(uid)


def update_self(u: dict, data: dict) -> dict:
    """Self-edit: nickname once per 7 days, prefs (P-29)."""
    upd: dict[str, Any] = {}
    if "nickname" in data and data["nickname"] != u["nickname"]:
        last = u.get("nickname_changed_at")
        if last and clock.ts() - clock.to_ts(last) < 7 * 86400 and u["status"] == "active":
            raise ApiError("nickname_once_a_week", 429)
        upd["nickname"], upd["nickname_skel"] = _check_nickname(data["nickname"], u["id"])
        upd["nickname_changed_at"] = clock.iso()
    if "prefs" in data:
        p = data["prefs"]
        if not isinstance(p, dict):
            raise ApiError("bad_request")
        allowed = {"theme": str, "accent": str, "density": str, "text_size": str, "motion": str, "chat_width": int,
                   "chat_open": bool, "locale": str}
        cur = db.loads(u["prefs"], {})
        for k, v in p.items():
            if k not in allowed or not isinstance(v, allowed[k]) or (isinstance(v, str) and len(v) > 40):
                raise ApiError("bad_prefs")
            cur[k] = v
        upd["prefs"] = db.dumps(cur)
    if upd:
        with db.tx():
            db.run("UPDATE users SET " + ", ".join(f"{k}=?" for k in upd) + " WHERE id=?", (*upd.values(), u["id"]))
            if "nickname" in upd:
                audit.log("user.nickname", actor=u, object_kind="user", object_id=u["id"],
                          before={"nickname": u["nickname"]}, after={"nickname": upd["nickname"]})
    return get(u["id"])


def purge_stale() -> int:
    """Pending/rejected with no activity for 30 days are deleted (P-20)."""
    cutoff = clock.iso(clock.ts() - 30 * 86400)
    rows = db.all("SELECT id FROM users WHERE status IN ('pending','rejected') AND COALESCE(last_seen, created_at) < ?",
                  (cutoff,))
    n = 0
    for r in rows:
        with db.tx():
            db.run("DELETE FROM sessions WHERE user_id=?", (r["id"],))
            db.run("DELETE FROM verify_codes WHERE subject_kind='user' AND subject_id=?", (r["id"],))
            db.run("DELETE FROM users WHERE id=?", (r["id"],))
            audit.log("user.expire", object_kind="user", object_id=r["id"])
        n += 1
    return n
