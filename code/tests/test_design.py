import hashlib
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from topaus_bench.design import Plant, Release, companies, episode_id, families

RELEASES = Path(__file__).parents[1] / "releases"
RELEASE = Release.read(RELEASES / "development.json")
LOADS = replace(RELEASE, problems={"unit-under-load": {**RELEASE.problems["delivery-shock"], "measure": "extra_projects", "max_strength": 3.0, "least_person_days": 11_000,
                                                       "doses": {"weak": {"size": 1, "days": 270}}}})


def test_the_matrix_is_full_and_repeats():
    a = list(families(RELEASE, "development", b"development"))
    assert a == list(families(RELEASE, "development", b"development"))
    assert len(a) == 3 * 4 * 40              # recipes, doses, replicates
    assert len({f.id for f in a}) == len({f.draw for f in a}) == len(a)
    assert sum(f.faint for f in a) == 480 / 6
    for f in a:
        assert 120 <= f.plant.start <= 450 and 0 <= f.plant.unit < RELEASE.recipes[f.recipe]


def test_a_faint_family_is_its_own_problem_barely_changed():
    f = next(families(RELEASE, "development", b"k"))
    for problem in ("delivery-shock", "service-shock"):
        assert replace(f, plant=replace(f.plant, problem=problem)).faint_plant() == Plant(problem, f.plant.unit, f.plant.start, 180, strength=1.02)
    load = replace(f, plant=Plant("unit-under-load", 0, 200, 270, extra_projects=2.0))
    assert load.faint_plant().problem == "delivery-shock"


def test_a_second_problem_is_configuration():
    shock = RELEASE.problems["delivery-shock"]
    two = replace(RELEASE, problems={"delivery-shock": shock, "service-shock": {**shock, "doses": {"2x": {"size": 2.0, "days": 180}}}})
    assert {f.plant.problem for f in families(two, "sealed", b"k")} == {"delivery-shock", "service-shock"}
    assert two.shares("sealed", "series-a-product@1") == {"delivery-shock": 0.8, "service-shock": 0.2} and RELEASE.shares("sealed", "series-a-product@1") == {"delivery-shock": 1.0}


def test_a_problem_of_the_whole_company_has_no_unit_and_stays_in_its_recipes():
    rule = RELEASE.problems["delivery-shock"]
    some = replace(RELEASE, problems={"delivery-shock": rule, "hiring-stalls": rule, "fewer-projects": {**rule, "recipes": ["growth-product@1"]}})
    found = list(families(some, "development", b"k"))
    assert {(f.plant.problem, f.plant.unit is None) for f in found} == {("delivery-shock", False), ("hiring-stalls", True), ("fewer-projects", True)}
    assert {f.recipe for f in found if f.plant.problem == "fewer-projects"} == {"growth-product@1"}
    assert some.possible("series-a-product@1") == ("delivery-shock", "hiring-stalls")
    assert some.shares("sealed", "series-a-product@1") == {"delivery-shock": 0.5, "hiring-stalls": 0.5}
    assert set(some.shares("sealed", "growth-product@1").values()) == {1 / 3}
    # A problem more moves no company of another.
    same = lambda f: (f.id, f.draw, f.plant, f.shown)  # noqa: E731
    assert set(map(same, families(RELEASE, "development", b"k"))) < set(map(same, found))
    for wrong in (("hiring-stalls", 0), ("delivery-shock", None)):
        with pytest.raises(ValueError, match="names"):
            Plant(*wrong, 200, 90, strength=2.0)
    for recipes in ([], ["seed-product@2"]):
        with pytest.raises(ValueError, match="recipe"):
            replace(RELEASE, problems={"fewer-projects": {**rule, "recipes": recipes}})


def siblings(companies=40):
    """Two shocks and a stall in every company, and projects in Growth alone."""
    rule = {k: v for k, v in RELEASE.problems["delivery-shock"].items() if k != "replicates"}
    problems = {"delivery-shock": rule, "service-shock": rule, "hiring-stalls": rule, "fewer-projects": {**rule, "recipes": ["growth-product@1"]}}
    return replace(RELEASE, problems=problems, siblings={"companies": {"development": companies, "sealed": companies},
                                                         "shown": dict.fromkeys(problems, ["1.5x", "1.7x"])})


def test_siblings_are_one_company_with_each_problem_in_turn():
    found = list(families(siblings(), "sealed", b"k"))
    groups = companies(found)
    assert len(groups) == 3 * 40 and Counter(map(len, groups)) == {3: 80, 4: 40} and len({f.id for f in found}) == len(found)
    for group in groups:
        assert len({(f.recipe, f.draw, f.plant.start, f.half, f.numbers["twin"], episode_id(b"k", f, "twin")) for f in group}) == 1
        assert [f.plant.problem for f in group] == list(siblings().possible(group[0].recipe)) and len({episode_id(b"k", f, "planted") for f in group}) == len(group)
        assert len({f.plant.unit for f in group if f.plant.unit is not None}) == 1
        # One sibling is shown, or the company without a change.
        assert sorted(f.shown for f in group) in (["twin"] * len(group), ["neither"] * (len(group) - 1) + ["planted"])
    assert len({g[0].draw for g in groups}) == len(groups)
    # Programs meet every dose of every problem alike, but for the shown ones, which keep to their own doses.
    met = [f for f in found if f.shown == "planted"]
    assert len(met) == 60 and {f.dose for f in met} == {"1.5x", "1.7x"} and {f.dose for f in found} == set(RELEASE.problems["delivery-shock"]["doses"])
    small = Counter(f.plant.problem for f in met if f.recipe == "series-a-product@1")
    assert set(small) == set(siblings().possible("series-a-product@1")) and max(small.values()) - min(small.values()) <= 1
    assert siblings().shares("sealed", "growth-product@1") == dict.fromkeys(siblings().possible("growth-product@1"), 1 / 4)
    halves = Counter(g[0].half for g in companies(families(siblings(), "development", b"k")))
    assert halves == {"calibration": 60, "evaluation": 60}


def test_a_dose_that_companies_reach_by_themselves_is_left_out_of_their_kind():
    small, large = "series-a-product@1", "growth-product@1"
    shock = RELEASE.problems["delivery-shock"]
    rule = {"measure": "strength", "max_strength": 10.0, "least_person_days": 0, "doses": {
        "1.5x": {"size": 1.5, "days": 180, "recipes": [small]}, "3x": {"size": 3.0, "days": 180, "recipes": [small, large]}}}
    alone = {**rule, "doses": {"6x": {"size": 6.0, "days": 180, "recipes": [large]}}}
    design = replace(RELEASE, problems={"service-shock": rule, "sales-stop-closing": alone}, siblings={
        "companies": {"development": 24}, "shown": {"service-shock": ["1.5x", "3x"], "sales-stop-closing": ["6x"]}})
    assert design.possible(small) == ("service-shock",) and design.possible(large) == ("sales-stop-closing", "service-shock") and not design.possible("series-b-product@1")
    found = {(f.recipe, f.plant.problem, f.dose) for f in families(design, "development", b"k")}
    assert found == {(small, "service-shock", "1.5x"), (small, "service-shock", "3x"), (large, "service-shock", "3x"), (large, "sales-stop-closing", "6x")}
    with pytest.raises(ValueError, match="no language model"):
        replace(design, siblings={**design.siblings, "shown": {"service-shock": ["1.5x"], "sales-stop-closing": ["6x"]}})
    # The same in a release without siblings, and a release says what it says: its digest follows the kinds.
    plain = replace(RELEASE, problems={"delivery-shock": {**shock, "doses": rule["doses"]}})
    assert {(f.recipe, f.dose) for f in families(plain, "development", b"k")} == {(small, "1.5x"), (small, "3x"), (large, "3x")}
    assert plain.shares("development", large) == {"delivery-shock": 1.0}


def test_without_siblings_every_family_is_a_company_and_nothing_moves():
    found = list(families(RELEASE, "development", b"development"))
    assert all(f.company == f.id for f in found) and "siblings" not in RELEASE.plain()
    f = found[0]
    assert episode_id(b"k", f, "twin") != episode_id(b"k", f, "planted")
    bad = siblings().siblings
    for wrong in ({**bad, "shown": {"delivery-shock": ["1.5x"]}}, {**bad, "shown": {**bad["shown"], "hiring-stalls": ["9x"]}}, {"companies": bad["companies"]}):
        with pytest.raises(ValueError):
            replace(siblings(), siblings=wrong)


def test_splits_and_keys_share_no_company():
    draws = [{f.draw for f in families(RELEASE, split, key)}
             for split, key in (("development", b"development"), ("sealed", b"s"), ("sealed", b"t"))]
    assert not draws[0] & draws[1] and not draws[1] & draws[2] and not draws[0] & draws[2]


def test_adding_a_replicate_moves_no_family():
    rules = {name: {**p, "replicates": {"development": p["replicates"]["development"] + 1, "sealed": 6}} for name, p in RELEASE.problems.items()}
    more = replace(RELEASE, problems=rules)
    old = {(f.id, f.draw, f.plant) for f in families(RELEASE, "development", b"k")}
    assert old < {(f.id, f.draw, f.plant) for f in families(more, "development", b"k")}


def test_a_load_is_sized_by_the_projects_it_brings():
    plant = Plant("unit-under-load", 0, 200, 365, extra_projects=2.0)
    # 100 people start 3.35 projects in 365 days; two more is a strength of 1 + 2 / 3.35.
    assert plant.with_people(100).strength == pytest.approx(1 + 2 / 3.35, abs=1e-6)
    shock = Plant("delivery-shock", 0, 200, 90, strength=3.0)
    assert shock.with_people(100) is shock
    with pytest.raises(ValueError):
        Plant("cut", 0, 1, 1, strength=2.0)


def test_small_units_receive_no_load_by_rule():
    def why(people, projects):
        return LOADS.outside(Plant("unit-under-load", 0, 200, 270, extra_projects=projects), people)
    assert "person-days" in why(40, 1) and why(41, 1) is None      # 41 * 270 = 11070
    assert why(41, 2) is None                                      # 2 / 1.016 + 1 = 2.97
    assert "above 3" in why(41, 3) and why(62, 3) is None
    assert RELEASE.outside(Plant("delivery-shock", 0, 200, 90, strength=6.0), 1) is None


def test_an_episode_name_differs_by_side_and_key():
    f = next(families(RELEASE, "development", b"k"))
    names = {episode_id(b"k", f, "planted"), episode_id(b"k", f, "twin"), episode_id(b"q", f, "planted")}
    assert len(names) == 3 and all(f.id not in n for n in names)


def test_the_edges_of_a_release_are_accepted():
    assert replace(RELEASE, first_start=0, last_start=0).last_start == 0
    days = {f.plant.start for f in families(replace(RELEASE, first_start=5, last_start=6), "development", b"k")}
    assert days == {5, 6}
    exact = LOADS.outside(Plant("unit-under-load", 0, 0, 365, extra_projects=2 * 0.0335 * 100), 100)
    assert exact is None                                           # strength 3 exactly


@pytest.mark.parametrize("change", [
    {"problems": {}}, {"first_start": -1}, {"first_start": 451},
    {"visits": (90, 90)}, {"visits": (90, 800)}, {"last_start": 700}, {"faint_every": 0}, {"false_alarm_budget": 1.0},
    {"problems": {"planned-cut": {}}},
    {"problems": {"delivery-shock": {"measure": "strength", "doses": {}}}},
    {"problems": {"delivery-shock": {**RELEASE.problems["delivery-shock"], "doses": {"long": {"size": 2.0, "days": 271}}}}},
])
def test_an_impossible_release_is_refused(change):
    with pytest.raises(ValueError):
        replace(RELEASE, **change)


def test_the_release_digest_follows_its_content():
    assert RELEASE.digest() != replace(RELEASE, resamples=1).digest()
    assert len(RELEASE.digest()) == hashlib.sha256().digest_size * 2
