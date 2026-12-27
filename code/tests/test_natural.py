"""What companies do by themselves, and which strengths a problem may then be planted at."""
from pathlib import Path

import numpy as np
import pytest
from fake import FakeCompanies, ints
from test_run import RELEASE
from test_times import struck

from topaus_bench.design import Release, families
from topaus_bench.natural import RARE, admit, dispersion, measure, swings, table
from topaus_bench.record import Record
from topaus_bench.run import Built
from topaus_bench.stats import share_interval


def counts(per_day):
    """A company whose people never change and whose projects arrive as told."""
    days = len(per_day)
    return Record(days, {"headcount": ints(day=range(days), present=[100] * days),
                         "company_log": ints(day=np.repeat(range(days), per_day), kind=[8] * int(sum(per_day)), subject=range(int(sum(per_day))))})


def test_a_company_that_stops_by_itself_is_seen_and_an_even_one_is_not():
    even = [1] * 720
    assert swings(counts(even), ("fewer-projects",)) == {}
    stopped = swings(counts([1] * 400 + [0] * 120 + [1] * 200), ("fewer-projects",))["fewer-projects"]
    assert stopped["size"] == 100.0 and 400 < stopped["day"] <= 440
    slower = swings(counts([2] * 400 + [1] * 320), ("fewer-projects",))["fewer-projects"]
    assert slower["size"] == pytest.approx(2.0, abs=0.05)


def test_a_teams_own_change_pays_for_the_teams():
    calm = [swings(struck("delivery-shock", 999, 400, (), [0] * 8, 0, seed), ("delivery-shock",)) for seed in range(20)]
    assert sum(map(bool, calm)) <= 1
    [found] = swings(struck("delivery-shock", 250, 400, {3}, [0] * 8, 0.15), ("delivery-shock",)).values()
    assert found["size"] == pytest.approx(3.0, rel=0.25) and 250 < found["day"] < 300


def test_a_short_record_says_nothing():
    assert swings(counts([1] * 150), ("fewer-projects",)) == {}


def test_dispersion_is_one_when_chance_is_even_and_more_when_events_clump():
    rng = np.random.default_rng(0)
    even = np.mean([dispersion(counts(rng.poisson(0.5, 720)), "fewer-projects") for _ in range(30)])
    clumped = np.mean([dispersion(counts(rng.poisson(np.repeat(rng.gamma(1, 0.5, 12), 60))), "fewer-projects") for _ in range(30)])
    assert even == pytest.approx(1.0, abs=0.25) and clumped > 4
    assert dispersion(Record(720, {}), "fewer-projects") is None


def test_strengths_are_dropped_until_all_problems_together_are_rare():
    def did(problem, size):
        return {problem: {"day": 300, "size": size}}
    asked = {"fewer-projects": [1.5, 3.0], "delivery-shock": [1.5, 3.0]}
    # Four in two hundred may pass: the upper end of their interval is 5.04%, and of three 4.3%.
    calm = [{}] * 194 + [did("delivery-shock", 1.6)] * 3
    assert admit(calm, asked) == (asked, []) and share_interval(3, 197)[1] < RARE == 0.05
    # Each problem alone is rare, and together they are not. The one that flags most gives up its weakest strength.
    both = [{}] * 192 + [did("delivery-shock", 1.6)] * 3 + [did("fewer-projects", 2.0)] * 5
    left, steps = admit(both, asked)
    assert left == {"fewer-projects": [3.0], "delivery-shock": [1.5, 3.0]}
    assert [(s["problem"], s["strength"], s["flagged"]) for s in steps] == [("fewer-projects", 1.5, 8)]
    # A company that did two things counts once, and a problem that nature reaches at every strength is refused.
    assert admit([{}] * 100 + [did("fewer-projects", 9.0)] * 20, asked)[0] == {"delivery-shock": [1.5, 3.0]}


def test_the_table_names_every_kind_problem_and_strength():
    found = measure(FakeCompanies(), RELEASE, 200)
    assert found["kinds"].keys() == set(RELEASE.recipes) and "| all together | | 0 of 200" in table(found)
    for recipe, r in found["kinds"].items():
        assert r["problems"]["delivery-shock"]["admitted"] == sorted(d["size"] for d in RELEASE.doses("delivery-shock", recipe).values()) and r["dropped"] == []


def test_a_family_keeps_what_its_company_did_by_itself():
    family = next(f for f in families(RELEASE, "development", b"k") if f.plant.problem == "delivery-shock")
    assert Built.open(FakeCompanies(), family, RELEASE).measures()["natural"] == {}


def test_the_release_says_what_the_words_say():
    panel = Release.read(Path(__file__).parents[1] / "releases" / "panel.json")
    words = (Path(__file__).parents[1] / "prompts" / "watch.md").read_text()
    assert min(d["size"] for p in panel.problems.values() for d in p["doses"].values()) == 1.5 and "at least one and a half times" in words
    assert {d["days"] for p in panel.problems.values() for d in p["doses"].values()} == {180} and "half a year" in words
    assert f"between day {panel.first_start} and day {panel.last_start}" in words and "hiring-stalls" not in panel.problems
