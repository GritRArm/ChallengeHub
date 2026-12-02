"""Challenges: settings schema, edits with audit diffs, and the lifecycle state machine.

Settings (§6a) live as JSON in challenges.settings; every key has a type, default, limits and the states in
which it may change. Every edit is one audit batch with revertable=1 (A-02, A-03) so the announcement
composer can show "Images per eval: 50 → 30" (H-19…H-21). Optimistic locking via row_version (L-33).

State machine (Appendix B "Challenge"):
  draft → scheduled → open ⇄ paused → ending → final_running → final_review → finalized → archived
  reopen: ending|final_running|final_review → open (final superseded); finalized → final_review (un-finalize)
  back to draft only with zero commits (L-34). Forbidden transitions raise ApiError('bad_transition').
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from typing import Any, Callable

from . import audit, clock, db
from .webutil import ApiError

STATES = ("draft", "scheduled", "open", "paused", "ending", "final_running", "final_review", "finalized", "archived")
LIVE_STATES = ("open", "paused")
RUNNING_STATES = ("scheduled", "open", "paused", "ending", "final_running", "final_review")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


@dataclass(frozen=True)
class Spec:
    default: Any
    typ: type | tuple
    lo: float | None = None
    hi: float | None = None
    choices: tuple | None = None
    frozen_after_open: bool = False          # e.g. I-17 classes, GR-01 mode
    sensitive: bool = False                  # never shown in announcement diffs (H-20)
    check: Callable[[Any], str | None] | None = None


def _hours(v) -> str | None:
    if not isinstance(v, dict):
        return "bad"
    if set(v) - {"enabled", "days", "start", "end"}:
        return "bad"
    days = v.get("days", [])
    if not isinstance(days, list) or any(d not in range(7) for d in days):
        return "bad"
    for k in ("start", "end"):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v.get(k, "00:00"))):
            return "bad"
    return None


def _weights(v) -> str | None:
    if not isinstance(v, dict) or not v:
        return "bad"
    if set(v) - {"map50", "map50_95", "fp", "precision", "recall", "f1"}:
        return "unknown_pillar"
    if any(not isinstance(x, (int, float)) or x < 0 for x in v.values()):
        return "bad"
    if abs(sum(v.values()) - 1.0) > 1e-6:
        return "weights_sum"                                     # M-09
    return None


def _filter(v) -> str | None:
    if not isinstance(v, dict) or set(v) - {"cohorts", "class_ids"}:
        return "bad"
    if not all(isinstance(x, int) for x in v.get("cohorts", []) + v.get("class_ids", [])):
        return "bad"
    return None


SETTINGS: dict[str, Spec] = {
    # period
    "pause_blocks_commits": Spec(True, bool),
    "extend_on_pause": Spec(False, bool),
    # eval cycle
    "interval_min": Spec(15, int, 2, 24 * 60),
    "n_images": Spec(50, int, 1, 2000),
    "eval_hours": Spec({"enabled": False, "days": [0, 1, 2, 3, 4], "start": "08:00", "end": "18:00"}, dict,
                       check=_hours),
    "quick_check": Spec(True, bool),
    # entry
    "group_min": Spec(2, int, 1, 20),
    "group_max": Spec(4, int, 1, 20),
    "group_proposals": Spec(False, bool),
    "allow_leader_repo": Spec(False, bool),
    "join_open": Spec(True, bool),
    "join_filter": Spec({"cohorts": [], "class_ids": []}, dict, check=_filter),
    "group_channel_validators": Spec(True, bool),
    # leaderboard
    "window_mode": Spec("last_k", str, choices=("last_k", "last_hours")),
    "window_k": Spec(30, int, 1, 1000),
    "window_hours": Spec(24, int, 1, 24 * 60),
    "min_evals": Spec(30, int, 1, 1000),
    "drop_zeros": Spec(2, int, 0, 100),
    "warmup_zeros": Spec(0, int, 0, 100),
    "final_formula": Spec("final", str, choices=("final", "blend")),
    "blend_alpha": Spec(0.5, float, 0.0, 1.0),
    "names": Spec("nickname", str, choices=("nickname", "name")),
    "students_see_others": Spec(False, bool),
    # limits
    "commits_per_day": Spec(3, int, 1, 100),
    "cores": Spec(2, int, 1, 64),
    "memory_mb": Spec(4096, int, 512, 65536),
    "latency_ms": Spec(200.0, float, 1, 60000),
    "latency_q": Spec(0.95, float, 0.5, 1.0),
    "load_timeout_s": Spec(60, int, 5, 600),
    "image_timeout_s": Spec(5.0, float, 0.5, 120),
    "max_model_mb": Spec(50, int, 1, 1024),
    "max_boxes": Spec(300, int, 1, 10000),
    # scoring
    "preset": Spec("sn44", str, choices=("sn44", "coco")),
    "weights": Spec({"map50": 0.6, "fp": 0.4}, dict, check=_weights),
    "theta": Spec(40.0, float, 0, 100),          # default = empty-model raw for the default weights (M-06)
    "beta": Spec(1.0, float, 0, 100),
    "floor": Spec(0.0, float, 0, 100),
    "streak_len": Spec(3, int, 1, 3),
    # reveal
    "reveal_live_images": Spec(True, bool),
    "reveal_live_gt": Spec(True, bool),
    "reveal_live_logs": Spec(True, bool),
    "reveal_final_after": Spec(True, bool),
    # integrity (tie-break defaults = SN44, on the 0–100 score scale)
    "tiebreak_threshold": Spec(3.9, float, 0, 100),
    "tiebreak_recent_n": Spec(10, int, 1, 100),
    "tiebreak_recent_min": Spec(8, int, 1, 100),
    "tiebreak_recent_diffs": Spec(2, int, 1, 100),
    "tiebreak_hist_n": Spec(10, int, 1, 100),
    "tiebreak_hist_min": Spec(8, int, 1, 100),
    "tiebreak_hist_diffs": Spec(3, int, 1, 100),
    "copy_placement": Spec("below", str, choices=("below", "exclude")),
}
SCORE_KEYS = {"preset", "weights", "theta", "beta", "floor"}          # change → score_config_version + rescore
WINDOW_KEYS = {"window_mode", "window_k", "window_hours", "min_evals", "drop_zeros", "warmup_zeros",
               "final_formula", "blend_alpha", "tiebreak_threshold", "tiebreak_recent_n", "tiebreak_recent_min",
               "tiebreak_recent_diffs", "tiebreak_hist_n", "tiebreak_hist_min", "tiebreak_hist_diffs",
               "copy_placement", "names", "students_see_others"}
COLUMN_FIELDS = {"title", "spec_md", "classes", "mode", "visibility", "repo_name", "verify_repo", "start_at",
                 "end_at"}


def defaults() -> dict:
    return {k: (v.default.copy() if isinstance(v.default, dict) else v.default) for k, v in SETTINGS.items()}


def settings_of(ch: dict) -> dict:
    s = defaults()
    s.update(db.loads(ch["settings"], {}))
    return s


def get(cid: int) -> dict | None:
    r = db.one("SELECT * FROM challenges WHERE id=?", (cid,))
    return dict(r) if r else None


def by_slug(slug: str) -> dict | None:
    r = db.one("SELECT * FROM challenges WHERE slug=?", (slug,))
    return dict(r) if r else None


def _validate_setting(key: str, value: Any) -> Any:
    spec = SETTINGS.get(key)
    if spec is None:
        raise ApiError("unknown_setting", 400, key=key)
    typ = spec.typ
    if typ is float and isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
    if typ is int and isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, typ) or (typ in (int, float) and isinstance(value, bool)):
        raise ApiError("setting_type", 400, key=key)
    if spec.lo is not None and value < spec.lo or spec.hi is not None and value > spec.hi:
        raise ApiError("setting_range", 400, key=key, lo=spec.lo, hi=spec.hi)
    if spec.choices and value not in spec.choices:
        raise ApiError("setting_choice", 400, key=key, choices=list(spec.choices))
    if spec.check:
        p = spec.check(value)
        if p:
            raise ApiError(f"setting_{p}", 400, key=key)
    return value


def _validate_classes(v: Any) -> list[dict]:
    if not isinstance(v, list) or not 1 <= len(v) <= 100:
        raise ApiError("classes_invalid")
    out, keys = [], set()
    for c in v:
        if isinstance(c, str):
            c = {"key": c, "name": c}
        if not isinstance(c, dict) or not isinstance(c.get("key"), str) or not isinstance(c.get("name"), str):
            raise ApiError("classes_invalid")
        k = c["key"].strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", k) or k in keys:
            raise ApiError("classes_invalid")
        keys.add(k)
        out.append({"key": k, "name": c["name"].strip()[:60] or k})
    return out


def create(actor: dict, *, slug: str, title: str) -> dict:
    slug = (slug or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ApiError("slug_invalid")
    if by_slug(slug):
        raise ApiError("slug_taken", 409)
    title = (title or "").strip()[:80]
    if not title:
        raise ApiError("title_required")
    with db.tx():
        cid = db.insert(
            "INSERT INTO challenges(slug, title, settings, secret, created_by, created_at, repo_name, verify_repo)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (slug, title, db.dumps({}), secrets.token_hex(32), actor["id"], clock.iso(), f"tv-{slug}",
             db.get_setting("verify_repo_default", "tv-verify")))
        db.insert("INSERT INTO channels(challenge_id, kind, name, validators_read, created_at) VALUES(?,?,?,?,?)",
                  (cid, "challenge", slug, 1, clock.iso()))                         # H-23
        audit.log("challenge.create", actor=actor, object_kind="challenge", object_id=cid, challenge_id=cid,
                  after={"slug": slug, "title": title})
    return get(cid)


def duplicate(actor: dict, src: dict, *, slug: str, title: str) -> dict:
    """A new draft with the source's spec, classes, mode, visibility, repo names and settings (GR-01: "duplicate the
    challenge to change the mode"). Not copied: dates, entrants, groups (use groups/copy), pools and evals — a new
    round starts clean and the final-pool guards (I-07, D-34) stay intact."""
    ch = create(actor, slug=slug, title=title or src["title"])
    with db.tx():
        db.run("UPDATE challenges SET spec_md=?, classes=?, mode=?, visibility=?, repo_name=?, verify_repo=?, settings=? "
               "WHERE id=?", (src["spec_md"], src["classes"], src["mode"], src["visibility"], src["repo_name"],
                              src["verify_repo"], src["settings"], ch["id"]))
        audit.log("challenge.duplicate", actor=actor, object_kind="challenge", object_id=ch["id"],
                  challenge_id=ch["id"], after={"from": src["slug"]})
    return get(ch["id"])


def update(actor: dict, cid: int, changes: dict, *, row_version: int, ip: str = "") -> tuple[dict, list[dict]]:
    """Apply column + settings changes atomically. Returns (challenge, diff rows for the composer)."""
    ch = get(cid)
    if ch is None:
        raise ApiError("not_found", 404)
    if ch["row_version"] != row_version:
        raise ApiError("changed_reload", 409, row_version=ch["row_version"])     # L-33
    state = ch["state"]
    if state in ("finalized", "archived"):
        raise ApiError("challenge_closed", 409)
    opened = state != "draft"
    cur_settings = settings_of(ch)
    new_settings = dict(cur_settings)
    cols: dict[str, Any] = {}
    diff: list[dict] = []
    for key, value in changes.items():
        if key in COLUMN_FIELDS:
            cols[key] = _validate_column(ch, key, value, opened)
            before = db.loads(ch[key], []) if key == "classes" else ch[key]
            if cols[key] != before:
                diff.append({"key": key, "before": before, "after": cols[key], "sensitive": False})
        elif key == "settings":
            if not isinstance(value, dict):
                raise ApiError("bad_request")
            for k, v in value.items():
                v = _validate_setting(k, v)
                if SETTINGS[k].frozen_after_open and opened:
                    raise ApiError("frozen_after_open", 409, key=k)
                if v != cur_settings.get(k):
                    new_settings[k] = v
                    diff.append({"key": k, "before": cur_settings.get(k), "after": v,
                                 "sensitive": SETTINGS[k].sensitive})
        else:
            raise ApiError("unknown_fields", 400, fields=[key])
    _cross_checks(ch, cols, new_settings)
    if not diff:
        return ch, []
    batch = audit.new_batch()
    score_changed = any(d["key"] in SCORE_KEYS for d in diff)
    with db.tx():
        sets, args = ["row_version=row_version+1"], []
        for k, v in cols.items():
            sets.append(f"{k}=?")
            args.append(db.dumps(v) if k == "classes" else v)
        stored = {k: v for k, v in new_settings.items() if v != SETTINGS[k].default}
        sets.append("settings=?")
        args.append(db.dumps(stored))
        if score_changed:
            sets.append("score_config_version=score_config_version+1")
        db.run(f"UPDATE challenges SET {', '.join(sets)} WHERE id=? AND row_version=?", (*args, cid, row_version))
        for d in diff:
            audit.log("challenge.setting", actor=actor, ip=ip, object_kind="challenge", object_id=cid,
                      challenge_id=cid, before={d["key"]: d["before"]}, after={d["key"]: d["after"]},
                      batch_id=batch, revertable=not d["sensitive"])
    ch2 = get(cid)
    if opened and any(d["key"] in ("cores", "memory_mb") for d in diff):        # L-20: timings no longer comparable
        db.set_setting("needs_calibration", True)
        audit.log("machine.calibration_needed", actor=actor, ip=ip, object_kind="challenge", object_id=cid,
                  challenge_id=cid, reason="cores or memory changed")
    if "end_at" in cols and cols["end_at"] != ch["end_at"] and state != "draft":
        _channel_hook("on_challenge_extended", cid, ch["end_at"], cols["end_at"])           # H-22 extend
    if score_changed and state != "draft":
        from . import jobs
        jobs.enqueue("rescore_challenge", f"rescore:{cid}:{ch2['score_config_version']}", {"challenge_id": cid},
                     priority=40)                                                    # L-17, L-18
    return ch2, diff


def _validate_column(ch: dict, key: str, value: Any, opened: bool) -> Any:
    if key == "title":
        v = (value or "").strip()[:80]
        if not v:
            raise ApiError("title_required")
        return v
    if key == "spec_md":
        if not isinstance(value, str) or len(value) > 50_000:
            raise ApiError("spec_too_long")
        return value
    if key == "classes":
        if opened:
            raise ApiError("frozen_after_open", 409, key=key)                        # I-17
        return _validate_classes(value)
    if key == "mode":
        if value not in ("individual", "group"):
            raise ApiError("setting_choice", 400, key=key)
        if opened:
            raise ApiError("frozen_after_open", 409, key=key)                        # GR-01
        return value
    if key == "visibility":
        if value not in ("private", "public"):
            raise ApiError("setting_choice", 400, key=key)
        return value                                                                 # L-35 handled by integrity
    if key in ("repo_name", "verify_repo"):
        v = (value or "").strip()
        if not REPO_RE.match(v):
            raise ApiError("repo_name_invalid", 400, key=key)
        return v
    if key == "start_at":
        if ch["state"] not in ("draft",):
            raise ApiError("frozen_after_open", 409, key=key)                        # L-05
        return _iso_or_none(value)
    if key == "end_at":
        v = _iso_or_none(value)
        if v is None:
            raise ApiError("end_required")
        if ch["state"] in ("ending", "final_running", "final_review"):
            raise ApiError("use_reopen", 409)                                        # L-13 via reopen()
        return v
    raise ApiError("unknown_fields", 400, fields=[key])


def _iso_or_none(v: Any) -> str | None:
    if v in (None, ""):
        return None
    try:
        return clock.iso(clock.parse(str(v)))
    except ValueError:
        raise ApiError("time_invalid")


def _cross_checks(ch: dict, cols: dict, s: dict) -> None:
    start = cols.get("start_at", ch["start_at"])
    end = cols.get("end_at", ch["end_at"])
    if start and end and clock.to_ts(end) <= clock.to_ts(start):
        raise ApiError("end_before_start")                                           # L-03
    if "end_at" in cols and ch["state"] in LIVE_STATES and end:
        if clock.to_ts(end) <= clock.ts() + s["interval_min"] * 60:
            raise ApiError("end_too_soon")                                           # L-05, L-12
    if s["min_evals"] > s["window_k"] and s["window_mode"] == "last_k":
        raise ApiError("min_evals_gt_window")                                        # W-02
    if s["group_min"] > s["group_max"]:
        raise ApiError("group_size_invalid")
    if s["preset"] == "coco" and set(s["weights"]) - {"map50_95", "map50", "precision", "recall", "f1", "fp"}:
        raise ApiError("setting_unknown_pillar")
    if s["preset"] == "sn44" and "map50_95" in s["weights"]:
        raise ApiError("setting_unknown_pillar")                                     # mAP50-95 needs the COCO preset
    from .scoring import compose
    try:
        compose.check_theta(s["theta"], s["weights"])                                # M-06 / D18
    except compose.ScoringConfigError:
        raise ApiError("theta_below_empty_model", 400, minimum=round(compose.empty_model_raw(s["weights"]), 4))


# ------------------------------------------------------------------------------------------- state machine
TRANSITIONS = {
    ("draft", "scheduled"), ("draft", "open"), ("scheduled", "open"), ("scheduled", "draft"), ("open", "draft"),
    ("open", "paused"), ("paused", "open"), ("open", "ending"), ("paused", "ending"),
    ("ending", "final_running"), ("final_running", "final_review"), ("final_review", "finalized"),
    ("finalized", "archived"), ("ending", "open"), ("final_running", "open"), ("final_review", "open"),
    ("finalized", "final_review"), ("scheduled", "ending"),
    ("ending", "final_review"),          # F-21: nothing to run in the final (no models, empty pool): straight to review
}


def transition(cid: int, to: str, *, actor: dict | None, reason: str = "", extra: dict | None = None) -> dict:
    """Move a challenge to a new state if allowed; logs state + audit. Raises ApiError('bad_transition')."""
    with db.tx() as c:
        ch = c.execute("SELECT * FROM challenges WHERE id=?", (cid,)).fetchone()
        if ch is None:
            raise ApiError("not_found", 404)
        frm = ch["state"]
        if (frm, to) not in TRANSITIONS:
            raise ApiError("bad_transition", 409, frm=frm, to=to)
        sets, args = ["state=?", "row_version=row_version+1"], [to]
        for k, v in (extra or {}).items():
            sets.append(f"{k}=?")
            args.append(v)
        c.execute(f"UPDATE challenges SET {', '.join(sets)} WHERE id=?", (*args, cid))
        c.execute("INSERT INTO challenge_state_log(challenge_id, from_state, to_state, actor_id, reason, at)"
                  " VALUES(?,?,?,?,?,?)", (cid, frm, to, (actor or {}).get("id"), reason, clock.iso()))
        audit.log(f"challenge.{to}", actor=actor, object_kind="challenge", object_id=cid, challenge_id=cid,
                  before={"state": frm}, after={"state": to, **(extra or {})}, reason=reason)
    _channel_hook("on_challenge_transition", cid, frm, to, reason)                      # H-22
    if to in _BOARD_STATES or frm == "finalized":
        _rebuild_board(cid)
    return get(cid)


# States whose entry changes what the board shows (final ranking appears, is withdrawn or is published): no cached
# snapshot may be served after them (F-15).
_BOARD_STATES = {"open", "final_running", "final_review", "finalized", "archived"}


def _rebuild_board(cid: int) -> None:
    try:
        from . import board
        board.build(cid)
    except Exception:
        import logging
        logging.getLogger("chub.challenges").exception("board rebuild after transition")


def _channel_hook(name: str, *args) -> None:
    """System message + notifications in the challenge channel; never breaks the state change itself."""
    try:
        from . import channel
        getattr(channel, name)(*args)
    except Exception:
        import logging
        logging.getLogger("chub.challenges").exception("channel hook %s", name)


def open_problems(ch: dict) -> tuple[list[str], list[str]]:
    """L-01: (blocking problems, warnings) before Open. Pool checks come from the GT store when present."""
    s = settings_of(ch)
    blocks, warns = [], []
    classes = db.loads(ch["classes"], [])
    if not classes:
        blocks.append("no_classes")
    if not ch["end_at"]:
        blocks.append("no_end_time")
    if not ch["repo_name"]:
        blocks.append("no_repo_name")
    try:
        from .gt import store as gt_store
        for w in gt_store.pool_warnings(ch["id"], s["n_images"]):
            (blocks if w.get("severity") == "error" else warns).append(w["code"])
    except (ImportError, AttributeError):
        blocks.append("pools_unavailable")
    if ch["mode"] == "group":
        from . import groups
        blocks += groups.open_problems(ch, s)
    if not db.scalar("SELECT count(*) FROM entrants WHERE challenge_id=? AND kind='baseline'", (ch["id"],), 0):
        warns.append("no_baseline")
    if not db.get_setting("sandbox_ok", False):
        blocks.append("sandbox_not_ready")
    return blocks, warns


def open_now(actor: dict, cid: int) -> dict:
    ch = get(cid)
    if ch is None:
        raise ApiError("not_found", 404)
    if ch["state"] != "draft":
        raise ApiError("bad_transition", 409, frm=ch["state"], to="open")
    blocks, _ = open_problems(ch)
    if blocks:
        raise ApiError("cannot_open", 409, problems=blocks)
    now = clock.ts()
    start = clock.to_ts(ch["start_at"]) if ch["start_at"] else now
    from .gt import store as gt_store
    gt_store.publish_sample(cid)                                                     # sample set becomes public
    if start > now:
        return transition(cid, "scheduled", actor=actor)
    return transition(cid, "open", actor=actor, extra={"start_at": clock.iso(now)})   # L-02


def pause(actor: dict, cid: int) -> dict:
    ch = get(cid)
    if ch["state"] != "open":
        raise ApiError("bad_transition", 409, frm=ch["state"], to="paused")         # L-09
    return transition(cid, "paused", actor=actor, extra={"paused_at": clock.iso()})


def resume(actor: dict, cid: int) -> dict:
    ch = get(cid)
    if ch["state"] != "paused":
        raise ApiError("bad_transition", 409, frm=ch["state"], to="open")
    s = settings_of(ch)
    extra: dict[str, Any] = {"paused_at": None}
    paused_s = clock.ts() - clock.to_ts(ch["paused_at"]) if ch["paused_at"] else 0
    extra["paused_total_s"] = ch["paused_total_s"] + paused_s
    if s["extend_on_pause"] and ch["end_at"]:
        extra["end_at"] = clock.iso(clock.to_ts(ch["end_at"]) + paused_s)        # L-08
    return transition(cid, "open", actor=actor, extra=extra)


def stop_now(actor: dict, cid: int, reason: str) -> dict:
    ch = get(cid)
    if ch["state"] not in ("open", "paused", "scheduled"):
        raise ApiError("bad_transition", 409, frm=ch["state"], to="ending")
    now = clock.iso()
    return transition(cid, "ending", actor=actor, reason=reason, extra={"end_at": now, "ended_at": now})  # L-10


def back_to_draft(actor: dict, cid: int) -> dict:
    if db.scalar("SELECT count(*) FROM commits WHERE challenge_id=?", (cid,), 0):
        raise ApiError("has_commits", 409)                                           # L-34
    return transition(cid, "draft", actor=actor)


def reopen(actor: dict, cid: int, new_end: str, reason: str) -> dict:
    """L-13/L-14/C-15: back to open; the final is marked superseded. Everything is validated BEFORE anything moves,
    so a refused re-open leaves a finalized challenge finalized (F-15). From finalized it passes through
    final_review (the un-finalize step of Appendix B) in the same transaction."""
    ch = get(cid)
    if ch["state"] not in ("ending", "final_running", "final_review", "finalized"):
        raise ApiError("bad_transition", 409, frm=ch["state"], to="open")
    end = _iso_or_none(new_end)
    if not end or clock.to_ts(end) <= clock.ts() + settings_of(ch)["interval_min"] * 60:
        raise ApiError("end_too_soon")
    with db.tx():
        if ch["state"] == "finalized":
            transition(cid, "final_review", actor=actor, reason="un-finalize: " + reason)
        db.run("UPDATE evals SET state='superseded' WHERE challenge_id=? AND kind='final' AND state<>'deleted'",
               (cid,))
        db.run("UPDATE commits SET state='active' WHERE challenge_id=? AND state='final'", (cid,))
        ch = transition(cid, "open", actor=actor, reason=reason, extra={"end_at": end, "ended_at": None,
                                                                         "finalized_at": None})
    return ch


def public(ch: dict, viewer: dict | None) -> dict:
    s = settings_of(ch)
    teacher = (viewer or {}).get("role") == "teacher"
    d = {k: ch[k] for k in ("id", "slug", "title", "state", "mode", "visibility", "repo_name", "verify_repo",
                            "start_at", "end_at", "ended_at", "finalized_at", "spec_md", "row_version",
                            "score_config_version")}
    d["classes"] = db.loads(ch["classes"], [])
    public_keys = ("interval_min", "n_images", "eval_hours", "commits_per_day", "cores", "memory_mb", "latency_ms",
                   "latency_q", "load_timeout_s", "image_timeout_s", "max_model_mb", "max_boxes", "preset",
                   "weights", "theta", "beta", "floor", "streak_len", "window_mode", "window_k", "window_hours",
                   "min_evals", "drop_zeros", "warmup_zeros", "final_formula", "blend_alpha", "names",
                   "group_min", "group_max", "group_proposals", "join_open", "join_filter",
                   "reveal_live_images", "reveal_live_gt", "reveal_live_logs", "reveal_final_after")
    d["settings"] = s if teacher else {k: s[k] for k in public_keys}
    if teacher:
        d["latency_seen"] = latency_seen(ch["id"], s)
    return d


def latency_seen(challenge_id: int, s: dict) -> dict | None:
    """T-15: what this hub PC really measured in the last 3 live evals (results with a latency verdict), so the
    teacher can choose a speed limit that fits the PC: the typical (median) p95 and a suggestion of 2x it, rounded up
    to 50 ms. None until at least 5 runs were measured."""
    rows = db.all("SELECT r.p95_ms FROM eval_results r JOIN evals e ON e.id=r.eval_id WHERE e.challenge_id=? AND"
                  " e.kind='live' AND e.id IN (SELECT id FROM evals WHERE challenge_id=? AND kind='live' AND state IN"
                  " ('done','partial') ORDER BY number DESC LIMIT 3) AND r.p95_ms IS NOT NULL AND"
                  " r.latency_state IN ('pass','fail','retimed')", (challenge_id, challenge_id))
    vals = sorted(float(r["p95_ms"]) for r in rows)
    if len(vals) < 5:
        return None
    med = vals[len(vals) // 2]
    suggest = int(-(-2 * med // 50) * 50)
    over = sum(1 for v in vals if v > s["latency_ms"])
    return {"runs": len(vals), "p95_median_ms": round(med, 1), "suggest_ms": max(50, suggest), "over_limit": over}
