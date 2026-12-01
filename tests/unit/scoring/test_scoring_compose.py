"""compose.py: formula, empty model, weights (M-06 .. M-09) with the numbers from the SN44 screenshot."""
import pytest

from hub.scoring import compose
from hub.scoring.compose import ScoringConfigError

W = {"map50": 0.6, "fp": 0.4}


@pytest.mark.parametrize("pillars,raw,after", [
    ({"map50": 75.0, "fp": 100.0}, 85.00, 48.75),
    ({"map50": 68.58, "fp": 90.0}, 77.148, 40.898),
    ({"map50": 58.75, "fp": 80.0}, 67.25, 31.00),
])
def test_M07_screenshot_numbers_theta_36_25(pillars, raw, after):
    r, a = compose.score(pillars, W, theta=36.25, beta=1.0, floor=0.0)
    assert r == pytest.approx(raw, abs=1e-9)
    assert a == pytest.approx(after, abs=1e-9)


def test_M07_theta_at_or_above_raw_gives_zero():
    r, a = compose.score({"map50": 50.0, "fp": 30.0}, W, theta=62.10, beta=1.0, floor=0.0)
    assert r == pytest.approx(42.0) and a == 0.0
    _, a = compose.score({"map50": 50.0, "fp": 30.0}, W, theta=42.0, beta=1.0, floor=0.0)
    assert a == 0.0


def test_M08_floor_and_beta():
    # after = beta * max(max(raw - theta, 0), floor)
    _, a = compose.score({"map50": 0.0, "fp": 0.0}, W, theta=10.0, beta=0.5, floor=4.0)
    assert a == pytest.approx(2.0)
    _, a = compose.score({"map50": 100.0, "fp": 100.0}, W, theta=40.0, beta=0.5, floor=4.0)
    assert a == pytest.approx(30.0)


def test_M06_empty_model_raw_is_fp_weight_times_100():
    assert compose.empty_model_raw(W) == pytest.approx(40.0)
    assert compose.empty_model_raw({"map50_95": 1.0}) == 0.0
    assert compose.empty_model_raw({"map50": 0.3, "fp": 0.3, "f1": 0.4}) == pytest.approx(30.0)


def test_M06_empty_model_scores_zero_when_theta_guards_it():
    pil = compose.empty_model_pillars()
    raw, after = compose.score(pil, W, theta=40.0, beta=1.0, floor=0.0)
    assert raw == pytest.approx(40.0) and after == 0.0


def test_M06_theta_below_empty_model_is_blocked():
    with pytest.raises(ScoringConfigError) as e:
        compose.check_theta(39.9, W)
    assert e.value.code == "theta_below_empty_model"
    compose.check_theta(40.0, W)


def test_M09_weights_must_sum_to_one():
    for bad in ({"map50": 0.6, "fp": 0.3}, {"map50": 0.7, "fp": 0.4}, {}, {"map50": -0.2, "fp": 1.2}):
        with pytest.raises(ScoringConfigError):
            compose.score({"map50": 1.0, "fp": 1.0}, bad, 0.0, 1.0, 0.0)
    compose.score({"map50": 1.0, "fp": 1.0, "f1": 0.0}, {"map50": 0.1, "fp": 0.2, "f1": 0.7}, 0.0, 1.0, 0.0)
    assert pytest.raises(ScoringConfigError, compose.check_weights, {"a": 0.5, "b": 0.4}).value.code == "weights_sum"


def test_M09_missing_pillar_with_weight_is_an_error():
    with pytest.raises(ScoringConfigError) as e:
        compose.score({"map50": 1.0}, W, 0.0, 1.0, 0.0)
    assert e.value.code == "pillar_missing"


def test_M13_full_precision_is_kept():
    raw, after = compose.score({"map50": 68.58, "fp": 90.0}, W, 36.25, 1.0, 0.0)
    assert after != round(after, 2)
