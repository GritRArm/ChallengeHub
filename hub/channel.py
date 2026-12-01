"""Discord-lite channels (H-01…H-33): ACL, messages, photos, mentions, emoji reactions, read state, moderation, poll.

Design notes (why it looks like this):
* One ACL SQL (`_visible_sql`) answers both "may this user read channel X" and "which channels may they read", so the
  poll, the channel list and the single-channel checks can never disagree (H-24, S-05).
* Raw text is stored (never HTML). We only NFC-normalize and strip bidi / zero-width / control characters (H-03).
* Every change to a message writes a row into `channel_events` in the same transaction. The poll cursor is the max
  event seq, so new messages, edits, deletions, reactions and pins all travel through the same cheap query (H-15).
* Ordering is by message id, never by clock (H-16).
* Moderation actions are audited with `audit.log` (A-01); a teacher removal keeps the original text in the audit row.
"""
from __future__ import annotations

import collections
import hashlib
import random
import re
import sqlite3
import threading
import unicodedata
from typing import Any

from . import audit, clock, db, notify, security
from .webutil import ApiError, not_found

MAX_REACTION_KINDS = 20                                                                 # H-13 (distinct emoji per message)
MAX_PHOTO_BYTES = 10 * 1024 * 1024                                                      # H-28
MAX_PHOTOS = 4                                                                          # H-29 (per message)
UPLOAD_LIMIT = (10, 60)                                                                 # H-30 (uploads per user per window s)
PENDING_KEEP_S = 24 * 3600                                                              # H-33
SEARCH_PAGE = 25                                                                        # H-34
SEARCH_LEN = (2, 100)                                                                   # H-34 (query length after trim)
SEARCH_LIMIT = (30, 60)                                                                 # H-34 (searches per user per window s)
MAX_LEN = 4000                                                                          # H-04
EDIT_WINDOW_S = 15 * 60                                                                 # H-09
MAX_PINS = 50                                                                           # H-12
MAX_USER_MENTIONS = 20                                                                  # H-07
PAGE = 50                                                                               # H-27
BROADCAST = ("everyone", "students", "validators")                                      # H-06
STUDENT_OPEN = ("open", "paused", "ending", "final_running", "final_review")
MUTE_SECONDS = {"10m": 600, "1h": 3600, "1d": 86400, "until_lifted": None}              # H-25
EVENTS_KEEP = 20000
_global_lock = threading.Lock()


# ------------------------------------------------------------------------------------------- text
def sanitize(text: Any) -> str:
    """NFC, strip bidi/zero-width/control characters, trim (H-03). Raises ApiError message_empty / message_length."""
    if not isinstance(text, str):
        raise ApiError("bad_request")
    if len(text) > MAX_LEN * 4:
        raise ApiError("message_length")
    s = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    out = []
    for ch in s:
        if ch in "\n\t":
            out.append(ch)
        elif ch in "  ":
            out.append("\n")
        elif unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co"):
            continue
        else:
            out.append(ch)
    s = "".join(out).strip()
    if not s:
        raise ApiError("message_empty")
    if len(s) > MAX_LEN:
        raise ApiError("message_length")                                                # H-04
    return s


_MENTION_RE = re.compile(r"(?<![\w@.])@(\w[\w.\-]{0,39})")


def parse_mention_tokens(text: str) -> list[str]:
    seen, out = set(), []
    for m in _MENTION_RE.finditer(text):
        t = m.group(1).rstrip(".-")
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


# ------------------------------------------------------------------------------------------- emoji reactions (H-13)
_PICT = ("\u00a9\u00ae\u203c\u2049\u2122\u2139\u2194-\u21aa\u231a-\u23ff\u24c2\u25a0-\u25ff\u2600-\u27bf"
         "\u2934\u2935\u2b05-\u2b55\u3030\u303d\u3297\u3299\U0001f000-\U0001f0ff\U0001f170-\U0001f251"
         "\U0001f300-\U0001f6ff\U0001f7e0-\U0001f7f0\U0001f900-\U0001faff")
_ELEM = rf"[{_PICT}](?:\ufe0f|[\U0001f3fb-\U0001f3ff])?"
_EMOJI_RE = re.compile(
    rf"(?:{_ELEM}(?:\u200d{_ELEM})*"                                  # one pictograph, tone, or a ZWJ sequence
    r"|[\U0001f1e6-\U0001f1ff]{2}"                                     # flag (two regional indicators)
    r"|[0-9#*]\ufe0f?\u20e3"                                           # keycap
    r"|\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f)")               # subdivision flag (England…)


def normalize_reaction(kind: Any) -> str:
    """A reaction is one emoji (a single grapheme: a symbol, a skin tone, a ZWJ family, a flag, a keycap).
    Returned without the variation selector U+FE0F so ❤ and ❤️ are one reaction. Raises ApiError reaction_invalid."""
    if not isinstance(kind, str) or not kind or len(kind) > 32:
        raise ApiError("reaction_invalid", 400)
    k = kind.replace("\ufe0f", "")
    if not k or not _EMOJI_RE.fullmatch(kind):
        raise ApiError("reaction_invalid", 400)
    return k


# ------------------------------------------------------------------------------------------- channels + ACL
_CH_SQL = ("SELECT c.*, h.state AS ch_state, h.slug AS ch_slug FROM channels c "
           "LEFT JOIN challenges h ON h.id=c.challenge_id")


def ensure_global() -> None:
    """#announcements and #general are created on demand (once)."""
    if db.scalar("SELECT count(*) FROM channels WHERE kind IN ('announcements','general')", (), 0) >= 2:
        return
    with _global_lock, db.tx() as c:
        for kind in ("announcements", "general"):
            c.execute("INSERT OR IGNORE INTO channels(kind, name, validators_read, created_at) VALUES(?,?,1,?)",
                      (kind, kind, clock.iso()))


def announcements_channel_id() -> int:
    ensure_global()
    return db.scalar("SELECT id FROM channels WHERE kind='announcements'")


def general_channel_id() -> int:
    ensure_global()
    return db.scalar("SELECT id FROM channels WHERE kind='general'")


def get(cid: int) -> dict | None:
    r = db.one(_CH_SQL + " WHERE c.id=?", (cid,))
    return dict(r) if r else None


def challenge_channel_id(challenge_id: int) -> int | None:
    return db.scalar("SELECT id FROM channels WHERE challenge_id=? AND kind='challenge'", (challenge_id,))


def frozen(ch: dict) -> bool:
    """Archived = frozen for everybody (H-12, H-23)."""
    return bool(ch["archived"]) or ch["ch_state"] == "archived"


def _visible_sql(role: str, with_id: bool) -> str:
    tail = " AND c.id=:cid" if with_id else ""
    if role == "teacher":
        return _CH_SQL + " WHERE 1=1" + tail
    if role == "validator":
        return (_CH_SQL + " WHERE (c.kind IN ('announcements','general','challenge') "
                "OR (c.kind='group' AND c.validators_read=1))" + tail)
    return (_CH_SQL + " WHERE (c.kind IN ('announcements','general') "
            "OR (c.kind='challenge' AND h.state NOT IN ('draft','scheduled') AND EXISTS ("
            "  SELECT 1 FROM entrants e WHERE e.challenge_id=c.challenge_id AND e.status IN ('active','frozen','test')"
            "  AND ((e.kind='user' AND e.user_id=:u) OR (e.kind='group' AND EXISTS ("
            "    SELECT 1 FROM group_members gm WHERE gm.group_id=e.group_id AND gm.user_id=:u AND gm.state='active')))))"
            " OR (c.kind='group' AND EXISTS (SELECT 1 FROM group_members gm JOIN groups g ON g.id=gm.group_id "
            "  WHERE gm.group_id=c.group_id AND gm.user_id=:u AND gm.state='active' AND g.status IN ('approved','frozen')))"
            ")" + tail)


def readable_channels(user: dict) -> list[dict]:
    if user["status"] != "active":
        return []
    ensure_global()
    rows = db.all(_visible_sql(user["role"], False) + " ORDER BY c.id", {"u": user["id"]})
    order = {"announcements": 0, "general": 1, "challenge": 2, "group": 3}
    return sorted((dict(r) for r in rows), key=lambda c: (order[c["kind"]], c["id"]))


def readable(user: dict, cid: int) -> dict | None:
    """The channel row if `user` may read it, else None (callers answer 404, S-05)."""
    if user["status"] != "active":
        return None
    r = db.one(_visible_sql(user["role"], True), {"u": user["id"], "cid": cid})
    return dict(r) if r else None


def can_read(user: dict, channel: dict) -> bool:
    return readable(user, channel["id"]) is not None


def post_block_reason(user: dict, ch: dict) -> str | None:
    """Why `user` may not post in a channel they can read (None = may post). Mutes/flood are checked separately."""
    if frozen(ch):
        return "channel_frozen"
    role, st = user["role"], ch["ch_state"]
    if ch["kind"] == "announcements" and role == "student":
        return "read_only"
    if ch["kind"] in ("challenge", "group"):
        if role == "student" and st not in STUDENT_OPEN:
            return "read_only"                                                           # Finalized = read-only (H-23)
        if role == "validator" and st == "finalized":
            return "read_only"
    if ch["locked"] and role != "teacher":
        return "channel_locked"
    return None


def can_post(user: dict, channel: dict) -> bool:
    ch = get(channel["id"])
    return ch is not None and can_read(user, ch) and post_block_reason(user, ch) is None


def reader_ids(ch: dict) -> list[tuple[int, str]]:
    """(user id, role) of every active user who can read the channel — used to expand @everyone etc."""
    kind = ch["kind"]
    if kind in ("announcements", "general"):
        rows = db.all("SELECT id, role FROM users WHERE status='active'")
        return [(r["id"], r["role"]) for r in rows]
    staff = "role='teacher'" + (" OR role='validator'" if kind == "challenge" or ch["validators_read"] else "")
    rows = list(db.all(f"SELECT id, role FROM users WHERE status='active' AND ({staff})"))
    if kind == "challenge" and ch["ch_state"] not in ("draft", "scheduled"):
        rows += db.all("SELECT u.id, u.role FROM users u WHERE u.status='active' AND u.role='student' AND u.id IN ("
                       " SELECT user_id FROM entrants WHERE challenge_id=:c AND kind='user' "
                       "  AND status IN ('active','frozen','test')"
                       " UNION SELECT gm.user_id FROM group_members gm JOIN entrants e ON e.group_id=gm.group_id "
                       "  AND e.kind='group' AND e.challenge_id=:c WHERE gm.state='active' "
                       "  AND e.status IN ('active','frozen','test'))", {"c": ch["challenge_id"]})
    elif kind == "group":
        rows += db.all("SELECT u.id, u.role FROM users u JOIN group_members gm ON gm.user_id=u.id "
                       "JOIN groups g ON g.id=gm.group_id WHERE u.status='active' AND u.role='student' "
                       "AND gm.group_id=? AND gm.state='active' AND g.status IN ('approved','frozen')",
                       (ch["group_id"],))
    return [(r["id"], r["role"]) for r in rows]


def _enrolled_user_ids(cid: int) -> list[int]:
    rows = db.all("SELECT u.id FROM users u WHERE u.status='active' AND u.role='student' AND u.id IN ("
                  " SELECT user_id FROM entrants WHERE challenge_id=:c AND kind='user' AND status IN ('active','frozen','test')"
                  " UNION SELECT gm.user_id FROM group_members gm JOIN entrants e ON e.group_id=gm.group_id "
                  "  AND e.kind='group' AND e.challenge_id=:c WHERE gm.state='active' "
                  "  AND e.status IN ('active','frozen','test'))", {"c": cid})
    return [r["id"] for r in rows]


# ------------------------------------------------------------------------------------------- events
def _event(c: sqlite3.Connection, channel_id: int, message_id: int, kind: str) -> None:
    seq = c.execute("INSERT INTO channel_events(channel_id, message_id, kind) VALUES(?,?,?)",
                    (channel_id, message_id, kind)).lastrowid
    if seq % 1000 == 0 and seq > EVENTS_KEEP:
        cut = seq - EVENTS_KEEP
        c.execute("DELETE FROM channel_events WHERE seq<=?", (cut,))
        c.execute("INSERT INTO settings(key, value) VALUES('chan_events_floor', ?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(cut),))


# ------------------------------------------------------------------------------------------- mutes
def active_mute(uid: int, cid: int) -> dict | None:
    r = db.one("SELECT * FROM mutes WHERE user_id=? AND lifted_at IS NULL AND (channel_id IS NULL OR channel_id=?) "
               "AND (until IS NULL OR until>?) ORDER BY id DESC LIMIT 1", (uid, cid, clock.iso()))
    return dict(r) if r else None


# ------------------------------------------------------------------------------------------- mentions
def _resolve_mentions(author: dict, ch: dict, text: str) -> dict:
    """{'meta': [...], 'notify': {uid}, 'broadcast': [...]}  (H-06, H-07, H-08)."""
    tokens = parse_mention_tokens(text)
    teacher = author["role"] == "teacher"
    broadcast = [t.lower() for t in tokens if t.lower() in BROADCAST] if teacher else []
    names = [t for t in tokens if t.lower() not in BROADCAST][:MAX_USER_MENTIONS]
    meta, notify_ids = [], set()
    if names:
        skels = {security.nickname_skeleton(n): n for n in names}
        rows = db.all(f"SELECT id, nickname, status FROM users WHERE nickname_skel IN ({','.join('?' * len(skels))})",
                      tuple(skels))
        for r in rows:
            inactive = r["status"] != "active"
            meta.append({"u": r["id"], "n": r["nickname"], "inactive": inactive})
            if inactive or r["id"] == author["id"]:
                continue                                                                # H-08
            if readable({"id": r["id"], "role": db.scalar("SELECT role FROM users WHERE id=?", (r["id"],)),
                         "status": "active"}, ch["id"]):
                notify_ids.add(r["id"])                                                 # H-07
    if broadcast:
        for uid, role in reader_ids(ch):
            if uid == author["id"]:
                continue
            if "everyone" in broadcast or (role == "student" and "students" in broadcast) \
                    or (role == "validator" and "validators" in broadcast):
                notify_ids.add(uid)
    return {"meta": meta, "notify": notify_ids, "broadcast": broadcast}


def _store_mentions(c: sqlite3.Connection, mid: int, ch: dict, author: dict, text: str, res: dict,
                    already: set[int]) -> None:
    c.execute("DELETE FROM mentions WHERE message_id=? AND user_id NOT IN (%s)"
              % (",".join(str(int(i)) for i in res["notify"]) or "NULL"), (mid,))
    for uid in res["notify"]:
        c.execute("INSERT OR IGNORE INTO mentions(message_id, user_id) VALUES(?,?)", (mid, uid))
    fresh = res["notify"] - already
    if fresh:
        snippet = text[:120]
        for uid in fresh:
            notify.notify(uid, "mention", {"channel_id": ch["id"], "channel": ch["name"], "challenge": ch["ch_slug"],
                                           "message_id": mid, "from": author["nickname"], "snippet": snippet,
                                           "broadcast": bool(res["broadcast"])},
                          coalesce_key=f"mention:{ch['id']}")


# ------------------------------------------------------------------------------------------- post
def _check_flood(user: dict, ch: dict, body: str) -> None:
    """H-05. Teacher exempt."""
    if user["role"] == "teacher":
        return
    key = f"msg:{user['id']}"
    if security.rate_limited(key, 5, 10, record=False) or security.rate_limited(key, 20, 60, record=False):
        raise ApiError("flood", 429, retry_after=10)
    now = clock.ts()
    for r in db.all("SELECT body, created_at FROM messages WHERE author_id=? ORDER BY id DESC LIMIT 5", (user["id"],)):
        if body and now - clock.to_ts(r["created_at"]) <= 60 and r["body"] == body:
            raise ApiError("duplicate_message", 429)
    if ch["slow_mode_s"]:
        last = db.scalar("SELECT created_at FROM messages WHERE channel_id=? AND author_id=? ORDER BY id DESC LIMIT 1",
                         (ch["id"], user["id"]))
        if last:
            wait = ch["slow_mode_s"] - (now - clock.to_ts(last))
            if wait > 0:
                raise ApiError("slow_mode", 429, retry_after=int(wait) + 1)
    security.hit(key)


def _attachment_ids(user: dict, cid: int, raw: Any) -> list[int]:
    """Photos waiting in the composer that go with this message (H-29): mine, same channel, not yet used."""
    if raw is None or raw == []:
        return []
    if not isinstance(raw, list) or any(not isinstance(i, int) or isinstance(i, bool) for i in raw):
        raise ApiError("bad_request")
    if len(set(raw)) != len(raw):
        raise ApiError("attachment_invalid", 400)
    if len(raw) > MAX_PHOTOS:
        raise ApiError("too_many_photos", 400, max=MAX_PHOTOS)
    for i in raw:
        if not db.one("SELECT 1 FROM message_attachments WHERE id=? AND uploader_id=? AND channel_id=? "
                      "AND message_id IS NULL", (i, user["id"], cid)):
            raise ApiError("attachment_invalid", 400)
    return list(raw)


def post_message(user: dict, cid: int, text: Any, *, reply_to: Any = None, client_msg_id: Any = None,
                 attachments: Any = None) -> tuple[dict, bool]:
    """Returns (raw message row as dict, duplicate?). Raises ApiError (404 if the channel is not readable).
    `attachments` = ids of photos uploaded first (H-29); a message may be photos only."""
    ch = readable(user, cid)
    if ch is None:
        raise not_found()
    if client_msg_id is not None:
        if not isinstance(client_msg_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", client_msg_id):
            raise ApiError("bad_request")
        old = db.one("SELECT * FROM messages WHERE author_id=? AND client_msg_id=?", (user["id"], client_msg_id))
        if old is not None:                                                             # H-17
            if old["channel_id"] != cid:
                raise ApiError("client_msg_id_reused", 409)
            return dict(old), True
    reason = post_block_reason(user, ch)
    if reason:
        raise ApiError(reason, 403)
    m = active_mute(user["id"], cid)
    if m:
        raise ApiError("muted", 403, until=m["until"])                                  # H-25
    ids = _attachment_ids(user, cid, attachments)
    try:
        body = sanitize(text)
    except ApiError as e:
        if not (ids and e.code == "message_empty"):
            raise
        body = ""                                                                       # photos only
    if reply_to is not None:
        if not isinstance(reply_to, int) or isinstance(reply_to, bool) or not db.one(
                "SELECT 1 FROM messages WHERE id=? AND channel_id=?", (reply_to, cid)):
            raise ApiError("reply_invalid", 400)
    _check_flood(user, ch, body)
    return _insert(user, ch, body, reply_to, client_msg_id, attach_ids=ids)


def _insert(author: dict | None, ch: dict, body: str, reply_to: int | None, client_msg_id: str | None,
            meta_extra: dict | None = None, attach_ids: list[int] | None = None) -> tuple[dict, bool]:
    res = _resolve_mentions(author, ch, body) if author else {"meta": [], "notify": set(), "broadcast": []}
    meta = dict(meta_extra or {})
    if res["meta"]:
        meta["mentions"] = res["meta"]
    if res["broadcast"]:
        meta["broadcast"] = res["broadcast"]
    try:
        with db.tx() as c:
            mid = c.execute("INSERT INTO messages(channel_id, author_id, body, reply_to, client_msg_id, created_at, meta)"
                            " VALUES(?,?,?,?,?,?,?)",
                            (ch["id"], author["id"] if author else None, body, reply_to, client_msg_id, clock.iso(),
                             db.dumps(meta))).lastrowid
            if attach_ids:
                n = c.execute(f"UPDATE message_attachments SET message_id=? WHERE message_id IS NULL AND id IN "
                              f"({','.join('?' * len(attach_ids))})", (mid, *attach_ids)).rowcount
                if n != len(attach_ids):
                    raise ApiError("attachment_invalid", 400)                           # used by a parallel send: roll back
            if author:
                _store_mentions(c, mid, ch, author, body, res, set())
                c.execute("INSERT INTO read_state(user_id, channel_id, last_read_id) VALUES(?,?,?) "
                          "ON CONFLICT(user_id, channel_id) DO UPDATE SET last_read_id=max(last_read_id, excluded.last_read_id)",
                          (author["id"], ch["id"], mid))
            _event(c, ch["id"], mid, "new")
    except sqlite3.IntegrityError:
        if author and client_msg_id:                                                    # lost a double-send race
            old = db.one("SELECT * FROM messages WHERE author_id=? AND client_msg_id=?", (author["id"], client_msg_id))
            if old:
                return dict(old), True
        raise
    return dict(db.one("SELECT * FROM messages WHERE id=?", (mid,))), False


def post_system(channel_id: int, text_key: str, params: dict | None = None) -> dict:
    """System message (author NULL). The client renders `system.key` with `system.params` from the texts file."""
    ch = get(channel_id)
    if ch is None:
        raise not_found()
    row, _ = _insert(None, ch, "", None, None, {"system": {"key": text_key, "params": params or {}}})
    return row


def post_system_or_user(actor: dict | None, channel_id: int, text: str) -> dict:
    """Announcements from the composer (H-19): a user post by `actor` (no flood limits), or a system text."""
    if actor is None:
        return post_system(channel_id, "text", {"text": sanitize(text)})
    ch = get(channel_id)
    if ch is None:
        raise not_found()
    body = sanitize(text)
    reason = post_block_reason(actor, ch)
    if reason or actor["role"] not in ("teacher", "validator") and ch["kind"] == "announcements":
        raise ApiError(reason or "read_only", 403)
    row, _ = _insert(actor, ch, body, None, None)
    return row


# ------------------------------------------------------------------------------------------- edit / delete / pin / react
def _load(user: dict, mid: int) -> tuple[dict, dict]:
    m = db.one("SELECT * FROM messages WHERE id=?", (mid,))
    if m is None:
        raise not_found()
    ch = readable(user, m["channel_id"])
    if ch is None:
        raise not_found()
    return dict(m), ch


def edit_message(user: dict, mid: int, text: Any) -> dict:
    m, ch = _load(user, mid)
    if m["author_id"] != user["id"]:
        raise ApiError("forbidden", 403)
    if m["deleted_kind"]:
        raise ApiError("message_deleted", 409)
    reason = post_block_reason(user, ch)
    if reason:
        raise ApiError(reason, 403)
    if active_mute(user["id"], ch["id"]):
        raise ApiError("muted", 403)
    if clock.ts() - clock.to_ts(m["created_at"]) > EDIT_WINDOW_S:
        raise ApiError("edit_window", 409)                                              # H-09
    body = sanitize(text)
    if body == m["body"]:
        return m
    if security.rate_limited(f"edit:{user['id']}", 10, 60):
        raise ApiError("flood", 429, retry_after=10)
    res = _resolve_mentions(user, ch, body)
    already = {r[0] for r in db.all("SELECT user_id FROM mentions WHERE message_id=?", (mid,))}
    meta = db.loads(m["meta"], {})
    meta.pop("mentions", None)
    meta.pop("broadcast", None)
    if res["meta"]:
        meta["mentions"] = res["meta"]
    if res["broadcast"]:
        meta["broadcast"] = res["broadcast"]
    with db.tx() as c:
        c.execute("INSERT INTO message_history(message_id, body, changed_at, kind) VALUES(?,?,?,'edit')",
                  (mid, m["body"], clock.iso()))
        c.execute("UPDATE messages SET body=?, edited_at=?, meta=? WHERE id=?", (body, clock.iso(), db.dumps(meta), mid))
        _store_mentions(c, mid, ch, user, body, res, already)
        _event(c, ch["id"], mid, "edit")
    return dict(db.one("SELECT * FROM messages WHERE id=?", (mid,)))


def delete_message(user: dict, mid: int, reason: str = "", ip: str = "", request_id: str | None = None) -> dict:
    """Author: tombstone. Teacher on someone else's message: 'removed by teacher', content kept in the audit (H-10)."""
    m, ch = _load(user, mid)
    if frozen(ch):
        raise ApiError("channel_frozen", 403)
    mine = m["author_id"] == user["id"]
    if not mine and user["role"] != "teacher":
        raise ApiError("forbidden", 403)
    if m["deleted_kind"]:
        return m
    kind = "author" if mine else "teacher"
    with db.tx() as c:
        c.execute("INSERT INTO message_history(message_id, body, changed_at, kind) VALUES(?,?,?,'delete')",
                  (mid, m["body"], clock.iso()))
        c.execute("UPDATE messages SET body='', deleted_kind=?, pinned=0 WHERE id=?", (kind, mid))
        c.execute("DELETE FROM mentions WHERE message_id=?", (mid,))
        if kind == "teacher":
            audit.log("message.remove", actor=user, ip=ip, object_kind="message", object_id=mid,
                      challenge_id=ch["challenge_id"], before={"body": m["body"], "author_id": m["author_id"],
                                                               "channel_id": ch["id"], "attachments": [
                                                                   r[0] for r in c.execute(
                                                                       "SELECT id FROM message_attachments "
                                                                       "WHERE message_id=? ORDER BY id", (mid,))]},
                      after={"deleted_kind": "teacher"}, reason=reason, request_id=request_id)
        _event(c, ch["id"], mid, "delete")
    return dict(db.one("SELECT * FROM messages WHERE id=?", (mid,)))


def history(mid: int) -> list[dict]:
    """Edit/delete history for the teacher (H-09)."""
    return [{"body": r["body"], "changed_at": r["changed_at"], "kind": r["kind"]}
            for r in db.all("SELECT * FROM message_history WHERE message_id=? ORDER BY id", (mid,))]


def set_pin(user: dict, mid: int, pinned: bool, ip: str = "", request_id: str | None = None) -> dict:
    m, ch = _load(user, mid)
    if user["role"] != "teacher":
        raise ApiError("forbidden", 403)
    if frozen(ch):
        raise ApiError("channel_frozen", 403)                                           # H-12
    if m["deleted_kind"]:
        raise ApiError("message_deleted", 409)
    if bool(m["pinned"]) == pinned:
        return m
    if pinned and db.scalar("SELECT count(*) FROM messages WHERE channel_id=? AND pinned=1", (ch["id"],), 0) >= MAX_PINS:
        raise ApiError("pin_limit", 409, max=MAX_PINS)
    with db.tx() as c:
        c.execute("UPDATE messages SET pinned=? WHERE id=?", (1 if pinned else 0, mid))
        audit.log("message.pin" if pinned else "message.unpin", actor=user, ip=ip, object_kind="message",
                  object_id=mid, challenge_id=ch["challenge_id"], after={"channel_id": ch["id"]},
                  request_id=request_id)
        _event(c, ch["id"], mid, "pin")
    return dict(db.one("SELECT * FROM messages WHERE id=?", (mid,)))


def toggle_reaction(user: dict, mid: int, kind: Any) -> tuple[bool, dict]:
    """Returns (now_on, reaction summary for the message). One row per (message, user, emoji) (H-13);
    at most 20 different emoji on one message."""
    m, ch = _load(user, mid)
    kind = normalize_reaction(kind)
    if frozen(ch):
        raise ApiError("channel_frozen", 403)
    if m["deleted_kind"]:
        raise ApiError("message_deleted", 409)
    if security.rate_limited(f"react:{user['id']}", 30, 60):
        raise ApiError("flood", 429, retry_after=10)
    with db.tx() as c:
        had = c.execute("DELETE FROM reactions WHERE message_id=? AND user_id=? AND kind=?",
                        (mid, user["id"], kind)).rowcount
        if not had:
            known = c.execute("SELECT 1 FROM reactions WHERE message_id=? AND kind=?", (mid, kind)).fetchone()
            if not known and c.execute("SELECT count(DISTINCT kind) FROM reactions WHERE message_id=?",
                                       (mid,)).fetchone()[0] >= MAX_REACTION_KINDS:
                raise ApiError("reaction_limit", 409, max=MAX_REACTION_KINDS)
            c.execute("INSERT INTO reactions(message_id, user_id, kind) VALUES(?,?,?)", (mid, user["id"], kind))
        _event(c, ch["id"], mid, "react")
    return (not had), _reactions([mid], user["id"]).get(mid, {})


# ------------------------------------------------------------------------------------------- photos (H-28…H-33)
def upload_photo(user: dict, cid: int, data: bytes, blobs) -> dict:
    """Normalize one uploaded photo and keep it waiting for the next message (H-28). Same checks as posting:
    a reader who may not post (muted, locked, read-only, archived) may not upload either."""
    ch = readable(user, cid)
    if ch is None:
        raise not_found()
    reason = post_block_reason(user, ch)
    if reason:
        raise ApiError(reason, 403)
    m = active_mute(user["id"], cid)
    if m:
        raise ApiError("muted", 403, until=m["until"])
    if len(data) > MAX_PHOTO_BYTES:
        raise ApiError("photo_too_large", 413, max_mb=MAX_PHOTO_BYTES >> 20)
    if user["role"] != "teacher" and security.rate_limited(f"photo:{user['id']}", *UPLOAD_LIMIT):
        raise ApiError("flood", 429, retry_after=10)                                    # H-30 (counts bad files too)
    from . import images                                                                # lazy: Pillow worker module
    purge_pending_photos(user["id"])
    norm = images.normalize(data)                                                       # EXIF, sRGB, no metadata, ≤ 1920 px
    blob, thumb = blobs.put_bytes(norm.jpeg), blobs.put_bytes(norm.thumb_m)
    aid = db.insert("INSERT INTO message_attachments(channel_id, uploader_id, blob, thumb_blob, w, h, bytes, created_at) "
                    "VALUES(?,?,?,?,?,?,?,?)", (cid, user["id"], blob, thumb, norm.w, norm.h, len(norm.jpeg), clock.iso()))
    return _photo_json({"id": aid, "w": norm.w, "h": norm.h, "bytes": len(norm.jpeg)})


def purge_pending_photos(uid: int | None = None) -> int:
    """Photos never sent with a message vanish after a day (rows only, H-33). Sent photos are never touched."""
    cut = clock.iso(clock.ts() - PENDING_KEEP_S)
    q, args = "DELETE FROM message_attachments WHERE message_id IS NULL AND created_at<?", [cut]
    if uid is not None:
        q, args = q + " AND uploader_id=?", [cut, uid]
    return db.run(q, tuple(args))


def _photo_json(r) -> dict:
    return {"id": r["id"], "w": r["w"], "h": r["h"], "bytes": r["bytes"],
            "url": f"/api/attachments/{r['id']}/full", "thumb": f"/api/attachments/{r['id']}/thumb"}


def attachment_blob(user: dict, aid: int, kind: str) -> tuple[str, str]:
    """(blob digest, content type) when `user` may see this photo, else raises 404 (H-31, S-05).
    Visible: to readers of the channel once the message is sent and not removed; to the uploader while it waits."""
    r = db.one("SELECT a.*, m.deleted_kind FROM message_attachments a LEFT JOIN messages m ON m.id=a.message_id "
               "WHERE a.id=?", (aid,))
    if r is None or kind not in ("full", "thumb"):
        raise not_found()
    if r["message_id"] is None:
        if r["uploader_id"] != user["id"] or readable(user, r["channel_id"]) is None:
            raise not_found()
    elif r["deleted_kind"] or readable(user, r["channel_id"]) is None:
        raise not_found()                                                               # removed with its message
    return (r["blob"], "image/jpeg") if kind == "full" else (r["thumb_blob"], "image/webp")


def members(user: dict, cid: int) -> list[dict]:
    """People who can read the channel, for the right-hand list (H-32). Muted marker is for the teacher only."""
    ch = readable(user, cid)
    if ch is None:
        raise not_found()
    ids = {uid for uid, _ in reader_ids(ch)}
    users = users_for(ids)
    muted = set()
    if user["role"] == "teacher":
        muted = {r[0] for r in db.all("SELECT user_id FROM mutes WHERE lifted_at IS NULL AND (channel_id IS NULL OR "
                                      "channel_id=?) AND (until IS NULL OR until>?)", (cid, clock.iso()))}
    out = [{"id": u["id"], "nickname": u["nickname"], "role": u["role"], "avatar": u["avatar"],
            "muted": u["id"] in muted} for u in users.values() if not u["inactive"]]
    return sorted(out, key=lambda u: (u["nickname"].lower(), u["id"]))


# ------------------------------------------------------------------------------------------- search (H-34)
def _fold(s: str) -> str:
    return unicodedata.normalize("NFC", s).casefold()


def search(user: dict, q: Any, *, channel_id: int | None = None, from_id: int | None = None, has_photo: bool = False,
           before: int | None = None) -> dict:
    """Search messages of the channels `user` may read now (H-34). Newest first, 25 per page, `before` pages back.
    Deleted messages (author or teacher) and automatic messages are never found. Matching is a case-insensitive
    substring after NFC + casefold, done in Python so every alphabet works; for plain ASCII queries a LIKE prefilter
    (wildcards escaped, so % and _ are literal) keeps the scan small. No FTS: classroom scale."""
    if not isinstance(q, str):
        raise ApiError("search_query", 400)
    q = q.strip()
    if (q or not (from_id or has_photo)) and not SEARCH_LEN[0] <= len(q) <= SEARCH_LEN[1]:
        raise ApiError("search_query", 400, min=SEARCH_LEN[0], max=SEARCH_LEN[1])
    if channel_id is not None:
        if readable(user, channel_id) is None:
            raise not_found()                                                           # S-05
        ids = [channel_id]
    else:
        ids = [c["id"] for c in readable_channels(user)]
    if security.rate_limited(f"search:{user['id']}", *SEARCH_LIMIT):
        raise ApiError("search_rate", 429, retry_after=10)
    names = {}
    if not ids:
        return {"results": [], "users": {}, "more": False}
    needle = _fold(q)
    base = (f"SELECT * FROM messages m WHERE m.channel_id IN ({','.join('?' * len(ids))}) AND m.deleted_kind IS NULL "
            "AND m.author_id IS NOT NULL AND m.id<?")
    extra, args = "", []
    if from_id:
        extra += " AND m.author_id=?"
        args.append(from_id)
    if has_photo:
        extra += " AND EXISTS (SELECT 1 FROM message_attachments a WHERE a.message_id=m.id)"
    if q and q.isascii():
        esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        # LIKE only narrows plain-ASCII bodies; a body with any non-ASCII letter always goes on to the casefold
        # check, so "strasse" still finds "Straße" (casefold can turn one letter into two).
        extra += " AND (m.body LIKE ? ESCAPE '\\' OR m.body GLOB ?)"
        args += [f"%{esc}%", "*[^\x01-\x7f]*"]
    cursor = before if isinstance(before, int) and before > 0 else 1 << 62
    found: list[dict] = []
    more = False
    while len(found) <= SEARCH_PAGE:
        rows = db.all(base + extra + " ORDER BY m.id DESC LIMIT 500", (*ids, cursor, *args))
        if not rows:
            break
        for r in rows:
            cursor = r["id"]
            if not needle or needle in _fold(r["body"]):
                found.append(dict(r))
                if len(found) > SEARCH_PAGE:
                    break
        if len(rows) < 500:
            break
    if len(found) > SEARCH_PAGE:
        more, found = True, found[:SEARCH_PAGE]
    msgs, users = render(found, user)
    for c in db.all(f"SELECT id, name FROM channels WHERE id IN ({','.join('?' * len(ids))})", tuple(ids)):
        names[c["id"]] = c["name"]
    for m in msgs:
        m["channel_name"] = names.get(m["channel_id"], "")
    return {"results": msgs, "users": users, "more": more}


# ------------------------------------------------------------------------------------------- read state
def mark_read(user: dict, cid: int, last_id: int | None) -> dict:
    """Server keeps max(last_read_id); it never goes back (H-14)."""
    ch = readable(user, cid)
    if ch is None:
        raise not_found()
    top = db.scalar("SELECT max(id) FROM messages WHERE channel_id=?", (cid,), 0)
    if last_id is None:
        last_id = top
    if not isinstance(last_id, int) or isinstance(last_id, bool) or last_id < 0:
        raise ApiError("bad_request")
    last_id = min(last_id, top)
    db.run("INSERT INTO read_state(user_id, channel_id, last_read_id) VALUES(?,?,?) "
           "ON CONFLICT(user_id, channel_id) DO UPDATE SET last_read_id=max(last_read_id, excluded.last_read_id)",
           (user["id"], cid, last_id))
    unread, mentions = unread_counts(user, [cid])
    lr = db.scalar("SELECT last_read_id FROM read_state WHERE user_id=? AND channel_id=?", (user["id"], cid), 0)
    return {"last_read_id": lr, "unread": unread.get(cid, 0), "mentions": mentions.get(cid, 0)}


def unread_counts(user: dict, channel_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    """Unread (capped at 100) and mention counts per channel. Own and deleted messages do not count."""
    uid = user["id"]
    read = {r[0]: r[1] for r in db.all("SELECT channel_id, last_read_id FROM read_state WHERE user_id=?", (uid,))}
    unread = {}
    for cid in channel_ids:
        unread[cid] = db.scalar("SELECT count(*) FROM (SELECT 1 FROM messages WHERE channel_id=? AND id>? "
                                "AND deleted_kind IS NULL AND COALESCE(author_id,-1)<>? LIMIT 100)",
                                (cid, read.get(cid, 0), uid), 0)
    mentions: dict[int, int] = {}
    wanted = set(channel_ids)
    for r in db.all("SELECT m.channel_id, count(*) AS n FROM mentions t JOIN messages m ON m.id=t.message_id "
                    "WHERE t.user_id=? AND m.deleted_kind IS NULL AND m.id > COALESCE((SELECT last_read_id FROM "
                    "read_state r WHERE r.user_id=t.user_id AND r.channel_id=m.channel_id),0) GROUP BY m.channel_id",
                    (uid,)):
        if r["channel_id"] in wanted:
            mentions[r["channel_id"]] = r["n"]
    return unread, mentions


# ------------------------------------------------------------------------------------------- rendering
def _reactions(ids: list[int], uid: int) -> dict[int, dict]:
    out: dict[int, dict] = {}
    if not ids:
        return out
    for r in db.all(f"SELECT message_id, kind, count(*) AS n, sum(user_id=?) AS mine FROM reactions "
                    f"WHERE message_id IN ({','.join('?' * len(ids))}) GROUP BY message_id, kind", (uid, *ids)):
        out.setdefault(r["message_id"], {})[r["kind"]] = {"n": r["n"], "mine": bool(r["mine"])}
    return out


def users_for(ids: set[int]) -> dict[int, dict]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    out = {}
    for r in db.all(f"SELECT id, nickname, role, status, avatar_blob FROM users WHERE id IN ({','.join('?' * len(ids))})",
                    tuple(ids)):
        removed = r["status"] == "removed"
        out[r["id"]] = {"id": r["id"], "nickname": f"Removed user #{r['id']}" if removed else r["nickname"],
                        "role": r["role"], "inactive": r["status"] != "active", "removed": removed,
                        "avatar": None if removed or not r["avatar_blob"] else f"/api/blob/avatar/{r['avatar_blob']}"}
    return out


def render(rows: list[dict], viewer: dict) -> tuple[list[dict], dict[int, dict]]:
    """Message rows → API messages (+ the author map). Deleted bodies are never emitted."""
    if not rows:
        return [], {}
    ids = [r["id"] for r in rows]
    marks = ",".join("?" * len(ids))
    reacts = _reactions(ids, viewer["id"])
    photos: dict[int, list[dict]] = {}
    for a in db.all(f"SELECT id, message_id, w, h, bytes FROM message_attachments WHERE message_id IN ({marks}) "
                    f"ORDER BY id", tuple(ids)):
        photos.setdefault(a["message_id"], []).append(_photo_json(a))
    me = {r[0] for r in db.all(f"SELECT message_id FROM mentions WHERE user_id=? AND message_id IN ({marks})",
                               (viewer["id"], *ids))}
    reply_ids = list({r["reply_to"] for r in rows if r["reply_to"]})
    replies = {}
    if reply_ids:
        for t in db.all(f"SELECT id, author_id, body, deleted_kind FROM messages WHERE id IN "
                        f"({','.join('?' * len(reply_ids))})", tuple(reply_ids)):
            replies[t["id"]] = {"id": t["id"], "author_id": t["author_id"], "deleted": bool(t["deleted_kind"]),
                                "snippet": "" if t["deleted_kind"] else t["body"][:100]}
    out = []
    for r in rows:
        meta = db.loads(r["meta"], {})
        d = {"id": r["id"], "channel_id": r["channel_id"], "author_id": r["author_id"],
             "body": "" if r["deleted_kind"] else ("" if meta.get("system") else r["body"]),
             "created_at": r["created_at"], "edited_at": r["edited_at"], "deleted": r["deleted_kind"],
             "pinned": bool(r["pinned"]), "system": meta.get("system"), "mentions": meta.get("mentions", []),
             "broadcast": meta.get("broadcast", []), "mentions_me": r["id"] in me,
             "reply_to": None if not r["reply_to"] else replies.get(
                 r["reply_to"], {"id": r["reply_to"], "author_id": None, "deleted": True, "snippet": ""}),
             "reactions": reacts.get(r["id"], {}),
             "attachments": [] if r["deleted_kind"] else photos.get(r["id"], [])}      # a removed message hides its photos (H-31)
        if r["author_id"] == viewer["id"]:
            d["client_msg_id"] = r["client_msg_id"]
        if r["deleted_kind"]:
            d["mentions"], d["reactions"], d["reply_to"] = [], {}, d["reply_to"]
        out.append(d)
    authors = users_for({r["author_id"] for r in rows} | {x["author_id"] for x in replies.values()})
    return out, authors


def channel_public(user: dict, ch: dict, unread: dict, mentions: dict) -> dict:
    cid = ch["id"]
    return {"id": cid, "kind": ch["kind"], "name": ch["name"], "challenge": ch["ch_slug"], "group_id": ch["group_id"],
            "locked": bool(ch["locked"]), "frozen": frozen(ch), "slow_mode_s": ch["slow_mode_s"],
            "can_post": post_block_reason(user, ch) is None and (
                ch["kind"] != "announcements" or user["role"] in ("teacher", "validator")),
            "muted": active_mute(user["id"], cid) is not None,
            "unread": unread.get(cid, 0), "mentions": mentions.get(cid, 0),
            "last_id": db.scalar("SELECT max(id) FROM messages WHERE channel_id=?", (cid,), 0),
            "pinned_count": db.scalar("SELECT count(*) FROM messages WHERE channel_id=? AND pinned=1", (cid,), 0)}


def list_channels(user: dict) -> list[dict]:
    chans = readable_channels(user)
    unread, mentions = unread_counts(user, [c["id"] for c in chans])
    return [channel_public(user, c, unread, mentions) for c in chans]


def page(user: dict, cid: int, *, before: int | None = None, after: int | None = None, around: int | None = None,
         limit: int = PAGE) -> dict:
    """History paged by id, 50 per page, with a jump-to-message mode (H-27)."""
    ch = readable(user, cid)
    if ch is None:
        raise not_found()
    limit = max(1, min(limit, PAGE))
    sql = "SELECT * FROM messages WHERE channel_id=?"
    if around is not None:
        if not db.one("SELECT 1 FROM messages WHERE id=? AND channel_id=?", (around, cid)):
            raise not_found()
        half = limit // 2
        rows = list(reversed(db.all(sql + " AND id<? ORDER BY id DESC LIMIT ?", (cid, around, half)))) \
            + db.all(sql + " AND id>=? ORDER BY id LIMIT ?", (cid, around, limit - half))
    elif after is not None:
        rows = db.all(sql + " AND id>? ORDER BY id LIMIT ?", (cid, after, limit))
    elif before is not None:
        rows = list(reversed(db.all(sql + " AND id<? ORDER BY id DESC LIMIT ?", (cid, before, limit))))
    else:
        rows = list(reversed(db.all(sql + " ORDER BY id DESC LIMIT ?", (cid, limit))))
    rows = [dict(r) for r in rows]
    msgs, users = render(rows, user)
    lo, hi = (rows[0]["id"], rows[-1]["id"]) if rows else (before or 0, after or 0)
    return {"messages": msgs, "users": users,
            "has_before": bool(rows) and bool(db.one("SELECT 1 FROM messages WHERE channel_id=? AND id<?", (cid, lo))),
            "has_after": bool(rows) and bool(db.one("SELECT 1 FROM messages WHERE channel_id=? AND id>?", (cid, hi))),
            "channel": channel_public(user, ch, *unread_counts(user, [cid]))}


def pins(user: dict, cid: int) -> dict:
    if readable(user, cid) is None:
        raise not_found()
    rows = [dict(r) for r in db.all("SELECT * FROM messages WHERE channel_id=? AND pinned=1 ORDER BY id", (cid,))]
    msgs, users = render(rows, user)
    return {"messages": msgs, "users": users}


# ------------------------------------------------------------------------------------------- moderation (teacher)
def mute_user(actor: dict, cid: int, user_id: int, duration: str, *, scope: str = "channel", reason: str = "",
              ip: str = "", request_id: str | None = None) -> dict:
    ch = get(cid)
    if ch is None:
        raise not_found()
    target = db.one("SELECT id, role, nickname FROM users WHERE id=?", (user_id,))
    if target is None:
        raise ApiError("user_not_found", 404)
    if target["role"] == "teacher":
        raise ApiError("cannot_mute_teacher", 409)
    if scope not in ("channel", "global"):
        raise ApiError("bad_request")
    chan = None if scope == "global" else cid
    now = clock.iso()
    with db.tx() as c:
        if duration == "lift":
            n = c.execute("UPDATE mutes SET lifted_at=?, lifted_by=? WHERE user_id=? AND lifted_at IS NULL AND "
                          "(channel_id IS ? ) AND (until IS NULL OR until>?)", (now, actor["id"], user_id, chan, now)).rowcount
            audit.log("channel.unmute", actor=actor, ip=ip, object_kind="channel", object_id=cid,
                      challenge_id=ch["challenge_id"], after={"user_id": user_id, "scope": scope, "lifted": n},
                      reason=reason, request_id=request_id)
            return {"lifted": n}
        if duration not in MUTE_SECONDS:
            raise ApiError("bad_request")
        secs = MUTE_SECONDS[duration]
        until = None if secs is None else clock.iso(clock.ts() + secs)
        mid = c.execute("INSERT INTO mutes(user_id, channel_id, until, actor_id, reason, created_at) VALUES(?,?,?,?,?,?)",
                        (user_id, chan, until, actor["id"], reason, now)).lastrowid
        audit.log("channel.mute", actor=actor, ip=ip, object_kind="channel", object_id=cid,
                  challenge_id=ch["challenge_id"], after={"user_id": user_id, "scope": scope, "until": until,
                                                          "duration": duration, "mute_id": mid},
                  reason=reason, request_id=request_id)
    return {"mute_id": mid, "until": until, "scope": scope}


def list_mutes(cid: int) -> list[dict]:
    rows = db.all("SELECT * FROM mutes WHERE lifted_at IS NULL AND (channel_id IS NULL OR channel_id=?) "
                  "AND (until IS NULL OR until>?) ORDER BY id", (cid, clock.iso()))
    return [{"id": r["id"], "user_id": r["user_id"], "scope": "global" if r["channel_id"] is None else "channel",
             "until": r["until"], "reason": r["reason"], "created_at": r["created_at"]} for r in rows]


def set_locked(actor: dict, cid: int, locked: bool, *, ip: str = "", request_id: str | None = None) -> dict:
    ch = get(cid)
    if ch is None:
        raise not_found()
    with db.tx():
        db.run("UPDATE channels SET locked=? WHERE id=?", (1 if locked else 0, cid))
        audit.log("channel.lock" if locked else "channel.unlock", actor=actor, ip=ip, object_kind="channel",
                  object_id=cid, challenge_id=ch["challenge_id"], before={"locked": bool(ch["locked"])},
                  after={"locked": locked}, request_id=request_id)
    return get(cid)


def set_slow_mode(actor: dict, cid: int, seconds: Any, *, ip: str = "", request_id: str | None = None) -> dict:
    ch = get(cid)
    if ch is None:
        raise not_found()
    if not isinstance(seconds, int) or isinstance(seconds, bool) or not 0 <= seconds <= 3600:
        raise ApiError("bad_request")
    with db.tx():
        db.run("UPDATE channels SET slow_mode_s=? WHERE id=?", (seconds, cid))
        audit.log("channel.slowmode", actor=actor, ip=ip, object_kind="channel", object_id=cid,
                  challenge_id=ch["challenge_id"], before={"slow_mode_s": ch["slow_mode_s"]},
                  after={"slow_mode_s": seconds}, request_id=request_id)
    return get(cid)


# ------------------------------------------------------------------------------------------- challenge lifecycle (H-22)
_TRANSITION_KEYS = {
    ("open", "paused"): "paused", ("paused", "open"): "resumed",
    ("open", "ending"): "ending", ("paused", "ending"): "ending", ("scheduled", "ending"): "ending",
    ("ending", "open"): "reopened", ("final_running", "open"): "reopened", ("final_review", "open"): "reopened",
    ("finalized", "final_review"): "reopened_review", ("final_review", "finalized"): "finalized",
    ("draft", "open"): "opened", ("scheduled", "open"): "opened",
}


def _announce_challenge(challenge_id: int, key: str, params: dict) -> None:
    ch = db.one("SELECT slug, title FROM challenges WHERE id=?", (challenge_id,))
    if ch is None:
        return
    cid = challenge_channel_id(challenge_id)
    params = {"challenge": ch["slug"], "title": ch["title"], **params}
    if cid is not None:
        post_system(cid, f"challenge.{key}", params)
    notify.notify_many(_enrolled_user_ids(challenge_id), "challenge_state",
                       {"challenge": ch["slug"], "title": ch["title"], "key": key, **{k: v for k, v in params.items()
                                                                                        if k in ("end_at", "reason")}},
                       coalesce_key=f"challenge_state:{challenge_id}")


def on_challenge_transition(challenge_id: int, from_state: str | None, to_state: str, reason: str = "") -> None:
    """Automatic system message in the challenge channel + a notification to enrolled students (H-22).
    States without a message (e.g. final_running, archived) are ignored."""
    key = _TRANSITION_KEYS.get((from_state, to_state))
    if key:
        _announce_challenge(challenge_id, key, {"reason": reason} if reason else {})


def on_challenge_extended(challenge_id: int, old_end: str | None, new_end: str | None) -> None:
    """Call after the end time is moved (H-22 'extend')."""
    _announce_challenge(challenge_id, "extended", {"end_at": new_end, "old_end_at": old_end})


# ------------------------------------------------------------------------------------------- poll (H-15)
_poll_times: collections.deque = collections.deque()
_poll_lock = threading.Lock()
POLL_VISIBLE_MS, POLL_HIDDEN_MS, POLL_MAX_MS = 3000, 30000, 60000


def _note_poll() -> int:
    """Count of polls in the last 10 s (simple load measure)."""
    now = clock.monotonic()
    with _poll_lock:
        _poll_times.append(now)
        while _poll_times and now - _poll_times[0] > 10:
            _poll_times.popleft()
        return len(_poll_times)


def next_poll_ms(visible: bool, load: int) -> int:
    base = POLL_VISIBLE_MS if visible else POLL_HIDDEN_MS
    if load > 150:                                   # ~50 visible tabs at 3 s is 170 requests per 10 s
        base *= 1 + (load - 150) / 20
    base = min(base, POLL_MAX_MS)
    return int(max(2000, min(POLL_MAX_MS, base * random.uniform(0.8, 1.2))))


def _parse_cursor(cursor: str | None) -> tuple[int, int, str] | None:
    if not cursor:
        return None
    try:
        a, b, c = cursor.split(".", 2)
        return int(a), int(b), c
    except ValueError:
        return None


def poll(user: dict, cursor: str | None, visible: bool) -> dict:
    """Everything the UI needs in one cheap call. `{"changed": false}` when the cursor is current."""
    load = _note_poll()
    uid = user["id"]
    chans = readable_channels(user)
    ids = [c["id"] for c in chans]
    head = db.scalar("SELECT max(seq) FROM channel_events", (), 0)
    nmax = notify.max_id(uid)
    n_unread = notify.unread_count(uid)
    rs = db.one("SELECT coalesce(sum(last_read_id),0) AS s, count(*) AS n FROM read_state WHERE user_id=?", (uid,))
    boards = {r["slug"]: r["version"] for r in db.all(
        "SELECT c.slug, b.version FROM board_snapshots b JOIN challenges c ON c.id=b.challenge_id"
        + ("" if user["role"] == "teacher" else " WHERE c.state<>'draft'"))}
    sig = hashlib.md5(repr((ids, rs["s"], rs["n"], n_unread, sorted(boards.items()),
                            [(c["locked"], c["slow_mode_s"]) for c in chans])).encode()).hexdigest()[:10]
    out: dict[str, Any] = {"server_now": clock.iso(), "next_poll_ms": next_poll_ms(visible, load)}
    cur = _parse_cursor(cursor)
    if cur and cur[0] == head and cur[1] == nmax and cur[2] == sig:
        out.update(changed=False, cursor=cursor)
        return out
    seq0, nid0 = (cur[0], cur[1]) if cur else (head, nmax)
    more, reset = False, False
    if cur and seq0 < db.get_setting("chan_events_floor", 0):
        reset, seq0 = True, head
    msgs: list[dict] = []
    new_seq = head
    if cur and ids and seq0 < head:
        evs = db.all(f"SELECT seq, message_id FROM channel_events WHERE seq>? AND seq<=? AND channel_id IN "
                     f"({','.join('?' * len(ids))}) ORDER BY seq LIMIT 201", (seq0, head, *ids))
        if len(evs) > 200:
            evs, more = evs[:200], True
            new_seq = evs[-1]["seq"]
        mids = list(dict.fromkeys(e["message_id"] for e in evs))
        if mids:
            rows = [dict(r) for r in db.all(f"SELECT * FROM messages WHERE id IN ({','.join('?' * len(mids))}) "
                                            f"ORDER BY id", tuple(mids))]
            msgs, users = render(rows, user)
        else:
            users = {}
    else:
        users = {}
    if cur:
        items = notify.list_for(uid, limit=100, after=nid0)[::-1]
        if len(items) >= 100:
            more, nid = True, items[-1]["id"]
        else:
            nid = nmax
    else:
        items = notify.list_for(uid, limit=20)[::-1]
        nid = nmax
    unread, mentions = unread_counts(user, ids)
    new_cursor = f"{new_seq}.{nid}.{'more' if more else sig}"
    out.update(changed=True, cursor=new_cursor, more=more, reset=reset, channels=ids, messages=msgs, users=users,
               unread=unread, mentions=mentions,
               notifications={"unread": n_unread, "items": items}, board_versions=boards)
    return out
