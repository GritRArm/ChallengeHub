"""Discord-lite channel + notifications (H-01…H-27, A-01, S-05, GR-24) and the poll micro-benchmark."""
from __future__ import annotations

import json
import statistics
import time

import pytest

from hub import channel, clock, db, notify, security
from tests.api.conftest import setup_teacher
from tests.api.test_challenges_groups import make_student, new_challenge

CH = "fruit-2026"


class W:
    """A small world: teacher, an open challenge with enrolled students a, b, one outsider and a validator."""


def enroll(cid, uid, status="active"):
    db.run("INSERT INTO entrants(challenge_id, kind, user_id, joined_at, status) VALUES(?,?,?,?,?)",
           (cid, "user", uid, clock.iso(), status))


def world(client, cfg, new_client, state="open"):
    w = W()
    w.teacher = setup_teacher(client, cfg)
    w.t = client
    w.ch = new_challenge(client)
    w.cid = w.ch["id"]
    db.run("UPDATE challenges SET state=? WHERE id=?", (state, w.cid))
    w.a, w.aid = make_student(client, new_client, "alice", "Alice")
    w.b, w.bid = make_student(client, new_client, "bobby", "Bobby")
    w.o, w.oid = make_student(client, new_client, "otto", "Otto")        # not enrolled
    w.v, w.vid = make_student(client, new_client, "vera", "Vera")
    client.post(f"/api/users/{w.vid}/role", json={"role": "validator"})
    enroll(w.cid, w.aid)
    enroll(w.cid, w.bid)
    w.chan = db.scalar("SELECT id FROM channels WHERE challenge_id=? AND kind='challenge'", (w.cid,))
    return w


def say(c, chan, text, **kw):
    return c.post(f"/api/channels/{chan}/messages", json={"body": text, **kw})


def setup_and_world(client, cfg, new_client, **kw):
    return world(client, cfg, new_client, **kw)


# ------------------------------------------------------------------------------------------- ACL
def test_H23_S05_acl_lifecycle_and_404(client, cfg, new_client):
    w = world(client, cfg, new_client, state="draft")
    assert say(w.t, w.chan, "teacher in draft").status_code == 201                # staff from Draft
    assert say(w.v, w.chan, "validator").status_code == 201
    assert say(w.a, w.chan, "nope").status_code == 404                              # students: not before Open (S-05)
    db.run("UPDATE challenges SET state='open' WHERE id=?", (w.cid,))
    assert say(w.a, w.chan, "hello").status_code == 201
    assert say(w.o, w.chan, "outsider").status_code == 404                          # not enrolled
    assert w.o.get(f"/api/channels/{w.chan}/messages").status_code == 404
    ids = [c["id"] for c in w.o.get("/api/channels").json()["channels"]]
    assert w.chan not in ids and len(ids) == 2                                      # announcements + general only
    db.run("UPDATE challenges SET state='finalized' WHERE id=?", (w.cid,))
    r = say(w.a, w.chan, "late")
    assert r.status_code == 403 and r.json()["error"] == "read_only"                # Finalized = read-only
    assert w.a.get(f"/api/channels/{w.chan}/messages").status_code == 200
    assert say(w.t, w.chan, "teacher still may").status_code == 201
    db.run("UPDATE challenges SET state='archived' WHERE id=?", (w.cid,))
    assert say(w.t, w.chan, "frozen").json()["error"] == "channel_frozen"          # archived = frozen
    assert w.a.get(f"/api/channels/{w.chan}/messages").status_code == 200           # never deleted
    assert db.scalar("SELECT count(*) FROM channels WHERE challenge_id=?", (w.cid,)) == 1


def test_H24_removed_or_banned_loses_read_messages_stay(client, cfg, new_client):
    w = world(client, cfg, new_client)
    assert say(w.a, w.chan, "I was here").status_code == 201
    eid = db.scalar("SELECT id FROM entrants WHERE user_id=?", (w.aid,))
    client.post(f"/api/entrants/{eid}/status", json={"status": "banned", "reason": "copied"})
    assert w.a.get(f"/api/channels/{w.chan}/messages").status_code == 404
    seen = w.b.get(f"/api/channels/{w.chan}/messages").json()["messages"]
    assert [m["body"] for m in seen] == ["I was here"]
    db.run("DELETE FROM entrants WHERE id=?", (eid,))                                # left the challenge
    assert say(w.a, w.chan, "again").status_code == 404
    assert len(db.all("SELECT 1 FROM messages WHERE author_id=?", (w.aid,))) == 1


def test_GR24_H23_group_channel_members_teacher_validators_setting(client, cfg, new_client):
    w = world(client, cfg, new_client)
    db.run("UPDATE challenges SET mode='group' WHERE id=?", (w.cid,))
    r = client.post(f"/api/challenges/{CH}/groups", json={"name": "Apples", "members": [w.aid, w.bid]})
    assert r.status_code == 201, r.text
    gch = db.scalar("SELECT id FROM channels WHERE kind='group'")
    assert say(w.a, gch, "hi team").status_code == 201
    assert say(w.o, gch, "x").status_code == 404
    assert w.v.get(f"/api/channels/{gch}/messages").status_code == 200              # validators_read=1 by default
    db.run("UPDATE channels SET validators_read=0 WHERE id=?", (gch,))
    assert w.v.get(f"/api/channels/{gch}/messages").status_code == 404
    gid = db.scalar("SELECT id FROM groups")
    db.run("UPDATE group_members SET state='left' WHERE group_id=? AND user_id=?", (gid, w.bid))
    assert w.b.get(f"/api/channels/{gch}/messages").status_code == 404              # moved member loses access
    assert [m["body"] for m in w.a.get(f"/api/channels/{gch}/messages").json()["messages"]] == ["hi team"]


def test_H12_announcements_staff_post_everyone_reads(client, cfg, new_client):
    w = world(client, cfg, new_client)
    chans = {c["kind"]: c["id"] for c in w.a.get("/api/channels").json()["channels"]}
    ann, gen = chans["announcements"], chans["general"]
    assert say(w.a, ann, "student").json()["error"] == "read_only"
    assert say(w.v, ann, "validator ok").status_code == 201
    assert say(w.t, ann, "teacher ok").status_code == 201
    assert say(w.o, gen, "everyone in general").status_code == 201
    assert len(w.o.get(f"/api/channels/{ann}/messages").json()["messages"]) == 2
    assert db.scalar("SELECT count(*) FROM channels WHERE kind IN ('announcements','general')") == 2


def test_acl_consistent_between_list_and_single_check(client, cfg, new_client):
    w = world(client, cfg, new_client)
    for u, uid in ((w.a, w.aid), (w.o, w.oid), (w.v, w.vid), (client, w.teacher["id"])):
        user = dict(db.one("SELECT * FROM users WHERE id=?", (uid,)))
        listed = {c["id"] for c in channel.readable_channels(user)}
        for c in db.all("SELECT * FROM channels"):
            assert (c["id"] in listed) == channel.can_read(user, dict(c))


# ------------------------------------------------------------------------------------------- text
def test_H01_H02_raw_text_stored_no_html_processing(client, cfg, new_client):
    w = world(client, cfg, new_client)
    txt = '<img src=x onerror=alert(1)> http://evil.example/a #tag **b**'
    r = say(w.a, w.chan, txt)
    assert r.json()["message"]["body"] == txt
    assert db.scalar("SELECT body FROM messages WHERE id=?", (r.json()["message"]["id"],)) == txt


def test_H03_bidi_zero_width_stripped_nfc(client, cfg, new_client):
    w = world(client, cfg, new_client)
    r = say(w.a, w.chan, "a‮b​c⁦d é \x07x")
    assert r.json()["message"]["body"] == "abcd é x"                           # NFC: e + U+0301 -> é
    assert say(w.a, w.chan, "​‎  ").json()["error"] == "message_empty"


def test_H04_length_limit(client, cfg, new_client):
    w = world(client, cfg, new_client)
    assert say(w.a, w.chan, "x" * 4000).status_code == 201
    r = say(w.a, w.chan, "y" * 4001)
    assert r.status_code == 400 and r.json()["error"] == "message_length"
    assert say(w.a, w.chan, "").json()["error"] == "message_empty"


# ------------------------------------------------------------------------------------------- flood
def test_H05_flood_limits_repeat_slowmode_teacher_exempt(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    for i in range(5):
        assert say(w.a, w.chan, f"m{i}").status_code == 201
    r = say(w.a, w.chan, "m5")
    assert r.status_code == 429 and r.json()["error"] == "flood"                    # 5 per 10 s
    fake_clock.advance(11)
    for i in range(5, 10):
        assert say(w.a, w.chan, f"m{i}").status_code == 201
    fake_clock.advance(11)
    for i in range(10, 15):
        assert say(w.a, w.chan, f"m{i}").status_code == 201
    fake_clock.advance(11)
    for i in range(15, 20):
        assert say(w.a, w.chan, f"m{i}").status_code == 201
    fake_clock.advance(11)
    assert say(w.a, w.chan, "m20").json()["error"] == "flood"                       # 20 per minute
    fake_clock.advance(30)
    assert say(w.a, w.chan, "fine now").status_code == 201
    r = say(w.a, w.chan, "fine now")
    assert r.json()["error"] == "duplicate_message"                                 # identical repeat < 60 s
    fake_clock.advance(61)
    assert say(w.a, w.chan, "fine now").status_code == 201
    # slow mode
    assert w.t.post(f"/api/channels/{w.chan}/slowmode", json={"seconds": 30}).status_code == 200
    fake_clock.advance(61)
    assert say(w.b, w.chan, "one").status_code == 201
    r = say(w.b, w.chan, "two")
    assert r.json()["error"] == "slow_mode" and r.json()["retry_after"] > 0
    fake_clock.advance(31)
    assert say(w.b, w.chan, "two").status_code == 201
    for i in range(12):                                                             # teacher exempt
        assert say(w.t, w.chan, "same").status_code == 201


def test_H17_client_msg_id_idempotent(client, cfg, new_client):
    w = world(client, cfg, new_client)
    r1 = say(w.a, w.chan, "once", client_msg_id="abc-1")
    r2 = say(w.a, w.chan, "once", client_msg_id="abc-1")
    assert r1.status_code == 201 and r2.status_code == 200 and r2.json()["duplicate"] is True
    assert r1.json()["message"]["id"] == r2.json()["message"]["id"]
    assert db.scalar("SELECT count(*) FROM messages WHERE author_id=?", (w.aid,)) == 1
    assert say(w.b, w.chan, "same id other user", client_msg_id="abc-1").status_code == 201


# ------------------------------------------------------------------------------------------- mentions
def mention_rows(uid):
    return db.scalar("SELECT count(*) FROM mentions WHERE user_id=?", (uid,))


def notifs(c, kind=None):
    items = c.get("/api/notifications").json()["notifications"]
    return [n for n in items if kind is None or n["kind"] == kind]


def test_H06_broadcast_teacher_only(client, cfg, new_client):
    w = world(client, cfg, new_client)
    r = say(w.a, w.chan, "@everyone @students look")
    assert r.status_code == 201 and r.json()["message"]["broadcast"] == []
    assert mention_rows(w.bid) == 0 and not notifs(w.b, "mention")                  # plain text, no notify
    r = say(w.t, w.chan, "@students deadline moved")
    assert r.json()["message"]["broadcast"] == ["students"]
    assert notifs(w.a, "mention") and notifs(w.b, "mention")
    assert not notifs(w.v, "mention") and not notifs(w.o, "mention")                # not students / cannot read
    say(w.t, w.chan, "@validators please check")
    assert notifs(w.v, "mention")
    say(w.t, w.chan, "@everyone all")
    assert mention_rows(w.vid) == 2 and mention_rows(w.oid) == 0                    # outsider cannot read -> skipped


def test_H07_mention_scope_and_cap(client, cfg, new_client):
    w = world(client, cfg, new_client)
    say(w.a, w.chan, "hey @bobby and @Otto and @b0bby")
    assert notifs(w.b, "mention")                                                   # nickname skeleton: b0bby ~ bobby
    assert not notifs(w.o, "mention")                                               # Otto cannot read the channel
    m = w.a.get(f"/api/channels/{w.chan}/messages").json()["messages"][-1]
    assert {x["n"] for x in m["mentions"]} >= {"Bobby", "Otto"}
    # at most 20 users
    for i in range(25):
        u = db.insert("INSERT INTO users(username,pw_hash,role,status,name,nickname,nickname_skel,created_at) "
                      "VALUES(?,?,?,?,?,?,?,?)", (f"u{i}", "x", "student", "active", "n", f"Nick{i:02d}",
                                                  f"nick{i:02d}", clock.iso()))
        enroll(w.cid, u)
    text = " ".join(f"@Nick{i:02d}" for i in range(25))
    mid = say(w.t, w.chan, text).json()["message"]["id"]
    assert db.scalar("SELECT count(*) FROM mentions WHERE message_id=?", (mid,)) == 20


def test_H08_disabled_user_not_notified_inactive_mark(client, cfg, new_client):
    w = world(client, cfg, new_client)
    db.run("UPDATE users SET status='disabled' WHERE id=?", (w.bid,))
    r = say(w.a, w.chan, "ping @Bobby")
    m = r.json()["message"]
    assert m["mentions"] == [{"u": w.bid, "n": "Bobby", "inactive": True}]          # "(inactive)"
    assert mention_rows(w.bid) == 0 and db.scalar("SELECT count(*) FROM notifications WHERE user_id=?", (w.bid,)) == 0
    assert r.json()["users"][str(w.aid)]["inactive"] is False


# ------------------------------------------------------------------------------------------- edit / delete
def test_H09_edit_window_history(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    mid = say(w.a, w.chan, "first").json()["message"]["id"]
    assert w.b.patch(f"/api/messages/{mid}", json={"body": "hack"}).status_code == 403
    r = w.a.patch(f"/api/messages/{mid}", json={"body": "second"})
    assert r.status_code == 200 and r.json()["message"]["body"] == "second" and r.json()["message"]["edited_at"]
    h = w.t.get(f"/api/messages/{mid}/history").json()["history"]
    assert [x["body"] for x in h] == ["first"]
    assert w.a.get(f"/api/messages/{mid}/history").status_code == 404               # teachers only
    fake_clock.advance(15 * 60 + 1)
    r = w.a.patch(f"/api/messages/{mid}", json={"body": "too late"})
    assert r.status_code == 409 and r.json()["error"] == "edit_window"


def test_H10_A01_delete_author_tombstone_teacher_removal_audited(client, cfg, new_client):
    w = world(client, cfg, new_client)
    m1 = say(w.a, w.chan, "regret").json()["message"]["id"]
    m2 = say(w.b, w.chan, "rude words").json()["message"]["id"]
    assert w.a.delete(f"/api/messages/{m2}").status_code == 403
    r = w.a.delete(f"/api/messages/{m1}")
    assert r.json()["message"]["deleted"] == "author" and r.json()["message"]["body"] == ""
    r = w.t.delete(f"/api/messages/{m2}", )
    assert r.json()["message"]["deleted"] == "teacher" and r.json()["message"]["body"] == ""
    row = db.one("SELECT * FROM audit WHERE action='message.remove'")
    assert row and "rude words" in row["before"] and row["actor_role"] == "teacher" and row["at"]   # A-01
    shown = w.a.get(f"/api/channels/{w.chan}/messages").json()["messages"]
    assert all(m["body"] == "" for m in shown)
    assert w.t.delete(f"/api/messages/{m2}").status_code == 200                      # idempotent


def test_H11_reply_and_deleted_stub(client, cfg, new_client):
    w = world(client, cfg, new_client)
    m1 = say(w.a, w.chan, "original text").json()["message"]["id"]
    r = say(w.b, w.chan, "answer", reply_to=m1).json()["message"]
    assert r["reply_to"]["snippet"] == "original text" and r["reply_to"]["deleted"] is False
    w.a.delete(f"/api/messages/{m1}")
    last = w.b.get(f"/api/channels/{w.chan}/messages").json()["messages"][-1]
    assert last["reply_to"]["deleted"] is True and last["reply_to"]["snippet"] == ""
    assert say(w.b, w.chan, "x", reply_to=999999).json()["error"] == "reply_invalid"


def test_H12_pins_max_50_teacher_only_audited_frozen(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    mid = say(w.a, w.chan, "pin me").json()["message"]["id"]
    assert w.a.post(f"/api/messages/{mid}/pin", json={"pinned": True}).status_code == 403
    r = w.t.post(f"/api/messages/{mid}/pin", json={"pinned": True})
    assert r.json()["message"]["pinned"] is True
    assert db.scalar("SELECT count(*) FROM audit WHERE action='message.pin'") == 1
    assert len(w.a.get(f"/api/channels/{w.chan}/pins").json()["messages"]) == 1
    for i in range(60):
        db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)",
                  (w.chan, w.aid, f"bulk{i}", clock.iso()))
    ids = [r[0] for r in db.all("SELECT id FROM messages WHERE body LIKE 'bulk%' ORDER BY id")]
    for i in ids[:49]:
        assert w.t.post(f"/api/messages/{i}/pin", json={"pinned": True}).status_code == 200
    r = w.t.post(f"/api/messages/{ids[49]}/pin", json={"pinned": True})
    assert r.status_code == 409 and r.json()["error"] == "pin_limit"
    db.run("UPDATE challenges SET state='archived' WHERE id=?", (w.cid,))
    r = w.t.post(f"/api/messages/{mid}/pin", json={"pinned": False})
    assert r.json()["error"] == "channel_frozen"
    assert w.a.post(f"/api/messages/{mid}/reactions", json={"kind": "❤"}).json()["error"] == "channel_frozen"
    assert w.a.patch(f"/api/messages/{mid}", json={"body": "edit"}).status_code == 403


def test_H13_reactions_any_emoji_toggle_unique_rate_limit(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    mid = say(w.a, w.chan, "react").json()["message"]["id"]
    for bad in ("poop", "heart", "a", "1", "😀😀", "😀a", "<b>", " ", "x" * 50, 7, "\u200d", "👍\u200d"):
        assert w.b.post(f"/api/messages/{mid}/reactions", json={"kind": bad}).json()["error"] == "reaction_invalid", bad
    r = w.b.post(f"/api/messages/{mid}/reactions", json={"kind": "❤\ufe0f"}).json()    # stored without U+FE0F
    assert r["on"] and r["reactions"]["❤"] == {"n": 1, "mine": True}
    r = w.a.post(f"/api/messages/{mid}/reactions", json={"kind": "❤"}).json()          # same emoji, other spelling
    assert r["reactions"]["❤"]["n"] == 2
    r = w.b.post(f"/api/messages/{mid}/reactions", json={"kind": "❤"}).json()          # toggle off
    assert not r["on"] and r["reactions"]["❤"]["n"] == 1
    assert db.scalar("SELECT count(*) FROM reactions WHERE message_id=? AND kind='❤'", (mid,)) == 1
    for good in ("🍌", "👍🏽", "👨\u200d👩\u200d👧", "🇯🇵", "1\ufe0f\u20e3", "🏴\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f", "✅", "🫠"):
        assert w.b.post(f"/api/messages/{mid}/reactions", json={"kind": good}).json()["on"], good


def test_H13_rate_30_toggles_per_minute_and_20_kinds_per_message(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    mid = say(w.a, w.chan, "react").json()["message"]["id"]
    emojis = [chr(0x1F600 + i) for i in range(22)]
    n = 0
    for i in range(40):
        rr = w.b.post(f"/api/messages/{mid}/reactions", json={"kind": emojis[0]})
        n += rr.status_code == 200
    assert n == 30                                                                  # 30 per minute
    fake_clock.advance(61)
    for e in emojis[1:21]:
        assert w.a.post(f"/api/messages/{mid}/reactions", json={"kind": e}).status_code == 200
    r = w.a.post(f"/api/messages/{mid}/reactions", json={"kind": emojis[21]})
    assert r.status_code == 409 and r.json()["error"] == "reaction_limit"           # the 21st distinct emoji is refused
    assert w.a.post(f"/api/messages/{mid}/reactions", json={"kind": emojis[3]}).json()["on"] is False   # toggling an old one still works


def test_H13_every_picker_emoji_is_accepted():
    """The validator accepts every emoji the picker can offer (the generated emoji-data.json)."""
    import pathlib
    f = pathlib.Path(__file__).resolve().parents[2] / "web/src/views/chat/emoji-data.json"
    if not f.exists():
        pytest.skip("emoji-data.json not generated")
    items = json.loads(f.read_text(encoding="utf-8"))["e"]
    assert len(items) > 1500
    bad = [e[0] for e in items if not _ok_emoji(e[0])]
    assert bad == []


def _ok_emoji(e):
    try:
        channel.normalize_reaction(e)
        return True
    except Exception:
        return False


def test_H13_old_named_reactions_were_migrated(client, cfg):
    """Migration 005 renames the eight old kinds to emoji (a fresh database has none, so test the SQL)."""
    from pathlib import Path
    sql = Path(__file__).resolve().parents[2].joinpath("hub/migrations/005_chat_attachments.sql").read_text(encoding="utf-8")
    setup_teacher(client, cfg)
    db.run("INSERT INTO reactions(message_id, user_id, kind) VALUES(1, 1, 'thumbs_up'), (1, 2, 'fire'), (1, 3, 'poop')")
    stmt = sql[sql.index("UPDATE reactions"):]
    db.run(stmt.strip().rstrip(";"))
    kinds = {r[0] for r in db.all("SELECT kind FROM reactions WHERE message_id=1")}
    assert kinds == {"👍", "🔥", "poop"}


# ------------------------------------------------------------------------------------------- read state / paging
def test_H14_read_state_max_never_back_and_unread_counts(client, cfg, new_client):
    w = world(client, cfg, new_client)
    ids = [say(w.a, w.chan, f"m{i}").json()["message"]["id"] for i in range(4)]
    ch_b = {c["id"]: c for c in w.b.get("/api/channels").json()["channels"]}[w.chan]
    assert ch_b["unread"] == 4
    r = w.b.post(f"/api/channels/{w.chan}/read", json={"last_read_id": ids[2]}).json()
    assert r["last_read_id"] == ids[2] and r["unread"] == 1
    r = w.b.post(f"/api/channels/{w.chan}/read", json={"last_read_id": ids[0]}).json()   # stale tab
    assert r["last_read_id"] == ids[2]
    r = w.b.post(f"/api/channels/{w.chan}/read", json={"last_read_id": 10 ** 9}).json()  # clamp
    assert r["last_read_id"] == ids[3] and r["unread"] == 0
    assert w.o.post(f"/api/channels/{w.chan}/read", json={}).status_code == 404


def test_H16_H27_order_by_id_and_paging_jump(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    for i in range(130):
        db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)",
                  (w.chan, w.aid, f"n{i}", clock.iso(clock.ts() - (i % 7) * 1000)))   # created_at is not monotonic
    p = w.a.get(f"/api/channels/{w.chan}/messages").json()
    ids = [m["id"] for m in p["messages"]]
    assert len(ids) == 50 and ids == sorted(ids) and p["has_before"] and not p["has_after"]
    older = w.a.get(f"/api/channels/{w.chan}/messages?before={ids[0]}").json()
    assert len(older["messages"]) == 50 and older["messages"][-1]["id"] < ids[0]
    target = older["messages"][10]["id"]
    j = w.a.get(f"/api/channels/{w.chan}/messages?around={target}").json()
    assert target in [m["id"] for m in j["messages"]] and len(j["messages"]) <= 50 and j["has_after"]
    nxt = w.a.get(f"/api/channels/{w.chan}/messages?after={ids[-1]}").json()
    assert nxt["messages"] == [] and not nxt["has_after"]
    assert w.a.get(f"/api/channels/{w.chan}/messages?around=99999999").status_code == 404
    assert w.a.get(f"/api/channels/{w.chan}/messages?limit=500").json()["messages"].__len__() == 50


# ------------------------------------------------------------------------------------------- moderation
def test_H25_A01_mute_lock_audited(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    assert w.a.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.bid, "duration": "10m"}).status_code == 403
    r = w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.aid, "duration": "10m", "reason": "spam"})
    assert r.status_code == 200
    assert say(w.a, w.chan, "hi").json()["error"] == "muted"
    assert w.a.get(f"/api/channels/{w.chan}/messages").status_code == 200           # muted users still read
    fake_clock.advance(601)
    assert say(w.a, w.chan, "hi").status_code == 201
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.aid, "duration": "until_lifted"})
    fake_clock.advance(5000)                                                          # session idle limit is 2 h
    assert say(w.a, w.chan, "still muted").json()["error"] == "muted"
    assert len(w.t.get(f"/api/channels/{w.chan}/mutes").json()["mutes"]) == 1
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.aid, "duration": "lift"})
    assert say(w.a, w.chan, "free again").status_code == 201
    # global mute covers other channels
    gen = channel.general_channel_id()
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.bid, "duration": "1h", "scope": "global"})
    assert say(w.b, gen, "x").json()["error"] == "muted"
    fake_clock.advance(3601)
    assert say(w.b, gen, "x").status_code == 201
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.bid, "duration": "1d"})
    assert w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.teacher["id"], "duration": "1d"}
                    ).json()["error"] == "cannot_mute_teacher"
    # lock
    assert w.t.post(f"/api/channels/{w.chan}/lock", json={"locked": True}).status_code == 200
    assert say(w.a, w.chan, "locked?").json()["error"] == "channel_locked"
    assert say(w.t, w.chan, "teacher can").status_code == 201
    w.t.post(f"/api/channels/{w.chan}/lock", json={"locked": False})
    acts = [r["action"] for r in db.all("SELECT action FROM audit WHERE action LIKE 'channel.%' ORDER BY id")]
    assert acts.count("channel.mute") == 4 and "channel.unmute" in acts and "channel.lock" in acts \
        and "channel.unlock" in acts and "channel.slowmode" not in acts
    row = db.one("SELECT * FROM audit WHERE action='channel.mute' ORDER BY id LIMIT 1")
    assert row["actor_role"] == "teacher" and row["reason"] == "spam" and row["at"] and row["request_id"]  # A-01
    w.t.post(f"/api/channels/{w.chan}/slowmode", json={"seconds": 5})
    assert db.one("SELECT after FROM audit WHERE action='channel.slowmode'")["after"]
    assert w.t.post(f"/api/channels/{w.chan}/slowmode", json={"seconds": 99999}).status_code == 400


# ------------------------------------------------------------------------------------------- system messages / lifecycle
def test_system_message_and_H22_transition_messages(client, cfg, new_client):
    w = world(client, cfg, new_client)
    row = channel.post_system(w.chan, "challenge.custom", {"x": 1})
    m = w.a.get(f"/api/channels/{w.chan}/messages").json()["messages"][-1]
    assert m["author_id"] is None and m["system"] == {"key": "challenge.custom", "params": {"x": 1}} and m["body"] == ""
    for frm, to, key in (("open", "paused", "paused"), ("paused", "open", "resumed"), ("open", "ending", "ending"),
                         ("final_review", "finalized", "finalized"), ("ending", "open", "reopened")):
        channel.on_challenge_transition(w.cid, frm, to)
        last = db.one("SELECT meta FROM messages ORDER BY id DESC LIMIT 1")["meta"]
        assert f'"challenge.{key}"' in last
    channel.on_challenge_extended(w.cid, "2026-12-20T09:00:00Z", "2026-12-25T09:00:00Z")
    n = notifs(w.a, "challenge_state")
    assert len(n) == 1 and n[0]["payload"]["count"] == 6 and n[0]["payload"]["key"] == "extended"   # coalesced
    assert notifs(w.o) == []
    assert not notifs(w.t)
    before = db.scalar("SELECT count(*) FROM messages")
    channel.on_challenge_transition(w.cid, "final_running", "final_review")                         # no message
    assert db.scalar("SELECT count(*) FROM messages") == before


def test_H19_post_system_or_user_announcement_names(client, cfg, new_client):
    w = world(client, cfg, new_client)
    ann = channel.announcements_channel_id()
    assert ann == channel.announcements_channel_id()
    t = dict(db.one("SELECT * FROM users WHERE id=?", (w.teacher["id"],)))
    msg = channel.post_system_or_user(t, ann, "@students new interval")
    assert msg["author_id"] == t["id"]
    assert notifs(w.a, "mention")
    msg2 = channel.post_system_or_user(None, ann, "system text")
    assert msg2["author_id"] is None


# ------------------------------------------------------------------------------------------- notifications
def test_H26_coalesce_keep_200_generic_kinds_read(client, cfg, new_client):
    w = world(client, cfg, new_client)
    for _ in range(3):
        notify.notify(w.aid, "gt_added", {"n_images": 1}, coalesce_key="gt:1")
    items = notifs(w.a, "gt_added")
    assert len(items) == 1 and items[0]["payload"]["count"] == 3
    db.insert("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
              (w.aid, "group_invite", '{"name":"Apples"}', clock.iso()))              # inserted directly by another module
    kinds = [n["kind"] for n in notifs(w.a)]
    assert "group_invite" in kinds
    for i in range(250):
        notify.notify(w.aid, "ping", {"i": i})
    assert db.scalar("SELECT count(*) FROM notifications WHERE user_id=?", (w.aid,)) == 200
    r = w.a.get("/api/notifications").json()
    assert r["unread"] == 200 and r["notifications"][0]["payload"]["i"] == 249
    first = r["notifications"][0]["id"]
    assert w.a.post("/api/notifications/read", json={"ids": [first]}).json()["unread"] == 199
    assert w.a.post("/api/notifications/read", json={"all": True}).json()["unread"] == 0
    notify.notify(w.aid, "x", {}, coalesce_key="k")
    w.a.post("/api/notifications/read", json={"all": True})
    notify.notify(w.aid, "x", {}, coalesce_key="k")                                   # read rows are not coalesced into
    assert db.scalar("SELECT count(*) FROM notifications WHERE user_id=? AND coalesce_key='k'", (w.aid,)) == 2
    assert w.b.post("/api/notifications/read", json={"ids": [first]}).json()["marked"] == 0   # not other users' rows


def test_H26_final_notice_has_no_score_before_finalize(client, cfg, new_client):
    w = world(client, cfg, new_client)
    chd = dict(db.one("SELECT * FROM challenges WHERE id=?", (w.cid,)))
    db.run("UPDATE challenges SET state='final_review' WHERE id=?", (w.cid,))
    chd["state"] = "final_review"
    notify.eval_done(w.aid, chd, 31, final=True, score=55.5, extra={"rank": 2, "pillars": {"mAP": 1}, "note": "ok"})
    p = notifs(w.a, "final_done")[0]["payload"]
    assert "score" not in p and "rank" not in p and "pillars" not in p and p["note"] == "ok" and p["final"]
    # a row written by another path with a score is scrubbed on read while not finalized
    db.insert("INSERT INTO notifications(user_id, kind, payload, created_at) VALUES(?,?,?,?)",
              (w.bid, "final_done", db.dumps({"challenge": CH, "score": 99, "final": True}), clock.iso()))
    assert "score" not in notifs(w.b, "final_done")[0]["payload"]
    db.run("UPDATE challenges SET state='finalized' WHERE id=?", (w.cid,))
    assert notifs(w.b, "final_done")[0]["payload"]["score"] == 99
    chd["state"] = "finalized"
    notify.eval_done(w.aid, chd, 31, final=True, score=55.5)
    assert any(n["payload"].get("score") == 55.5 for n in notifs(w.a, "final_done"))
    notify.eval_done(w.aid, chd, 5, score=40.0)                                         # live eval notice may carry a score
    assert notifs(w.a, "eval_done")[0]["payload"]["score"] == 40.0


# ------------------------------------------------------------------------------------------- poll
def test_H15_poll_idle_304_equivalent_and_changes(client, cfg, new_client):
    w = world(client, cfg, new_client)
    first = w.a.get("/api/poll?visible=1").json()
    assert first["changed"] is True and first["messages"] == [] and w.chan in first["channels"]
    cur = first["cursor"]
    idle = w.a.get(f"/api/poll?cursor={cur}&visible=1").json()
    assert idle["changed"] is False and idle["cursor"] == cur and len(str(idle)) < 200
    mid = say(w.b, w.chan, "hello @Alice").json()["message"]["id"]
    p = w.a.get(f"/api/poll?cursor={cur}&visible=1").json()
    assert p["changed"] and [m["id"] for m in p["messages"]] == [mid]
    assert p["unread"][str(w.chan)] == 1 and p["mentions"][str(w.chan)] == 1
    assert p["notifications"]["unread"] == 1 and p["notifications"]["items"][0]["kind"] == "mention"
    assert p["users"][str(w.bid)]["nickname"] == "Bobby"
    cur = p["cursor"]
    assert w.a.get(f"/api/poll?cursor={cur}").json()["changed"] is False
    w.b.patch(f"/api/messages/{mid}", json={"body": "edited"})                          # edits travel through the poll
    p = w.a.get(f"/api/poll?cursor={cur}").json()
    assert p["messages"][0]["body"] == "edited" and p["messages"][0]["edited_at"]
    cur = p["cursor"]
    w.a.post(f"/api/channels/{w.chan}/read", json={})                                   # another tab marks read
    p = w.a.get(f"/api/poll?cursor={cur}").json()
    assert p["changed"] and p["unread"][str(w.chan)] == 0 and p["messages"] == []
    assert w.o.get("/api/poll").json()["messages"] == [] and not w.o.get("/api/poll").json()["mentions"]
    # outsiders never receive messages of channels they cannot read
    ocur = w.o.get("/api/poll").json()["cursor"]
    say(w.a, w.chan, "secret stuff")
    po = w.o.get(f"/api/poll?cursor={ocur}").json()
    assert "secret" not in str(po) and po["messages"] == []


def test_H15_board_versions_and_interval(client, cfg, new_client):
    w = world(client, cfg, new_client)
    db.run("INSERT INTO board_snapshots(challenge_id, version, json, built_at) VALUES(?,?,?,?)",
           (w.cid, 4, "{}", clock.iso()))
    p = w.a.get("/api/poll").json()
    assert p["board_versions"] == {CH: 4}
    cur = p["cursor"]
    db.run("UPDATE board_snapshots SET version=5 WHERE challenge_id=?", (w.cid,))
    p = w.a.get(f"/api/poll?cursor={cur}").json()
    assert p["changed"] and p["board_versions"] == {CH: 5} and p["messages"] == []
    vis = [channel.next_poll_ms(True, 1) for _ in range(200)]
    hid = [channel.next_poll_ms(False, 1) for _ in range(200)]
    assert all(2400 <= v <= 3600 for v in vis) and len(set(vis)) > 20                  # 3000 ± 20 %
    assert all(24000 <= v <= 36000 for v in hid)
    heavy = [channel.next_poll_ms(True, 5000) for _ in range(50)]
    assert all(48000 <= v <= 60000 for v in heavy)                                      # capped at 60 s
    assert 3000 < max(channel.next_poll_ms(True, 250) for _ in range(50)) < 60000


def test_poll_requires_login_and_csrf_for_writes(client, cfg, new_client):
    w = world(client, cfg, new_client)
    anon = new_client()
    assert anon.get("/api/poll").status_code == 401
    assert w.a.post(f"/api/channels/{w.chan}/messages", json={"body": "x"}, csrf=False).status_code == 403


def test_poll_latency_60_users(client, cfg, new_client):
    """H-15 target: p95 < 20 ms with 60 users. Skipped (not failed) when the box itself is overloaded."""
    w = world(client, cfg, new_client)
    users = []
    for i in range(58):
        uid = db.insert("INSERT INTO users(username,pw_hash,role,status,name,nickname,nickname_skel,created_at) "
                        "VALUES(?,?,?,?,?,?,?,?)", (f"load{i}", "x", "student", "active", "n", f"Load{i}",
                                                    f"load{i}", clock.iso()))
        enroll(w.cid, uid)
        s = new_client()
        token, _ = security.new_session(uid, remember=True, limited=False, ip="127.0.0.1", agent="t")
        s.tc.cookies.set(security.SESSION_COOKIE, token)
        users.append(s)
    users += [w.a, w.b]
    for i in range(30):
        db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)",
                  (w.chan, w.aid, f"seed{i}", clock.iso()))
    tokens = [u.tc.cookies.get(security.SESSION_COOKIE) for u in users]
    cursors = [u.get("/api/poll").json()["cursor"] for u in users]
    t0 = time.perf_counter()
    for _ in range(100000):
        pass
    if time.perf_counter() - t0 > 0.5:
        pytest.skip("machine too slow for a latency measurement")
    base = []
    for _ in range(30):
        t = time.perf_counter()
        client.get("/api/health")
        base.append((time.perf_counter() - t) * 1000)
    p95 = lambda xs: statistics.quantiles(xs, n=100)[94] if len(xs) > 5 else max(xs)    # noqa: E731
    work_idle, work_busy, http = [], [], []
    for rnd in range(5):
        for i, u in enumerate(users):
            # (1) server work only: session lookup + poll + JSON, no test-client/threadpool overhead
            t = time.perf_counter()
            user, _s = security.session_user(tokens[i])
            r = channel.poll(user, cursors[i], True)
            json.dumps(r)
            (work_idle if not r["changed"] else work_busy).append((time.perf_counter() - t) * 1000)
            # (2) the whole HTTP round trip through the in-process test client
            t = time.perf_counter()
            r2 = u.get(f"/api/poll?cursor={cursors[i]}&visible=1").json()
            http.append((time.perf_counter() - t) * 1000)
            cursors[i] = r2["cursor"]
        say(w.t, w.chan, f"round {rnd}")                                               # new message -> everybody changes once
    print(f"\npoll ms: server work idle p50={statistics.median(work_idle):.2f} p95={p95(work_idle):.2f} | "
          f"changed p50={statistics.median(work_busy):.2f} p95={p95(work_busy):.2f} | "
          f"http round trip p50={statistics.median(http):.2f} p95={p95(http):.2f} | "
          f"/api/health baseline p95={p95(base):.2f}")
    assert p95(work_idle + work_busy) < 20, "poll server work p95 over 20 ms"
    if p95(base) < 10:                       # the test client itself is not the bottleneck on this box right now
        assert p95(http) < 20 + p95(base), "poll HTTP p95 far above the bare-endpoint baseline"


# ------------------------------------------------------------------------------------------- photos (H-28…H-33)
def _jpeg(w=800, h=600, orient=None, gps=False, color=(30, 160, 90)):
    import io
    from PIL import Image
    im = Image.new("RGB", (w, h), color)
    out = io.BytesIO()
    if orient or gps:
        ex = Image.Exif()
        if orient:
            ex[0x0112] = orient
        if gps:
            ex[0x8825] = {1: "N"}
        im.save(out, "JPEG", exif=ex.tobytes())
    else:
        im.save(out, "JPEG")
    return out.getvalue()


def upload(c, chan, data):
    return c.post(f"/api/channels/{chan}/attachments", content=data)


def test_H28_upload_normalizes_strips_gps_and_makes_thumbnail(client, cfg, new_client):
    import io
    from PIL import Image
    w = world(client, cfg, new_client)
    r = upload(w.a, w.chan, _jpeg(3000, 1000, orient=6, gps=True))
    assert r.status_code == 201, r.text
    a = r.json()["attachment"]
    assert max(a["w"], a["h"]) <= 1920 and a["h"] > a["w"]                           # rotated by EXIF, long side capped
    full = w.a.get(a["url"])                                                          # the uploader sees it while it waits
    assert full.status_code == 200 and full.headers["content-type"] == "image/jpeg"
    assert "nosniff" in full.headers["x-content-type-options"]
    im = Image.open(io.BytesIO(full.content))
    assert not im.getexif() and im.size == (a["w"], a["h"])
    th = w.a.get(a["thumb"])
    assert th.headers["content-type"] == "image/webp" and Image.open(io.BytesIO(th.content)).size[0] <= 640
    assert w.a.get(f"/api/attachments/{a['id']}/other").status_code == 404           # only full | thumb


def test_H28_bad_files_and_limits(client, cfg, new_client):
    w = world(client, cfg, new_client)
    assert upload(w.a, w.chan, b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>").json()["error"] == "image_unsupported"
    assert upload(w.a, w.chan, b"GIF89a" + b"\x00" * 40).status_code == 422             # cut file
    r = upload(w.a, w.chan, b"\xff\xd8\xff" + b"x" * (10 * 1024 * 1024 + 5))
    assert r.status_code == 413 and r.json()["error"] == "photo_too_large"
    assert db.scalar("SELECT count(*) FROM message_attachments") == 0                # nothing stored
    assert w.a.post(f"/api/channels/{w.chan}/attachments", content=_jpeg(), csrf=False).status_code == 403   # CSRF header
    db.run("UPDATE channels SET locked=1 WHERE id=?", (w.chan,))
    assert upload(w.a, w.chan, _jpeg()).json()["error"] == "channel_locked"          # may not post = may not upload
    assert upload(w.t, w.chan, _jpeg()).status_code == 201                            # the teacher may
    db.run("UPDATE channels SET locked=0 WHERE id=?", (w.chan,))
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.aid, "duration": "1h"})
    assert upload(w.a, w.chan, _jpeg()).json()["error"] == "muted"


def test_H29_send_with_photos_limit_ownership_and_photo_only(client, cfg, new_client):
    w = world(client, cfg, new_client)
    ids = [upload(w.a, w.chan, _jpeg(color=(i * 40, 90, 90))).json()["attachment"]["id"] for i in range(5)]
    r = say(w.a, w.chan, "five", attachments=ids)
    assert r.status_code == 400 and r.json()["error"] == "too_many_photos"
    assert say(w.b, w.chan, "stolen", attachments=ids[:1]).json()["error"] == "attachment_invalid"    # not b's photo
    assert say(w.a, w.chan, "x", attachments=[ids[0], ids[0]]).json()["error"] == "attachment_invalid"
    assert say(w.a, w.chan, "x", attachments=[99999]).json()["error"] == "attachment_invalid"
    assert say(w.a, w.chan, "x", attachments="1").status_code == 400
    r = say(w.a, w.chan, "", attachments=ids[:2])                                       # photos only
    assert r.status_code == 201
    m = r.json()["message"]
    assert m["body"] == "" and [x["id"] for x in m["attachments"]] == ids[:2]
    assert say(w.a, w.chan, "again", attachments=ids[:1]).json()["error"] == "attachment_invalid"    # already sent
    assert say(w.a, w.chan, "   ").json()["error"] == "message_empty"                   # no text, no photos
    other = channel.general_channel_id()
    assert say(w.a, other, "wrong channel", attachments=[ids[2]]).json()["error"] == "attachment_invalid"
    two = say(w.a, w.chan, "", attachments=[ids[2]]).json()["message"]
    assert say(w.a, w.chan, "", attachments=[ids[3]]).status_code == 201               # an empty-text repeat is no "duplicate"
    got = w.b.get(f"/api/channels/{w.chan}/messages").json()["messages"]
    assert {x["id"]: [p["id"] for p in x["attachments"]] for x in got}[two["id"]] == [ids[2]]


def test_H29_client_msg_id_retry_does_not_use_photos_twice(client, cfg, new_client):
    w = world(client, cfg, new_client)
    pid = upload(w.a, w.chan, _jpeg()).json()["attachment"]["id"]
    r1 = say(w.a, w.chan, "pic", attachments=[pid], client_msg_id="abc-1")
    r2 = say(w.a, w.chan, "pic", attachments=[pid], client_msg_id="abc-1")
    assert r1.status_code == 201 and r2.status_code == 200 and r2.json()["duplicate"]
    assert r1.json()["message"]["id"] == r2.json()["message"]["id"]
    assert db.scalar("SELECT count(*) FROM messages WHERE body='pic'") == 1


def test_H30_upload_rate_limit_teacher_exempt(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    codes = [upload(w.a, w.chan, _jpeg(64, 64, color=(i, i, i))).status_code for i in range(13)]
    assert codes[:10] == [201] * 10 and codes[10:] == [429] * 3
    fake_clock.advance(61)
    assert upload(w.a, w.chan, _jpeg()).status_code == 201
    assert all(upload(w.t, w.chan, _jpeg(64, 64, color=(i, 0, 0))).status_code == 201 for i in range(12))


def test_H31_photos_only_for_channel_readers_404_otherwise(client, cfg, new_client):
    w = world(client, cfg, new_client)
    pid = upload(w.a, w.chan, _jpeg()).json()["attachment"]["id"]
    assert w.b.get(f"/api/attachments/{pid}/full").status_code == 404                  # waiting photo: uploader only
    assert w.t.get(f"/api/attachments/{pid}/full").status_code == 404
    say(w.a, w.chan, "look", attachments=[pid])
    for who in (w.a, w.b, w.t, w.v):
        for kind in ("full", "thumb"):
            r = who.get(f"/api/attachments/{pid}/{kind}")
            assert r.status_code == 200 and "nosniff" in r.headers["x-content-type-options"]
            assert "content-encoding" not in r.headers                                  # JPEG/WebP: never gzipped again
    assert w.o.get(f"/api/attachments/{pid}/full").status_code == 404                  # not enrolled
    assert w.o.get(f"/api/attachments/{pid}/thumb").json() == {"error": "not_found"}
    assert w.o.get("/api/attachments/99999/full").status_code == 404
    assert upload(w.o, w.chan, _jpeg()).status_code == 404                              # cannot upload to it either
    anon = new_client()
    assert anon.get(f"/api/attachments/{pid}/full").status_code in (401, 403)
    db.run("UPDATE challenges SET state='draft' WHERE id=?", (w.cid,))                  # students lose the channel (S-05)
    assert w.b.get(f"/api/attachments/{pid}/full").status_code == 404
    assert w.v.get(f"/api/attachments/{pid}/full").status_code == 200


def test_H32_members_by_role_muted_marker_teacher_only(client, cfg, new_client):
    w = world(client, cfg, new_client)
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.bid, "duration": "1h"})
    for who in (w.a, w.t):
        r = who.get(f"/api/channels/{w.chan}/members")
        assert r.status_code == 200
        by = {m["nickname"].lower(): m for m in r.json()["members"]}
        assert {"alice", "bobby", "vera"} <= set(by) and "otto" not in by             # outsider is not in the list
        assert by["vera"]["role"] == "validator" and by["alice"]["role"] == "student"
        assert by["bobby"]["muted"] == (who is w.t)
    assert w.o.get(f"/api/channels/{w.chan}/members").status_code == 404


def test_H33_removed_message_hides_photos_but_keeps_files_and_rows(client, cfg, new_client, fake_clock):
    from hub.blobs import BlobStore
    w = world(client, cfg, new_client)
    pid = upload(w.a, w.chan, _jpeg()).json()["attachment"]["id"]
    mid = say(w.a, w.chan, "private photo", attachments=[pid]).json()["message"]["id"]
    blob = db.scalar("SELECT blob FROM message_attachments WHERE id=?", (pid,))
    assert w.b.delete(f"/api/messages/{mid}").status_code == 403
    assert w.t.delete(f"/api/messages/{mid}").status_code == 200
    got = {m["id"]: m for m in w.b.get(f"/api/channels/{w.chan}/messages").json()["messages"]}
    assert got[mid]["attachments"] == [] and got[mid]["deleted"] == "teacher"
    for who in (w.a, w.b, w.t):
        assert who.get(f"/api/attachments/{pid}/full").status_code == 404
    assert BlobStore(cfg.path("blobs")).has(blob)                                                    # file kept for the audit
    assert db.scalar("SELECT message_id FROM message_attachments WHERE id=?", (pid,)) == mid
    # an author's own delete hides too
    p2 = upload(w.a, w.chan, _jpeg(color=(1, 2, 3))).json()["attachment"]["id"]
    m2 = say(w.a, w.chan, "mine", attachments=[p2]).json()["message"]["id"]
    assert w.a.delete(f"/api/messages/{m2}").status_code == 200
    assert w.b.get(f"/api/attachments/{p2}/thumb").status_code == 404
    # unsent photos expire after a day; sent ones never do
    p3 = upload(w.a, w.chan, _jpeg(color=(9, 9, 9))).json()["attachment"]["id"]
    fake_clock.advance(25 * 3600)
    assert channel.purge_pending_photos() == 1
    assert db.scalar("SELECT count(*) FROM message_attachments WHERE id IN (?,?)", (pid, p2)) == 2
    assert db.scalar("SELECT count(*) FROM message_attachments WHERE id=?", (p3,)) == 0


def test_H33_attachment_blobs_are_in_the_backup_scan(client, cfg, new_client):
    from hub import ops
    w = world(client, cfg, new_client)
    pid = upload(w.a, w.chan, _jpeg()).json()["attachment"]["id"]
    digests = ops._scan_digests(db.conn())
    assert db.scalar("SELECT blob FROM message_attachments WHERE id=?", (pid,)) in digests
    assert db.scalar("SELECT thumb_blob FROM message_attachments WHERE id=?", (pid,)) in digests


# ------------------------------------------------------------------------------------------- search (H-34…H-37)
def find(c, **p):
    from urllib.parse import urlencode
    return c.get("/api/chat/search?" + urlencode(p))


def test_H34_search_only_readable_channels_idor_group_channel(client, cfg, new_client):
    w = world(client, cfg, new_client)
    db.run("UPDATE challenges SET mode='group' WHERE id=?", (w.cid,))
    assert client.post(f"/api/challenges/{CH}/groups", json={"name": "Apples", "members": [w.aid, w.bid]}).status_code in (200, 201)
    gch = db.scalar("SELECT id FROM channels WHERE kind='group'")
    say(w.a, gch, "secret banana plan")
    say(w.a, w.chan, "banana in the challenge channel")
    anon = new_client()
    # student c: enrolled, not in the group
    oc, ocid = make_student(client, new_client, "carol", "Carol")
    enroll(w.cid, ocid)
    r = find(oc, q="banana")
    assert r.status_code == 200
    got = [m["body"] for m in r.json()["results"]]
    assert got == ["banana in the challenge channel"]                            # the group's secret is not found
    assert find(oc, q="banana", channel=gch).status_code == 404                  # a named, unreadable channel: 404 (S-05)
    assert find(w.o, q="banana", channel=w.chan).status_code == 404              # not enrolled
    assert find(w.o, q="banana").json()["results"] == []                         # and nothing in "all channels"
    assert {m["body"] for m in find(w.a, q="banana").json()["results"]} == {"secret banana plan", "banana in the challenge channel"}
    names = {m["channel_id"]: m["channel_name"] for m in find(w.t, q="banana").json()["results"]}
    assert names == {w.chan: "fruit-2026", gch: "group-Apples"}                  # each result names its channel
    assert find(anon, q="banana").status_code in (401, 403)                      # not signed in
    db.run("UPDATE challenges SET state='draft' WHERE id=?", (w.cid,))           # students lose the channel: search follows at once
    assert find(w.b, q="banana", channel=w.chan).status_code == 404


def test_H35_deleted_removed_system_excluded_muted_found_paging_filters(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    keep = say(w.a, w.chan, "apple keep").json()["message"]["id"]
    gone = say(w.a, w.chan, "apple author deleted").json()["message"]["id"]
    off = say(w.b, w.chan, "apple teacher removed").json()["message"]["id"]
    w.a.delete(f"/api/messages/{gone}")
    w.t.delete(f"/api/messages/{off}")
    channel.post_system(w.chan, "text", {"text": "apple in a system line"})
    w.t.post(f"/api/channels/{w.chan}/mute", json={"user_id": w.bid, "duration": "1h"})
    muted_msg = db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)",
                          (w.chan, w.bid, "apple from muted bobby", clock.iso()))
    for who in (w.a, w.t):                                                       # not even the teacher finds removed ones
        ids = [m["id"] for m in find(who, q="apple").json()["results"]]
        assert ids == [muted_msg, keep], ids                                     # newest first, muted found
    # paging: 30 more messages, pages of 25, `before` goes back
    ids = [db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)",
                     (w.chan, w.aid, f"pear number {i}", clock.iso())) for i in range(30)]
    p1 = find(w.b, q="pear").json()
    assert len(p1["results"]) == 25 and p1["more"] and [m["id"] for m in p1["results"]] == ids[::-1][:25]
    p2 = find(w.b, q="pear", before=p1["results"][-1]["id"]).json()
    assert [m["id"] for m in p2["results"]] == ids[::-1][25:] and not p2["more"]
    assert "users" in p1 and p1["results"][0]["author_id"] in {int(k) for k in p1["users"]}
    # filters: from, has=photo, channel
    assert {m["author_id"] for m in find(w.b, q="apple", **{"from": w.bid}).json()["results"]} == {w.bid}
    pid = upload(w.a, w.chan, _jpeg()).json()["attachment"]["id"]
    ph = say(w.a, w.chan, "apple with photo", attachments=[pid]).json()["message"]["id"]
    assert [m["id"] for m in find(w.b, q="apple", has="photo").json()["results"]] == [ph]
    assert [m["id"] for m in find(w.b, q="", has="photo").json()["results"]] == [ph]           # empty q with a filter
    assert [m["id"] for m in find(w.b, q="", **{"from": w.bid}).json()["results"]] == [muted_msg]
    gen = channel.general_channel_id()
    say(w.a, gen, "apple in general")
    assert {m["channel_id"] for m in find(w.b, q="apple").json()["results"]} == {w.chan, gen}
    assert {m["channel_id"] for m in find(w.b, q="apple", channel=gen).json()["results"]} == {gen}


def test_H36_search_text_rules_wildcards_literal_case_and_unicode(client, cfg, new_client):
    w = world(client, cfg, new_client)
    for t in ("100% sure", "100 percent", "snake_case name", "snakeXcase name", "Grüße aus Köln", "ПРИВЕТ мир", "back\\slash"):
        db.insert("INSERT INTO messages(channel_id, author_id, body, created_at) VALUES(?,?,?,?)", (w.chan, w.aid, t, clock.iso()))
    got = lambda q: [m["body"] for m in find(w.b, q=q).json()["results"]]    # noqa: E731
    assert got("100%") == ["100% sure"]                                       # % is literal
    assert got("e_c") == ["snake_case name"]                                  # _ is literal
    assert got("%%") == [] and got("__") == []
    assert got("back\\s") == ["back\\slash"]
    assert got("SNAKE_CASE") == ["snake_case name"]                           # case-insensitive
    assert got("grüsse") == ["Grüße aus Köln"] and got("GRÜ") == ["Grüße aus Köln"]      # casefold: ß = ss
    assert got("grusse") == [] and got("aus koln") == []                                   # no accent folding
    assert got("sse aus") == ["Grüße aus Köln"]                     # ASCII query, ß in the body: ß = ss still found
    assert got("приветик") == [] and got("привет") == ["ПРИВЕТ мир"]                      # not only ASCII
    assert got("  100%  ") == ["100% sure"]                                   # trimmed
    for bad in ("", " ", "a", " a ", "x" * 101):
        r = find(w.b, q=bad)
        assert r.status_code == 400 and r.json()["error"] == "search_query", bad
    assert find(w.b, q="x" * 100).status_code == 200 and find(w.b, q="ab").status_code == 200
    assert find(w.b, q="ab", **{"from": "x"}).status_code == 400


def test_H37_search_rate_limit_30_per_minute(client, cfg, new_client, fake_clock):
    w = world(client, cfg, new_client)
    codes = [find(w.a, q="hello").status_code for _ in range(33)]
    assert codes[:30] == [200] * 30 and codes[30:] == [429] * 3
    assert find(w.a, q="hello").json()["error"] == "search_rate"
    assert find(w.b, q="hello").status_code == 200                              # per user
    fake_clock.advance(61)
    assert find(w.a, q="hello").status_code == 200
