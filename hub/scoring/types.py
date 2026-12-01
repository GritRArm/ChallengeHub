"""Plain data types shared by the scoring modules.

Boxes are tuples so they serialize trivially and can be stored next to results; all coordinates are pixels
in the normalized image (docs/architecture.md, "Scoring contract").
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple


class PredBox(NamedTuple):
    x1: float
    y1: float
    x2: float
    y2: float
    cls: int
    conf: float


class GtBox(NamedTuple):
    x1: float
    y1: float
    x2: float
    y2: float
    cls: int


@dataclass
class GtImage:
    ref: str
    w: int
    h: int
    boxes: list[GtBox] = field(default_factory=list)


@dataclass
class Parsed:
    """Result of parsing one raw miner frame.

    `structural_error` set means the whole frame is a RED "bad output" (R-12, message is a path such as
    "boxes[3].x1"). Otherwise `boxes` holds the usable boxes and the counters say what was thrown away, so the
    preflight can warn (R-15, R-17) without failing the run.
    """

    boxes: list[PredBox] = field(default_factory=list)
    structural_error: str | None = None
    n_raw: int = 0
    nonfinite: int = 0      # NaN / inf coordinates (R-13)
    swapped: int = 0        # x2 < x1 or y2 < y1 (R-15)
    zero_area: int = 0      # zero area before or after clipping (R-14)
    bad_class: int = 0      # R-16
    bad_conf: int = 0       # NaN / inf confidence (R-17)
    truncated: int = 0      # boxes cut by max_boxes (R-18)
    conf_missing: int = 0   # conf absent -> 1.0 (R-17, preflight warning)
    clipped: int = 0        # boxes that were clipped to the image (R-14)

    @property
    def invalid(self) -> int:
        return self.nonfinite + self.swapped + self.zero_area + self.bad_conf

    @property
    def ok(self) -> bool:
        return self.structural_error is None
