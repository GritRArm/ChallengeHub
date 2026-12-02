"""Small fixes found in the offline school rehearsal (tests/rehearsal): API side.

P-17  a class behind one address: the sign-up refusal says "an hour", and the teacher's Needs you says why.
T-15  choosing the speed limit: Control gets what this hub PC measured (teacher only).
F-22  the grades CSV works for an individual-mode challenge (the button is new; the route existed).
"""
from __future__ import annotations

from hub import clock, db
from tests.api.conftest import setup_teacher, signup
from tests.api.test_challenges_groups import make_student, new_challenge


def test_P17_signup_refused_for_an_hour_and_the_teacher_is_told(client, cfg, new_client):
    setup_teacher(client, cfg)
    for i in range(20):                                                   # one computer address (the test client)
        r = signup(new_client(), f"kid{i:02d}", f"Kid{i:02d}", gogs=f"http://gogs.lan:3000/kid{i:02d}")
        assert r.status_code == 201, r.text
    r = signup(new_client(), "kid20", "Kid20", gogs="http://gogs.lan:3000/kid20")
    assert r.status_code == 429 and r.json()["error"] == "too_many_signups"
    import json
    texts = json.load(open("static/texts/en.json"))
    assert "hour" in texts["errors.too_many_signups"] and "15" not in texts["errors.too_many_signups"]
    alerts = client.get("/api/home").json()["alerts"]
    a = [x for x in alerts if x["kind"] == "signup_refused"]
    assert a and a[0]["n"] == 1
    assert "Admin › Site" in texts["needs.alert_detail.signup_refused"]
    db.set_setting("per_ip_limits", False)                                # the teacher switched per-address limits off
    assert not [x for x in client.get("/api/home").json()["alerts"] if x["kind"] == "signup_refused"]
    assert signup(new_client(), "kid21", "Kid21", gogs="http://gogs.lan:3000/kid21").status_code == 201


def _live_eval_with_p95(cid: int, number: int, p95s: list[float], limit_state=("pass",)) -> None:
    now = clock.iso()
    eid = db.insert("INSERT INTO evals(challenge_id, number, kind, state, score_config_version, created_at) "
                    "VALUES(?,?,'live','done',1,?)", (cid, number, now))
    for i, p in enumerate(p95s):
        db.run("INSERT INTO eval_results(eval_id, entrant_id, state, created_at, p95_ms, latency_state) "
               "VALUES(?,?, 'ok', ?, ?, ?)", (eid, 1000 + i, now, p, limit_state[i % len(limit_state)]))


def test_T15_speed_limit_hint_from_what_this_pc_measured(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, "fruit-2026")
    cid = db.scalar("SELECT id FROM challenges WHERE slug='fruit-2026'")
    ch = client.get("/api/challenges/fruit-2026").json()["challenge"]
    assert ch["latency_seen"] is None                                     # nothing measured yet
    _live_eval_with_p95(cid, 1, [180, 190, 210], ("pass", "pass", "fail"))
    _live_eval_with_p95(cid, 2, [205, 220, 1500], ("fail", "fail", "fail"))
    _live_eval_with_p95(cid, 3, [999], ("not_measured",))                 # a busy-host run is not a measurement
    seen = client.get("/api/challenges/fruit-2026").json()["challenge"]["latency_seen"]
    assert seen["runs"] == 6 and seen["p95_median_ms"] == 210.0           # sorted 180 190 205 210 220 1500 -> [3]
    assert seen["suggest_ms"] == 450                                      # 2 x 210 = 420, rounded up to 50
    assert seen["over_limit"] == 4                                        # default limit 200 ms
    s, _ = make_student(client, new_client, "minsu", "Minsu")
    db.run("UPDATE challenges SET state='open' WHERE id=?", (cid,))       # students never see a draft
    assert "latency_seen" not in s.get("/api/challenges/fruit-2026").json()["challenge"]       # teacher only


def test_F22_grades_csv_for_an_individual_challenge(client, cfg, new_client):
    setup_teacher(client, cfg)
    new_challenge(client, "fruit-2026")
    make_student(client, new_client, "minsu", "Minsu")
    r = client.get("/api/challenges/fruit-2026/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    head = r.content.decode("utf-8-sig").splitlines()[0]
    assert head.startswith("final_rank,window_rank,entrant")
