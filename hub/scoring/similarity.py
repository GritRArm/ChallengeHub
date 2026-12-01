"""Copy detection by score history (SN44 rule, classroom version) and grouping (B-01 ... B-20).

Scores are the after-theta composite scores on the hub's 0-100 scale, so SN44's 0-1 thresholds (0.039 / 0.041
/ 0.05) are scaled by 100 (`threshold_for_profile`). Callers pass only evals where *both* commits were active
(B-16). Eval keys must sort by time (eval numbers); "recent" means the highest keys.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from .sn44 import _iou_matrix

ZERO_EPS = 1e-9
PROFILE_THRESHOLDS = {1: 0.039, 2: 0.041, 3: 0.05}


def threshold_for_profile(profile: int, scale: float = 100.0) -> float:
    return PROFILE_THRESHOLDS[int(profile)] * scale


@dataclass(frozen=True)
class TieConfig:
    threshold: float = 5.0        # score points; a difference of exactly this is "within" (B-04)
    recent_n: int = 10
    recent_min: int = 8
    recent_diffs: int = 2         # this many differing evals -> models differ
    hist_n: int = 10
    hist_min: int = 8
    hist_diffs: int = 3
    seed: str = ""                # fixed per challenge so chips never flicker (B-17)


@dataclass(frozen=True)
class Verdict:
    similar: bool
    stage: str                    # recent_insufficient | recent_different | historical_insufficient |
                                  # historical_different | same | same_hash | override_same | override_different
    recent_compared: int = 0
    recent_diffs: int = 0
    hist_compared: int = 0
    hist_diffs: int = 0


def _common_positive(a: dict, b: dict) -> list:
    return [k for k in a.keys() & b.keys() if a[k] > ZERO_EPS and b[k] > ZERO_EPS]


def _count_diffs(keys, a: dict, b: dict, cfg: TieConfig) -> int:
    # abs diff strictly above the threshold; the epsilon keeps 0.55 - 0.50 vs 0.05 style float noise "within"
    return sum(1 for k in keys if abs(a[k] - b[k]) > cfg.threshold + 1e-9)


def _hash_rank(seed: str, key) -> tuple:
    return (hashlib.sha256(f"{seed}:{key}".encode()).digest(), str(key))


def compare(a_scores: dict, b_scores: dict, cfg: TieConfig | None = None) -> Verdict:
    """B-02 ... B-04. `similar=True` only with enough evidence in both samples; missing evidence never demotes."""
    cfg = cfg or TieConfig()
    common = sorted(_common_positive(a_scores, b_scores), reverse=True)
    recent = common[:cfg.recent_n]
    if len(recent) < cfg.recent_min:
        return Verdict(False, "recent_insufficient", recent_compared=len(recent))
    rd = _count_diffs(recent, a_scores, b_scores, cfg)
    if rd >= cfg.recent_diffs:
        return Verdict(False, "recent_different", len(recent), rd)
    older = sorted(common[cfg.recent_n:], key=lambda k: _hash_rank(cfg.seed, k))[:cfg.hist_n]
    if len(older) < cfg.hist_min:
        return Verdict(False, "historical_insufficient", len(recent), rd, len(older))
    hd = _count_diffs(older, a_scores, b_scores, cfg)
    if hd >= cfg.hist_diffs:
        return Verdict(False, "historical_different", len(recent), rd, len(older), hd)
    return Verdict(True, "same", len(recent), rd, len(older), hd)


# grouping -----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class TieEntrant:
    id: object
    model_hash: str | None
    first_seen: object = None            # comparable (poll sequence); equal = same poll (B-09); None = unknown
    scores: dict = field(default_factory=dict)   # eval key -> after score


@dataclass(frozen=True)
class Override:
    """B-14: teacher decision for a pair of model hashes. `original_hash` resolves a same-poll tie (B-09)."""
    kind: str                            # "same" | "different"
    original_hash: str | None = None
    original_id: object | None = None    # when both entrants have the same hash, name the entrant itself


@dataclass
class Group:
    anchor: object
    members: list                        # entrant ids in display order, original first (B-08)
    original: object | None              # None while the teacher has to decide
    teacher_decides: bool = False
    verdicts: dict = field(default_factory=dict)   # member id -> Verdict against the anchor


@dataclass
class GroupResult:
    groups: list
    demotions: dict                      # copy id -> original id ("same as #N"); empty for undecided groups
    baseline_chips: dict                 # entrant id -> baseline id (B-13, never a copy flag)


def _pair_verdict(a: TieEntrant, b: TieEntrant, cfg: TieConfig, overrides: dict) -> Verdict:
    if a.model_hash is not None and a.model_hash == b.model_hash:
        return Verdict(True, "same_hash")                                   # B-01
    ov = overrides.get(frozenset((a.model_hash, b.model_hash))) if a.model_hash and b.model_hash else None
    if ov is not None:                                                       # B-14
        return Verdict(ov.kind == "same", f"override_{ov.kind}")
    return compare(a.scores, b.scores, cfg)


def _fs_key(e: TieEntrant, pos: int):
    return (e.first_seen is None, e.first_seen if e.first_seen is not None else 0, pos)


def group(entrants: list, cfg: TieConfig | None = None, overrides: dict | None = None,
          baselines: list | None = None) -> GroupResult:
    """Anchored grouping in rank order (`entrants` must already be sorted best first).

    Each entrant is compared with the anchor (first member) of each group only, so A~B, B~C but A!~C leaves C
    out (B-06). An entrant sharing a model hash with any member joins that group (B-07). Entrants matching a
    baseline get a baseline chip and take no part in grouping (B-13).
    """
    cfg = cfg or TieConfig()
    overrides = overrides or {}
    baseline_chips: dict = {}
    pool: list[tuple[int, TieEntrant]] = []
    for pos, e in enumerate(entrants):
        hit = next((bl for bl in (baselines or []) if _pair_verdict(e, bl, cfg, overrides).similar), None)
        if hit is not None:
            baseline_chips[e.id] = hit.id
        else:
            pool.append((pos, e))

    buckets: list[list[tuple[int, TieEntrant]]] = []
    verdicts: list[dict] = []
    for pos, e in pool:
        target = None
        if e.model_hash is not None:
            target = next((i for i, g in enumerate(buckets)
                           if any(m.model_hash == e.model_hash for _, m in g)), None)
        if target is not None:
            verdicts[target][e.id] = Verdict(True, "same_hash")
        else:
            for i, g in enumerate(buckets):
                v = _pair_verdict(g[0][1], e, cfg, overrides)
                if v.similar:
                    target = i
                    verdicts[i][e.id] = v
                    break
        if target is None:
            buckets.append([(pos, e)])
            verdicts.append({})
        else:
            buckets[target].append((pos, e))

    groups: list[Group] = []
    demotions: dict = {}
    for g, vd in zip(buckets, verdicts):
        ordered = sorted(g, key=lambda t: _fs_key(t[1], t[0]))           # B-08: first-seen, unknown last
        first = ordered[0][1]
        fs0 = first.first_seen
        tied = [e for _, e in ordered] if fs0 is None else [e for _, e in ordered if e.first_seen == fs0]
        original = first.id
        teacher = False
        if len(g) > 1 and len(tied) > 1:                                  # B-09: same poll / all unknown
            chosen = _override_original(tied, overrides)
            if chosen is None:
                teacher, original = True, None
            else:
                original = chosen.id
                ordered = sorted(ordered, key=lambda t: t[1].id != chosen.id)   # stable: chosen first
        members = [e.id for _, e in ordered]
        groups.append(Group(anchor=g[0][1].id, members=members, original=original,
                            teacher_decides=teacher, verdicts=vd))
        if len(g) > 1 and original is not None:
            for mid in members:
                if mid != original:
                    demotions[mid] = original
    return GroupResult(groups, demotions, baseline_chips)


def _override_original(tied: list, overrides: dict):
    by_hash = {e.model_hash: e for e in tied if e.model_hash}
    by_id = {e.id: e for e in tied}
    for key, ov in overrides.items():
        if ov.kind != "same":
            continue
        if ov.original_id in by_id:
            return by_id[ov.original_id]
        if ov.original_hash in by_hash and key <= set(by_hash):
            return by_hash[ov.original_hash]
    return None


# prediction agreement -----------------------------------------------------------------------------------
def prediction_agreement(a_preds: dict, b_preds: dict, min_iou: float = 0.5) -> dict:
    """How alike two models' outputs are on the same images (used to confirm a score-based match).

    Per image, boxes are paired one-to-one (Hungarian on IoU, same class only); a pair counts as matched at
    IoU >= `min_iou`. `matched_fraction` = 2*matched / (boxes of A + boxes of B); `mean_iou` is over matched
    pairs. Two models that output nothing at all agree perfectly.
    """
    n_a = n_b = matched = 0
    iou_sum = 0.0
    for ref in sorted(set(a_preds) | set(b_preds), key=str):
        A, B = a_preds.get(ref) or [], b_preds.get(ref) or []
        n_a += len(A)
        n_b += len(B)
        if not A or not B:
            continue
        pa = np.asarray(A, dtype=np.float64).reshape(len(A), -1)
        pb = np.asarray(B, dtype=np.float64).reshape(len(B), -1)
        iou = _iou_matrix(pa, pb)
        iou = np.where(pa[:, 4][:, None] == pb[:, 4][None, :], iou, 0.0)
        r, c = linear_sum_assignment(-iou)
        v = iou[r, c]
        hit = v >= min_iou
        matched += int(hit.sum())
        iou_sum += float(v[hit].sum())
    total = n_a + n_b
    return {
        "mean_iou": iou_sum / matched if matched else (1.0 if total == 0 else 0.0),
        "matched_fraction": 2.0 * matched / total if total else 1.0,
        "n_a": n_a, "n_b": n_b, "matched": matched,
    }
