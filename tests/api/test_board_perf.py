"""Speed rules for the board and "my evals" (no behaviour change): batch queries give the same answers as the per-row ones,
and the number of database queries does not grow with the number of entrants or evals.
Uses the seeded demo hub (tests/ui/seed_demo.py): 12 entrants, 16 evals."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))
import seed_demo  # noqa: E402

from hub import board, db  # noqa: E402
from hub.api import evals as evals_api  # noqa: E402


@pytest.fixture(scope="module")
def demo():
    with seed_demo.start_demo() as d:
        yield d


def _count_queries(fn):
    c = db.conn()
    seen: list[str] = []
    c.set_trace_callback(seen.append)
    try:
        out = fn()
    finally:
        c.set_trace_callback(None)
    return out, len(seen)


def test_batch_ranks_equal_the_per_eval_ranks(demo):
    ids = [r["id"] for r in db.all("SELECT id FROM evals WHERE kind='live'")]
    assert len(ids) >= 10
    batch = evals_api._ranks_in_evals(ids)
    for i in ids:
        assert batch[i] == evals_api._rank_in_eval(i)
    assert evals_api._ranks_in_evals([]) == {}


def test_my_evals_uses_a_constant_number_of_queries(demo):
    ids = [r["id"] for r in db.all("SELECT id FROM evals WHERE kind='live'")]
    _, n = _count_queries(lambda: evals_api._ranks_in_evals(ids))
    assert n <= 3, n                                                     # was one query per eval
    r = demo.login("minsu").get("/api/challenges/fruit-2026/evals/mine")
    assert r.status_code == 200 and len(r.json()["evals"]) >= 10


def test_board_view_queries_do_not_grow_with_the_number_of_rows(demo):
    cid = db.scalar("SELECT id FROM challenges WHERE slug='fruit-2026'")
    ch = dict(db.one("SELECT * FROM challenges WHERE id=?", (cid,)))
    snap = board.get(cid)
    viewer = dict(db.one("SELECT * FROM users WHERE nickname='Minsu'"))
    out, n = _count_queries(lambda: board.view(snap, viewer, ch))
    rows = len(out["rows"])
    assert rows >= 10
    assert n <= rows * 1.2 + 4, (n, rows)                                # display() still needs its user row; nothing else is per row
    assert sum(1 for r in out["rows"] if r["mine"]) == 1


def test_R08_failed_card_says_which_image(demo):
    """A red card carries the 1-based image where the run stopped, so its hover can say "Crashed at image 3"."""
    cid = db.scalar("SELECT id FROM challenges WHERE slug='fruit-2026'")
    r = db.one("SELECT r.id, r.entrant_id, e.number FROM eval_results r JOIN evals e ON e.id=r.eval_id "
               "WHERE e.challenge_id=? AND e.kind='live' AND r.state='ok' ORDER BY e.number DESC LIMIT 1", (cid,))
    db.run("UPDATE eval_results SET state='own_fail', category='crash', failed_index=2 WHERE id=?", (r["id"],))
    try:
        snap = board.build(cid)
        card = next(row for row in snap["rows"] if row["entrant_id"] == r["entrant_id"])["cards"][str(r["number"])]
        assert card["outcome"] == "own_fail" and card["reason"] == "crash" and card["at"] == 3
        ok = [c for row in snap["rows"] for c in row["cards"].values() if c["outcome"] == "ok"]
        assert ok and all(c["at"] is None for c in ok)
    finally:
        db.run("UPDATE eval_results SET state='ok', category=NULL, failed_index=NULL WHERE id=?", (r["id"],))
        board.build(cid)
