import numpy as np
import pytest

from topaus_bench.hypotheses import Resilience, resilience, size
from topaus_bench.stats import logistic
from topaus_bench.times import Distance

CALM = {"planted": [], "twin": []}


def fall(gap, start=10):
    return Distance(start, (0,) * len(gap), {"work_delivered": tuple(gap)}, (0.0,) * len(gap))


def test_depth_and_recovery_after_the_change_ends():
    gap = [0.0] * 10 + [0.3] * 20 + [0.1] * 5 + [0.019] * 30
    assert resilience(fall(gap), 25, CALM) == Resilience(0.3, 35, 10, False)
    assert resilience(fall(gap[:-1]), 25, CALM).recovered is None         # 29 days are not 30
    assert resilience(fall([0.0] * 10 + [0.02] * 60), 20, CALM).recovered is None
    assert resilience(fall([0.0] * 10 + [0.1] * 20), 25, CALM) == Resilience(0.1, None, None, False)


def test_a_cut_only_the_planted_company_made_is_said():
    cut = [{"kind": "cut-decided", "day": 12}]
    gap = [0.0] * 60
    assert resilience(fall(gap), 20, {"planted": cut, "twin": []}).cut_only_when_planted
    assert not resilience(fall(gap), 20, {"planted": cut, "twin": cut}).cut_only_when_planted
    assert not resilience(fall(gap, 13), 20, {"planted": cut, "twin": []}).cut_only_when_planted


def test_the_regression_gives_the_log_odds():
    # 10 of 40 against 30 of 40: a log odds ratio of ln 9, and an exact fit of the four cells.
    x = np.repeat([0.0, 1.0], 40)
    y = np.concatenate([np.repeat([1, 0], [10, 30]), np.repeat([1, 0], [30, 10])])
    fit = logistic(y, {"x": x, "same": np.ones(80)}, [str(i) for i in range(80)])
    assert fit.keys() == {"intercept", "x"}
    assert fit["x"]["value"] == pytest.approx(np.log(9) / 2) and fit["intercept"]["value"] == pytest.approx(0, abs=1e-9)
    # The model's own error of the log odds ratio is sqrt(2/10 + 2/30); each half is one spread of x.
    half = (fit["x"]["high"] - fit["x"]["low"]) / 2
    assert half == pytest.approx(1.96 * np.sqrt(2 / 10 + 2 / 30) / 2 * np.sqrt(80 / 79), rel=1e-3)


def test_a_cluster_counts_once():
    rng = np.random.default_rng(3)
    x, y = rng.normal(size=60), (rng.random(60) < 0.5).astype(float)
    ids = [str(i) for i in range(60)]
    once = logistic(y, {"x": x}, ids)["x"]
    copies = logistic(np.tile(y, 3), {"x": np.tile(x, 3)}, ids * 3)["x"]
    assert copies["value"] == pytest.approx(once["value"]) and copies["high"] == pytest.approx(once["high"], rel=1e-6)


@pytest.mark.parametrize("y,x", [([1] * 20, range(20)), ([0] * 10 + [1] * 10, range(20)), ([0, 1, 1], range(3))])
def test_data_that_decide_nothing_give_nothing(y, x):
    assert logistic(np.array(y), {"x": np.array(list(x), dtype=float)}, [str(i) for i in x]) is None


def test_two_columns_that_say_the_same_give_nothing():
    x = np.arange(40.0)
    y = np.tile([0, 1], 20)
    assert logistic(y, {"a": x, "b": 2 * x}, [str(i) for i in x]) is None


def cases(n=400, seed=5):
    """Companies timely less often as they grow, and more often as the struck unit is a larger part and the problem stronger."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        people, share, strength, problem = int(rng.integers(20, 1000)), rng.uniform(0.05, 0.9), float(rng.choice([1.5, 3.0, 6.0])), str(rng.choice(["a-b", "c-d"]))
        odds = -1.2 * (np.log(people) - 5.5) + 3 * (share - 0.5) + np.log(strength / 3) + 0.8 * (problem == "c-d")
        out.append({"timely": bool(rng.random() < 1 / (1 + np.exp(-odds))), "company": str(i), "problem": problem, "strength": strength, "people": people, "unit_people": people * share})
    return out


def test_size_is_compared_at_equal_strength_of_the_same_problem_and_nothing_else():
    fit = size(cases())
    assert list(fit) == ["intercept", "log people", "unit share", "log strength", "c d"]
    assert fit["log people"]["high"] < 0 < min(fit[k]["low"] for k in ("unit share", "log strength", "c d"))
    # What is known only after the start changes nothing, even when a case carries it.
    assert size([{**c, "readable": 200, "reading": 9.0 * c["timely"]} for c in cases()]) == fit


def test_the_size_test_counts_a_company_once():
    once, twice = size(cases()), size(cases() * 2)
    assert twice["log people"]["high"] == pytest.approx(once["log people"]["high"], rel=1e-6)
