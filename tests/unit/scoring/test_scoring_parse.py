"""parse_frame: R-11 .. R-20."""
import math

import pytest

from hub.scoring.parse import parse_frame
from hub.scoring.types import PredBox

W, H = 200, 100


def frame(*boxes, **extra):
    return {"frame_id": 0, "boxes": list(boxes), **extra}


def box(x1=10, y1=10, x2=50, y2=60, cls_id=0, conf=0.9, **extra):
    d = {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "cls_id": cls_id}
    if conf is not None:
        d["conf"] = conf
    d.update(extra)
    return d


def parse(raw, n_classes=3, max_boxes=300, **kw):
    return parse_frame(raw, W, H, n_classes, max_boxes, **kw)


def test_R19_empty_output_is_valid():
    p = parse(frame())
    assert p.ok and p.boxes == [] and p.n_raw == 0


def test_happy_path_returns_predbox_tuples():
    p = parse(frame(box()))
    assert p.boxes == [PredBox(10.0, 10.0, 50.0, 60.0, 0, 0.9)] and p.invalid == 0


@pytest.mark.parametrize("raw,path", [
    (None, "frame"), ([], "frame"), ("x", "frame"),                       # R-11 / R-12: not a dict
    ({"frame_id": 0}, "boxes"), ({"boxes": None}, "boxes"), ({"boxes": {}}, "boxes"),
    (frame(5), "boxes[0]"), (frame(box(), None), "boxes[1]"),
    (frame({"x1": 1, "y1": 1, "x2": 5, "cls_id": 0}), "boxes[0].y2"),     # missing key
    (frame({"x1": 1, "y1": 1, "x2": 5, "y2": 5}), "boxes[0].cls_id"),
    (frame(box(x1="10")), "boxes[0].x1"),                                  # wrong type
    (frame(box(), box(y2=None)), "boxes[1].y2"),
    (frame(box(x2=True)), "boxes[0].x2"),
    (frame(box(x1=[1])), "boxes[0].x1"),
    (frame(box(conf="0.9")), "boxes[0].conf"),
    (frame(box(conf=True)), "boxes[0].conf"),
])
def test_R12_structural_errors_name_the_path(raw, path):
    p = parse(raw)
    assert p.structural_error == path and not p.ok


def test_R11_wrong_frame_id():
    assert parse(frame(), expected_frame_id=3).structural_error == "frame_id"
    assert parse({"frame_id": 3, "boxes": []}, expected_frame_id=3).ok


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 10 ** 400])
def test_R13_nonfinite_coordinates_are_dropped_and_counted(bad):
    p = parse(frame(box(x1=bad), box()))
    assert p.ok and len(p.boxes) == 1 and p.nonfinite == 1 and p.invalid == 1


def test_R14_clipping_and_zero_area_after_clip():
    p = parse(frame(box(x1=-20, y1=-5, x2=500, y2=300)))
    assert p.boxes == [PredBox(0.0, 0.0, 200.0, 100.0, 0, 0.9)] and p.clipped == 1
    p = parse(frame(box(x1=300, y1=10, x2=400, y2=50)))                 # entirely outside
    assert p.boxes == [] and p.zero_area == 1
    p = parse(frame(box(x1=-50, y1=10, x2=0, y2=50)))                   # touches the border only
    assert p.boxes == [] and p.zero_area == 1


def test_R14_zero_area_before_clipping():
    p = parse(frame(box(x1=10, x2=10), box(y1=20, y2=20)))
    assert p.boxes == [] and p.zero_area == 2


def test_R15_swapped_coordinates_are_dropped_and_counted():
    p = parse(frame(box(x1=50, x2=10), box(y1=60, y2=10), box()))
    assert len(p.boxes) == 1 and p.swapped == 2


def test_R16_class_ids():
    ok = parse(frame(box(cls_id=1.0), box(cls_id=2), box(cls_id=0)))
    assert [b.cls for b in ok.boxes] == [1, 2, 0] and ok.bad_class == 0
    assert all(isinstance(b.cls, int) for b in ok.boxes)
    for bad in (1.5, "1", True, False, -1, 3, 99, math.nan, math.inf, None, [1]):
        p = parse(frame(box(cls_id=bad), box()))
        assert p.ok and p.bad_class == 1 and len(p.boxes) == 1, bad


def test_R17_missing_conf_defaults_to_one_and_is_counted():
    p = parse(frame(box(conf=None), box(conf=0.3)))
    assert [b.conf for b in p.boxes] == [1.0, 0.3] and p.conf_missing == 1
    p = parse(frame({"x1": 1, "y1": 1, "x2": 9, "y2": 9, "cls_id": 0, "conf": None}))
    assert p.boxes[0].conf == 1.0 and p.conf_missing == 1


def test_R17_nan_conf_dropped_other_finite_kept():
    p = parse(frame(box(conf=math.nan), box(conf=math.inf), box(conf=1.7), box(conf=-0.4), box(conf=0)))
    assert p.bad_conf == 2 and [b.conf for b in p.boxes] == [1.7, -0.4, 0.0] and p.invalid == 2


def test_R18_truncation_keeps_top_conf_and_original_order():
    boxes = [box(x1=i, x2=i + 5, conf=c) for i, c in enumerate([0.5, 0.9, 0.1, 0.9, 0.7])]
    p = parse(frame(*boxes), max_boxes=3)
    assert p.truncated == 2
    assert [b.x1 for b in p.boxes] == [1, 3, 4]               # conf .9, .9, .7 in original order


def test_R18_truncation_tie_prefers_earlier_box():
    boxes = [box(x1=i, x2=i + 5, conf=0.5) for i in range(4)]
    p = parse(frame(*boxes), max_boxes=2)
    assert [b.x1 for b in p.boxes] == [0, 1] and p.truncated == 2


def test_R18_truncation_counts_only_valid_boxes():
    p = parse(frame(box(x1=math.nan), box(), box(), box()), max_boxes=2)
    assert p.nonfinite == 1 and p.truncated == 1 and len(p.boxes) == 2


def test_R20_polygons_keypoints_extra_keys_ignored():
    p = parse(frame(box(polygon=[[1, 2], [3, 4]], extra="x", keypoints=[1, 2]),
                    keypoints=[[1, 2]], polygons=[[1, 2, 3]], note="hello"))
    assert p.ok and len(p.boxes) == 1


def test_numpy_scalars_are_accepted():
    import numpy as np
    p = parse(frame(box(x1=np.float32(10), cls_id=np.int64(2), conf=np.float64(0.5))))
    assert p.ok and p.boxes[0].cls == 2
