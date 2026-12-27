from math import comb

import numpy as np
import pytest
from fake import FakeCompanies, ints
from scipy.stats import hypergeom

from topaus_bench.design import Plant
from topaus_bench.record import Record, standing
from topaus_bench.signals import LIMIT, NOTHING, OUTCOME_DAYS, OUTCOMES, WINDOWS, Owners, Watch, both, fewer_tail, lower_tail, more_tail, outcomes, share_tail, standard, trailing
from topaus_bench.times import (
    DRIFT_LEVEL, MATERIAL_DAYS, MATERIAL_GAP, MATERIAL_OUTCOMES, Distance, Drift, customer_consequence, first_difference, gaps, material, quiet_threshold, readable, widest)


def at(record, day=None):
    """A record read on one day, by default its last."""
    return Watch(record, [day or record.days])


def reading(watch, problem, teams):
    return float(watch.of(problem, [teams]).reading[0])


NO_DRIFT = Drift((0.0,), dict.fromkeys(OUTCOMES, 0.0), 0.0)


def distance(start, rows, shortfall=None, **found):
    flat = (0.0,) * len(rows)
    return Distance(start, tuple(rows), {k: tuple(found.get(k, flat)) for k in NO_DRIFT.gaps}, tuple(shortfall or flat))


def test_trailing_sums():
    assert trailing(np.array([1.0, 2, 3, 4]), 2).tolist()[1:] == [3, 5, 7]
    assert np.isnan(trailing(np.array([1.0, 2]), 3)).all()


def test_outcomes_read_thirty_days():
    r = Record(31, {
        "activity": ints(day=[0, 30, 30], what=[1, 1, 0], done=[100, 50, None], returned=[10, None, None], entity=[0] * 3, failed=[0] * 3),
        "finances": ints(day=list(range(31)), revenue=[2] * 31, cash=[0] * 31),
        "headcount": ints(day=list(range(31)), present=[10] * 30 + [40]),
    })
    o = outcomes(r, [])
    assert o["work_delivered"][29:].tolist() == [90, 50]
    assert o["revenue"][29:].tolist() == [60, 60]
    assert o["people"][29:].tolist() == [10, 11]


def test_the_share_test_is_fishers():
    # One row by hand: 3 events in 5 recent trials, 1 in 5 earlier. P(3 or 4 of the 4 events are recent)
    # is [C(5,3) C(5,1) + C(5,4)] / C(10,4) = 55 / 210. No recent event is certain to be reached.
    assert share_tail([3, 0], [1, 0], [5, 5], [5, 5]).tolist() == pytest.approx([55 / 210, 1.0])
    # Against an independent implementation, near and far in the tail.
    rng = np.random.default_rng(0)
    n1, n0 = rng.integers(1, 3000, 2000), rng.integers(1, 30000, 2000)
    x1, x0 = rng.binomial(n1, rng.choice([0.02, 0.1, 0.3], 2000)), rng.binomial(n0, 0.1)
    assert share_tail(x1, x0, n1, n0) == pytest.approx(np.where(x1 > 0, hypergeom.sf(x1 - 1, n1 + n0, x1 + x0, n1), 1.0), rel=1e-6, abs=1e-12)


def test_a_team_that_has_done_nothing_yet_is_unremarkable():
    assert share_tail(0, 0, 0, 0) == more_tail(np.array(0), 0, 0, 0) == share_tail(0, 5, 0, 5) == 1.0
    r = struck("delivery-shock", 155, 200, {1}, [0, 0, 0], 0.2)
    late = at(Record(200, {**r.tables, "queues": ints(day=[0, 0, 0, 199], queue=range(4), owner_family=[1] * 4, owner=range(4), kind=[0] * 4)}))
    assert reading(late, "delivery-shock", [3]) == -LIMIT and late.scan("delivery-shock").teams[0].tolist() == [False, True, False, False]


def test_a_team_does_not_exist_before_its_first_day():
    r = struck("delivery-shock", 155, 200, {1}, [0, 0, 0], 0.2)
    w = Watch(Record(200, {**r.tables, "queues": ints(day=[0, 0, 150], queue=range(3), owner_family=[1] * 3, owner=range(3), kind=[0] * 3)}), [150, 151])
    assert w.alone("delivery-shock")[2].tolist() == [[True, True], [True, True], [False, True]]
    assert w.of("delivery-shock", [[2], [2]]).reading[0] == NOTHING


def test_the_rate_test_is_the_exact_binomial():
    # 3 of 4 events on the last of three days: 4 (1/3)^3 (2/3) + (1/3)^4 = 9 / 81.
    assert more_tail(np.array([3]), np.array([1]), np.array([1]), np.array([2])).tolist() == pytest.approx([9 / 81])


def test_a_reading_pays_for_its_looks():
    assert standard(np.array([0.025]))[0] == pytest.approx(1.959964, abs=1e-6)
    assert standard(np.array([0.0125]), 2)[0] == pytest.approx(1.959964, abs=1e-6)
    assert standard(np.array([0.0, 1.0])).tolist() == [38.0, -38.0]


def test_a_gap_is_a_share_of_the_twin():
    def company(present):
        return Record(30, {"headcount": ints(day=list(range(30)), present=[present] * 30)})
    def between(a, b):
        return gaps(outcomes(a, []), outcomes(b, []))

    g = between(company(90), company(100))
    assert g["people"][28] == 0.0 and g["people"][29] == pytest.approx(0.1)
    assert between(company(5), company(0))["people"][29] == np.inf
    assert (g["revenue"] == 0).all()


def test_widest_needs_the_days_in_a_row():
    assert widest([0.2, 0.2, 0.0, 0.3, 0.1], days=2) == 0.2
    assert widest([0.2], days=2) == 0.0


def test_material_starts_the_thirty_days_and_beats_the_faint_change():
    gap = [0.0] * 50 + [0.05] * 30 + [0.0] * 20
    d = distance(40, [0] * 100, revenue=gap)
    assert material(d, NO_DRIFT) == (50, "revenue")
    assert material(distance(40, [0] * 100, revenue=[0.0] * 50 + [0.05] * 29 + [0.0] * 21), NO_DRIFT) == (None, None)
    assert material(d, Drift((0.0,), {**NO_DRIFT.gaps, "revenue": 0.05}, 0.0)) == (None, None)
    both = distance(40, [0] * 100, revenue=gap, people=[0.0] * 45 + [0.06] * 55)
    assert material(both, NO_DRIFT) == (45, "people")


def test_the_customer_consequence_is_the_first_lower_revenue_beyond_a_faint_change():
    d = distance(2, [0] * 6, shortfall=[0.0, 0.0, 0.0, 0.01, 0.0, 0.03])
    assert customer_consequence(d, NO_DRIFT) == 3
    assert customer_consequence(d, Drift((0.0,), NO_DRIFT.gaps, 0.01)) == 5
    assert customer_consequence(d, Drift((0.0,), NO_DRIFT.gaps, 0.03)) is None


def test_only_less_revenue_is_a_shortfall():
    def company(late):
        return Record(33, {"finances": ints(day=list(range(33)), revenue=[10] * 31 + [late] * 2, cash=[0] * 33), "headcount": ints(day=[0], present=[1])})
    less = Distance.between(company(4), company(10), 31, []).shortfall
    assert less[:31] == (0.0,) * 31 and less[31:] == pytest.approx((6 / 300, 12 / 300))
    assert max(Distance.between(company(40), company(10), 31, []).shortfall) <= 0


def test_first_difference_counts_from_the_start():
    d = distance(2, [0, 0, 1, 0, 5])
    assert first_difference(d, NO_DRIFT) == 2
    assert first_difference(d, Drift((1.0, 1.0, 1.0), NO_DRIFT.gaps, 0.0)) == 4
    assert first_difference(d, Drift((9.0,), NO_DRIFT.gaps, 0.0)) is None


def test_drift_is_the_high_percentile_by_days_since_the_start():
    d = Drift.measure([distance(1, [0, 1, 1]), distance(0, [0, 3, 0], people=[0.1] * 3)])
    assert d.rows == (1.0, 3.0, 3.0)
    assert d.gaps["people"] == 0.0           # three days are no thirty
    with pytest.raises(ValueError):
        Drift.measure([])


def test_a_difference_before_the_start_is_an_error():
    source = FakeCompanies()
    shock = Plant("delivery-shock", 0, 40, 30, strength=8.0)
    planted, twin = (source.record("x", 1, 90, shock, side) for side in ("planted", "twin"))
    assert Distance.between(planted, twin, 40, []).rows[40] > 0
    with pytest.raises(ValueError, match="before the start"):
        Distance.between(planted, twin, 60, [])


def test_readable_is_strictly_after_the_start():
    days, calm = np.array([90, 91, 92]), np.zeros(3)
    assert readable(days, np.array([9.0, 1, 5]), calm, 90, 2.0) == 92 and readable(days, np.array([9.0, 9, 5]), calm, 90, 2.0) == 91
    assert readable(days, np.array([9.0, 2, 2]), calm, 90, 2.0) is None


@pytest.mark.parametrize("rang,expected", [(225, 180), (180, None), (135, None), (90, None)])
def test_what_the_twin_shows_too_is_not_readable(rang, expected):
    days = np.array([90, 135, 180, 225])
    assert readable(days, np.array([0.0, 1, 5, 5]), 9.0 * (days == rang), 100, 2.0) == expected


def test_the_quiet_threshold_lets_a_tenth_pass():
    readings = [float(x) for x in range(20)]
    t = quiet_threshold(readings, 0.1)
    assert t == 17.0 and sum(r > t for r in readings) == 2
    assert quiet_threshold([1.0, 2.0], 0.1) == 2.0


def test_readings_find_the_struck_unit():
    source = FakeCompanies()
    shock = at(source.record("x", 1, 90, Plant("delivery-shock", 0, 45, 45, strength=3.0), "planted"))
    assert shock.owners.queues[0, 0].keys() >= {0} and reading(shock, "delivery-shock", [0, 2]) > 10 > abs(reading(shock, "delivery-shock", [1, 3])) * 2
    load = at(source.record("x", 1, 200, Plant("unit-under-load", 1, 155, 45, strength=11.0), "planted"))
    assert reading(load, "unit-under-load", [1, 3]) > 3 > reading(load, "unit-under-load", [0, 2])


def test_a_day_read_among_many_is_that_day_read_alone():
    """The answer for a day uses nothing dated later: cut the record there and it says the same, for every reading."""
    source, teams, lists = FakeCompanies(), [1, 3], {}
    for problem in ("delivery-shock", "unit-under-load", *WHOLE):
        long = source.record("x", 2, 400, Plant(problem, None if problem in WHOLE else 1, 220, 150, strength=4.0), "planted")
        whole = Watch(long, range(90, 401))
        for day in (90, 137, 221, 300, 400):
            alone, i = Watch(standing(long, day, lists), [day]), day - 90
            for one, all_ in ((alone.scan(problem), whole.scan(problem)), (alone.strongest(problem), whole.strongest(problem)),
                              (alone.of(problem, [teams]), whole.of(problem, [teams] * 311))):
                assert one.reading[0] == all_.reading[i] and one.since[0] == all_.since[i] and (one.teams[0] == all_.teams[i]).all()
            (height, since), (heights, sinces) = alone.cusum(problem), whole.cusum(problem)
            assert height[:, 0] == pytest.approx(heights[:, i]) and (since[:, 0] == sinces[:, i]).all()


def test_who_owns_a_queue_or_a_project():
    r = Record(60, {
        "roster": ints(person=[1, 2, 3, 4], team=[5, 5, 6, 6]),
        # Project 0: two people of team 5, one of team 6, who later leaves. Project 1: one of each, so the lower team.
        "project_staff": ints(day=[1] * 4 + [59] * 3, project=[0, 0, 0, 0, 1, 1, 2], change=[0, 0, 0, 1, 0, 0, 0], person=[1, 2, 3, 3, 4, 1, 9]),
        "queues": ints(day=[0, 1, 59, 59], queue=[70, 71, 72, 73], owner_family=[1, 2, 2, 2], owner=[6, 0, 1, 2], kind=[0] * 4),
    })
    w = at(r)
    # Project 2 is staffed by somebody no longer on the roster, so nobody owns it.
    assert w.owners.homes == {0: 5, 1: 5} and dict(w.owners.queues) == {(6, 0): {70: 0}, (5, 0): {71: 1, 72: 59}}
    # Told where they were on the day it opened, it reads that instead.
    assert Owners(r, {0: 6, 1: None}).homes == {0: 6}
    # Team 5 opened one project in the last 15 days and one in the 45 before them; team 6 opened none.
    tail = more_tail(np.array(1), 1, 15, 45)
    assert reading(w, "unit-under-load", [5]) == pytest.approx(float(standard(tail, 2))) and reading(w, "unit-under-load", [6]) == -LIMIT


def test_people_who_left_still_say_whose_project_it_was():
    r = Record(9, {
        "roster": ints(person=[1], team=[5]),
        "people": ints(day=[4, 5, 6], change=[1, 1, 0], person=[2, 3, 1], team=[6, 6, 7]),
        "project_staff": ints(day=[0] * 4, project=[0] * 4, change=[0, 0, 0, 1], person=[1, 2, 3, 1]),
    })
    assert Owners(r).homes == {0: 6}


def test_an_unknown_owner_is_an_error_not_a_silence():
    with pytest.raises(ValueError, match="unknown kind, 0"):
        Owners(Record(1, {"queues": ints(day=[0], queue=[1], owner_family=[0], owner=[0], kind=[0])}))


def test_a_series_that_ends_early_is_filled_with_nothing():
    r = Record(40, {"finances": ints(day=[0], revenue=[7], cash=[0])})
    assert outcomes(r, [])["revenue"].tolist()[29:] == [7] + [0] * 10


def test_a_gap_on_the_start_day_is_material():
    assert material(distance(50, [0] * 80, revenue=[0.0] * 50 + [0.05] * 30), NO_DRIFT) == (50, "revenue")
    assert material(distance(51, [0] * 80, revenue=[0.0] * 50 + [0.05] * 30), NO_DRIFT) == (None, None)
    # The day before the start has no full window either: nothing is missing at the edge.
    empty = outcomes(Record(30, {}), [])
    assert gaps(empty, empty)["people"].tolist() == [0.0] * 30


def test_the_registered_rules():
    """Changing one of these changes a registered rule; it needs a new registration."""
    assert (WINDOWS, OUTCOME_DAYS, OUTCOMES) == (
        (15, 45, 90, 180), 30, ("revenue", "people", "work_delivered", "unit_work_delivered", "failed_tasks", "unit_failed_tasks", "cash"))
    assert MATERIAL_OUTCOMES == ("revenue", "people", "work_delivered")
    assert (MATERIAL_GAP, MATERIAL_DAYS, DRIFT_LEVEL) == (0.05, 30, 0.95)


def test_the_struck_units_own_work_is_told_apart():
    r = Record(30, {
        "activity": ints(day=[0, 1, 2], what=[1, 1, 1], owner=[2, 2, 2], entity=[70, 71, 70], done=[100, 40, 10], returned=[5, 0, None], failed=[1, 2, None]),
        "queues": ints(day=[0, 0], queue=[70, 71], owner_family=[1, 1], owner=[4, 5], kind=[0, 0]),
        "finances": ints(day=list(range(30)), revenue=[0] * 30, cash=[60] * 30),
    })
    o = {name: values[29] for name, values in outcomes(r, [4]).items()}
    assert o == {"revenue": 0, "people": 0, "work_delivered": 145, "unit_work_delivered": 105, "failed_tasks": 3, "unit_failed_tasks": 1, "cash": pytest.approx(60)}


def test_only_the_registered_outcomes_make_damage_material():
    gap = [0.5] * 60
    assert material(distance(0, [0] * 60, cash=gap, failed_tasks=gap, unit_work_delivered=gap), NO_DRIFT) == (None, None)
    assert material(distance(0, [0] * 60, people=gap), NO_DRIFT) == (0, "people")


def test_the_longest_look_wins_when_the_change_is_slow():
    # One failure more in every hundred tasks for the last 90 days: too little for 45 days, enough for 90.
    days = list(range(300))
    r = Record(300, {
        "activity": ints(day=days, what=[1] * 300, owner=[2] * 300, entity=[7] * 300, n=[100] * 300,
                         failed=[2 if d % 2 else 3 for d in days[:210]] + [4 if d % 2 else 3 for d in days[210:]]),
        "queues": ints(day=[0], queue=[7], owner_family=[1], owner=[0], kind=[0]),
    })
    best = Watch(r, [15, 300]).of("delivery-shock", [[0], [0]])
    assert best.since[1] == 300 - 90 and best.reading[1] > 3 and best.reading[0] == 0      # fifteen days leave nothing to compare with


def struck(problem, start, days, teams, kinds, share, seed=1):
    """A hundred tasks a day a team, one in twenty failing, and `share` of them from `start` in some teams."""
    rng = np.random.default_rng(seed)
    n = len(kinds)
    p = np.array([[share if d >= start and t in teams else 0.05 for t in range(n)] for d in range(days)])
    return Record(days, {
        "activity": ints(day=np.repeat(range(days), n), what=[1] * days * n, owner=[2] * days * n, entity=list(range(n)) * days,
                         n=[100] * days * n, failed=rng.binomial(100, p).ravel()),
        "queues": ints(day=[0] * n, queue=range(n), owner_family=[1] * n, owner=range(n), kind=kinds)})


def test_a_problem_is_read_only_in_the_work_it_strikes():
    # Teams 0 and 1 build, 2 and 3 serve; the service work of team 2 starts to fail.
    w = at(struck("service-shock", 150, 200, {2}, [0, 0, 1, 1], 0.2))
    assert w.owners.doing("delivery-shock").keys() == {0, 1} and w.owners.doing("service-shock").keys() == {2, 3}
    assert reading(w, "service-shock", [0, 2]) == reading(w, "service-shock", [2]) > 10 > 3 > reading(w, "delivery-shock", [0, 2])


def test_the_scan_finds_the_group_that_moved_together():
    r = struck("delivery-shock", 155, 200, {1, 4, 6}, [0] * 8, 0.07)
    found = at(r).scan("delivery-shock")
    assert found.teams[0, [1, 4, 6]].all() and found.since[0] == 155 and found.reading[0] > 3
    assert found.reading[0] > max(reading(at(r), "delivery-shock", [t]) for t in range(8)) - 1
    calm = [at(struck("delivery-shock", 999, 200, (), [0] * 8, 0, seed)).scan("delivery-shock").reading[0] for seed in range(20)]
    assert sorted(calm)[-2] < 3                       # it pays for the groups it tried
    assert at(r).scan("service-shock").reading[0] == at(r, 15).scan("delivery-shock").reading[0] == NOTHING


def test_the_scan_pays_for_the_groups_there_were_that_day():
    # By hand on one day: every leading group, its exact test, and all groups of its size times the windows.
    r = struck("delivery-shock", 155, 200, {1, 4}, [0] * 5, 0.12)
    failed, tasks = (r.column("activity", c).reshape(200, 5).T.astype(float) for c in ("failed", "n"))
    best = -np.inf
    for w in WINDOWS:
        x1, x0, n1, n0 = failed[:, -w:].sum(1), failed[:, :-w].sum(1), tasks[:, -w:].sum(1), tasks[:, :-w].sum(1)
        order = np.argsort(-((x1 + 0.5) / (n1 + 1) / ((x0 + 0.5) / (n0 + 1))), kind="stable")
        for k in range(1, 6):
            g = order[:k]
            best = max(best, float(standard(hypergeom.sf(x1[g].sum() - 1, (n1 + n0)[g].sum(), (x1 + x0)[g].sum(), n1[g].sum()), comb(5, k) * len(WINDOWS))))
    assert at(r).scan("delivery-shock").reading[0] == pytest.approx(best, rel=1e-6)


def test_the_cumulative_sum_by_hand():
    # The first 90 days fail 5 in 100. Then ten days at 10 in 100, each worth 10 ln 2 + 90 ln(0.9 / 0.95).
    days = 100
    r = Record(days, {"activity": ints(day=range(days), what=[1] * days, owner=[2] * days, entity=[0] * days, n=[100] * days, failed=[5] * 90 + [10] * 10),
                      "queues": ints(day=[0], queue=[0], owner_family=[1], owner=[0], kind=[0])})
    usual = 450.5 / 9001
    step = 10 * np.log(2) + 90 * np.log((1 - 2 * usual) / (1 - usual))
    height, since = Watch(r, [90, 91, 100]).cusum("delivery-shock")
    assert height.tolist() == [pytest.approx([0, step, 10 * step])] and since[0, 1:].tolist() == [90, 90]
    assert at(r).cusum("unit-under-load")[0].tolist() == [[0.0]] and at(r).cusum("service-shock")[0].shape == (0, 1)


WHOLE = ("customers-harder-to-keep", "fewer-projects", "hiring-stalls", "market-turns-cold", "sales-stop-closing", "service-cost-jump")


def test_fewer_events_than_chances_by_hand():
    # Four events, one of them recent, though the recent half held three quarters of the chances:
    # P(0 or 1 of 4 at 3/4) = 1/256 + 12/256. No event at all says nothing.
    rows = fewer_tail(np.array([1, 0, 1]), np.array([3, 0, 2]), np.array([3, 3, 0]), np.array([1, 1, 5]))
    assert rows.tolist() == pytest.approx([13 / 256, 1.0, 1.0])


def test_the_indicator_test_is_students():
    days, values = np.array([0, 30, 60, 90]), np.array([1.0, 2, 3, -2])
    # Old mean 2 with squares adding to 2 over 2 degrees, new value -2: t = -4 / sqrt(1 + 1/3).
    t = -4 / np.sqrt(4 / 3)
    assert lower_tail(days, values, 90) == pytest.approx(0.5 + t / (2 * np.sqrt(2 + t * t)))
    assert lower_tail(days, values, 91) == lower_tail(days, values, 0) == lower_tail(days[:2], values[:2], 30) == 1.0
    assert lower_tail(days, np.array([1.0, 1, 1, 1]), 90) == 1.0 and lower_tail(days, np.array([1.0, 1, 1, 0]), 90) == 0.0
    assert both(np.array([0.1]), 0.2)[0] == pytest.approx(0.02 * (1 - np.log(0.02))) and np.isfinite(both(np.array([0.0]), 0.0))[0]


@pytest.mark.parametrize("problem", WHOLE)
def test_a_problem_of_the_whole_company_shows_in_its_own_reading(problem):
    source, draws = FakeCompanies(), range(1, 6)
    planted, twin = ([at(source.record("x", i, 400, Plant(problem, None, 220, 180, strength=5.0), side)) for i in draws] for side in ("planted", "twin"))
    said, calm = ({p: float(np.median([reading(w, p, []) for w in of])) for p in WHOLE} for of in (planted, twin))
    assert said[problem] > 3 and max(calm.values()) < 1
    # Only the two that both cut signings are alike, and the market's own indicator tells them apart.
    alike = {"market-turns-cold", "sales-stop-closing"}
    assert all(z < 1 for p, z in said.items() if p != problem and not {p, problem} <= alike)
    assert max(said, key=said.get) == problem
    # The scan and the sum read the same single group.
    one = planted[0]
    assert not one.scan(problem).teams.any() and one.scan(problem).reading[0] == reading(one, problem, [])
    height, day = np.median([[v[0, 0] for v in w.cusum(problem)] for w in planted], axis=0)
    assert (height, day) == (0.0, 0) if problem == "market-turns-cold" else height > 5 and abs(day - 220) < 45


def test_open_seats_are_those_planned_less_the_people_and_those_hired():
    r = Record(6, {"headcount": ints(day=range(6), present=[70, 70, 70, 71, 71, 71]),
                   "company_log": ints(day=[1, 2, 4], kind=[5, 0, 5], subject=[73, 0, 171], until=[None, 3, None])})
    open_, planned = at(r)._open_seats
    # Before a plan nothing is known. Hired on day 2, a seat is taken before anybody sits in it. A seventh of 71 people at most.
    assert planned.tolist() == [0, 1, 1, 1, 1, 1] and open_.tolist() == pytest.approx([0, 3, 2, 2, 71 / 7, 71 / 7])


def test_the_whole_company_is_every_team():
    o = outcomes(FakeCompanies().record("x", 1, 60, None, "twin"), None)
    assert o["unit_work_delivered"][59] == o["work_delivered"][59] and o["unit_failed_tasks"][59] == o["failed_tasks"][59] > 0
