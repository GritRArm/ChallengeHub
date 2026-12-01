"""Precomputed leaderboard snapshot (docs/architecture.md "Board snapshot JSON", §6b, W-xx, B-xx, T-14).

build(cid) computes the full (teacher) board once per eval / rescore / settings change and stores it in
board_snapshots; view(snapshot, viewer) filters it per viewer at request time (names mode, hidden rows,
repo paths, test entries). The board is a pure function of the DB (W-17).
"""
from __future__ import annotations

import logging

from . import challenges, clock, db, entrants
from .scoring import similarity, window

log = logging.getLogger("chub.board")
COLUMNS = 30
PILLAR_LABELS = {"map50": "mAP", "map50_95": "mAP50-95", "fp": "FP", "precision": "P", "recall": "R", "f1": "F1"}


def _results_by_entrant(cid: int) -> tuple[list[dict], dict[int, list[dict]]]:
    evs = [dict(r) for r in db.all("SELECT * FROM evals WHERE challenge_id=? AND kind='live' AND state NOT IN "
                                   "('deleted','superseded','cancelled') ORDER BY number", (cid,))]
    rows = db.all("SELECT r.*, s.raw, s.after, s.pillars, c.content_hash, c.model_hash FROM eval_results r "
                  "JOIN evals e ON e.id=r.eval_id LEFT JOIN eval_scores s ON s.result_id=r.id AND s.current=1 "
                  "LEFT JOIN commits c ON c.id=r.commit_id WHERE e.challenge_id=? AND e.kind='live' AND e.state NOT IN "
                  "('deleted','superseded','cancelled') ORDER BY e.number", (cid,))
    by: dict[int, list[dict]] = {}
    for r in rows:
        by.setdefault(r["entrant_id"], []).append(dict(r))
    return evs, by


def _latency_dots(results: list[dict], ev_number: dict[int, int]) -> dict[int, str]:
    """T-14 per eval: pass | 1 | 2 | 3 | bad_output | not_measured, walking each content hash in eval order."""
    dots, count, content = {}, 0, None
    for r in results:
        n = ev_number[r["eval_id"]]
        if r["content_hash"] != content:
            content, count = r["content_hash"], 0
        if r["state"] == "grey" or r["latency_state"] in (None, "not_measured"):
            if r["state"] == "own_fail" and r["category"] == "bad_output":
                dots[n] = "bad_output"
                count = 0
            else:
                dots[n] = "not_measured"
            continue
        if r["state"] == "own_fail" and r["category"] == "bad_output":
            dots[n] = "bad_output"
            count = 0
            continue
        if r["latency_state"] == "fail":
            count = min(count + 1, 3)
            dots[n] = str(count)
        elif r["state"] == "own_fail":
            count = 0
            dots[n] = "not_measured"
        else:
            if count < 3:
                count = 0
            dots[n] = "pass" if count < 3 else "3"
    return dots


def _predictions_agree(ch: dict, a_id: int, b_id: int, last_n: int = 3) -> bool:
    """B-02 confirmation: a score-based "same model" verdict must also show nearly identical boxes on the same
    images (mean matched IoU ≥ 0.95 and ≥ 95 % of boxes matched) in their most recent common evals. Two honest
    models with similar skill can score within the threshold for many evals; their boxes still differ."""
    from . import evals as evals_mod
    rows = db.all("SELECT a.eval_id, a.preds_blob AS pa, b.preds_blob AS pb FROM eval_results a JOIN eval_results b "
                  "ON a.eval_id=b.eval_id JOIN evals e ON e.id=a.eval_id WHERE a.entrant_id=? AND b.entrant_id=? AND "
                  "a.state='ok' AND b.state='ok' AND e.kind='live' AND e.state IN ('done','partial') "
                  "ORDER BY e.number DESC LIMIT ?", (a_id, b_id, last_n))
    if not rows:
        return False
    for r in rows:
        ev = db.one("SELECT * FROM evals WHERE id=?", (r["eval_id"],))
        gts = evals_mod.gt_images(ch, db.loads(ev["images"], []), db.loads(ev["label_versions"], {}))
        pa, _, _ = evals_mod._parse_all(ch, gts, evals_mod.get_json(r["pa"]) or {})
        pb, _, _ = evals_mod._parse_all(ch, gts, evals_mod.get_json(r["pb"]) or {})
        ag = similarity.prediction_agreement(pa, pb)
        if ag.get("mean_iou", 0) < 0.95 or ag.get("matched_fraction", 0) < 0.95:
            return False
    return True


def _first_seen(e: dict, model_hash: str | None) -> int | None:
    """B-08/B-10: earliest first-seen sequence of this model hash in this entrant's repo (any time)."""
    if not model_hash:
        return None
    if e["repo_id"]:
        seq = db.scalar("SELECT min(seq) FROM model_first_seen WHERE model_hash=? AND repo_id=?",
                        (model_hash, e["repo_id"]))
        if seq is not None:
            return seq
    return db.scalar("SELECT min(id) FROM commits WHERE entrant_id=? AND model_hash=?", (e["id"], model_hash))


def build(cid: int) -> dict:
    ch = challenges.get(cid)
    s = challenges.settings_of(ch)
    evs, by = _results_by_entrant(cid)
    ev_number = {e["id"]: e["number"] for e in evs}
    cols = list(reversed(evs))[:COLUMNS]
    col_numbers = {e["number"] for e in cols}
    # top score per eval (W-13: ties all gold; grey excluded)
    top: dict[int, float] = {}
    for rs in by.values():
        for r in rs:
            if r["state"] == "ok" and r["after"] is not None:
                n = ev_number[r["eval_id"]]
                top[n] = max(top.get(n, float("-inf")), r["after"])
    ent_rows = [dict(r) for r in db.all("SELECT * FROM entrants WHERE challenge_id=? AND status<>'withdrawn' "
                                        "ORDER BY id", (cid,))]
    rows, tie_ents, baselines = [], [], []
    now = clock.ts()
    for e in ent_rows:
        rs = by.get(e["id"], [])
        active = db.one("SELECT * FROM commits WHERE entrant_id=? AND state IN ('active','final') ORDER BY id DESC "
                        "LIMIT 1", (e["id"],))
        points = []
        for r in rs:
            if r["excluded"]:
                continue
            grey = r["state"] == "grey"
            after = r["after"] if r["after"] is not None else (0.0 if r["state"] == "own_fail" else None)
            ev = next(x for x in evs if x["id"] == r["eval_id"])
            points.append(window.Point(key=ev["number"], t=clock.to_ts(ev["created_at"]), after=after, grey=grey))
        wr = window.compute(points, k=s["window_k"], min_evals=s["min_evals"], drop_zeros=s["drop_zeros"],
                            warmup_zeros=s["warmup_zeros"],
                            mode="hours" if s["window_mode"] == "last_hours" else "last_k",
                            hours=s["window_hours"], now=now)
        dots = _latency_dots(rs, ev_number)
        cards = {}
        for r in rs:
            n = ev_number[r["eval_id"]]
            if n not in col_numbers:
                continue
            outcome = {"queued": "queued", "running": "running"}.get(r["state"], r["state"])
            pillars = db.loads(r["pillars"], {}) if r["pillars"] else {}
            cards[str(n)] = {
                "raw": r["raw"], "after": r["after"],
                "pillars": {PILLAR_LABELS.get(k, k): round(v, 2) for k, v in pillars.items() if k in s["weights"]},
                "outcome": outcome, "top": bool(r["state"] == "ok" and r["after"] is not None and top.get(n) is not None
                                                and abs(r["after"] - top[n]) < 1e-9),
                "latency": dots.get(n, "not_measured"), "reason": r["category"] if r["state"] != "ok" else None,
                # R-08: where an own-fault run stopped (1-based), so the card can say "Crashed at image 3"
                "at": r["failed_index"] + 1 if r["state"] == "own_fail" and r["failed_index"] is not None else None,
                "result_id": r["id"]}
        streak = db.one("SELECT * FROM streaks WHERE entrant_id=? AND content_hash=?",
                        (e["id"], active["content_hash"])) if active and active["content_hash"] else None
        chips = []
        if streak and streak["settled"]:
            chips.append({"kind": "excluded_latency"})
        if e["status"] in ("banned", "test", "frozen"):
            chips.append({"kind": e["status"]})
        official = wr.official
        if streak and streak["settled"]:
            official = None                                                       # W-12
        if e["status"] in ("banned", "test", "frozen") or e["kind"] == "baseline":
            official = None
        commit_evals, prev = [], None                                              # chart: dotted commit lines
        for r in rs:
            if r["content_hash"] != prev:
                commit_evals.append(ev_number[r["eval_id"]])
                prev = r["content_hash"]
        row = {"entrant_id": e["id"], "kind": e["kind"], "status": e["status"], "commit_evals": commit_evals,
               "commit": {"sha7": active["sha"][:7], "at": active["activated_at"] or active["requested_at"]}
               if active else None,
               "model_hash": active["model_hash"] if active else None,
               "evals_counted": wr.counted, "official": official, "provisional": wr.provisional,
               "chips": chips, "cards": cards, "first_seen": _first_seen(e, active["model_hash"] if active else None)}
        rows.append(row)
        scores = {}
        for r in rs:
            if r["state"] == "ok" and r["after"] is not None and active and r["model_hash"] == active["model_hash"]:
                scores[ev_number[r["eval_id"]]] = r["after"]                      # B-16
        if e["kind"] == "baseline":
            if active:
                baselines.append(similarity.TieEntrant(id=e["id"], model_hash=active["model_hash"], scores=scores))
        elif active and e["status"] == "active":
            tie_ents.append((row, similarity.TieEntrant(id=e["id"], model_hash=active["model_hash"],
                                                        first_seen=row["first_seen"], scores=scores)))
    # tie-break (public mode only, B-15)
    demotions: dict = {}
    if ch["visibility"] == "public" and tie_ents:
        cfg = similarity.TieConfig(threshold=s["tiebreak_threshold"], recent_n=s["tiebreak_recent_n"],
                                   recent_min=s["tiebreak_recent_min"], recent_diffs=s["tiebreak_recent_diffs"],
                                   hist_n=s["tiebreak_hist_n"], hist_min=s["tiebreak_hist_min"],
                                   hist_diffs=s["tiebreak_hist_diffs"], seed=ch["secret"][:16])
        ordered = sorted(tie_ents, key=lambda t: -(t[0]["official"] if t[0]["official"] is not None
                                                   else (t[0]["provisional"] or 0) - 1000))
        overrides = {}
        for o in db.all("SELECT * FROM tiebreak_overrides WHERE challenge_id=?", (cid,)):
            overrides[(o["a_hash"], o["b_hash"])] = similarity.Override(kind=o["decision"])
        try:
            res = similarity.group([t for _, t in ordered], cfg, overrides, baselines)
            hashes = {t.id: t.model_hash for _, t in ordered}
            demotions = {cp: orig for cp, orig in res.demotions.items()
                         if hashes.get(cp) == hashes.get(orig) or _predictions_agree(ch, cp, orig)}
            for row, te in ordered:
                if te.id in res.baseline_chips:
                    row["chips"].append({"kind": "baseline"})
            for g in res.groups:
                if g.teacher_decides:
                    for m in g.members:
                        next(r for r, t in ordered if t.id == m)["chips"].append({"kind": "teacher_decides"})
        except Exception:
            log.exception("tie-break")
    elif tie_ents:
        # B-15: private mode has no tie-break and nobody is demoted, but the teacher gets a note for every pair of
        # entrants that submitted exactly the same model (view() hides this chip from everyone else).
        by_hash: dict = {}
        for row, te in tie_ents:
            if te.model_hash:
                by_hash.setdefault(te.model_hash, []).append(row)
        for same in by_hash.values():
            if len(same) > 1:
                for row in same:
                    row["chips"].append({"kind": "same_hash_note",
                                         "with": [o["entrant_id"] for o in same if o is not row]})
    # ranking (W-07) with copy placement (B-20)
    rank_rows = [window.RankRow(key=r["entrant_id"], official=None if (r["entrant_id"] in demotions and
                                s["copy_placement"] == "exclude") else r["official"],
                                first_seen=r["first_seen"], provisional=r["provisional"]) for r in rows]
    ranked = {x.key: x for x in window.rank(rank_rows)}
    rows.sort(key=lambda r: ranked[r["entrant_id"]].position)
    for r in rows:
        r["rank"] = ranked[r["entrant_id"]].rank
    if demotions:
        by_id = {r["entrant_id"]: r for r in rows}
        for copy_id, orig_id in demotions.items():
            if copy_id in by_id and orig_id in by_id:
                by_id[copy_id]["chips"].append({"kind": "same_as", "entrant_id": orig_id})
        if s["copy_placement"] == "below":
            # move each copy right after its original (and after earlier copies of it), then renumber:
            # copies never share a rank with or rank above their original
            for copy_id, orig_id in sorted(demotions.items(), key=lambda kv: by_id.get(kv[0], {}).get("first_seen") or 0):
                if copy_id not in by_id or orig_id not in by_id or by_id[orig_id]["rank"] is None:
                    continue
                cp = by_id[copy_id]
                rows.remove(cp)
                at = rows.index(by_id[orig_id]) + 1
                while at < len(rows) and rows[at]["entrant_id"] in demotions and demotions[rows[at]["entrant_id"]] == orig_id:
                    at += 1
                rows.insert(at, cp)
            prev_key, rank = None, 0
            for i, r in enumerate(rows):
                if r["rank"] is None:
                    continue
                key = (round(r["official"], 9) if r["official"] is not None else None, r["entrant_id"] in demotions)
                if key != prev_key or r["entrant_id"] in demotions:
                    rank = i + 1
                prev_key = key
                r["rank"] = rank
        for r in rows:                                                   # chip shows the original's final rank
            for c in r["chips"]:
                if c["kind"] == "same_as":
                    c["rank"] = by_id[c["entrant_id"]]["rank"]
    unranked_from = next((i for i, r in enumerate(rows) if r["rank"] is None), len(rows))
    final = _final_ranking(ch, s, rows, demotions)
    from .scheduler import next_eval_at
    nxt = next_eval_at(ch)
    cur = db.one("SELECT * FROM evals WHERE challenge_id=? AND state IN ('created','running') ORDER BY id DESC LIMIT 1",
                 (cid,))
    current = None
    if cur:
        done = db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=? AND state NOT IN ('queued','running')",
                         (cur["id"],), 0)
        total = db.scalar("SELECT count(*) FROM eval_results WHERE eval_id=?", (cur["id"],), 0)
        current = {"number": cur["number"], "kind": cur["kind"], "state": cur["state"], "done": done, "total": total}
    snap = {
        "challenge": {"id": ch["id"], "slug": ch["slug"], "title": ch["title"], "state": ch["state"], "mode": ch["mode"],
                      "visibility": ch["visibility"], "interval_min": s["interval_min"],
                      "next_eval_at": clock.iso(nxt) if nxt else None, "end_at": ch["end_at"],
                      "evals_total": len(evs), "min_evals": s["min_evals"], "window_k": s["window_k"],
                      "current_eval": current, "preset": s["preset"],
                      "pillar_labels": [PILLAR_LABELS.get(k, k) for k in s["weights"]],
                      "names": s["names"], "students_see_others": s["students_see_others"]},
        "columns": [{"number": e["number"], "started_at": e["started_at"] or e["created_at"], "state": e["state"],
                     "n_images": len(db.loads(e["images"], [])), "n_images_target": e["n_target"]} for e in cols],
        "rows": rows,
        "unranked_from": unranked_from,
        "final": final,
        "built_at": clock.iso(),
    }
    with db.tx():
        v = (db.scalar("SELECT version FROM board_snapshots WHERE challenge_id=?", (cid,), 0) or 0) + 1
        db.run("INSERT INTO board_snapshots(challenge_id, version, json, built_at) VALUES(?,?,?,?) ON CONFLICT"
               "(challenge_id) DO UPDATE SET version=excluded.version, json=excluded.json, built_at=excluded.built_at",
               (cid, v, db.dumps(snap), clock.iso()))
    return snap


def _final_ranking(ch: dict, s: dict, rows: list[dict], demotions: dict | None = None) -> dict | None:
    """F-01…F-21: the final eval's ranking. Score = final eval `after` (own fault = 0; no model / grey = none),
    or the blend α·window + (1−α)·final when chosen (no window score → not eligible, F-10).
    Ties: window official score, then a shared rank (F-16).
    Copies (F-17): `demotions` {copy: original} are the copy groups the live evals ended with (public mode; the
    final eval itself never changes them). copy_placement "below": a copy is placed right below its original and
    never shares its rank; "exclude": the copy is left out of the ranking. Entrants the teacher excluded from the
    final (F-08) are listed unranked."""
    ev = db.one("SELECT * FROM evals WHERE challenge_id=? AND kind='final' AND state NOT IN ('superseded','deleted') "
                "ORDER BY id DESC LIMIT 1", (ch["id"],))
    if ev is None:
        return None
    demotions = demotions or {}
    res = {r["entrant_id"]: dict(r) for r in db.all(
        "SELECT r.entrant_id, r.state, r.category, r.excluded, s.after FROM eval_results r LEFT JOIN eval_scores s ON "
        "s.result_id=r.id AND s.current=1 WHERE r.eval_id=?", (ev["id"],))}
    by_row = {r["entrant_id"]: r for r in rows}
    out = []
    for eid, row in by_row.items():
        if row["kind"] == "baseline" or row["status"] in ("banned", "test", "frozen"):
            continue
        r = res.get(eid)
        if r is None:
            out.append({"entrant_id": eid, "final": None, "score": None, "state": "no_model", "category": None})
            continue
        if r["state"] in ("queued", "running") or r["state"] == "grey" or r["excluded"]:
            fin = None
        else:
            fin = r["after"] if r["after"] is not None else 0.0
        score = fin
        if s["final_formula"] == "blend":
            score = None if fin is None or row["official"] is None else \
                s["blend_alpha"] * row["official"] + (1 - s["blend_alpha"]) * fin
        item = {"entrant_id": eid, "final": fin, "score": score, "state": r["state"], "category": r["category"]}
        if r["excluded"]:
            item["excluded"] = r["excluded"]
        if eid in demotions and demotions[eid] in by_row:
            item["same_as"] = demotions[eid]
            if s["copy_placement"] == "exclude":
                item["score"] = None
        out.append(item)

    def win(x):
        return by_row[x["entrant_id"]]["official"] or -1e9
    ranked = sorted([x for x in out if x["score"] is not None], key=lambda x: (-x["score"], -win(x)))
    if s["copy_placement"] == "below":
        ids = {x["entrant_id"]: x for x in ranked}
        for copy_id, orig_id in sorted(demotions.items(), key=lambda kv: by_row.get(kv[0], {}).get("first_seen") or 0):
            if copy_id not in ids or orig_id not in ids:
                continue
            cp = ids[copy_id]
            ranked.remove(cp)
            at = ranked.index(ids[orig_id]) + 1
            while at < len(ranked) and ranked[at].get("same_as") == orig_id:
                at += 1
            ranked.insert(at, cp)
    prev, rank = None, 0
    for i, x in enumerate(ranked):
        copy = "same_as" in x and x["same_as"] in {y["entrant_id"] for y in ranked}
        key = (round(x["score"], 9), round(win(x), 9), copy)
        if key != prev or copy:
            rank = i + 1
        prev = key
        x["rank"] = rank
    unranked = [dict(x, rank=None) for x in out if x["score"] is None]
    return {"eval_number": ev["number"], "state": ev["state"], "formula": s["final_formula"],
            "rows": ranked + unranked}


def on_eval_finished(challenge_id: int, eval_id: int) -> None:
    build(challenge_id)


def get(cid: int, rebuild_if_older_than: float = 30.0) -> dict:
    r = db.one("SELECT * FROM board_snapshots WHERE challenge_id=?", (cid,))
    if r is None or clock.ts() - clock.to_ts(r["built_at"]) > rebuild_if_older_than:
        return build(cid)
    return db.loads(r["json"])


def view(snap: dict, viewer: dict, ch: dict) -> dict:
    """Per-viewer filter (S-05, D-09, E-10, E-11)."""
    role = viewer["role"]
    staff = role in ("teacher", "validator")
    names = snap["challenge"]["names"]
    out = dict(snap)
    out["server_now"] = clock.iso()
    if out.get("final") and role != "teacher" and ch["state"] not in ("finalized", "archived"):
        out["final"] = {"hidden": True}                                          # F-07: nothing before finalize
    rows = []
    # one query for all entrants and one for my groups, instead of two or three queries per row
    ents = {x["id"]: dict(x) for x in db.all("SELECT * FROM entrants WHERE challenge_id=?", (ch["id"],))}
    my_groups = {x[0] for x in db.all("SELECT group_id FROM group_members WHERE user_id=? AND state='active'", (viewer["id"],))}
    for r in snap["rows"]:
        if not staff and r["status"] in ("banned", "test", "frozen"):
            continue
        if r["kind"] == "baseline" and role != "teacher":
            continue
        e = ents.get(r["entrant_id"]) or entrants.get(r["entrant_id"])
        if e is None:
            continue
        r2 = dict(r)
        r2["entrant"] = entrants.display(e, viewer, names)
        mine = e["kind"] == "user" and e["user_id"] == viewer["id"] or e["kind"] == "group" and e["group_id"] in my_groups
        r2["mine"] = bool(mine)
        r2["can_open"] = bool(staff or mine or snap["challenge"]["students_see_others"])
        if role != "teacher":
            r2["chips"] = [c for c in r2["chips"] if c["kind"] != "same_hash_note"]          # B-15: teacher only
        if not staff:
            r2.pop("model_hash", None)
            r2["chips"] = [c for c in r2["chips"] if c["kind"] in ("same_as", "baseline", "excluded_latency")]
            if not r2["can_open"]:
                r2["cards"] = {k: {kk: vv for kk, vv in v.items() if kk != "result_id"} for k, v in r2["cards"].items()}
        rows.append(r2)
    out["rows"] = rows
    out["unranked_from"] = next((i for i, r in enumerate(rows) if r["rank"] is None), len(rows))
    return out
