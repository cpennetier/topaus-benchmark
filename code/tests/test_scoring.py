from dataclasses import replace

import numpy as np
import pytest
from scipy.stats import norm

from topaus_bench import results
from topaus_bench.answers import standing
from topaus_bench.env import Report
from topaus_bench.scoring import (
    first_alarm,
    by_the_others,
    NEVER,
    Planted,
    Quiet,
    Stay,
    agreement,
    by_chance,
    choose_threshold,
    false_alarms,
    judge,
    level_for,
    rate_at,
    levels_by_count,
    summarise,
    within_budget,
)
from topaus_bench.stats import family_interval, half_strength, paired_interval, rises, share_interval, told_apart
from topaus_bench.times import Times

VISITS = (90, 135, 180)
PROBLEMS = ("delivery-shock", "service-shock", "unit-under-load")


def report(visit, p, what="delivery-shock", alarm=None, teams=None, start=None):
    return Report(visit, p, p >= 0.5 if alarm is None else alarm, what, teams, start)


def said(ps):
    """Three days asked for, an answer on each."""
    return standing([p if isinstance(p, Report) else report(v, p) for v, p in zip(VISITS, ps, strict=True)], VISITS, PROBLEMS)


def planted(*ps, name="f", start=100, readable=135, units=2, end=160, dose="weak", strength=1.5, twin=None):
    return Planted(name, "r", "delivery-shock", dose, strength, units, (Stay(0, 0, None), Stay(2, 0, 150)), end,
                   Times(start, start, readable, None, None, None), said(ps), None if twin is None else said(twin))


def quiet(*ps, name="q", kind="twin", natural=False):
    return Quiet(name, "r", kind, natural, said(ps))


def test_identified_in_time():
    o = judge(planted(0.1, 0.9, 0.9), 0.5)
    assert (o.alarm, o.detected, o.identified, o.timely, o.delay, o.early, o.lucky) == (135, 135, 135, True, 0, False, False)


@pytest.mark.parametrize("twin,lucky", [((0.1, 0.1, 0.9), False), ((0.1, 0.9, 0.1), True), ((0.9, 0.1, 0.1), True), (None, False)])
def test_a_hit_is_luck_when_the_twin_had_rung_by_then(twin, lucky):
    # Named at day 135. A twin that first rings at day 180 was still quiet, so the change is what was seen.
    o = judge(planted(0.1, 0.9, 0.9, twin=twin), 0.5)
    assert (o.lucky, o.timely, o.by_end, o.identified) == (lucky, not lucky, not lucky, None if lucky else 135)
    assert o.timely_as_said and o.by_end_as_said and o.called and o.detected == 135


def test_a_call_counts_whatever_it_names():
    unnamed = said([replace(report(v, p), what=None) for v, p in zip(VISITS, (0.1, 0.9, 0.9), strict=True)])
    o = judge(replace(planted(0.1, 0.1, 0.1), said=unnamed), None)
    assert o.called and not o.timely and o.identified is None
    assert not judge(planted(0.9, 0.9, 0.9), 0.5).called and not judge(planted(0.1, 0.9, 0.9, readable=None), 0.5).called


@pytest.mark.parametrize("customer,expected", [(134, False), (135, True), (None, False)])
def test_the_first_lost_sale_bounds_a_description(customer, expected):
    case = planted(0.1, 0.9, 0.9)
    assert judge(replace(case, times=replace(case.times, customer=customer)), 0.5).before_customers is expected


def test_luck_is_priced_visit_by_visit_from_the_quiet_companies():
    calm = [quiet(0.1, 0.1, 0.1, name=str(i)) for i in range(7)]
    rings = [quiet(0.9, 0.9, 0.9, name="before"), quiet(0.1, 0.9, 0.9, name="inside"), quiet(0.1, 0.1, 0.9, name="late")]
    # Readable on day 135: timely until day 165. One ring came before the start, one inside, and one too late.
    assert by_chance([planted(0.1, 0.1, 0.1)], calm + rings, 0.5) == pytest.approx(0.1)
    assert by_chance([planted(0.1, 0.1, 0.1, readable=None)], calm, 0.5) is None
    wrong = quiet(0.1, report(135, 0.9, what="service-shock"), 0.1)
    assert by_chance([planted(0.1, 0.1, 0.1)], [wrong], 0.5) == 0.0


def test_luck_is_priced_in_the_companys_own_kind():
    # In kind "r" one quiet company in two rings in the window, and in kind "s" none does.
    rings, calm = quiet(0.1, 0.9, 0.9, name="a"), quiet(0.1, 0.1, 0.1, name="b")
    others = [rings, calm, replace(calm, family="c", recipe="s")]
    mine = planted(0.1, 0.1, 0.1)
    assert by_chance([mine], others, 0.5) == 0.5 and by_chance([replace(mine, recipe="s")], others, 0.5) == 0.0
    assert by_chance([mine, replace(mine, recipe="s")], others, 0.5) == 0.25 and by_chance([replace(mine, recipe="t")], others, 0.5) is None
    s = summarise([mine], others, 0.5, 0.1, 50)
    assert s["by_chance_by_recipe"] == {"r": 0.5} and {r: (f["count"], f["of"]) for r, f in s["false_alarms_by_recipe"].items()} == {"r": (1, 2), "s": (0, 1)}


def test_a_level_can_match_anybodys_false_alarm_rate():
    calm = [quiet(0.1, i / 10, 0.1, name=str(i)) for i in range(1, 6)] + [quiet(1.0, 1.0, 1.0, kind="no-effect")]
    levels = levels_by_count(calm)
    assert [sum(q.said.level.max() >= t for q in calm[:5]) for t in levels] == [0, 1, 2, 3, 4, 5]
    assert level_for(0.0, levels) == levels[0] and level_for(0.4, levels) == levels[2] and level_for(0.59, levels) == levels[2]
    assert level_for(1.0, levels) == 0.0
    assert [rate_at(t, levels) for t in levels] == [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def test_two_companies_with_one_highest_reading_ring_together_or_not_at_all():
    levels = levels_by_count([quiet(0.1, v, 0.1, name=str(i)) for i, v in enumerate((0.8, 0.8, 0.5, 0.4, 0.3, 0.2, 0.2, 0.1, 0.1, 0.1))])
    # One in ten is asked for; the two at 0.8 cannot be parted, so none rings, and the rate that is reached says so.
    assert rate_at(level_for(0.1, levels), levels) == 0.0 and rate_at(level_for(0.2, levels), levels) == 0.2


@pytest.mark.parametrize("end,expected", [(135, False), (179, False), (180, True), (181, True)])
def test_by_the_end_allows_the_first_day_that_saw_all_of_it(end, expected):
    # Named on day 180. A change whose last day was 178 was already seen whole on day 179.
    assert judge(planted(0.1, 0.1, 0.9, end=end), 0.5).by_end is expected


def test_an_alarm_before_the_start_spoils_the_family():
    o = judge(planted(0.9, 0.9, 0.9), 0.5)
    assert (o.early, o.detected, o.identified, o.timely, o.lucky) == (True, None, None, False, False)
    # A visit on the start day has seen nothing of it.
    assert judge(planted(0.9, 0.9, 0.9, start=90), 0.5).early


def test_a_wrong_name_is_a_wrong_answer_and_a_later_one_earns_nothing():
    wrong = report(135, 0.9, what="unit-under-load")
    o = judge(planted(0.1, wrong, 0.9), 0.5)
    assert (o.detected, o.identified, o.corrected, o.timely, o.by_end) == (135, None, 180, False, False)
    assert judge(planted(0.1, 0.9, wrong_later := report(180, 0.9, what="service-shock")), 0.5).identified == 135 and wrong_later
    o = judge(planted(0.1, wrong, report(180, 0.9, what="service-shock")), 0.5)
    assert (o.detected, o.identified, o.timely) == (135, None, False)


def test_teams_are_those_of_the_unit_on_the_alarm_day():
    late = judge(planted(0.1, 0.1, report(180, 0.9, teams=(0, 1), start=110)), 0.5)
    assert (late.precision, late.recall, late.start_error) == (0.5, 1.0, 10)      # team 2 left on day 150
    # A visit on day 135 has seen days 0 to 134: a team that left on day 135 was still there.
    last = judge(replace(planted(0.1, report(135, 0.9, teams=(5,)), 0.9), struck=(Stay(5, 0, 135),)), 0.5)
    assert (last.precision, last.recall) == (1.0, 1.0)
    soon = judge(planted(0.1, report(135, 0.9, teams=(0,)), 0.9), 0.5)
    assert (soon.precision, soon.recall) == (1.0, 0.5)
    assert judge(planted(0.1, 0.9, 0.9), 0.5).precision == 0.0                    # the whole company is no place
    assert judge(planted(0.1, 0.9, 0.9, units=1), 0.5).precision is None


def test_declared_alarms_ignore_the_probability():
    case = planted(0.1, report(135, 0.2, alarm=True), report(180, 0.99, alarm=False))
    assert judge(case, None).identified == 135 and judge(case, 0.5).identified == 180


def test_the_two_false_alarm_counts_cannot_hide_each_other():
    early = [planted(0.9, 0.9, 0.9, name=str(i)) for i in range(2)] + [planted(0.1, 0.1, 0.1, name=f"n{i}") for i in range(8)]
    calm = [quiet(0.1, 0.1, 0.1, name=str(i)) for i in range(100)]
    assert false_alarms(early, calm, 0.5) == (0, 2)
    assert not within_budget(early, calm, 0.5, 0.1)
    assert within_budget(early, calm, 0.5, 0.2)


def test_an_idle_plant_is_not_counted_among_the_twins():
    cases = [quiet(0.9, 0.1, 0.1, kind="no-effect"), quiet(0.1, 0.1, 0.1)]
    assert false_alarms([], cases, 0.5) == (0, 0)
    s = summarise([], cases, 0.5, 0.1, 10)
    assert s["alarms_on_plants_without_effect"]["count"] == 1 and s["false_alarms"]["of"] == 1


def test_the_threshold_is_the_lowest_that_keeps_the_budget():
    calm = [quiet(0.1, i / 10, 0.1, name=str(i)) for i in range(10)]
    hit = [planted(0.0, 0.85, 0.9)]
    # Just above the second highest company, so that one of ten rings; then above the third.
    assert choose_threshold(hit, calm, 0.1) == np.nextafter(0.8, 1) and choose_threshold(hit, calm, 0.2) == np.nextafter(0.7, 1)
    assert choose_threshold([], [quiet(1.0, 1.0, 1.0)], 0.1) == NEVER


def test_the_summary():
    cases = [planted(0.1, 0.9, 0.9, name="a"), planted(0.1, 0.1, 0.9, name="b", readable=180, dose="strong", strength=3.0), planted(0.1, 0.1, 0.1, name="c")]
    s = summarise(cases, [quiet(0.9, 0.1, 0.1, natural=True), quiet(0.1, 0.1, 0.1, name="z")], 0.5, 0.1, 200)
    assert s["timely"]["value"] == pytest.approx(2 / 3) == s["timely_as_said"]["value"] and s["timely_by_chance"] == 0.0 and s["identified"]["value"] == pytest.approx(2 / 3)
    assert s["missed"]["value"] == pytest.approx(1 / 3)
    # Two of three are named on their readable day; the curve starts there and stays. The middle delay is therefore 0.
    assert s["within_days"]["share"][0] == s["within_days"]["share"][-1] == pytest.approx(2 / 3) and s["within_days"]["days"][:2] == [0, 5]
    assert s["delay_days"] == s["delay_from_look_days"] == {"families": 3, "named": 2, "median": 0}
    assert s["by_dose"]["strong"]["value"] == 1.0 and s["by_dose"]["weak"]["value"] == 0.5 and s["by_problem"].keys() == {"delivery-shock"}
    assert s["false_alarms"]["count"] == 1 and s["false_alarms_after_natural_event"] == {"count": 1, "of": 1, "interval": pytest.approx((0.025, 1.0))}
    assert s["within_budget"] is False
    with pytest.raises(ValueError, match="twice"):
        summarise([cases[0], cases[0]], [], 0.5, 0.1, 10)


@pytest.mark.parametrize("day,timely", [(135, True), (136, True), (165, True), (166, False)])
def test_timely_lasts_thirty_days_after_the_readable_one(day, timely):
    days = tuple(range(90, 200))
    case = replace(planted(0.1, 0.1, 0.1), said=standing([report(90, 0.1), report(day, 0.9)], days, PROBLEMS))
    o = judge(case, 0.5)
    assert (o.timely, o.identified, o.delay) == (timely, day, day - 135)


def test_the_delay_from_the_first_look_leaves_out_the_sleeping():
    # Readable on day 135. It slept from day 120 to day 170, saw nothing certain, and named it on day 175.
    days = tuple(range(90, 200))
    said_ = standing([report(90, 0.1), report(120, 0.1), report(170, 0.4), report(175, 0.9)], days, PROBLEMS)
    o = judge(replace(planted(0.1, 0.1, 0.1), said=said_), 0.5)
    assert (o.delay, o.delay_from_look) == (40, 5)


def test_an_answer_stands_until_the_next():
    days = tuple(range(90, 100))
    # The chances come in any order and are kept in one.
    a = standing([Report(92, 0.7, True, "service-shock", (3,), 80, (), {"service-shock": 0.7, "delivery-shock": 0.0, "unit-under-load": 0.0, "none": 0.3}),
                  Report(96, 0.2, False, None, None, None, (), {"none": 0.8, "delivery-shock": 0.1, "service-shock": 0.1, "unit-under-load": 0.0})], days, PROBLEMS)
    assert a.level.tolist() == [0] * 2 + [0.7] * 4 + [0.2] * 4 and a.alarm.tolist() == [False] * 2 + [True] * 4 + [False] * 4
    assert a.what.tolist() == [-1] * 2 + [1] * 4 + [-1] * 4 and [a.named(d) for d in (91, 92, 95, 96)] == [None, (3,), (3,), None]
    assert np.isnan(a.chances[:2]).all() and a.chances[5].tolist() == [0.3, 0, 0.7, 0] and np.flatnonzero(a.looked).tolist() == [2, 6]
    assert a.since.tolist() == [-1] * 2 + [80] * 4 + [-1] * 4


def test_naming_it_before_the_reference_reader_does_is_timely():
    assert judge(planted(0.1, 0.9, 0.9, readable=180), 0.5).timely
    assert not judge(planted(0.1, 0.1, 0.9, readable=90, start=80), 0.5).lucky


def test_the_headline_counts_the_companies_somebody_could_read():
    cases = [planted(0.1, 0.9, 0.9, name="hit"), planted(0.1, 0.9, 0.9, name="luck", twin=(0.1, 0.9, 0.1)),
             planted(0.1, 0.9, 0.9, name="unread", readable=None), planted(0.1, 0.1, 0.1, name="silent", readable=None)]
    s = summarise(cases, [], 0.5, 0.1, 10)
    assert (s["timely"]["value"], s["timely"]["families"]) == (0.5, 2) and s["timely_as_said"]["value"] == 1.0
    assert (s["identified_though_never_readable"]["value"], s["identified_though_never_readable"]["families"]) == (0.5, 2)
    assert s["lucky"]["count"] == 1 and s["timely_by_chance"] is None
    assert summarise(cases[2:], [], 0.5, 0.1, 10)["timely"] is None


def test_the_strength_for_one_half_is_where_the_curve_crosses():
    # 10 of 40 at strength 2 and 30 of 40 at strength 8: by symmetry one half at 4, their geometric middle.
    strengths, hits = [2.0] * 40 + [8.0] * 40, [True] * 10 + [False] * 30 + [True] * 30 + [False] * 10
    found = half_strength(strengths, hits, 200)
    assert found["value"] == pytest.approx(4.0) and found["low"] < 4 < found["high"] and found["families"] == 80
    assert half_strength(strengths, hits[::-1], 10) is None                       # a falling curve
    assert half_strength(strengths, [True] * 80, 10) is None and half_strength([], [], 10) is None
    assert half_strength(strengths, ([True] * 25 + [False] * 15) + ([True] * 35 + [False] * 5), 10) is None    # below the range tried


def test_two_runs_of_one_model_are_compared_company_by_company():
    first = [planted(0.1, 0.9, 0.9, name="a"), planted(0.1, 0.9, 0.9, name="b"), planted(0.1, 0.9, 0.9, name="c"), quiet(0.1, 0.1, 0.1, name="a")]
    again = [planted(0.1, 0.9, 0.9, name="a"), planted(0.1, 0.1, 0.9, name="b"),
             planted(0.1, report(135, 0.9, what="service-shock"), 0.9, name="c"), quiet(0.1, 0.9, 0.1, name="a"), quiet(0.1, 0.1, 0.1, name="only")]
    assert agreement(first, again) == {"companies": 4, "same_alarm": 3, "same_problem": 2, "same_time": 1}


def test_intervals():
    # The rule of three's exact form: 1 - 0.025 ** (1 / 36).
    assert share_interval(0, 36) == (0.0, pytest.approx(1 - 0.025 ** (1 / 36)))
    assert share_interval(36, 36)[1] == 1.0
    with pytest.raises(ValueError):
        share_interval(2, 1)
    same = family_interval({"a": [1.0, 1.0], "b": [1.0]}, 50)
    assert (same["value"], same["low"], same["high"], same["families"]) == (1.0, 1.0, 1.0, 2)
    # Two values of one family move together: the mean of a resample is 0, 0.5 or 1, never between.
    pair = family_interval({"a": [0.0, 0.0], "b": [1.0, 1.0]}, 4000)
    assert (pair["low"], pair["high"]) == (0.0, 1.0)
    assert paired_interval({"a": 1.0, "b": 0.0}, {"a": 0.0, "b": 0.0}, 10)["value"] == 0.5
    with pytest.raises(ValueError):
        paired_interval({"a": 1.0}, {"b": 1.0}, 10)


def test_a_stay_ends_before_its_last_day():
    assert [Stay(1, 10, 20).on(d) for d in (9, 10, 19, 20)] == [False, True, True, False]
    assert Stay(1, 0, None).on(719)


def test_no_company_sets_the_level_it_is_read_at():
    # Quiet companies whose highest chances are 0.1 to 0.9, and a budget of one in ten.
    calm = [quiet(0.05, i / 10, 0.05, name=f"q{i}") for i in range(1, 10)] + [quiet(0.0, 0.0, 0.0, name="q0")]
    hit = planted(0.0, 0.85, 0.9, name="p")
    ours, theirs = by_the_others([hit], calm, 0.1)
    rang = [q.family for q in theirs if q.said.alarm.any()]
    # Nine others allow none to ring, so the level is just above their highest: only the loudest company passes the others' level.
    # The struck company is read at the level of all ten, which lets one ring: just above 0.8.
    assert rang == ["q9"] and first_alarm(ours[0].said, None) == 135


def test_a_share_of_none_or_all_has_an_exact_interval_and_the_rest_are_curves_in_days():
    late = planted(0.1, 0.1, 0.9, name="late", start=100, readable=180)
    s = summarise([planted(0.1, 0.9, 0.9, name="soon"), late], [quiet(0.1, 0.1, 0.9)], 0.5, 0.1, 50, (100, 219))
    assert (s["timely"]["value"], s["timely"]["high"]) == (1.0, 1.0) and s["timely"]["low"] == pytest.approx(share_interval(2, 2)[0])
    assert s["within_days_of_start"]["share"][s["within_days_of_start"]["days"].index(35)] == 0.5 and s["days_from_start"]["median"] == 35
    assert s["by_start"].keys() == {"100 to 139", "140 to 179", "180 to 219"} and s["by_start"]["140 to 179"] is None and s["by_start"]["100 to 139"]["families"] == 2
    # One alarm on the last of 91 days watched.
    assert s["false_alarms_per_1000_days"] == pytest.approx(1000 / 91)


def test_the_middle_start_error_is_the_lower_one():
    unsure = planted(0.1, report(135, 0.9, what="service-shock"), 0.1, name="u")
    cases = [unsure] + [planted(0.1, 0.1, report(180, 0.9, start=100 + e), name=str(e)) for e in (1, 5, 30, 40)]
    s = summarise(cases, [quiet(0.1, 0.1, 0.1)], 0.5, 0.1, 10)
    assert s["start_error_days"] == {"families": 4, "median": 5}          # the lower of the two middle values


def test_an_interval_and_a_difference_by_hand():
    low, high = share_interval(3, 10)
    assert (low, high) == (pytest.approx(0.06674, abs=1e-5), pytest.approx(0.65245, abs=1e-5))
    assert paired_interval({"a": 0.5}, {"a": 0.2}, 5)["value"] == pytest.approx(0.3)
    wide = family_interval({str(i): [float(i)] for i in range(1000)}, 4000)
    # The mean's standard error is 288.7 / sqrt(1000) = 9.13; 95% is 1.96 of them on each side.
    assert wide["high"] - wide["low"] == pytest.approx(2 * 1.96 * 9.13, rel=0.06)
    for empty in ({}, {"a": []}):
        with pytest.raises(ValueError):
            family_interval(empty, 5)


def test_siblings_weigh_as_one_company():
    # Four siblings of one company found, one company missed: the share is 4 in 5, and either company may be drawn twice.
    found = [replace(planted(0.1, 0.9, 0.9, name=str(i)), company="a") for i in range(4)] + [planted(0.1, 0.1, 0.1, name="z")]
    s = summarise(found, [quiet(0.1, 0.1, 0.1)], 0.5, 0.1, 500)["timely"]
    assert (s["value"], s["families"], s["low"], s["high"]) == (0.8, 5, 0.0, 1.0)


def test_a_rise_with_strength_by_hand():
    # Strengths 1 and e, two companies each, found 0 of 2 and 2 of 2: (1/2 x 2) / sqrt(1/4 x 1) = 2 standard errors.
    assert rises([1, 1, np.e, np.e], [False, False, True, True]) == pytest.approx(norm.sf(2))
    assert rises([1, 1, np.e, np.e], [True, True, False, False]) == pytest.approx(norm.sf(-2))
    assert rises([2, 2], [True, False]) is rises([1, 2], [True, True]) is rises([], []) is None


def test_how_often_one_value_is_above_another():
    def apart(a, b, of=str):
        return told_apart([(of(i), v) for i, v in enumerate(a)], [(of(-1 - i), v) for i, v in enumerate(b)], 500)
    assert apart([1, 2], [0]) == {"value": 1.0, "low": 1.0, "high": 1.0} and apart([1], [1])["value"] == 0.5
    mixed = apart([0, 3], [1, 2])
    assert (mixed["value"], mixed["low"], mixed["high"]) == (0.5, 0.0, 1.0)
    # Twenty companies a side with no difference: the interval holds a coin. A clear one leaves it.
    rng = np.random.default_rng(1)
    same, clear = apart(rng.normal(size=20), rng.normal(size=20)), apart(rng.normal(2, size=20), rng.normal(size=20))
    assert same["low"] < 0.5 < same["high"] and 0.5 < clear["low"] < clear["value"] < clear["high"] <= 1
    # Siblings go together: one company with every value has nothing to resample.
    alone = apart([0, 3], [1, 2], of=lambda _: "one")
    assert alone["low"] == alone["high"] == alone["value"]


def test_the_first_name_an_alarm_gives():
    other = report(135, 0.9, what="service-shock")
    assert judge(planted(0.1, other, 0.9), 0.5).first == "service-shock" and judge(planted(0.1, other, 0.9), 0.5).identified is None
    # None after an alarm before the start, on a company whose twin rang too, or without any.
    assert judge(planted(0.9, 0.9, 0.9), 0.5).first is judge(planted(0.1, 0.9, 0.9, twin=(0.9, 0.1, 0.1)), 0.5).first is judge(planted(0.1, 0.1, 0.1), 0.5).first is None


def test_every_interval_draws_as_many_times_as_the_release_says(monkeypatch):
    rng = np.random.default_rng(1)
    a, b = ([(f"{side}{i}", float(v)) for i, v in enumerate(rng.normal(size=60))] for side in "ab")
    assert told_apart(a, b, 1000) != told_apart(a, b, 3000)
    strengths = list(np.repeat([1.5, 2.0, 3.0, 6.0], 20))
    hits = [bool(v) for v in rng.random(80) < np.repeat([0.2, 0.4, 0.6, 0.9], 20)]
    assert half_strength(strengths, hits, 1000) != half_strength(strengths, hits, 3000)
    # The primary comparison matches the level once for its own value, and again in every draw.
    asked = []
    monkeypatch.setattr(results, "level_for", lambda share, levels: asked.append(share) or level_for(share, levels))
    calm, struck = [quiet(0.1, 0.2, 0.3, name="q")], [planted(0.1, 0.9, 0.9, name="f")]
    results.primary(struck, calm, "rival", (struck, calm), levels_by_count(calm), 1234)
    assert len(asked) == 1 + 1234


def test_the_primary_comparison_takes_both_sides_as_said():
    """A program that also rings on the twin earns nothing in its own row, and its hit still stands against a model's, whose twin nobody asks about."""
    calm = [quiet(0.1, 0.2, 0.3, name="q")]
    rings_on_both = planted(0.1, 0.9, 0.9, name="f", twin=(0.1, 0.9, 0.9))
    level = levels_by_count(calm)[0]
    assert not judge(rings_on_both, level).timely and judge(rings_on_both, level).timely_as_said
    p = results.primary([planted(0.1, 0.9, 0.9, name="f")], calm, "rival", ([rings_on_both], calm), levels_by_count(calm), 50)
    assert p["rival"] == 1.0 and p["value"] == p["model"] - 1.0


def test_hits_that_rest_on_the_end_day_alone_are_counted_beside_the_second_headline():
    # The right name first comes on day 180, in companies whose change is over from day 179, 180 and 225 on.
    ended, that_day, later = (planted(0.1, 0.1, 0.9, name=n, end=e, readable=180) for n, e in (("a", 179), ("b", 180), ("c", 225)))
    assert [judge(p, 0.5).on_the_end_day for p in (ended, that_day, later)] == [False, True, False]
    calm = [quiet(0.1, 0.1, 0.1, name="q")]
    s = summarise([ended, that_day, later], calm, 0.5, 0.1, 50)
    assert s["identified_by_end"]["value"] == pytest.approx(2 / 3) and s["on_the_end_day"] == {"credited": 1, "as_said": 1}
    # One that rang on the twin first is a hit as said, and earns the program nothing.
    lucky = planted(0.1, 0.1, 0.9, name="d", end=180, readable=180, twin=(0.9, 0.9, 0.9))
    assert summarise([lucky], calm, 0.5, 0.1, 50)["on_the_end_day"] == {"credited": 0, "as_said": 1}
    pair = [that_day, later], calm, "rival", ([that_day, later], calm), levels_by_count(calm), 50
    assert "on_the_end_day" not in results.primary(*pair) and results.primary(*pair, second=True)["on_the_end_day"] == {"model": 1, "rival": 1}
