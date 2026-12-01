"""Ground-truth backend through the API and the store: upload, import/export, labels, pools, contributions.

Test names carry the rule ID (docs/edge-cases.md). Pool-rule tests insert image rows directly (fast); the ingest
tests use real uploads."""
from __future__ import annotations

import hashlib
import io
import json
import time
import zipfile

import numpy as np
import pytest
from PIL import Image

from hub import audit, clock, db
from hub.gt import contrib, store, yolo_io
from tests.api.conftest import setup_teacher, signup
from tests.api.test_accounts import approve, login

CLASSES = [{"key": "apple", "name": "Apple"}, {"key": "pear", "name": "Pear"}, {"key": "kiwi", "name": "Kiwi"}]
BOX = {"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.6}
BOX2 = {"k": "pear", "x1": 0.55, "y1": 0.2, "x2": 0.9, "y2": 0.8}


# ------------------------------------------------------------------------------------------------ helpers
def pic(seed: int, w=160, h=120, fmt="JPEG", **kw) -> bytes:
    small = np.random.default_rng(seed).integers(0, 255, (6, 8, 3), dtype="uint8")
    b = io.BytesIO()
    Image.fromarray(small).resize((w, h), Image.Resampling.BICUBIC).save(b, fmt, **kw)
    return b.getvalue()


@pytest.fixture
def teacher(client, cfg):
    setup_teacher(client, cfg)
    return client


@pytest.fixture
def st(app):
    return app.app.state                       # blobs, cfg (the Headers wrapper holds the Starlette app)


@pytest.fixture
def validator(teacher, new_client):
    return make_validator(teacher, new_client, "val1", "Val1")


def make_validator(teacher, new_client, username, nick):
    c = new_client()
    uid = signup(c, username, nick, role="validator").json()["user"]["id"]
    approve(teacher, uid, "validator")
    assert login(c, username).status_code == 200
    c.uid = uid
    return c


def make_challenge(slug="fruit", classes=CLASSES, state="open", end_at=None, settings=None) -> int:
    return db.insert("INSERT INTO challenges(slug, title, classes, state, secret, settings, end_at, created_at)"
                     " VALUES(?,?,?,?,?,?,?,?)", (slug, slug, json.dumps(classes), state, "s3cret", json.dumps(settings or {}),
                                                  end_at, clock.iso()))


def mk_image(seed: int, *, status="accepted", boxes=(BOX,), source="teacher", contributor_id=None, cluster=None,
             phash=None, revealed=False, w=200, h=100, label_status="reviewed") -> int:
    """Insert an image row (and one label version) without normalizing anything."""
    sha = hashlib.sha256(f"img{seed}".encode()).hexdigest()
    ph = phash if phash is not None else int.from_bytes(hashlib.sha256(f"ph{seed}".encode()).digest()[:8], "big") - (1 << 63)
    iid = db.insert("INSERT INTO images(sha, orig_sha, phash, w, h, bytes, source, contributor_id, consent, status, created_at,"
                    " revealed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (sha, sha, ph, w, h, 100, source, contributor_id, 1 if contributor_id else 0, status, clock.iso(),
                     clock.iso() if revealed else None))
    db.run("UPDATE images SET cluster_id=? WHERE id=?", (cluster or iid, iid))
    if boxes is not None:
        db.run("INSERT INTO labels(image_id, version, boxes, status, author_kind, created_at, reviewed_at) VALUES(?,1,?,?, 'person',?,?)",
               (iid, db.dumps(list(boxes)), label_status, clock.iso(), clock.iso()))
    return iid


def delete_image(c, iid, reason=""):
    return c.tc.request("DELETE", f"/api/gt/images/{iid}", json={"reason": reason}, headers={"X-CHUB": "1"})


def upload(c, data: bytes, name="a.jpg", tags=""):
    return c.post(f"/api/gt/images?name={name}&tags={tags}", content=data)


def post_labels(c, iid, boxes, base=None, **kw):
    return c.post(f"/api/gt/images/{iid}/labels", json={"boxes": boxes, "base_version": base, **kw})


def zip_bytes(entries) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in entries:
            zi = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))          # fixed time: the same entries give the same zip sha
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, d)
    return b.getvalue()


def audit_actions() -> list[str]:
    return [r["action"] for r in db.all("SELECT action FROM audit ORDER BY id")]


# ================================================================================================ ingest
def test_D13_exact_duplicate_not_stored_twice(teacher, st):
    a = upload(teacher, pic(1))
    assert a.status_code == 201 and a.json()["created"]
    b = upload(teacher, pic(1), name="again.jpg")
    assert b.status_code == 200 and b.json()["duplicate_of"] == a.json()["image_id"] and not b.json()["created"]
    assert db.scalar("SELECT count(*) FROM images", (), 0) == 1
    row = store.get_image_row(a.json()["image_id"])
    assert set(st.blobs.iter_digests()) == {row["sha"], row["thumb_s"], row["thumb_m"]}      # image + thumbnails, nothing else


def test_D01_garbage_upload_stores_nothing(teacher, st):
    r = upload(teacher, b"not an image" * 20)
    assert r.status_code == 422 and r.json()["error"] == "image_unsupported"
    r = upload(teacher, pic(2)[:300])
    assert r.status_code == 422 and r.json()["error"] == "image_incomplete"
    assert db.scalar("SELECT count(*) FROM images", (), 0) == 0 and not list(st.blobs.iter_digests())


def test_D01_zip_sent_as_image_points_to_import(teacher):
    r = upload(teacher, zip_bytes([("a.txt", b"x")]))
    assert r.status_code == 415 and r.json()["error"] == "use_import"


def test_D14_near_duplicates_cluster_and_stay_in_one_split(teacher):
    a = upload(teacher, pic(3, 320, 240)).json()
    b = upload(teacher, pic(3, 160, 120, quality=60), name="small.jpg").json()      # same picture, resized and recompressed
    c = upload(teacher, pic(4)).json()
    assert b["created"] and [n["image_id"] for n in b["near"]] == [a["image_id"]]
    imgs = {i: teacher.get(f"/api/gt/images/{i}").json()["image"] for i in (a["image_id"], b["image_id"], c["image_id"])}
    assert imgs[a["image_id"]]["cluster_id"] == imgs[b["image_id"]]["cluster_id"] != imgs[c["image_id"]]["cluster_id"]
    assert {"code": "near_duplicate", "of": [a["image_id"]]} in imgs[b["image_id"]]["warnings"]
    cid = make_challenge()
    for i in (a["image_id"], b["image_id"]):
        assert post_labels(teacher, i, [BOX], review=True).status_code == 201
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [a["image_id"]], "split": "live"}).status_code == 200
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [b["image_id"]], "split": "final"})
    assert r.status_code == 409 and r.json()["failures"][0]["code"] == "cluster_other_split"          # D-14, I-12
    assert r.json()["failures"][0]["mates"] == [{"image_id": a["image_id"], "split": "live"}]
    ok_ = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [b["image_id"]], "split": "live"})
    assert ok_.status_code == 200                                                                      # same split: fine


def test_D14_clusters_merge_transitively():
    """a - h1 - h2 are chained by distances of 8; b is far from all: one cluster of three plus a singleton."""
    from hub import images as im
    ids = {}
    with db.tx() as c:
        for name, ph in (("a", 0), ("b", 0xFFFFFFFFFFFF0000), ("h1", 0xFF), ("h2", 0xFFFF)):
            ids[name] = mk_image(len(ids) + 1, phash=im.to_signed(ph))
            store._assign_cluster(c, ids[name], ph)
    cl = {n: db.scalar("SELECT cluster_id FROM images WHERE id=?", (i,)) for n, i in ids.items()}
    assert cl["a"] == cl["h1"] == cl["h2"] != cl["b"]
    assert im.distance(0, 0xFFFF) == 16                                          # a and h2 are only connected through h1
    assert store.cluster_mates(ids["a"]) == [ids["h1"], ids["h2"]]


def test_D31_upload_cap_enforced_while_streaming_and_tmp_cleaned(teacher, monkeypatch, st):
    from hub.api import gt
    monkeypatch.setattr(gt, "IMAGE_CAP", 1000)
    r = upload(teacher, b"\xff\xd8\xff" + b"0" * 5000)
    assert r.status_code == 413 and r.json()["error"] == "too_large"
    r = teacher.post("/api/gt/imports", content=b"PK" * 3000)           # also capped by Content-Length / while streaming
    assert r.status_code in (413, 422)
    monkeypatch.setattr(gt, "ZIP_CAP", 100)
    r = teacher.post("/api/gt/imports", content=b"x" * 5000)
    assert r.status_code == 413
    assert not [f for f in st.cfg.path("tmp").iterdir() if f.name.startswith("up-")]


def test_D31_clean_tmp_removes_old_abandoned_uploads(cfg, fake_clock):
    import os
    d = cfg.path("tmp")
    old, new, other = d / "up-old", d / "up-new", d / "keep.txt"
    for f in (old, new, other):
        f.write_bytes(b"x")
    os.utime(old, (clock.ts() - 7200, clock.ts() - 7200))
    os.utime(new, (clock.ts(), clock.ts()))
    os.utime(other, (clock.ts() - 7200, clock.ts() - 7200))
    assert store.clean_tmp(d) == 1 and not old.exists() and new.exists() and other.exists()


def test_D47_non_teachers_cannot_list_or_read_images(teacher, validator, new_client, st):
    iid = upload(teacher, pic(5)).json()["image_id"]
    row = store.get_image_row(iid)
    for c in (validator,):
        assert c.get("/api/gt/images").status_code == 404
        assert c.get(f"/api/gt/images/{iid}").status_code == 404
        assert c.get(f"/api/gt/blob/{row['sha']}").status_code == 404           # not theirs
        assert c.get(f"/api/gt/blob/{row['thumb_s']}").status_code == 404
    anon = new_client()
    assert anon.get(f"/api/gt/blob/{row['sha']}").status_code == 401
    assert teacher.get(f"/api/gt/images/{iid + 99}").status_code == 404
    full, thumb = teacher.get(f"/api/gt/blob/{row['sha']}"), teacher.get(f"/api/gt/blob/{row['thumb_s']}")
    assert full.headers["content-type"] == "image/jpeg" and thumb.headers["content-type"] == "image/webp"
    assert full.headers["x-content-type-options"] == "nosniff" and full.content == st.blobs.read(row["sha"])
    assert teacher.get("/api/gt/blob/" + "0" * 64).status_code == 404 and teacher.get("/api/gt/blob/..%2f..").status_code == 404


# ================================================================================================ labels
def test_D36_stale_base_returns_409_with_head(teacher):
    iid = mk_image(1, status="inbox", boxes=None)
    v1 = post_labels(teacher, iid, [BOX], None).json()["label"]
    assert v1["version"] == 1
    other = post_labels(teacher, iid, [BOX2], 1)                       # a second teacher saved on top of v1
    assert other.status_code == 201 and other.json()["label"]["version"] == 2
    r = post_labels(teacher, iid, [BOX, BOX2], 1)                      # first teacher still thinks v1 is the head
    assert r.status_code == 409 and r.json()["error"] == "stale_base"
    assert r.json()["head"]["version"] == 2 and r.json()["head"]["boxes"][0]["k"] == "pear"
    assert post_labels(teacher, iid, [BOX], None).status_code == 409   # "no base" is stale too


def test_D37_revert_creates_a_new_version_and_keeps_history(teacher):
    iid = mk_image(1, status="inbox", boxes=None)
    post_labels(teacher, iid, [BOX], None)
    post_labels(teacher, iid, [BOX, BOX2], 1)
    r = teacher.post(f"/api/gt/images/{iid}/revert", json={"to_version": 1, "base_version": 2})
    assert r.status_code == 201 and r.json()["label"]["version"] == 3 and r.json()["label"]["boxes"] == [BOX]
    vs = teacher.get(f"/api/gt/images/{iid}/labels").json()["versions"]
    assert [v["version"] for v in vs] == [1, 2, 3] and vs[2]["note"] == "revert to v1"
    assert "gt.label_revert" in audit_actions()


def test_D42_prelabel_never_counts_as_reviewed_until_a_person_saves(teacher):
    iid = mk_image(1, status="inbox", boxes=None)
    pre = store.save_prelabel(iid, [BOX], challenge_id=make_challenge())
    assert pre["version"] == 0 and pre["author_kind"] == "model"
    assert store.save_prelabel(iid, [BOX2]) is None                    # never overwrites existing labels
    r = teacher.post(f"/api/gt/images/{iid}/review", json={"version": 0})
    assert r.status_code == 409 and r.json()["error"] == "prelabel_not_reviewable"
    assert store.label_versions_for(1, [iid]) == {}
    assert store.get_image_row(iid)["status"] == "inbox"               # a pre-label does not even start labeling
    v1 = post_labels(teacher, iid, [BOX], 0, review=True)
    assert v1.status_code == 201 and store.label_versions_for(1, [iid]) == {iid: 1}
    assert store.get_image_row(iid)["status"] == "accepted"


def test_D43_out_of_bounds_clipped_or_dropped_with_warnings(teacher):
    iid = mk_image(1, status="inbox", boxes=None)
    r = post_labels(teacher, iid, [{"k": "apple", "x1": -0.2, "y1": 0.1, "x2": 0.5, "y2": 0.5},
                                   {"k": "apple", "x1": 1.2, "y1": 0.1, "x2": 1.5, "y2": 0.5},
                                   {"k": "pear", "x1": 0.6, "y1": 0.6, "x2": 0.3, "y2": 0.2}])
    lab = r.json()["label"]
    assert len(lab["boxes"]) == 2 and lab["boxes"][0]["x1"] == 0.0
    assert lab["boxes"][1]["x1"] == 0.3 and lab["boxes"][1]["x2"] == 0.6           # drawn backwards: swapped
    assert {"i": 0, "code": "clipped"} in lab["warnings"] and {"i": 1, "code": "dropped_outside"} in lab["warnings"]


def test_D44_qa_warnings_duplicate_tiny_and_conflicting(teacher):
    iid = mk_image(1, status="inbox", boxes=None, w=200, h=100)
    tiny = {"k": "kiwi", "x1": 0.5, "y1": 0.5, "x2": 0.53, "y2": 0.7}              # 6 px wide
    lab = post_labels(teacher, iid, [BOX, dict(BOX), tiny, dict(BOX, k="pear")]).json()["label"]
    codes = {(w["code"], w["i"]) for w in lab["warnings"]}
    assert ("duplicate_box", 1) in codes and ("tiny_box", 2) in codes and ("conflicting_classes", 3) in codes


def test_I18_bad_boxes_block_review_and_are_repaired_at_freeze(teacher):
    cid = make_challenge()
    iid = mk_image(1, status="inbox", boxes=None, w=200, h=100)
    sliver = {"k": "apple", "x1": 0.5, "y1": 0.5, "x2": 0.505, "y2": 0.9}           # 1 px wide
    assert post_labels(teacher, iid, [BOX, sliver]).status_code == 201
    r = teacher.post(f"/api/gt/images/{iid}/review", json={"version": 1})
    assert r.status_code == 422 and r.json()["error"] == "bad_boxes" and r.json()["indices"] == [1]
    # a legacy/bad version that is already reviewed: freeze clips or drops, never crashes, and says so
    db.run("UPDATE labels SET status='reviewed' WHERE image_id=?", (iid,))
    db.run("UPDATE labels SET boxes=? WHERE image_id=?",
           (db.dumps([BOX, sliver, {"k": "apple", "x1": 0.9, "y1": 0.1, "x2": 1.3, "y2": 0.5}]), iid))
    g = store.eval_gt(cid, [iid], {iid: 1})[iid]
    assert [b[4] for b in g.boxes] == [0, 0] and g.boxes[1][2] == 200.0                # third box clipped to the edge
    assert {w["code"] for w in g.warnings} == {"dropped_at_freeze", "clipped_at_freeze"}
    again = store.eval_gt(cid, [iid], {iid: 1})[iid]
    assert again.boxes == g.boxes                                                      # I-13: same input, same output


def test_D39_latest_reviewed_version_is_used_and_old_evals_keep_theirs(teacher):
    cid = make_challenge()
    iid = mk_image(1, status="inbox", boxes=None)
    post_labels(teacher, iid, [BOX], None, review=True)
    first = store.label_versions_for(cid, [iid])
    assert first == {iid: 1}
    store.freeze_versions(first)                                       # an eval froze v1
    post_labels(teacher, iid, [BOX, BOX2], 1)                          # v2 saved, not yet reviewed
    assert store.label_versions_for(cid, [iid]) == {iid: 1}            # still v1
    teacher.post(f"/api/gt/images/{iid}/review", json={"version": 2})
    assert store.label_versions_for(cid, [iid]) == {iid: 2}
    assert len(store.eval_gt(cid, [iid], first)[iid].boxes) == 1       # the past eval still sees its version
    assert len(store.eval_gt(cid, [iid], {iid: 2})[iid].boxes) == 2
    st_ = {r["version"]: r["status"] for r in db.all("SELECT version, status FROM labels WHERE image_id=?", (iid,))}
    assert st_ == {1: "frozen", 2: "reviewed"}


def test_D45_D46_stable_keys_and_class_map_per_challenge(teacher):
    c1 = make_challenge("a", CLASSES)
    c2 = make_challenge("b", [{"key": "kiwi", "name": "Kiwi"}, {"key": "apple", "name": "Green apple"}])   # other order, other set
    iid = mk_image(1, boxes=[BOX, BOX2])
    g1 = store.eval_gt(c1, [iid], {iid: 1})[iid]
    g2 = store.eval_gt(c2, [iid], {iid: 1})[iid]
    assert [b[4] for b in g1.boxes] == [0, 1]
    assert [b[4] for b in g2.boxes] == [1]                                              # apple moved to index 1; pear is not a class here
    assert g2.warnings == [{"i": 1, "code": "unmapped_class", "key": "pear"}]
    db.run("UPDATE challenges SET classes=? WHERE id=?", (json.dumps([{"key": "apple", "name": "Red apple"}] + CLASSES[1:]), c1))
    assert [b[4] for b in store.eval_gt(c1, [iid], {iid: 1})[iid].boxes] == [0, 1]       # a rename changes nothing
    db.run("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?, 'live', ?)", (c1, iid, clock.iso()))
    assert store.class_usage(c1) == {"apple": 1, "pear": 1}                              # the challenge module blocks deleting these
    r = post_labels(teacher, iid, [dict(BOX, k="grape")], 1, challenge_id=c1)
    assert r.status_code == 400 and r.json()["error"] == "unknown_class"


def test_pixel_boxes_use_stored_image_size(teacher):
    cid = make_challenge()
    iid = mk_image(1, boxes=[{"k": "pear", "x1": 0.25, "y1": 0.5, "x2": 0.75, "y2": 1.0}], w=400, h=300)
    g = store.eval_gt(cid, [iid], {str(iid): 1})[iid]                       # JSON-decoded keys are strings
    assert g.boxes == [(100.0, 150.0, 300.0, 300.0, 1)] and (g.w, g.h) == (400, 300)
    gi = g.as_gt_image("ref1")
    assert gi.boxes[0].cls == 1 and gi.w == 400


def test_I06_unreview_leaves_the_usable_set(teacher):
    cid = make_challenge()
    iid = mk_image(1)
    store.assign_pool(cid, [iid], "live", None)
    assert [u["id"] for u in store.usable_pool(cid, "live")] == [iid]
    r = teacher.post(f"/api/gt/images/{iid}/status", json={"action": "unreview"})
    assert r.status_code == 200 and r.json()["image"]["status"] == "labeling"
    assert store.usable_pool(cid, "live") == []
    assert teacher.post(f"/api/gt/images/{iid}/review", json={"version": 1}).status_code == 200
    assert store.usable_pool(cid, "live") == []                                          # removed from pools when un-reviewed
    assert db.scalar("SELECT removed_at FROM challenge_images WHERE image_id=?", (iid,)) is not None


def test_D40_final_label_fix_after_end_needs_unfreeze(teacher, fake_clock):
    cid = make_challenge(end_at=clock.iso(clock.ts() + 3600))
    iid = mk_image(1)
    store.assign_pool(cid, [iid], "final", None)
    assert post_labels(teacher, iid, [BOX2], 1).status_code == 201                       # before the end: free to edit
    fake_clock.advance(7200)
    login(teacher, "teacher1", "Correct-Horse-9")                                           # the session idled out
    r = post_labels(teacher, iid, [BOX], 2)
    assert r.status_code == 409 and r.json()["error"] == "final_locked"
    r = post_labels(teacher, iid, [BOX], 2, unfreeze_reason="mislabelled kiwi")
    assert r.status_code == 201
    row = db.one("SELECT * FROM audit WHERE action='gt.unfreeze'")
    assert row and row["reason"] == "mislabelled kiwi" and row["challenge_id"] == cid


# ================================================================================================ lifecycle
def test_D33_delete_retires_when_referenced_and_purges_when_not(teacher, st):
    up = upload(teacher, pic(7)).json()["image_id"]
    row = store.get_image_row(up)
    used = mk_image(2)
    cid = make_challenge()
    db.insert("INSERT INTO evals(challenge_id, number, kind, state, images, score_config_version, created_at) VALUES(?,?,?,?,?,?,?)",
              (cid, 1, "live", "done", json.dumps([used]), 1, clock.iso()))
    r = delete_image(teacher, used, "bad")
    assert r.status_code == 200 and r.json()["result"] == "retired"
    assert store.get_image_row(used)["status"] == "retired"
    assert teacher.post(f"/api/gt/images/{used}/status", json={"action": "restore"}).json()["image"]["status"] == "accepted"
    assert delete_image(teacher, up).json()["result"] == "purged"
    assert not st.blobs.has(row["sha"]) and not st.blobs.has(row["thumb_s"])
    assert teacher.get(f"/api/gt/images/{up}").status_code == 404                        # hidden
    again = upload(teacher, pic(7))                                                        # the same file can come back
    assert again.status_code == 201 and again.json()["image_id"] == up and st.blobs.has(row["sha"])
    assert store.get_image_row(up)["status"] == "inbox"
    with pytest.raises(Exception) as e:
        store.purge(st.blobs, used, None)
    assert e.value.code == "still_referenced"


def test_D33_used_pool_rows_also_keep_an_image(teacher, st):
    cid = make_challenge()
    iid = mk_image(1)
    store.assign_pool(cid, [iid], "live", None)
    store.mark_used(cid, [iid])
    assert store.delete_image(st.blobs, iid, None) == "retired"
    assert db.scalar("SELECT removed_at FROM challenge_images WHERE image_id=?", (iid,)) is not None   # not in the pool any more
    assert db.scalar("SELECT ever_used FROM challenge_images WHERE image_id=?", (iid,)) == 1            # but the history stays


def test_lifecycle_guards(teacher):
    iid = mk_image(1, status="inbox", boxes=None)
    for action, code in (("submit_review", "bad_transition"), ("unreview", "bad_transition"), ("restore", "bad_transition")):
        r = teacher.post(f"/api/gt/images/{iid}/status", json={"action": action})
        assert r.status_code == 409 and r.json()["error"] == code
    assert teacher.post(f"/api/gt/images/{iid}/status", json={"action": "reject"}).json()["error"] == "reason_required"
    assert teacher.post(f"/api/gt/images/{iid}/status", json={"action": "nope"}).status_code == 400
    r = teacher.post(f"/api/gt/images/{iid}/status", json={"action": "reject", "reason": "blurry"})
    assert r.json()["image"]["status"] == "rejected"
    assert post_labels(teacher, iid, [BOX], None).json()["error"] == "image_not_editable"
    assert teacher.post(f"/api/gt/images/{iid}/status", json={"action": "reconsider"}).json()["image"]["status"] == "inbox"


# ================================================================================================ pools
def test_I07_used_or_revealed_images_never_go_final_and_final_to_live_is_one_way(teacher):
    cid = make_challenge()
    fresh, used, shown, sample_img, demo = (mk_image(i) for i in range(1, 6))
    store.assign_pool(cid, [used, demo], "live", None)
    store.mark_used(cid, [used])
    store.reveal([shown])
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [fresh, used, shown], "split": "final"})
    assert r.status_code == 409
    assert {f["image_id"]: f["code"] for f in r.json()["failures"]} == {used: "used_or_revealed", shown: "used_or_revealed"}
    assert db.scalar("SELECT count(*) FROM challenge_images WHERE split='final'", (), 0) == 0                 # all-or-nothing
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [fresh, demo], "split": "final"}).status_code == 200
    # final -> live is allowed ...
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [demo], "split": "live"}).status_code == 200
    # ... and one-way
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [demo], "split": "final"})
    assert r.status_code == 409 and r.json()["failures"][0]["code"] == "used_or_revealed"
    # a sample image of an open challenge is public -> revealed -> never final
    teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [sample_img], "split": "sample"})
    assert store.get_image_row(sample_img)["revealed_at"] is not None
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [sample_img], "split": "final"}).status_code == 409


def test_I07_sample_in_a_draft_challenge_is_not_yet_public(teacher):
    cid = make_challenge(state="draft")
    iid = mk_image(1)
    store.assign_pool(cid, [iid], "sample", None)
    assert store.get_image_row(iid)["revealed_at"] is None
    assert store.assign_pool(cid, [iid], "final", None)["assigned"] == [iid]          # not public: may still go final
    store.assign_pool(cid, [iid], "sample", None)
    store.publish_sample(cid)                                                          # the scheduler calls this at open
    assert store.get_image_row(iid)["revealed_at"] is not None


def test_D34_final_locks_at_the_end_time(teacher, fake_clock):
    cid = make_challenge(end_at=clock.iso(clock.ts() + 3600))
    a, b, c = mk_image(1), mk_image(2), mk_image(3)
    store.assign_pool(cid, [a, b], "final", None)
    fake_clock.advance(3601)
    for url, payload in ((f"/api/gt/pools/{cid}/assign", {"image_ids": [c], "split": "final"}),
                         (f"/api/gt/pools/{cid}/remove", {"image_ids": [a]}),
                         (f"/api/gt/pools/{cid}/assign", {"image_ids": [a], "split": "live"})):
        r = teacher.post(url, json=payload)
        assert r.status_code == 409 and r.json()["error"] in ("final_locked", "pool_guard"), url
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [c], "split": "live"}).status_code == 200
    assert teacher.post(f"/api/gt/images/{a}/status", json={"action": "retire"}).json()["error"] == "final_locked"
    db.run("UPDATE challenges SET end_at=NULL, state='final_running' WHERE id=?", (cid,))       # state also locks
    assert store.final_locked(cid)


def test_V09_validator_images_need_an_audited_override_for_final(teacher):
    cid = make_challenge()
    v = mk_image(1, source="validator", contributor_id=999)
    assert store.assign_pool(cid, [v], "live", None)["assigned"] == [v]
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [v], "split": "final"})
    assert r.status_code == 409 and r.json()["failures"][0]["code"] == "validator_final"
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [mk_image(2, source="validator", contributor_id=999)],
                                                           "split": "final", "override_reason": "teacher checked it"})
    assert r.status_code == 200
    row = db.one("SELECT * FROM audit WHERE action='gt.final_override'")
    assert row["reason"] == "teacher checked it" and row["challenge_id"] == cid


def test_V08_contributor_who_competes_has_images_excluded(teacher, new_client):
    val = make_validator(teacher, new_client, "val2", "Val2")
    cid = make_challenge()
    mine, other = mk_image(1, source="validator", contributor_id=val.uid), mk_image(2)
    assert store.assign_pool(cid, [mine, other], "live", None)["assigned"] == [mine, other]
    assert [u["id"] for u in store.usable_pool(cid, "live")] == [mine, other]
    db.insert("INSERT INTO entrants(challenge_id, kind, user_id, joined_at) VALUES(?, 'user', ?, ?)", (cid, val.uid, clock.iso()))
    assert [u["id"] for u in store.usable_pool(cid, "live")] == [other]                 # excluded automatically, no manual step
    assert {"code": "contributor_conflict", "severity": "warn", "images": [mine]} in store.pool_warnings(cid)
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [mine], "split": "sample"})
    assert r.status_code == 409 and r.json()["failures"][0]["code"] == "contributor_conflict"
    # group members count too
    cid2 = make_challenge("g")
    gid = db.insert("INSERT INTO groups(challenge_id, name, name_skel, status, created_at) VALUES(?,?,?,?,?)",
                    (cid2, "G", "g", "approved", clock.iso()))
    db.insert("INSERT INTO group_members(group_id, challenge_id, user_id, state) VALUES(?,?,?, 'active')", (gid, cid2, val.uid))
    assert store.conflicted(cid2, [mine, other]) == {mine}


def test_pool_assign_requires_accepted_reviewed_images(teacher):
    cid = make_challenge()
    inbox = mk_image(1, status="inbox", boxes=None)
    unreviewed = mk_image(2, status="accepted", label_status="saved")
    r = teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [inbox, unreviewed, 9999], "split": "live"})
    assert r.status_code == 409 and {f["code"] for f in r.json()["failures"]} == {"not_accepted"} and len(r.json()["failures"]) == 3
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [], "split": "live"}).status_code == 400
    assert teacher.post(f"/api/gt/pools/{cid}/assign", json={"image_ids": [1], "split": "nope"}).status_code == 400
    assert teacher.post("/api/gt/pools/999/assign", json={"image_ids": [1], "split": "live"}).status_code == 404


def test_I12_near_duplicate_pairs_across_live_and_final_are_flagged(teacher):
    cid = make_challenge()
    a = mk_image(1, phash=0b1010, cluster=None)
    b = mk_image(2, phash=0b1011, cluster=None)                                     # distance 1, different clusters (as if acked)
    store.assign_pool(cid, [a], "live", None)
    store.assign_pool(cid, [b], "final", None)
    w = {x["code"]: x for x in store.pool_warnings(cid)}
    assert w["near_dup_live_final"]["pairs"] == [[a, b]]
    with db.tx() as c:                                                              # same cluster in two splits (merged later)
        c.execute("UPDATE images SET cluster_id=? WHERE id=?", (a, b))
    assert {x["code"] for x in store.pool_warnings(cid)} >= {"cluster_split"}


def test_I11_picks_never_hold_two_near_duplicates_and_are_deterministic(teacher):
    cid = make_challenge()
    ids = [mk_image(i, boxes=[BOX] if i % 3 else []) for i in range(1, 13)]
    db.run("UPDATE images SET cluster_id=? WHERE id IN (?,?,?)", (ids[0], ids[0], ids[1], ids[2]))         # three near-duplicates
    db.run("UPDATE images SET cluster_id=? WHERE id IN (?,?)", (ids[5], ids[5], ids[6]))
    store.assign_pool(cid, ids, "live", None)
    for seed in ("s1", "s2", "s3", "s4"):
        pick = store.pick_for_eval(cid, "live", 8, seed)
        assert len(pick) == 8 and len(set(pick)) == 8
        clusters = [db.scalar("SELECT cluster_id FROM images WHERE id=?", (i,)) for i in pick]
        assert len(set(clusters)) == len(clusters)                                  # I-11
        assert any(p for p in pick if json.loads(db.scalar("SELECT boxes FROM labels WHERE image_id=?", (p,))))   # I-08
        assert pick == store.pick_for_eval(cid, "live", 8, seed)
    assert store.pick_for_eval(cid, "live", 50, "x") and len(store.pick_for_eval(cid, "live", 50, "x")) == 9    # 12 images, 9 clusters
    assert store.pick_for_eval(cid, "live", 8, "s1") != store.pick_for_eval(cid, "live", 8, "s2")               # seeded order differs


def test_I02_least_used_first(teacher):
    cid = make_challenge()
    ids = [mk_image(i) for i in range(1, 7)]
    store.assign_pool(cid, ids, "live", None)
    store.bump_uses(cid, ids[:3])
    assert set(store.pick_for_eval(cid, "live", 3, "x")) == set(ids[3:])


def test_D35_pool_warnings_and_size_rule(teacher):
    cid = make_challenge(settings={"images_per_eval": 20})
    assert [w["code"] for w in store.pool_warnings(cid)][:3] == ["live_below_n", "final_empty", "sample_small"]
    ids = [mk_image(i) for i in range(1, 25)]
    store.assign_pool(cid, ids[:22], "live", None)
    store.assign_pool(cid, ids[22:], "final", None)
    codes = {w["code"]: w for w in store.pool_warnings(cid)}
    assert "live_below_n" not in codes and codes["live_small"]["need"] == 100 and codes["final_small"]["need"] == 150
    assert codes["class_missing_live"]["classes"] == ["pear", "kiwi"]
    s = teacher.get(f"/api/gt/pools/{cid}").json()
    assert s["splits"]["live"]["usable"] == 22 and s["splits"]["final"]["usable"] == 2 and s["per_class"]["apple"]["live"] == 22
    assert store.pool_size_check(20, 20) == {"ok": True, "use": 20, "of": 20, "reason": None}
    assert store.pool_size_check(12, 20)["use"] == 12 and store.pool_size_check(12, 20)["ok"]       # >= max(10, N/2): n/N card
    assert store.pool_size_check(9, 20) == {"ok": False, "use": 0, "of": 20, "reason": "pool_small"}
    assert store.pool_size_check(15, 40)["ok"] is False                                              # N/2 = 20 > 15


def test_A07_final_pool_views_and_exports_are_audited(teacher):
    cid = make_challenge()
    store.assign_pool(cid, [mk_image(1)], "final", None)
    teacher.get(f"/api/gt/images?challenge_id={cid}&split=final")
    teacher.get(f"/api/gt/images?challenge_id={cid}&split=live")
    assert audit_actions().count("gt.final_view") == 1


# ================================================================================================ import / export
def real_zip(extra=(), with_yaml=True, labels=True):
    rows = [("train/images/a.jpg", pic(11)), ("train/images/b.jpg", pic(12)), ("val/images/c.png", pic(13, fmt="PNG")),
            ("val/images/d.jpg", pic(14))]
    lab = {"train/labels/a.txt": b"0 0.3 0.4 0.2 0.2\r\n1 0.7 0.6 0.2 0.3\r\n",
           "train/labels/b.txt": b"",                                                            # negative
           "val/labels/c.txt": b"0 0.5 0.5 0.2 0.2\n5 0.5 0.5 0.2 0.2\n0 0.1 0.1 0.2 0.2 0.99\n"}   # bad class 5 + conf column
    out = rows + ([(k, v) for k, v in lab.items()] if labels else [])                            # d.jpg has no label file
    if with_yaml:
        out.append(("data.yaml", b"names:\n  0: apple\n  1: PEAR\n"))
    return zip_bytes(out + list(extra))


def test_D29_D22_D23_D30_import_two_phases(teacher, st):
    cid = make_challenge()
    r = teacher.post(f"/api/gt/imports?name=fruit.zip&challenge_id={cid}", content=real_zip())
    assert r.status_code == 201
    imp = r.json()["import"]
    rep = imp["report"]
    assert rep["classes"]["proposal"] == {"0": "apple", "1": "pear"}
    assert rep["images"]["paired"] == 3 and rep["images"]["unlabeled"] == 1 and rep["tags"] == {"train": 2, "val": 2}
    assert db.scalar("SELECT count(*) FROM images", (), 0) == 0                                  # phase 1 stores nothing
    done = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"wait": True}).json()["import"]
    assert done["status"] == "done" and done["result"]["ingested"] == 4 and done["result"]["labeled"] == 3
    assert done["result"]["negatives"] == 1 and done["result"]["unlabeled"] == 1
    assert [n["lines"] for n in done["result"]["needs_review"]] == [[{"line": 2, "code": "bad_class"}]]
    imgs = {i["orig_name"]: i for i in teacher.get("/api/gt/images").json()["images"]}
    assert imgs["a.jpg"]["status"] == "review" and imgs["a.jpg"]["n_boxes"] == 2 and "train" in imgs["a.jpg"]["tags"]
    assert imgs["b.jpg"]["status"] == "review" and imgs["b.jpg"]["has_labels"] and imgs["b.jpg"]["n_boxes"] == 0      # D-22 negative
    assert imgs["d.jpg"]["status"] == "inbox" and not imgs["d.jpg"]["has_labels"]                                    # D-22 unlabeled
    assert imgs["c.png"]["status"] == "labeling" and any(w["code"] == "needs_review" for w in imgs["c.png"]["warnings"])  # D-23
    lab = teacher.get(f"/api/gt/images/{imgs['a.jpg']['id']}/labels").json()["head"]
    assert lab["author_kind"] == "import" and lab["status"] == "saved" and lab["boxes"][1]["k"] == "pear"
    assert lab["boxes"][0] == {"k": "apple", "x1": 0.2, "y1": 0.3, "x2": 0.4, "y2": 0.5}
    # idempotent by zip sha: the same zip again changes nothing
    again = teacher.post(f"/api/gt/imports?name=fruit.zip&challenge_id={cid}", content=real_zip()).json()["import"]
    assert again["id"] == imp["id"] and again["status"] == "done"
    assert db.scalar("SELECT count(*) FROM images", (), 0) == 4
    assert teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"wait": True}).json()["import"]["status"] == "done"
    assert db.scalar("SELECT count(*) FROM labels", (), 0) == 3
    assert "gt.import_commit" in audit_actions()


def test_D30_restart_mid_import_skips_ingested_images(teacher, st, cfg):
    cid = make_challenge()
    data = real_zip()
    sha = hashlib.sha256(data).hexdigest()
    p = cfg.path("tmp") / "up-x"
    p.write_bytes(data)
    imp = yolo_io.start_import(cfg, p, sha, name="x.zip", challenge_id=cid, actor=None)
    with pytest.raises(RuntimeError):
        yolo_io.commit(imp["id"], None, cfg=cfg, blobs=st.blobs, actor=None, fail_after=2)
    assert yolo_io.get_import(imp["id"])["status"] == "failed" and db.scalar("SELECT count(*) FROM images", (), 0) == 2
    res = yolo_io.commit(imp["id"], None, cfg=cfg, blobs=st.blobs, actor=None)
    assert res["status"] == "done" and db.scalar("SELECT count(*) FROM images", (), 0) == 4
    assert db.scalar("SELECT count(*) FROM labels", (), 0) == 3                            # no label doubled
    assert res["result"]["duplicates"] == 2 and res["result"]["ingested"] == 2
    assert not (cfg.path("tmp") / "imports" / f"{sha}.zip").exists()                       # temp zip cleaned
    # a crash between the image and its labels is healed by the next run
    iid = db.scalar("SELECT id FROM images WHERE orig_name='a.jpg'")
    db.run("DELETE FROM labels WHERE image_id=?", (iid,))
    db.run("UPDATE images SET status='inbox' WHERE id=?", (iid,))
    db.run("UPDATE gt_imports SET status='ready', zip_path=? WHERE id=?", (str(p), imp["id"]))
    p.write_bytes(data)
    yolo_io.commit(imp["id"], None, cfg=cfg, blobs=st.blobs, actor=None)
    assert db.scalar("SELECT count(*) FROM labels WHERE image_id=?", (iid,)) == 1


def test_D17_bomb_zip_stops_and_commits_nothing(teacher):
    bomb = zip_bytes([("images/a.jpg", pic(1)), ("labels/a.txt", b"0" * (8 << 20))])
    r = teacher.post("/api/gt/imports", content=bomb)
    assert r.status_code == 422 and r.json()["error"] == "zip_bomb"
    assert db.scalar("SELECT count(*) FROM images", (), 0) == 0
    assert db.one("SELECT status, error FROM gt_imports")["status"] == "refused"
    assert not list((teacher.tc.app.app.state.cfg.path("tmp") / "imports").glob("*.zip"))


def test_D29_mapping_screen_rules(teacher, st):
    cid = make_challenge()
    z = real_zip(with_yaml=False)
    imp = teacher.post(f"/api/gt/imports?challenge_id={cid}", content=z).json()["import"]
    assert imp["report"]["classes"]["needs_mapping"] and imp["report"]["classes"]["names"] is None
    r = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"wait": True})
    assert r.status_code == 409 and r.json()["error"] == "mapping_required"                # no yaml: teacher supplies the order
    r = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"mapping": {"0": "apple"}, "wait": True})
    assert r.status_code == 409 and r.json()["error"] == "mapping_incomplete" and 1 in r.json()["missing"]
    r = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"mapping": {"0": "grape", "1": "pear", "5": None}, "wait": True})
    assert r.status_code == 400 and r.json()["error"] == "bad_mapping"
    r = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"mapping": ["kiwi", None, None, None, None, "pear"], "wait": True})
    assert r.status_code == 200
    ok_ = {i["orig_name"]: i for i in teacher.get("/api/gt/images").json()["images"]}
    head = teacher.get(f"/api/gt/images/{ok_['a.jpg']['id']}/labels").json()["head"]
    assert [b["k"] for b in head["boxes"]] == ["kiwi"]                                      # class 1 mapped to "ignore"
    assert any(w["code"] == "ignored_class_boxes" and w["n"] == 1 for w in head["warnings"])


def test_D29_name_mismatch_needs_teacher_mapping_with_yaml(teacher):
    cid = make_challenge()
    z = zip_bytes([("data.yaml", b"names: [apple, banana]\n"), ("images/a.jpg", pic(1)), ("labels/a.txt", b"1 .5 .5 .2 .2\n")])
    imp = teacher.post(f"/api/gt/imports?challenge_id={cid}", content=z).json()["import"]
    assert imp["report"]["classes"]["proposal"] == {"0": "apple", "1": None} and imp["report"]["classes"]["unmatched_names"] == ["banana"]
    assert teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"wait": True}).json()["error"] == "mapping_required"
    r = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"mapping": {"0": "apple", "1": "kiwi"}})
    assert r.status_code == 202
    for _ in range(100):
        if teacher.get(f"/api/gt/imports/{imp['id']}").json()["import"]["status"] == "done":
            break
        time.sleep(0.1)
    assert teacher.get(f"/api/gt/imports/{imp['id']}").json()["import"]["result"]["labeled"] == 1


def test_D10_exif_imported_images_listed_and_flip_option(teacher):
    base = Image.new("RGB", (120, 80), (0, 0, 255))
    base.paste((255, 0, 0), (0, 0, 60, 40))
    raw = base.transpose(Image.Transpose.ROTATE_90)                                         # raw is 80x120, EXIF 8 says "rotate it back"
    ex = Image.Exif()
    ex[0x0112] = 8
    b = io.BytesIO()
    raw.save(b, "JPEG", exif=ex.tobytes())
    cid = make_challenge()
    z = zip_bytes([("data.yaml", b"names: [apple]\n"), ("images/r.jpg", b.getvalue()), ("labels/r.txt", b"0 0.25 0.25 0.5 0.5\n")])
    imp = teacher.post(f"/api/gt/imports?challenge_id={cid}", content=z).json()["import"]
    res = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"wait": True}).json()["import"]["result"]
    assert res["exif_oriented"][0]["orientation"] == 8 and res["exif_oriented"][0]["name"] == "images/r.jpg"
    iid = res["exif_oriented"][0]["image_id"]
    img = teacher.get(f"/api/gt/images/{iid}").json()["image"]
    assert (img["w"], img["h"]) == (120, 80) and {"code": "exif_transposed", "orientation": 8} in img["warnings"]
    head = teacher.get(f"/api/gt/images/{iid}/labels").json()["head"]
    # the labels are assumed to fit the transposed image; "flip" applies the EXIF transform to them instead
    r = teacher.post(f"/api/gt/images/{iid}/transform", json={"op": "exif", "base_version": 1})
    assert r.status_code == 201 and r.json()["label"]["version"] == 2 and r.json()["label"]["note"] == "transform exif"
    old, new = head["boxes"][0], r.json()["label"]["boxes"][0]
    assert (new["x1"], new["y1"], new["x2"], new["y2"]) == (old["y1"], 1 - old["x2"], old["y2"], 1 - old["x1"])     # rotate 90 ccw


def test_transform_ops_match_pillow():
    from hub.gt import boxes as bx
    from PIL import Image as I
    base = I.new("RGB", (60, 30), (0, 0, 0))
    base.paste((255, 255, 255), (6, 3, 18, 12))                    # white block, left top
    box = [{"k": "a", "x1": 6 / 60, "y1": 3 / 30, "x2": 18 / 60, "y2": 12 / 30}]
    ops = {"flip_h": I.Transpose.FLIP_LEFT_RIGHT, "flip_v": I.Transpose.FLIP_TOP_BOTTOM, "rot90": I.Transpose.ROTATE_270,
           "rot180": I.Transpose.ROTATE_180, "rot270": I.Transpose.ROTATE_90, "transpose": I.Transpose.TRANSPOSE,
           "transverse": I.Transpose.TRANSVERSE}
    for op, pil in ops.items():
        im = base.transpose(pil)
        bb = im.convert("L").point(lambda v: 255 if v > 128 else 0).getbbox()
        w, h = im.size
        want = (bb[0] / w, bb[1] / h, bb[2] / w, bb[3] / h)
        got = bx.transform(box, op)[0]
        assert (got["x1"], got["y1"], got["x2"], got["y2"]) == pytest.approx(want, abs=1e-6), op


def test_D32_export_streams_yolo_zip_in_class_order_with_version_choice(teacher, st):
    cid = make_challenge()
    a = mk_image(1, boxes=[BOX, BOX2], w=100, h=100)
    b = mk_image(2, boxes=[], w=100, h=100)
    for i in (a, b):
        st.blobs.put_bytes(f"jpeg{i}".encode())
        db.run("UPDATE images SET sha=? WHERE id=?", (hashlib.sha256(f"jpeg{i}".encode()).hexdigest(), i))
    store.assign_pool(cid, [a, b], "live", None)
    db.run("INSERT INTO labels(image_id, version, boxes, status, author_kind, created_at) VALUES(?,2,?, 'saved','person',?)",
           (a, db.dumps([BOX]), clock.iso()))
    r = teacher.get(f"/api/gt/export?challenge_id={cid}&split=live")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = sorted(z.namelist())
    assert names == ["data.yaml", f"images/live/img_{a:06d}.jpg", f"images/live/img_{b:06d}.jpg",
                     f"labels/live/img_{a:06d}.txt", f"labels/live/img_{b:06d}.txt"]
    yml = z.read("data.yaml").decode()
    assert yml.index('0: "Apple"') < yml.index('1: "Pear"') < yml.index('2: "Kiwi"') and "nc: 3" in yml
    assert z.read(f"labels/live/img_{a:06d}.txt").decode() == "0 0.300000 0.350000 0.400000 0.500000\n1 0.725000 0.500000 0.350000 0.600000\n"
    assert z.read(f"labels/live/img_{b:06d}.txt") == b""                                    # negative = empty file
    assert z.read(f"images/live/img_{a:06d}.jpg") == b"jpeg1"
    head = zipfile.ZipFile(io.BytesIO(teacher.get(f"/api/gt/export?challenge_id={cid}&split=live&version=head").content))
    assert head.read(f"labels/live/img_{a:06d}.txt").decode().count("\n") == 1               # v2 (saved, one box)
    v1 = zipfile.ZipFile(io.BytesIO(teacher.get(f"/api/gt/export?challenge_id={cid}&split=live&version=1").content))
    assert v1.read(f"labels/live/img_{a:06d}.txt").decode().count("\n") == 2
    assert teacher.get(f"/api/gt/export?challenge_id={cid}&split=live&version=zzz").status_code == 400
    assert teacher.get(f"/api/gt/export?challenge_id={cid}&split=nope").status_code == 400
    assert teacher.get("/api/gt/export?challenge_id=999&split=live").status_code == 404


def test_D32_export_is_teacher_only_and_final_export_is_audited(teacher, validator, new_client, st):
    cid = make_challenge()
    iid = mk_image(1)
    st.blobs.put_bytes(b"x")
    db.run("UPDATE images SET sha=? WHERE id=?", (hashlib.sha256(b"x").hexdigest(), iid))
    store.assign_pool(cid, [iid], "final", None)
    assert validator.get(f"/api/gt/export?challenge_id={cid}&split=final").status_code == 404
    assert new_client().get(f"/api/gt/export?challenge_id={cid}&split=final").status_code == 401
    assert "gt.export" not in audit_actions()
    assert teacher.get(f"/api/gt/export?challenge_id={cid}&split=final").status_code == 200
    row = db.one("SELECT * FROM audit WHERE action='gt.export'")
    assert json.loads(row["after"])["split"] == "final" and row["challenge_id"] == cid and row["actor_role"] == "teacher"


def test_export_import_roundtrip_by_name(teacher, st, cfg):
    cid = make_challenge()
    iid = upload(teacher, pic(21, 200, 100)).json()["image_id"]
    post_labels(teacher, iid, [BOX, BOX2], None, review=True)
    store.assign_pool(cid, [iid], "live", None)
    z = teacher.get(f"/api/gt/export?challenge_id={cid}&split=live").content
    db.run("DELETE FROM challenge_images")                              # pretend a fresh hub
    db.run("DELETE FROM labels")
    db.run("DELETE FROM images")
    imp = teacher.post(f"/api/gt/imports?challenge_id={cid}", content=z).json()["import"]
    assert imp["report"]["classes"]["proposal"] == {"0": "apple", "1": "pear", "2": "kiwi"}
    assert not imp["report"]["classes"]["needs_mapping"]
    res = teacher.post(f"/api/gt/imports/{imp['id']}/commit", json={"wait": True}).json()["import"]["result"]
    assert res["ingested"] == 1 and res["labeled"] == 1


# ================================================================================================ validator contributions
def contribute(c, data, name="v.jpg", consent=1, note="", challenge_id="", batch=""):
    return c.post(f"/api/gt/contributions?name={name}&consent={consent}&note={note}&challenge_id={challenge_id}&batch={batch}",
                  content=data)


def test_V02_V13_provenance_consent_and_idempotent_retry(validator, teacher):
    assert contribute(validator, pic(31), consent=0).json()["error"] == "consent_required"
    r = contribute(validator, pic(31), name="../../x/photo.jpg", note="from my phone")
    assert r.status_code == 201 and r.json()["state"] == "received" and "image_id" not in r.json()
    r2 = contribute(validator, pic(31), name="photo2.jpg")                        # double click / retry
    assert r2.status_code == 200 and r2.json()["id"] == r.json()["id"] and r2.json()["replayed"]
    row = db.one("SELECT * FROM contributions")
    assert db.scalar("SELECT count(*) FROM contributions", (), 0) == 1 and db.scalar("SELECT count(*) FROM images", (), 0) == 1
    assert row["consent"] == 1 and row["orig_name"] == "photo.jpg" and row["note"] == "from my phone" and row["orig_sha"]
    img = db.one("SELECT * FROM images")
    assert img["source"] == "validator" and img["contributor_id"] == validator.uid and img["status"] == "inbox" and img["consent"] == 1
    for sql in ("UPDATE contributions SET consent=0", "UPDATE contributions SET orig_sha='x'", "UPDATE contributions SET contributor_id=1",
                "UPDATE images SET contributor_id=1", "UPDATE images SET orig_name='x'", "UPDATE images SET source='teacher'"):
        with pytest.raises(Exception, match="immutable"):
            db.run(sql)                                                          # V-02 provenance cannot change


def test_V01_limits_with_reset_time(validator, monkeypatch, fake_clock):
    monkeypatch.setattr(contrib, "PER_DAY", 3)
    for i in range(3):
        assert contribute(validator, pic(40 + i)).status_code == 201
        fake_clock.advance(60)
    r = contribute(validator, pic(50))
    assert r.status_code == 429 and r.json()["error"] == "rate_limited"
    first = db.scalar("SELECT min(created_at) FROM contributions")
    assert clock.parse(r.json()["reset_at"]) == clock.parse(first) + __import__("datetime").timedelta(days=1)
    assert contribute(validator, pic(40)).status_code == 200                      # a retry of an old file is not a new upload
    fake_clock.advance(86400 - 100)
    login(validator, "val1")                                                       # the session idled out
    assert contribute(validator, pic(50)).status_code == 201                      # the oldest dropped out of the window
    monkeypatch.setattr(contrib, "PER_DAY", 100)
    monkeypatch.setattr(contrib, "MAX_PENDING", 5)
    r = contribute(validator, pic(51))
    assert r.status_code == 201
    r = contribute(validator, pic(52))
    assert r.status_code == 429 and r.json()["error"] == "too_many_pending"
    from hub.api import gt
    monkeypatch.setattr(gt, "IMAGE_CAP", 500)
    assert contribute(validator, pic(53)).status_code == 413                       # 40 MB per file (cap patched down here)


def test_V03_labels_through_the_same_parser_with_errors_reported(validator, teacher):
    cid = make_challenge()
    r = contribute(validator, pic(60), challenge_id=cid).json()
    out = validator.post(f"/api/gt/contributions/{r['id']}/labels", content=b"0 .5 .5 .2 .2\n9 .5 .5 .2 .2\n1 .5 .5 .2 nan\n")
    assert out.status_code == 200 and out.json()["boxes"] == 1
    assert [(e["line"], e["code"]) for e in out.json()["label_errors"]] == [(2, "bad_class"), (3, "non_finite")]
    assert validator.post(f"/api/gt/contributions/{r['id']}/labels", content=b"0 .5 .5 .2 .2").json()["error"] == "labels_exist"
    inbox = teacher.get("/api/gt/inbox").json()["items"]
    assert inbox[0]["has_labels"] and len(inbox[0]["label_errors"]) == 2
    iid = inbox[0]["image_id"]
    head = teacher.get(f"/api/gt/images/{iid}/labels").json()["head"]
    assert head["author_kind"] == "import" and head["status"] == "saved" and head["boxes"][0]["k"] == "apple"
    other = contribute(validator, pic(61)).json()                                    # no challenge suggested -> no class list
    assert validator.post(f"/api/gt/contributions/{other['id']}/labels", content=b"0 .5 .5 .2 .2").json()["error"] == "labels_need_challenge"


def test_V10_a_challenge_the_validator_cannot_see_goes_to_the_global_inbox(validator, teacher):
    hidden = make_challenge("secret", state="draft")
    r = contribute(validator, pic(62), challenge_id=hidden)
    assert r.status_code == 201
    assert db.scalar("SELECT suggested_challenge_id FROM contributions") is None
    assert len(teacher.get("/api/gt/inbox").json()["items"]) == 1


def test_V04_V12_accept_reject_edit_and_notifications(validator, teacher):
    cid = make_challenge()
    batch = "b1"
    ids = [contribute(validator, pic(70 + i), batch=batch, challenge_id=cid).json()["id"] for i in range(3)]
    assert db.scalar("SELECT count(*) FROM notifications WHERE kind='gt_inbox_new'", (), 0) == 1          # coalesced for the hour
    assert json.loads(db.scalar("SELECT payload FROM notifications WHERE kind='gt_inbox_new'"))["n_new"] == 3
    assert teacher.post("/api/gt/inbox/decide", json={"ids": ids[:1], "action": "reject"}).json()["error"] == "reason_required"
    assert teacher.post("/api/gt/inbox/decide", json={"ids": ids[:1], "action": "reject", "reason": "too dark"}).json()["done"] == ids[:1]
    assert teacher.post("/api/gt/inbox/decide", json={"ids": ids[1:], "action": "accept"}).json()["done"] == ids[1:]
    assert teacher.post("/api/gt/inbox/decide", json={"ids": ids[1:], "action": "accept"}).json()["skipped"] == ids[1:]   # already decided
    mine = {m["id"]: m for m in validator.get("/api/gt/contributions").json()["items"]}
    assert mine[ids[0]]["state"] == "rejected" and mine[ids[0]]["reason"] == "too dark"
    assert mine[ids[1]]["state"] == "accepted" and "reason" not in mine[ids[1]]
    n = db.all("SELECT * FROM notifications WHERE user_id=? AND kind='gt_decision'", (validator.uid,))
    assert len(n) == 1 and json.loads(n[0]["payload"]) == {"batch_id": "b1", "n_accepted": 2, "n_rejected": 1}      # one per batch
    img = {r["id"]: r for r in db.all("SELECT * FROM images")}
    states = sorted(r["status"] for r in img.values())
    assert states == ["labeling", "labeling", "rejected"]
    # a teacher edit creates a new version and keeps the contributor's original
    iid = db.scalar("SELECT image_id FROM contributions WHERE id=?", (ids[1],))
    store.add_import_labels(iid, [BOX], actor=None)
    edit = post_labels(teacher, iid, [BOX, BOX2], 1)
    vs = teacher.get(f"/api/gt/images/{iid}/labels").json()["versions"]
    assert [(v["version"], v["author_kind"]) for v in vs] == [(1, "import"), (2, "person")] and edit.status_code == 201
    assert "gt.contribution_reject" in audit_actions() and "gt.contribution_accept" in audit_actions()


def test_V05_V06_duplicates_are_merged_and_reveal_nothing(teacher, validator):
    iid = upload(teacher, pic(80)).json()["image_id"]
    cid = make_challenge()
    post_labels(teacher, iid, [BOX], None, review=True)
    store.assign_pool(cid, [iid], "final", None)                                         # it sits in the hidden final pool
    r = contribute(validator, pic(80), name="mine.jpg")
    assert r.status_code == 201 and r.json()["state"] == "received" and set(r.json()) == {
        "id", "state", "batch_id", "orig_name", "created_at", "decided_at", "replayed", "label_errors"}
    assert db.scalar("SELECT count(*) FROM images", (), 0) == 1                          # merged, not stored twice
    row = db.one("SELECT * FROM contributions")
    assert row["merged"] == 1 and row["image_id"] == iid
    assert teacher.get("/api/gt/inbox").json()["items"] == []                            # merged ones are not inbox work
    assert [c["id"] for c in teacher.get(f"/api/gt/images/{iid}").json()["image"]["contributions"]] == [row["id"]]
    mine = validator.get("/api/gt/contributions").json()["items"][0]
    assert mine["state"] == "received" and mine["thumb"] is None                         # no thumbnail, no pool, no hint
    assert validator.get(f"/api/gt/pools/{cid}").status_code == 404
    assert validator.get(f"/api/gt/blob/{store.get_image_row(iid)['sha']}").status_code == 404
    assert db.scalar("SELECT count(*) FROM notifications WHERE kind='gt_inbox_new'", (), 0) == 0   # teacher has nothing to do


def test_V06_contributor_sees_own_thumbnail_but_not_after_quarantine(validator, teacher):
    cid = contribute(validator, pic(81)).json()["id"]
    mine = validator.get("/api/gt/contributions").json()["items"][0]
    r = validator.get(f"/api/gt/blob/{mine['thumb']}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    teacher.post("/api/gt/inbox/decide", json={"ids": [cid], "action": "quarantine", "reason": "faces"})
    mine = validator.get("/api/gt/contributions").json()["items"][0]
    assert mine["state"] == "rejected" and "reason" not in mine                             # no hint why
    assert validator.get(f"/api/gt/blob/{r.request.url.path.rsplit('/', 1)[1]}").status_code == 404


def test_V07_demoted_validator_loses_access_at_once_but_accepted_images_stay(validator, teacher, new_client):
    cid = contribute(validator, pic(82)).json()["id"]
    teacher.post("/api/gt/inbox/decide", json={"ids": [cid], "action": "accept"})
    assert validator.get("/api/gt/contributions").status_code == 200
    r = teacher.post(f"/api/users/{validator.uid}/role", json={"role": "student"})
    assert r.status_code == 200
    assert validator.get("/api/gt/contributions").status_code == 404
    assert contribute(validator, pic(83)).status_code == 403
    assert db.one("SELECT status FROM images")["status"] == "labeling" and db.scalar("SELECT contributor_id FROM images") == validator.uid


def test_V11_quarantine_purges_after_thirty_days(validator, teacher, st, fake_clock):
    cid = contribute(validator, pic(84)).json()["id"]
    iid = db.scalar("SELECT image_id FROM contributions")
    row = store.get_image_row(iid)
    teacher.post("/api/gt/inbox/decide", json={"ids": [cid], "action": "quarantine", "reason": "privacy"})
    assert store.get_image_row(iid)["status"] == "quarantine" and db.one("SELECT state FROM contributions")["state"] == "quarantine"
    assert teacher.get(f"/api/gt/blob/{row['sha']}").status_code == 200                       # the teacher can still look
    fake_clock.advance(29 * 86400)
    assert store.purge_expired(st.blobs) == {"purged": [], "kept": []} and st.blobs.has(row["sha"])
    fake_clock.advance(2 * 86400)
    assert store.purge_expired(st.blobs) == {"purged": [iid], "kept": []}
    assert not st.blobs.has(row["sha"]) and store.get_image_row(iid, include_purged=True)["status"] == "purged"
    assert db.scalar("SELECT count(*) FROM labels", (), 0) == 0


def test_V11_quarantine_of_an_image_an_eval_uses_is_kept(teacher, st, fake_clock):
    cid = make_challenge()
    iid = mk_image(1)
    db.insert("INSERT INTO evals(challenge_id, number, kind, state, images, score_config_version, created_at) VALUES(?,?,?,?,?,?,?)",
              (cid, 1, "live", "done", json.dumps([iid]), 1, clock.iso()))
    store.set_status(iid, "quarantine", None)
    fake_clock.advance(40 * 86400)
    assert store.purge_expired(st.blobs) == {"purged": [], "kept": [iid]}


def test_V14_withdraw_only_while_pending(validator, teacher, st):
    a = contribute(validator, pic(90)).json()["id"]
    b = contribute(validator, pic(91)).json()["id"]
    iid_a = db.scalar("SELECT image_id FROM contributions WHERE id=?", (a,))
    sha_a = store.get_image_row(iid_a)["sha"]
    r = validator.post(f"/api/gt/contributions/{a}/withdraw", json={})
    assert r.status_code == 200 and r.json()["state"] == "withdrawn"
    assert not st.blobs.has(sha_a) and store.get_image_row(iid_a, include_purged=True)["status"] == "purged"
    teacher.post("/api/gt/inbox/decide", json={"ids": [b], "action": "accept"})
    r = validator.post(f"/api/gt/contributions/{b}/withdraw", json={})
    assert r.status_code == 409 and r.json()["error"] == "not_pending"
    assert validator.post("/api/gt/contributions/9999/withdraw", json={}).status_code == 404
    again = contribute(validator, pic(90))                                                   # may come back after a withdrawal
    assert again.status_code == 201 and again.json()["id"] == a and again.json()["state"] == "received"
    assert store.get_image_row(iid_a)["status"] == "inbox" and st.blobs.has(sha_a)


def test_V14_other_validators_cannot_touch_my_contribution(validator, teacher, new_client):
    other = make_validator(teacher, new_client, "val9", "Val9")
    cid = contribute(validator, pic(92)).json()["id"]
    assert other.post(f"/api/gt/contributions/{cid}/withdraw", json={}).status_code == 404
    assert other.post(f"/api/gt/contributions/{cid}/labels", content=b"").status_code == 404
    assert other.get("/api/gt/contributions").json()["items"] == []
    assert other.post("/api/gt/inbox/decide", json={"ids": [cid], "action": "accept"}).status_code == 403


def test_students_cannot_use_gt_endpoints(teacher, new_client):
    s = new_client()
    uid = signup(s, "stu", "Stu").json()["user"]["id"]
    approve(teacher, uid)
    login(s, "stu")
    assert s.post("/api/gt/images", content=pic(1)).status_code == 403
    assert s.post("/api/gt/contributions?consent=1", content=pic(1)).status_code == 403
    for url in ("/api/gt/images", "/api/gt/inbox", "/api/gt/contributions", "/api/gt/storage", "/api/gt/imports/1"):
        assert s.get(url).status_code == 404, url
    assert s.post("/api/gt/imports", content=b"PK").status_code == 403


def test_D48_storage_stats(teacher):
    iid = upload(teacher, pic(95)).json()["image_id"]
    s = teacher.get("/api/gt/storage").json()
    assert s["images"] == 1 and s["blob_count"] >= 2 and s["image_bytes"] > 0 and s["disk_total"] > 0
    assert isinstance(s["warning"], bool)
