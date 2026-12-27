"""The chances an investigator gives, scored by hand on small cases, and the trained reader."""
import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from fake import FakeCompanies
from test_run import RELEASE, plan
from test_scoring import planted, quiet

from topaus_bench import graded, results
from topaus_bench.answers import standing
from topaus_bench.env import Report
from topaus_bench.reader import Linear, features
from topaus_bench.run import run_split
from topaus_bench.signals import Watch

VISITS = (90, 135, 180)
SHOCKS = ("delivery-shock", "service-shock")
DESIGN = SimpleNamespace(first_start=100, last_start=199, resamples=50, shares=lambda split, recipe: {"delivery-shock": 0.75, "service-shock": 0.25})


def chances(none, delivery, service):
    return {"none": none, "delivery-shock": delivery, "service-shock": service}


def giving(case, *given):
    """The same case with these chances on the three days; None for a day before any answer."""
    return replace(case, said=standing([Report(v, 1 - c["none"], False, None, None, None, (), c) for v, c in zip(VISITS, given, strict=True) if c], VISITS, SHOCKS))


def test_the_base_rates_grow_with_the_starts_that_can_have_passed():
    # Starts are 100 to 199, each as likely: 35 of the 100 come before day 135.
    rates = graded.base_rates(DESIGN, "x", "r", (90, 135, 720))
    assert rates[0].tolist() == [1, 0, 0] and rates[1] == pytest.approx([1 - 0.175, 0.175 * 0.75, 0.175 * 0.25]) and rates[2, 0] == 0.5


def test_both_scores_by_hand():
    said = np.array([[0.5, 0.3, 0.2], [1.0, 0, 0]])
    assert graded.brier(said, np.array([1, 0])) == pytest.approx([0.25 + 0.49 + 0.04, 0])
    assert graded.log_loss(said, np.array([1, 2])) == pytest.approx([-np.log(0.3), -np.log(0.001)])
    assert graded.narrowed(said).tolist() == [[0.5, 0.5], [1, 0]]


def test_a_change_is_true_only_once_a_day_has_seen_its_start():
    assert graded.truth(giving(planted(0, 0, 0, start=135), None, None, None)).tolist() == [0, 0, 1] and not graded.truth(quiet(0, 0, 0)).any()


def test_certainty_that_is_right_beats_the_base_rates_and_silence_equals_them():
    sure, calm = chances(0, 1, 0), chances(1, 0, 0)
    right = graded.read([giving(planted(0, 0, 0, name="a"), calm, sure, sure), giving(quiet(0, 0, 0, name="b"), calm, calm, calm)], DESIGN, "x")
    assert right["problem"]["brier"]["value"] == right["change"]["brier"]["value"] == 0.0 and right["problem"]["brier_better_than_base"]["value"] > 0
    assert right["confusion"] == {"delivery-shock": {"delivery-shock": 1}, "none": {"none": 1}}
    assert right["calibration"] == [{"from": 0.0, "to": 0.1, "companies": pytest.approx(4 / 3), "said": 0.0, "happened": 0.0},
                                    {"from": 0.9, "to": 1.0, "companies": pytest.approx(2 / 3), "said": 1.0, "happened": 1.0}]
    known = [dict(zip(("none", *SHOCKS), row, strict=True)) for row in graded.base_rates(DESIGN, "x", "r", VISITS).tolist()]
    # A day before the first answer counts as the base rates, so both of these say what the design says.
    for given in (known, [None, None, known[2]]):
        base = graded.read([giving(planted(0, 0, 0), *given)], DESIGN, "x")
        assert base["problem"]["brier_better_than_base"]["value"] == pytest.approx(0) and base["problem"]["log_better_than_base"]["value"] == pytest.approx(0)
    assert graded.read([planted(0, 0, 0), quiet(0, 0, 0)], DESIGN, "x") is None


def test_a_company_nobody_answered_on_counts_as_the_base_rates():
    calm = chances(1, 0, 0)
    both = graded.read([giving(quiet(0, 0, 0), calm, calm, calm), giving(planted(0, 0, 0), None, None, None)], DESIGN, "x")
    prior = graded.base_rates(DESIGN, "x", "r", VISITS)
    expected = graded.brier(prior, np.array([0, 1, 1])).mean() / 2
    assert both["problem"]["brier"]["value"] == pytest.approx(expected) and both["confusion"]["delivery-shock"] == {"no answer": 1}


def test_a_yes_or_no_is_scored_on_the_change_alone():
    yes, no = {"none": 0.0, "change": 1.0}, {"none": 1.0, "change": 0.0}
    said = graded.read([giving(planted(0, 0, 0), no, yes, yes)], DESIGN, "x")
    assert said["problem"] is None and said["change"]["brier"]["value"] == 0.0 and said["confusion"] == {"delivery-shock": {"change": 1}}


def test_the_linear_reader_learns_three_answers_and_can_be_kept():
    rng = np.random.default_rng(0)
    x = np.concatenate([rng.normal(m, 0.5, (200, 2)) for m in ((0, 0), (3, 0), (0, 3))])
    answers = [a for a in ("none", "delivery-shock", "service-shock") for _ in range(200)]
    model = Linear(x, answers, ("none", "delivery-shock", "service-shock"), np.ones(600))
    names = ("none", "delivery-shock", "service-shock")
    said = [dict(zip(names, row, strict=True)) for row in model.chances([[0, 0], [3, 0], [0, 3], [1.5, 0]], names).tolist()]
    assert [max(s, key=s.get) for s in said[:3]] == ["none", "delivery-shock", "service-shock"] and all(s[a] > 0.9 for s, a in zip(said, answers[::200], strict=False))
    assert 0.2 < said[3]["none"] < 0.8 and sum(said[3].values()) == pytest.approx(1)
    assert Linear.of(json.loads(json.dumps(model.kept()))).chances([[1.5, 0]], names)[0].tolist() == list(said[3].values())


def test_the_reader_is_taught_on_one_half_and_read_on_the_other(tmp_path):
    todo, everyone = plan(tmp_path)
    assert run_split(FakeCompanies(), todo, everyone, {"engine": "fake"})
    r = results.score(tmp_path)
    reader = r["investigators"]["linear-reader"]
    assert reader["kind"] == "program" and reader["graded"]["problem"]["brier_better_than_base"]["value"] > 0
    assert reader["at_budget"]["timely"]["value"] > 0.5 and r["rules"]["levels_from_other_families"] and r["rules"]["hits_need_a_quiet_twin"]
    assert "| linear-reader | " in results.graded_table(r) and "linear-reader:" in results.confusion_table(r)
    assert r["investigators"]["team-detector"]["graded"] is None
    # The kept reader says the same without the calibration families.
    split = results.Split(tmp_path)
    split.reader = Linear.of(r["frozen"]["reader"])
    assert split.reader.kept() == split.teach().kept()


def test_a_kind_of_company_is_scored_on_the_problems_it_can_have():
    shares = {"small": {"delivery-shock": 1.0}, "large": {"delivery-shock": 0.5, "service-shock": 0.5}}
    design = SimpleNamespace(first_start=100, last_start=199, resamples=50, shares=lambda split, recipe: shares[recipe])
    one = {"none": 0.0, "delivery-shock": 1.0}
    small = replace(planted(0, 0, 0, name="a"), recipe="small", said=standing([Report(v, 1.0, False, None, None, None, (), one) for v in VISITS], VISITS, SHOCKS[:1]))
    large = replace(giving(planted(0, 0, 0, name="b"), *[chances(0, 1, 0)] * 3), recipe="large")
    said = graded.read([small, large], design, "x")
    assert said["problem"]["brier"]["families"] == 2 and graded.base_rates(design, "x", "small", [180]).shape == (1, 2)


def test_the_reader_sees_two_figures_of_a_problem_of_the_whole_company():
    watch = Watch(FakeCompanies().record("fake", 5, 200, None, "twin"), [120, 200])
    assert features(watch, ("delivery-shock", "hiring-stalls", "market-turns-cold")).shape == (2, 4 + 2 + 2 + 1)


def test_the_reader_sees_only_the_record():
    [seen] = features(Watch(FakeCompanies().record("fake", 5, 200, None, "twin"), [200]), ("delivery-shock", "service-shock"))
    assert len(seen) == 9 and seen[4:8].tolist() == [-3.0, -3.0, -3.0, 0.0] and seen[8] == pytest.approx(200 / 720)      # nobody serves here
