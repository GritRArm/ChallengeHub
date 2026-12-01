"""Image library API (D-49 ... D-58). Rows are inserted directly (fast); the rules under test are the library's own."""
from __future__ import annotations

import pytest

from hub import audit, db
from hub.gt import store
from tests.api.test_gt import BOX, make_challenge, make_validator, mk_image, pic, teacher, st, validator  # noqa: F401


def folders(c):
    r = c.get("/api/library/folders")
    assert r.status_code == 200, r.text
    return {f["id"]: f for f in r.json()["folders"]}


def images(c, folder="all", **kw):
    q = "&".join(f"{k}={v}" for k, v in kw.items())
    r = c.get(f"/api/library/images?folder={folder}" + (f"&{q}" if q else ""))
    assert r.status_code == 200, r.text
    return r.json()


def ids_of(res):
    return [i["id"] for i in res["images"]]


def new_folder(c, name="Fruit photos"):
    r = c.post("/api/library/folders", {"name": name})
    assert r.status_code == 201, r.text
    return r.json()["folder"]["folder_id"]


# ------------------------------------------------------------------------------------------------ D-49 / D-51
def test_D49_library_hides_retired_rejected_and_purged_images(teacher):
    keep = mk_image(1)
    for n, status in enumerate(("retired", "rejected", "quarantine", "purged"), 2):
        mk_image(n, status=status)
    assert ids_of(images(teacher)) == [keep]


def test_D49_pending_validator_photo_shows_only_in_validator_folder(teacher, validator, st):
    from hub.gt import contrib
    user = db.one("SELECT * FROM users WHERE username='val1'")
    out = contrib.submit(st.blobs, dict(user), pic(5), name="a.jpg", consent=True, batch_id="b1", tmp_dir=st.cfg.path("tmp"))
    iid = out["image_id"] if "image_id" in out else db.scalar("SELECT image_id FROM contributions ORDER BY id DESC")
    assert ids_of(images(teacher)) == []
    assert ids_of(images(teacher, "unsorted")) == []
    v = images(teacher, "validator")
    assert ids_of(v) == [iid]
    assert v["images"][0]["contributor"] == "Val1" and v["images"][0]["contribution_id"]
    f = folders(teacher)
    assert f["validator"]["count"] == 1 and f["validator"]["new"] == 1
    assert f["all"]["count"] == 0
    # accepted: it joins the library
    cid = v["images"][0]["contribution_id"]
    assert teacher.post("/api/gt/inbox/decide", {"ids": [cid], "action": "accept"}).status_code == 200
    assert ids_of(images(teacher)) == [iid] and folders(teacher)["validator"]["count"] == 0


def test_D51_virtual_folders_and_counts(teacher):
    cid = make_challenge("fruit")
    a, b, c, d = (mk_image(i) for i in range(1, 5))
    fid = new_folder(teacher)
    assert teacher.post(f"/api/library/folders/{fid}/add", {"image_ids": [a]}).status_code == 200
    assert teacher.post("/api/library/send", {"image_ids": [b], "slug": "fruit", "split": "live"}).status_code == 200
    assert teacher.post("/api/library/send", {"image_ids": [c], "slug": "fruit", "split": "sample"}).status_code == 200
    f = folders(teacher)
    assert f["all"]["count"] == 4
    assert f["unsorted"]["count"] == 1                                  # only d: a is in a folder, b and c in pools
    assert f["c:fruit"]["count"] == 2 and f["c:fruit"]["challenge_id"] == cid
    assert f["p:fruit:live"]["count"] == 1 and f["p:fruit:sample"]["count"] == 1 and f["p:fruit:final"]["count"] == 0
    assert f["p:fruit:final"]["parent"] == "c:fruit"
    assert f[f"f:{fid}"]["count"] == 1
    assert ids_of(images(teacher, "unsorted")) == [d]
    assert ids_of(images(teacher, "c:fruit")) == [c, b]
    assert ids_of(images(teacher, "p:fruit:live")) == [b]
    assert ids_of(images(teacher, f"f:{fid}")) == [a]
    # the tile knows its pools and folders
    tile = {i["id"]: i for i in images(teacher)["images"]}
    assert tile[b]["pools"] == [{"slug": "fruit", "split": "live"}] and tile[a]["folders"] == [fid]


def test_D51_unknown_folders_are_refused(teacher):
    make_challenge("fruit")
    assert teacher.get("/api/library/images?folder=c:nope").status_code == 404
    assert teacher.get("/api/library/images?folder=f:999").status_code == 404
    assert teacher.get("/api/library/images?folder=p:fruit:weird").status_code == 400
    assert teacher.get("/api/library/images?folder=zzz").status_code == 400
    assert teacher.get("/api/library/images?status=weird").status_code == 400


def test_D51_removed_from_pool_returns_to_unsorted(teacher):
    make_challenge("fruit")
    a = mk_image(1)
    teacher.post("/api/library/send", {"image_ids": [a], "slug": "fruit", "split": "live"})
    assert folders(teacher)["unsorted"]["count"] == 0
    r = teacher.post("/api/library/unsend", {"image_ids": [a], "slug": "fruit", "split": "live"})
    assert r.status_code == 200 and r.json()["removed"] == [a]
    assert folders(teacher)["unsorted"]["count"] == 1


# ------------------------------------------------------------------------------------------------ D-50 / D-52 / D-53
def test_D50_folder_names_are_cleaned_unique_and_audited(teacher):
    fid = new_folder(teacher, "  Kitchen   set ")
    assert folders(teacher)[f"f:{fid}"]["name"] == "Kitchen set"
    assert teacher.post("/api/library/folders", {"name": "kitchen SET"}).status_code == 409
    for bad in ("", "   ", "x" * 61, 5):
        assert teacher.post("/api/library/folders", {"name": bad}).status_code == 400
    other = new_folder(teacher, "Fruit")
    assert teacher.patch(f"/api/library/folders/{other}", {"name": "KITCHEN set"}).json()["error"] == "folder_exists"
    assert teacher.patch(f"/api/library/folders/{other}", {"name": "Fruit photos"}).status_code == 200
    assert teacher.patch(f"/api/library/folders/{fid}", {"name": "kitchen set"}).status_code == 200   # same folder, new case
    acts = [r["action"] for r in db.all("SELECT action FROM audit")]
    assert {"library.folder_create", "library.folder_rename"} <= set(acts)


def test_D50_at_most_200_folders(teacher):
    for n in range(200):
        db.run("INSERT INTO library_folders(name, name_key, created_at) VALUES(?,?, 'x')", (f"f{n}", f"f{n}"))
    assert teacher.post("/api/library/folders", {"name": "one more"}).json()["error"] == "too_many_folders"


def test_D52_deleting_a_folder_keeps_the_images(teacher):
    a, b = mk_image(1), mk_image(2)
    fid = new_folder(teacher)
    teacher.post(f"/api/library/folders/{fid}/add", {"image_ids": [a, b]})
    assert folders(teacher)["unsorted"]["count"] == 0
    r = teacher.delete(f"/api/library/folders/{fid}")
    assert r.status_code == 200 and r.json()["images_kept"] == 2
    f = folders(teacher)
    assert f["unsorted"]["count"] == 2 and f["all"]["count"] == 2 and f"f:{fid}" not in f
    assert db.scalar("SELECT count(*) FROM images WHERE status<>'purged'") == 2
    assert teacher.delete(f"/api/library/folders/{fid}").status_code == 404
    assert "library.folder_delete" in [r["action"] for r in db.all("SELECT action FROM audit")]


def test_D53_add_is_idempotent_and_skips_unusable_ids(teacher):
    a = mk_image(1)
    gone = mk_image(2, status="retired")
    fid = new_folder(teacher)
    r = teacher.post(f"/api/library/folders/{fid}/add", {"image_ids": [a, a, gone, 99999]}).json()
    assert r["added"] == 1 and {s["image_id"]: s["code"] for s in r["skipped"]} == {gone: "not_in_library", 99999: "not_found"}
    r = teacher.post(f"/api/library/folders/{fid}/add", {"image_ids": [a]}).json()
    assert r["added"] == 0 and r["already"] == 1
    assert teacher.post(f"/api/library/folders/{fid}/add", {"image_ids": []}).status_code == 400
    assert teacher.post("/api/library/folders/9999/add", {"image_ids": [a]}).status_code == 404


def test_D53_move_adds_to_target_and_leaves_the_source(teacher):
    a, b = mk_image(1), mk_image(2)
    src, dst = new_folder(teacher, "Src"), new_folder(teacher, "Dst")
    teacher.post(f"/api/library/folders/{src}/add", {"image_ids": [a, b]})
    r = teacher.post("/api/library/move", {"image_ids": [a], "to": dst, "from": src}).json()
    assert r["added"] == 1 and r["removed"] == 1
    assert ids_of(images(teacher, f"f:{src}")) == [b] and ids_of(images(teacher, f"f:{dst}")) == [a]
    # an image can be in many folders: adding without "from" keeps both
    teacher.post("/api/library/move", {"image_ids": [b], "to": dst})
    assert sorted(ids_of(images(teacher, f"f:{dst}"))) == [a, b] and ids_of(images(teacher, f"f:{src}")) == [b]
    teacher.post(f"/api/library/folders/{dst}/remove", {"image_ids": [a]})
    assert ids_of(images(teacher, f"f:{dst}")) == [b]


# ------------------------------------------------------------------------------------------------ D-54
def test_D54_label_status_filter_and_counts(teacher):
    nothing = mk_image(1, boxes=None, status="inbox")
    prelabel = mk_image(2, boxes=None, status="inbox")
    db.run("INSERT INTO labels(image_id, version, boxes, status, author_kind, created_at) VALUES(?,0,'[]','saved','model','x')", (prelabel,))
    saved = mk_image(3, status="labeling", label_status="saved")
    reviewed = mk_image(4)
    frozen = mk_image(5, label_status="frozen")
    # an older reviewed version does not count when the newest one is only saved
    newer = mk_image(6)
    db.run("INSERT INTO labels(image_id, version, boxes, status, author_kind, created_at) VALUES(?,2,'[]','saved','person','x')", (newer,))
    r = images(teacher)
    assert r["counts"] == {"not_labeled": 2, "needs_review": 2, "reviewed": 2, "all": 6}
    assert sorted(ids_of(images(teacher, status="not_labeled"))) == [nothing, prelabel]
    assert sorted(ids_of(images(teacher, status="needs_review"))) == [saved, newer]
    assert sorted(ids_of(images(teacher, status="reviewed"))) == [reviewed, frozen]
    page = images(teacher, status="reviewed", limit=1)
    assert page["total"] == 2 and len(page["images"]) == 1
    tile = {i["id"]: i for i in r["images"]}
    assert tile[reviewed]["n_boxes"] == 1 and tile[nothing]["n_boxes"] == 0 and tile[prelabel]["model_prelabel"] is True


def test_D54_search_by_name_tag_or_id(teacher):
    a, b = mk_image(1), mk_image(2)
    db.run("DROP TRIGGER images_provenance_immutable")                # test-only: set display names
    db.run("UPDATE images SET orig_name='IMG_ABC.jpg' WHERE id=?", (a,))
    db.run("UPDATE images SET orig_name='plain.jpg', tags='[\"kitchen\"]' WHERE id=?", (b,))
    assert ids_of(images(teacher, q="abc")) == [a]
    assert ids_of(images(teacher, q="kitchen")) == [b]
    assert ids_of(images(teacher, q=str(b))) == [b]
    assert ids_of(images(teacher, q="%25")) == []                       # a literal percent sign matches nothing
    assert images(teacher, q="kitchen")["counts"]["all"] == 1


def test_D58_paging_newest_first_and_ids_for_the_sequence(teacher):
    made = [mk_image(i) for i in range(1, 8)]
    p1, p2 = images(teacher, limit=3), images(teacher, limit=3, offset=3)
    assert ids_of(p1) == made[::-1][:3] and ids_of(p2) == made[::-1][3:6] and p1["total"] == 7
    r = teacher.get("/api/library/ids?folder=all&status=reviewed").json()
    assert r["ids"] == made[::-1] and r["total"] == 7


def test_D58_final_view_is_audited_and_routes_are_teacher_only(teacher, validator, st):
    make_challenge("fruit")
    images(teacher, "p:fruit:final")
    assert "gt.final_view" in [r["action"] for r in db.all("SELECT action FROM audit")]
    for url in ("/api/library/folders", "/api/library/images", "/api/library/ids"):
        assert validator.get(url).status_code == 404            # D-47: hidden, not 'forbidden'
    assert validator.post("/api/library/folders", {"name": "x"}).status_code in (403, 404)
    assert validator.post("/api/library/send", {"image_ids": [1], "slug": "f", "split": "live"}).status_code in (403, 404)


# ------------------------------------------------------------------------------------------------ D-55
def test_D55_mark_reviewed_only_where_a_person_version_exists(teacher):
    saved = mk_image(1, status="labeling", label_status="saved")
    nothing = mk_image(2, boxes=None, status="inbox")
    prelabel = mk_image(3, boxes=None, status="inbox")
    db.run("INSERT INTO labels(image_id, version, boxes, status, author_kind, created_at) VALUES(?,0,'[]','saved','model','x')", (prelabel,))
    done = mk_image(4)
    r = teacher.post("/api/library/review", {"image_ids": [saved, nothing, prelabel, done]}).json()
    assert sorted(r["reviewed"]) == sorted([saved, done])
    assert {s["image_id"]: s["code"] for s in r["skipped"]} == {nothing: "no_labels", prelabel: "prelabel_not_reviewable"}
    assert db.one("SELECT status FROM labels WHERE image_id=? AND version=1", (saved,))["status"] == "reviewed"
    assert db.one("SELECT status FROM images WHERE id=?", (saved,))["status"] == "accepted"
    assert images(teacher, status="reviewed")["total"] == 2


def test_D55_mark_reviewed_reports_bad_boxes(teacher):
    bad = mk_image(1, status="labeling", label_status="saved", boxes=[{"k": "apple", "x1": 0.1, "y1": 0.1, "x2": 0.1, "y2": 0.1}])
    r = teacher.post("/api/library/review", {"image_ids": [bad]}).json()
    assert r["reviewed"] == [] and r["skipped"] == [{"image_id": bad, "code": "bad_boxes"}]


# ------------------------------------------------------------------------------------------------ D-56
def test_D56_send_uses_the_pool_guards_all_or_nothing(teacher):
    make_challenge("fruit")
    good = mk_image(1)
    unreviewed = mk_image(2, status="labeling", label_status="saved")
    r = teacher.post("/api/library/send", {"image_ids": [good, unreviewed], "slug": "fruit", "split": "live"})
    assert r.status_code == 409 and r.json()["error"] == "pool_guard"
    assert r.json()["failures"] == [{"image_id": unreviewed, "code": "not_accepted"}]
    assert images(teacher, "p:fruit:live")["total"] == 0                # nothing changed
    r = teacher.post("/api/library/send", {"image_ids": [good], "slug": "fruit", "split": "live"})
    assert r.status_code == 200 and r.json()["assigned"] == [good] and "warnings" in r.json()
    assert teacher.post("/api/library/send", {"image_ids": [good], "slug": "nope", "split": "live"}).status_code in (403, 404)
    assert teacher.post("/api/library/send", {"image_ids": [good], "slug": "fruit", "split": "x"}).status_code == 400


def test_D56_final_rules_still_apply(teacher):
    make_challenge("fruit")
    used, fresh, revealed = mk_image(1), mk_image(2), mk_image(3, revealed=True)
    teacher.post("/api/library/send", {"image_ids": [used], "slug": "fruit", "split": "live"})
    db.run("UPDATE challenge_images SET ever_used=1 WHERE image_id=?", (used,))
    r = teacher.post("/api/library/send", {"image_ids": [used, revealed], "slug": "fruit", "split": "final"})
    assert r.status_code == 409 and {f["code"] for f in r.json()["failures"]} == {"used_or_revealed"}
    assert teacher.post("/api/library/send", {"image_ids": [fresh], "slug": "fruit", "split": "final"}).status_code == 200


def test_D56_final_pool_refused_once_locked(teacher):
    make_challenge("done", state="finalized")
    a = mk_image(1)
    r = teacher.post("/api/library/send", {"image_ids": [a], "slug": "done", "split": "final"})
    assert r.status_code == 409 and r.json()["error"] == "final_locked"
    assert folders(teacher)["p:done:final"]["locked"] is True


def test_D56_cluster_mates_in_another_split_need_a_decision(teacher):
    make_challenge("fruit")
    a = mk_image(1, cluster=100)
    b = mk_image(2, cluster=100)
    teacher.post("/api/library/send", {"image_ids": [a], "slug": "fruit", "split": "live"})
    r = teacher.post("/api/library/send", {"image_ids": [b], "slug": "fruit", "split": "sample"})
    assert r.status_code == 409 and r.json()["failures"][0]["code"] == "cluster_other_split"
    assert teacher.post("/api/library/send", {"image_ids": [b], "slug": "fruit", "split": "sample",
                                              "ack_near_dup": True}).status_code == 200


# ------------------------------------------------------------------------------------------------ D-57
def test_D57_delete_follows_d33_and_one_failure_does_not_block(teacher, st):
    make_challenge("fruit")
    free = mk_image(1)
    used = mk_image(2)
    teacher.post("/api/library/send", {"image_ids": [used], "slug": "fruit", "split": "live"})
    db.run("UPDATE challenge_images SET ever_used=1 WHERE image_id=?", (used,))
    fid = new_folder(teacher)
    teacher.post(f"/api/library/folders/{fid}/add", {"image_ids": [free, used]})
    r = teacher.post("/api/library/delete", {"image_ids": [free, used, 99999], "reason": "bad photos"}).json()
    assert {x["image_id"]: x["result"] for x in r["results"]} == {free: "purged", used: "retired"}
    assert r["purged"] == 1 and r["retired"] == 1 and r["skipped"][0]["code"] == "not_found"
    assert db.one("SELECT status FROM images WHERE id=?", (free,))["status"] == "purged"
    assert db.one("SELECT status FROM images WHERE id=?", (used,))["status"] == "retired"
    assert ids_of(images(teacher)) == []                                 # both are gone from the library
    assert db.scalar("SELECT count(*) FROM library_folder_images WHERE image_id=?", (free,)) == 0


def test_D57_locked_final_image_is_skipped_not_fatal(teacher):
    make_challenge("done", state="finalized")
    locked = mk_image(1)
    db.run("INSERT INTO challenge_images(challenge_id, image_id, split, added_at) VALUES(?,?, 'final', 'x')",
           (db.scalar("SELECT id FROM challenges WHERE slug='done'"), locked))
    free = mk_image(2)
    r = teacher.post("/api/library/delete", {"image_ids": [locked, free]}).json()
    assert [x["image_id"] for x in r["results"]] == [free]
    assert r["skipped"] == [{"image_id": locked, "code": "final_locked"}]


def test_D58_unknown_body_fields_are_refused(teacher):
    a = mk_image(1)
    assert teacher.post("/api/library/review", {"image_ids": [a], "x": 1}).status_code == 400
    assert teacher.post("/api/library/delete", {"ids": [a]}).status_code == 400


def test_D58_listing_and_counts_stay_fast_with_thousands_of_images(teacher):
    import hashlib
    import time
    n = 6000
    with db.tx() as c:
        for i in range(n):
            sha = hashlib.sha256(f"bulk{i}".encode()).hexdigest()
            iid = c.execute("INSERT INTO images(sha, orig_sha, phash, w, h, bytes, source, status, created_at, orig_name)"
                            " VALUES(?,?,?,?,?,?, 'teacher', 'accepted', 'x', ?)", (sha, sha, i, 640, 480, 10, f"bulk{i}.jpg")).lastrowid
            if i % 3:
                c.execute("INSERT INTO labels(image_id, version, boxes, status, author_kind, created_at) VALUES(?,1,'[{}]',?, 'person','x')",
                          (iid, "reviewed" if i % 3 == 1 else "saved"))
    t0 = time.perf_counter()
    r = images(teacher, "unsorted", limit=60)
    ids = teacher.get("/api/library/ids?folder=unsorted&status=reviewed").json()
    f = teacher.get("/api/library/folders").json()["folders"]
    took = time.perf_counter() - t0
    assert r["total"] == n and r["counts"] == {"not_labeled": n // 3, "needs_review": n // 3, "reviewed": n // 3, "all": n}
    assert ids["total"] == n // 3 and len(f) >= 3
    assert took < 3.0, took                                              # a few thousand images: paging, counts and ids in well under a second or two
