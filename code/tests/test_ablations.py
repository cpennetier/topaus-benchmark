"""The arms change one thing each, and are held against two runs of the usual words."""
import json
from dataclasses import replace

import pytest
from fake import FakeCompanies
from test_claude import SHARES, STUB, play
from test_run import RELEASE, SIBLINGS, acting

from topaus_bench import mcp
from topaus_bench.ablations import KEY, NAME, against_repeats, choose, compare, drives, measured, names, pool, run, table
from topaus_bench.arms import ARMS, reworded
from topaus_bench.claude import Model, instructions
from topaus_bench.design import KEYS, families
from topaus_bench.env import Budget, Episode, Pace, Refused
from topaus_bench.results import Split

DAYS = range(90, 721)


def tools_of(arm):
    source = FakeCompanies()
    e = Episode("c", range(10, 100), lambda d: source.record("x", 1, d, None, "twin"), ("delivery-shock",), "graded", tools=ARMS[arm].tools, pace=ARMS[arm].pace)
    return e, mcp.Tools(e)


def test_each_arm_changes_its_own_words_and_no_others():
    usual = instructions("graded", SHARES, DAYS)
    said = {arm: instructions("graded", SHARES, DAYS, arm) for arm in ARMS}
    assert "`note`" in usual and "`note`" not in said["no-notebook"] and "There is no notebook" in said["no-notebook"]
    assert "In about half" in usual and "between day 120 and day 450" in usual and not any(w in said["no-base-rates"] for w in ("about half\n", "day 120", "day 450"))
    two = {"delivery-shock": 0.5, "service-shock": 0.5}
    assert "of the changes)" in instructions("graded", two, DAYS) and "of the changes)" not in instructions("graded", two, DAYS, "no-base-rates")
    assert "You look every 30 days." in said["fixed-pace"] and "Looking often" not in said["fixed-pace"] and "from 1 to" not in said["fixed-pace"]
    assert all("{" not in t for t in said.values()) and instructions("graded", SHARES, DAYS, None) == usual
    with pytest.raises(ValueError, match="0 times"):
        reworded("other words", "no-notebook")


def test_the_tools_follow_the_arm():
    e, tools = tools_of("no-notebook")
    assert "notebook" not in mcp.arrival(e.reset()[0]) and [t["name"] for t in tools.offered()] == ["query", "report", "advance"]
    with pytest.raises(Refused, match="no note"):
        e.step({"type": "note", "text": "x"})
    e, tools = tools_of("fixed-pace")
    e.reset()
    assert next(t for t in tools.offered() if t["name"] == "advance")["inputSchema"]["properties"]["days"] == {"type": "integer", "minimum": 30, "maximum": 30}
    e.step({"type": "report", "report": {"chances": {"none": 1, "delivery-shock": 0}, "alarm": False}})
    with pytest.raises(Refused, match="30 days pass"):
        e.step({"type": "advance", "days": 7})
    assert e.step({"type": "advance", "days": 30})[0]["day"] == 40


def test_a_model_without_a_notebook_runs_through_the_protocol(monkeypatch):
    _, events, session = play(monkeypatch, "plain", model=replace(STUB, arm="no-notebook"))
    assert session["ended"] == "finished" and session["arm"] == "no-notebook" and "note" not in [e["action"]["type"] for e in events]


def test_an_arm_is_the_same_model_with_one_thing_changed():
    for model in ("sonnet", "opus"):
        usual, again, *arms = (Model.named(n) for n in names(model))
        assert [a.arm for a in arms] == list(ARMS) and usual.arm is None and replace(again, name=usual.name) == usual
        assert all(replace(a, name=usual.name, arm=None) == usual for a in arms)


def test_ten_companies_that_no_other_split_holds(tmp_path):
    everyone = pool(SIBLINGS, None)
    found, passed = choose(SIBLINGS, everyone, FakeCompanies())
    assert [f.shown for f in found] == ["planted"] * 5 + ["twin"] * 5 and len({f.company for f in found}) == 10 and passed == []
    assert len({f.plant.problem for f in found[:3]}) == 3                                 # each problem once before any comes twice
    others = {f.draw for split, key in KEYS.items() for f in families(replace(SIBLINGS, siblings={**SIBLINGS.siblings, "companies": {split: 40}}), split, key)}
    assert KEY not in KEYS.values() and not {f.draw for f in everyone} & others
    # One that the engine refuses gives its place to the next, and says so.
    again, passed = choose(SIBLINGS, everyone, FakeCompanies(refuse=frozenset({"market-turns-cold"})))
    assert passed and len(again) == 10 and not any(f.plant.problem == "market-turns-cold" for f in again if f.shown == "planted")
    with pytest.raises(ValueError, match="siblings"):
        pool(RELEASE, None)


def test_a_change_is_held_against_how_far_repeats_differ():
    first, second = [40, 60, 50, 80, 30], [50, 50, 60, 70, 40]
    small, large = (against_repeats([v + by for v in first], first, second, 1.0) for by in (5, 60))
    assert small["p"] > 0.05 / 3 > large["p"] and small["low"] < small["change"] < small["high"] and large["low"] > 0
    assert small["between_repeats"] == 10 and small["companies"] == 5
    # Repeats that agree to the day do not make a change of nothing certain.
    assert against_repeats(first, first, first, 1.0)["p"] == 1.0


def test_a_whole_experiment_with_stand_ins(tmp_path):
    runs = dict(zip(names("sonnet"), (acting("company-test"), acting("company-test"), acting("never"), acting("company-test"), acting("always")), strict=True))
    out = tmp_path / NAME
    release = replace(SIBLINGS, recipes={"fake": 2})
    assert run(FakeCompanies(), release, out, runs, {"engine": "fake"}, workers=2)
    chosen = json.loads((out / "chosen.json").read_text())["families"]
    assert len(chosen) == 10 and all(len(list((out / "episodes" / n).iterdir())) == 10 for n in runs)
    split = Split(out)
    result = compare({n: measured(split, n) for n in runs}, "sonnet")
    assert result["companies"] == {"struck": 5, "quiet": 5} and result["arms"]["sonnet-no-base-rates"]["delay"]["change"] == 0
    loud = result["arms"]["sonnet-fixed-pace"]
    assert loud["false_alarms"]["arm"] == 5 and result["runs"]["sonnet-fixed-pace"]["named"] == 0          # it rang before every start
    assert result["runs"]["sonnet-no-notebook"]["false_alarms"] == 0 and result["runs"]["sonnet-no-notebook"]["delay"] == 180
    assert "| sonnet-fixed-pace | 0 of 5 | 180 | 5 of 5 |" in table(result)
    with pytest.raises(ValueError, match="another release"):
        run(FakeCompanies(), replace(release, resamples=7), out, runs, {"engine": "fake"})
    with pytest.raises(ValueError, match="at most 4"):
        run(FakeCompanies(), release, out, runs, {"engine": "fake"}, workers=5)


def test_every_run_has_its_own_arm():
    assert all(drive.keywords["model"].name == name for name, drive in drives("opus").items())
    assert [drive.keywords["model"].arm for drive in drives("opus").values()] == [None, None, *ARMS]


def test_the_smallest_kind_is_left_out():
    both = replace(SIBLINGS, recipes={"fake": 2, "series-a-product@1": 1})
    assert {f.recipe for f in pool(both, None)} == {"fake"}


def test_a_given_pace_has_its_words_its_steps_and_its_budget():
    usual = instructions("graded", SHARES, DAYS)
    assert instructions("graded", SHARES, DAYS, pace=Pace(1, 90)) == usual and Pace().budget(DAYS) == Budget()
    # A step of thirty days says what the arm of the experiment says, but for the actions its looks need.
    arm = instructions("graded", SHARES, DAYS, "fixed-pace")
    assert instructions("graded", SHARES, DAYS, pace=Pace(30, 30)) == arm.replace("600 actions", "644 actions")
    between = instructions("graded", SHARES, DAYS, pace=Pace(7, 30))
    assert "from 7 to 30 days apart." in between and "to let pass, from 7 to 30." in between and "Looking often finds a change sooner" in between
    # A daily pace asks for 631 looks, and the budget holds a report and an advance for each beside the usual 600.
    assert (Pace(1, 1).looks(DAYS), Pace(1, 1).budget(DAYS).actions) == (631, 600 + 2 * 631)
    for least, most in ((0, 5), (9, 3), (1, 91)):
        with pytest.raises(ValueError, match="a pace goes"):
            Pace(least, most)
