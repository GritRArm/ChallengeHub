"""M-12 / I-10 / M-01..M-03: our coco_map must equal pycocotools (used here as the oracle only)."""
import contextlib
import io

import numpy as np
import pytest

pycocotools = pytest.importorskip("pycocotools")
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

from hub.scoring import coco_map
from hub.scoring.types import GtBox, GtImage, PredBox
from scoring_testlib import random_scene


def coco_reference(gts, preds, n_classes):
    """(map50_95, map50) in 0..1 straight from pycocotools; -1 when no class has GT."""
    images = [{"id": i + 1, "width": g.w, "height": g.h} for i, g in enumerate(gts)]
    cats = [{"id": c + 1, "name": str(c)} for c in range(n_classes)]
    gt_anns, dt_anns = [], []
    for i, g in enumerate(gts):
        for b in g.boxes:
            w, h = b[2] - b[0], b[3] - b[1]
            gt_anns.append({"id": len(gt_anns) + 1, "image_id": i + 1, "category_id": b[4] + 1,
                            "bbox": [b[0], b[1], w, h], "area": w * h, "iscrowd": 0})
        for b in preds.get(g.ref) or []:
            w, h = b[2] - b[0], b[3] - b[1]
            dt_anns.append({"id": len(dt_anns) + 1, "image_id": i + 1, "category_id": b[4] + 1,
                            "bbox": [b[0], b[1], w, h], "area": w * h, "score": b[5], "iscrowd": 0})
    with contextlib.redirect_stdout(io.StringIO()):
        coco_gt = COCO()
        coco_gt.dataset = {"images": images, "categories": cats, "annotations": gt_anns}
        coco_gt.createIndex()
        coco_dt = COCO()
        coco_dt.dataset = {"images": images, "categories": cats, "annotations": dt_anns}
        coco_dt.createIndex()
        ev = COCOeval(coco_gt, coco_dt, "bbox")
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
    return float(ev.stats[0]), float(ev.stats[1])


def check(gts, preds, n_classes):
    ours = coco_map.evaluate(gts, preds, n_classes)
    ref95, ref50 = coco_reference(gts, preds, n_classes)
    if ref95 == -1:
        assert ours["grey"] is True and ours["map50_95"] == 0.0 and ours["map50"] == 0.0
    else:
        assert ours["grey"] is False
        assert ours["map50_95"] == pytest.approx(ref95 * 100.0, abs=1e-6)
        assert ours["map50"] == pytest.approx(ref50 * 100.0, abs=1e-6)
    return ours


@pytest.mark.parametrize("seed", range(180))
def test_M12_random_parity(seed):
    gts, preds, n_classes = random_scene(seed)
    check(gts, preds, n_classes)


@pytest.mark.parametrize("seed", range(30))
def test_M12_parity_many_boxes_over_maxdets(seed):
    """More than 100 detections of one class on one image: pycocotools cuts at 100."""
    gts, preds, n_classes = random_scene(1000 + seed, many=True)
    check(gts, preds, n_classes)


@pytest.mark.parametrize("seed", range(10))
def test_M12_parity_larger_scenes(seed):
    gts, preds, n_classes = random_scene(2000 + seed, n_images=40, n_classes=5)
    check(gts, preds, n_classes)


def test_M12_parity_no_gt_anywhere_is_grey():
    gts = [GtImage("a", 100, 100, []), GtImage("b", 100, 100, [])]
    preds = {"a": [PredBox(1, 1, 50, 50, 0, 0.9)]}
    r = check(gts, preds, 2)
    assert r["grey"] is True


def test_M12_parity_no_predictions():
    gts = [GtImage("a", 100, 100, [GtBox(10, 10, 60, 60, 0)])]
    r = check(gts, {}, 2)
    assert r["map50_95"] == 0.0 and r["grey"] is False


def test_M12_parity_all_classes_missing_but_predictions():
    gts = [GtImage("a", 100, 100, [])]
    r = check(gts, {"a": [PredBox(1, 1, 50, 50, 1, 0.9)]}, 3)
    assert r["grey"] is True


def test_I10_parity_class_only_in_predictions_is_left_out():
    gts = [GtImage("a", 100, 100, [GtBox(10, 10, 60, 60, 0)])]
    preds = {"a": [PredBox(10, 10, 60, 60, 0, 0.9), PredBox(10, 10, 60, 60, 1, 0.99)]}
    r = check(gts, preds, 2)
    assert r["map50"] == pytest.approx(100.0) and set(r["per_class"]) == {0}


def test_M01_parity_empty_images_add_nothing():
    gts = [GtImage("a", 100, 100, [GtBox(10, 10, 60, 60, 0)]), GtImage("e", 100, 100, [])]
    preds = {"a": [PredBox(10, 10, 60, 60, 0, 0.9)]}
    r = check(gts, preds, 1)
    assert r["map50_95"] == pytest.approx(100.0)


def test_M02_parity_gt_class_without_predictions_counts_zero():
    gts = [GtImage("a", 100, 100, [GtBox(10, 10, 60, 60, 0), GtBox(0, 0, 20, 20, 1)])]
    preds = {"a": [PredBox(10, 10, 60, 60, 0, 0.9)]}
    r = check(gts, preds, 2)
    assert r["map50"] == pytest.approx(50.0)


def test_M12_parity_equal_iou_prefers_last_gt_like_pycocotools():
    """Two identical GTs: COCO picks the later one, the SN44 preset the earlier one; the AP is the same."""
    g = GtBox(10, 10, 60, 60, 0)
    gts = [GtImage("a", 100, 100, [g, g])]
    check(gts, {"a": [PredBox(10, 10, 60, 60, 0, 0.9)]}, 1)


def test_M12_parity_boundary_iou_exactly_at_threshold():
    # IoU exactly 0.5 and exactly 0.75 with integer boxes
    gts = [GtImage("a", 200, 200, [GtBox(0, 0, 100, 100, 0)])]
    preds = {"a": [PredBox(0, 0, 100, 50, 0, 0.9)]}          # IoU 0.5
    check(gts, preds, 1)
    preds = {"a": [PredBox(0, 0, 100, 75, 0, 0.9)]}          # IoU 0.75
    check(gts, preds, 1)


def test_M12_no_pycocotools_import_at_runtime():
    import hub.scoring.coco_map as m
    src = open(m.__file__).read()
    assert "import pycocotools" not in src and "from pycocotools" not in src
