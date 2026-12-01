"""Auto-split of reviewed images into sample / live / final (rules L-36…L-41) through the API."""
from __future__ import annotations

import pytest

from hub import db
from tests.api.test_gt import BOX, BOX2, make_challenge, mk_image, teacher  # noqa: F401  (fixtures)


def split_of(cid: int) -> dict[int, str]:
    return {r["image_id"]: r["split"] for r in db.all(
        "SELECT image_id, split FROM challenge_images WHERE challenge_id=? AND removed_at IS NULL", (cid,))}


def run(teacher, slug, ids, **kw):
    return teacher.post(f"/api/challenges/{slug}/pools/auto-split", json={"image_ids": ids, **kw})


def many(n, start=1, **kw):
    return [mk_image(start + k, boxes=(BOX if k % 2 else BOX2,), **kw) for k in range(n)]


def test_L39_sizes_sample_ten_final_third_rest_live(teacher):
    cid = make_challenge("fruit", state="draft")
    ids = many(60)
    r = run(teacher, "fruit", ids)
    assert r.status_code == 200, r.text
    c = r.json()["counts"]
    assert c["sample"] == 10 and c["final"] == 20 and c["live"] == 30
    sp = split_of(cid)
    assert len(sp) == 60 and sorted(sp) == sorted(ids)
    assert r.json()["skipped"] == []


def test_L39_every_class_stays_in_live_and_final(teacher):
    cid = make_challenge("fruit", state="draft")
    ids = many(30)
    run(teacher, "fruit", ids)
    sp = split_of(cid)
    for split in ("live", "final"):
        keys = {b["k"] for i in ids if sp[i] == split for b in db.loads(
            db.one("SELECT boxes FROM labels WHERE image_id=?", (i,))["boxes"], [])}
        assert keys == {"apple", "pear"}, split


def test_L39_sample_is_at_most_a_quarter(teacher):
    make_challenge("fruit", state="draft")
    c = run(teacher, "fruit", many(20)).json()["counts"]
    assert c == {"sample": 5, "final": 7, "live": 8}


def test_L39_tiny_set_keeps_one_live(teacher):
    cid = make_challenge("fruit", state="draft")
    ids = many(3)
    r = run(teacher, "fruit", ids).json()
    assert r["counts"]["live"] >= 1 and sum(r["counts"].values()) == 3
    assert len(split_of(cid)) == 3


def test_L37_clusters_stay_together(teacher):
    cid = make_challenge("fruit", state="draft")
    groups = []
    ids = []
    for g in range(12):                                    # 12 clusters of 3 look-alikes
        first = mk_image(100 + g * 10, boxes=(BOX,))
        mates = [mk_image(100 + g * 10 + k, boxes=(BOX,), cluster=first) for k in (1, 2)]
        groups.append([first, *mates])
        ids += [first, *mates]
    assert run(teacher, "fruit", ids).status_code == 200
    sp = split_of(cid)
    for g in groups:
        assert len({sp[i] for i in g}) == 1


def test_L37_mates_already_in_pool_pull_the_cluster(teacher):
    cid = make_challenge("fruit", state="draft")
    a = mk_image(1)
    b = mk_image(2, cluster=a)
    c1 = mk_image(3)
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [a], "split": "live"}).status_code == 200
    r = run(teacher, "fruit", [b, c1]).json()
    assert split_of(cid)[b] == "live"
    assert {"image_id": a, "reason": "already_in_pool"} not in r["skipped"]


def test_L38_used_revealed_validator_never_final(teacher):
    cid = make_challenge("fruit", state="draft")
    bad_used = mk_image(1)
    bad_rev = mk_image(2, revealed=True)
    bad_val = mk_image(3, source="validator")
    other = make_challenge("old", state="open")
    db.run("INSERT INTO challenge_images(challenge_id, image_id, split, added_at, ever_used) VALUES(?,?,?,?,1)",
           (other, bad_used, "live", "2026-01-01T00:00:00Z"))
    ids = [bad_used, bad_rev, bad_val] + many(9, start=50)
    r = run(teacher, "fruit", ids, sample=0, final_fraction=0.5).json()
    sp = split_of(cid)
    assert all(sp[i] != "final" for i in (bad_used, bad_rev, bad_val))
    assert r["kept_out_of_final"] == 3
    assert r["counts"]["final"] >= 5


def test_L38_cluster_with_a_burned_image_stays_out_of_final(teacher):
    cid = make_challenge("fruit", state="draft")
    burned = mk_image(1, revealed=True)
    mate = mk_image(2, cluster=burned)
    ids = [burned, mate] + many(8, start=60)
    run(teacher, "fruit", ids, sample=0, final_fraction=0.9)
    sp = split_of(cid)
    assert sp[burned] != "final" and sp[mate] == sp[burned]


def test_L38_skips_with_reasons(teacher):
    cid = make_challenge("fruit", state="draft")
    inbox = mk_image(1, status="inbox")
    unreviewed = mk_image(2, label_status="saved")
    ok_ids = many(6, start=10)
    r = run(teacher, "fruit", [inbox, unreviewed, 99999, *ok_ids]).json()
    reasons = {s["image_id"]: s["reason"] for s in r["skipped"]}
    assert reasons == {inbox: "not_reviewed", unreviewed: "not_reviewed", 99999: "not_found"}
    assert set(split_of(cid)) == set(ok_ids)


def test_L38_contributor_conflict_skipped(teacher, new_client):
    from hub import clock
    from tests.api.test_gt import make_validator
    v = make_validator(teacher, new_client, "val9", "Val9")
    cid = make_challenge("fruit", state="draft")
    mine = mk_image(1, source="validator", contributor_id=v.uid)
    ok_ids = many(4, start=20)
    db.insert("INSERT INTO entrants(challenge_id, kind, user_id, joined_at) VALUES(?, 'user', ?, ?)", (cid, v.uid, clock.iso()))
    r = run(teacher, "fruit", [mine, *ok_ids]).json()
    assert {"image_id": mine, "reason": "contributor_conflict"} in r["skipped"]
    assert mine not in split_of(cid)


def test_L40_same_ids_same_split(teacher):
    ids = many(40)
    a = make_challenge("a", state="draft")
    b = make_challenge("b", state="draft")
    run(teacher, "a", ids)
    run(teacher, "b", ids)
    sa, sb = split_of(a), split_of(b)
    assert sorted(sa.values()) == sorted(sb.values())          # same sizes (different seeds may pick other images)
    run_again = run(teacher, "a", ids).json()
    assert run_again["counts"] == {"sample": 0, "live": 0, "final": 0}
    assert {s["reason"] for s in run_again["skipped"]} == {"already_in_pool"}
    assert split_of(a) == sa


def test_L41_second_batch_counts_toward_targets(teacher):
    cid = make_challenge("fruit", state="draft")
    first = run(teacher, "fruit", many(30)).json()["counts"]
    assert first["sample"] == 7                                  # a quarter of 30
    r = run(teacher, "fruit", many(30, start=500)).json()
    assert r["counts"]["sample"] == 3                           # tops the sample up to 10, no more
    sp = list(split_of(cid).values())
    assert sp.count("final") == 20 and sp.count("sample") == 10


@pytest.mark.parametrize("state", ["open", "paused", "final_review", "finalized"])
def test_L36_only_draft_or_scheduled(teacher, state):
    make_challenge("fruit", state=state)
    r = run(teacher, "fruit", many(5))
    assert r.status_code == 409 and r.json()["error"] == "not_draft"


def test_L36_scheduled_allowed_and_inputs_checked(teacher):
    make_challenge("fruit", state="scheduled")
    assert run(teacher, "fruit", many(5)).status_code == 200
    assert run(teacher, "fruit", []).status_code == 400
    assert run(teacher, "fruit", ["x"]).status_code == 400
    assert run(teacher, "fruit", [1], sample=-1).status_code == 400
    assert run(teacher, "fruit", [1], final_fraction=2).status_code == 400
    assert run(teacher, "nope", [1]).status_code == 404


def test_L36_teacher_only(teacher, new_client):
    make_challenge("fruit", state="draft")
    anon = new_client()
    assert run(anon, "fruit", [1]).status_code in (401, 403)


def test_L39_with_the_library_api_ids(teacher):
    """The wizard's path: reviewed ids of a library folder -> auto-split (library endpoints from the library part)."""
    from hub import library
    cid = make_challenge("fruit", state="draft")
    ids = many(24)
    me = dict(db.one("SELECT * FROM users LIMIT 1"))
    fid = library.create_folder("Photos", me)["folder_id"]
    library.add_to_folder(fid, ids + [mk_image(900, status="inbox", boxes=None)], me)
    folders = teacher.get("/api/library/folders").json()["folders"]
    f = next(x for x in folders if x["id"] == f"f:{fid}")
    assert f["count"] == 25
    got = teacher.get(f"/api/library/ids?folder=f:{fid}&status=reviewed").json()
    assert sorted(got["ids"]) == sorted(ids)
    r = run(teacher, "fruit", got["ids"]).json()
    assert r["counts"] == {"sample": 6, "live": 10, "final": 8}
    assert len(split_of(cid)) == 24
