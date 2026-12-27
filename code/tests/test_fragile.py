"""The side study and the chains behind it, on companies made by hand."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest
from fake import FakeCompanies, ints

from topaus_bench.chains import chain, contracts, failures, flows, losses, rebuild, runway_months, shortfall, slack, state, worst
from topaus_bench.fragile import Study, cell, matched, run, table, verdict
from topaus_bench.record import Record
from topaus_bench.source import PlantRefused

STUDY = Study("fragile", "made by hand", "?", ("fake",), 220, (6, 18), (90, 120), (6.0, 10.0), 60, 3, 60)


def books(*changes: tuple, days: int = 100, **tables: pa.Table) -> Record:
    day, customer, change, value = zip(*changes, strict=True)
    return Record(days, {"contracts": ints(day=list(day), customer=list(customer), change=list(change), annual_cents=list(value)), **tables})


OPENING = [(0, 1, 0, 600), (0, 2, 0, 300), (0, 3, 0, 100)]


def test_contracts_are_replayed_to_the_opening_of_a_day():
    r = books(*OPENING, (10, 2, 2, 500), (20, 1, 3, None), (30, 3, 1, 150))
    assert contracts(r, 10) == {1: 600, 2: 300, 3: 100}
    assert contracts(r, 21) == {2: 500, 3: 100} and contracts(r, 99) == {2: 500, 3: 150}


def test_the_flows_add_up_to_the_change_in_the_book():
    r = books(*OPENING, (10, 2, 2, 500), (20, 1, 3, None), (30, 3, 1, 150), (40, 9, 0, 70), (90, 8, 0, 1))
    said = flows(r, 10, 40)
    assert {k: (v["count"], v["value"]) for k, v in said.items() if v["count"]} == {
        "signed": (1, 70), "renewed": (1, 50), "expanded": (1, 200), "lost": (1, -600)}
    assert sum(v["value"] for v in said.values()) == sum(contracts(r, 41).values()) - sum(contracts(r, 10).values())


def test_failures_are_told_apart_by_kind_of_work():
    activity = ints(day=[9, 10, 19, 20, 10, 10, 10], what=[1, 1, 1, 1, 1, 0, 1], owner=[2, 2, 2, 2, 2, 0, 2], entity=[0, 0, 0, 0, 1, 0, 7],
                    n=[9, 10, 10, 9, 20, 9, 9], failed=[9, 4, 1, 9, 1, 9, 9])
    queues = ints(queue=[0, 1, 7], owner_family=[1, 1, 2], owner=[0, 1, 0], kind=[0, 1, 0], day=[0, 0, 0])
    ended = ints(day=[5, 10, 11, 12, 30], customer=[1, 1, 1, 2, 3], change=[1, 1, 2, 3, 0], annual_cents=[1] * 5,
                 failed=[9, 3, None, 2, None], delivered=[9, 60, None, 40, None])
    assert failures(Record(40, {"activity": activity, "queues": queues, "contracts": ended}), 10, 20) == {
        "building": {"failed": 5.0, "of": 20.0}, "service": {"failed": 1.0, "of": 20.0}, "customers_terms": {"failed": 5.0, "of": 100.0}}


def test_a_loss_says_its_day_its_share_and_whether_the_customer_was_there_before():
    r = books(*OPENING, (20, 1, 3, None), (30, 5, 0, 100), (40, 3, 3, None), (50, 5, 3, None))
    assert losses(r, 20) == {1: {"day": 20, "share": 0.6, "existing": True}, 3: {"day": 40, "share": 0.2, "existing": True},
                             5: {"day": 50, "share": 0.25, "existing": False}}
    assert losses(r, 21).keys() == {3, 5}


def test_the_chain_sets_the_two_companies_side_by_side():
    people = ints(day=[5, 30, 31, 32], person=[1, 2, 3, 4], change=[1, 1, 1, 0], cause=[1, 1, 3, 1])
    more = {"people": people, "headcount": ints(day=range(100), present=[7] * 100), "runway": ints(day=range(100), runway_days=[300] * 100)}
    planted = books(*OPENING, (20, 1, 3, None), (40, 3, 3, None), (50, 4, 0, 10), **more)
    twin = books(*OPENING, (45, 3, 3, None), (60, 2, 3, None), **{**more, "people": people.slice(0, 2)})
    c = chain(planted, twin, 20, [0])
    assert [x["customer"] for x in c["lost_only_planted"]] == [1] and [x["customer"] for x in c["lost_only_twin"]] == [2]
    assert c["lost_by_both"] == [{"customer": 3, "planted": 40, "twin": 45}] and c["signed"] == {"planted": 1, "twin": 0}
    assert c["exits"] == {"planted": {"cut": 1, "resigned": 1}, "twin": {"resigned": 1}}        # a notice is not an exit
    assert c["at_start"] == {"customers": 3, "largest_customer": 0.6, "largest_three": 1.0, "runway_months": 10.0, "unit_slack": None, "people": 7}


def test_slack_is_the_free_share_of_the_teams_month():
    r = Record(60, {"hours": ints(day=[9, 10, 39, 39, 39, 40], scope=[0, 0, 0, 1, 0, 0], entity=[1, 1, 1, 1, 2, 1],
                                  used_for=[8, 7, 8, 8, 8, 8], minutes=[99, 30, 10, 50, 50, 99])})
    assert slack(r, [1], 40) == 0.25 and slack(r, [3], 40) is None


def test_runway_is_infinite_for_a_company_that_burns_nothing():
    r = Record(3, {"runway": ints(day=[0, 1, 2], runway_days=[300, None, 45])})
    assert runway_months(r).tolist() == [10.0, np.inf, 1.5]
    assert state(books(*OPENING, days=3, runway=r.tables["runway"], headcount=ints(day=[0, 1, 2], present=[1, 1, 1])), [], 2)["runway_months"] is None


def test_the_largest_shortfall_and_its_day():
    said = {"planted": {"revenue": [None, 0, 90, 50, 99, 0]}, "twin": {"revenue": [None, 100, 100, 100, 100, 0]}}
    assert shortfall(said, "revenue", 2) == (0.5, 3) and shortfall(said, "revenue", 4) == (pytest.approx(0.01), 4)
    assert shortfall({"planted": said["twin"], "twin": said["planted"]}, "revenue", 2) == (0.0, None)


@pytest.mark.parametrize("months,start,sound", [
    ({}, None, True), ({95: 18.0}, 95, False), ({95: 5.9, 97: 6.0}, 97, False), ({95: 5.9}, None, False), ({89: 10.0, 121: 10.0}, None, True)])
def test_who_is_fragile(months, start, sound):
    line = np.full(130, 30.0)
    line[list(months)] = list(months.values())
    said = verdict(line, STUDY)
    assert (said["start"], said["sound"]) == (start, sound)


class Edge(FakeCompanies):
    """Two companies in three are sound. A fragile one fails its raise when planted, and one twin does too."""

    def fragile(self, number):
        return number % 3 == 0

    def record(self, recipe, number, days, plant, side):
        r = super().record(recipe, number, days, plant, side)
        months = [300 if self.fragile(number) and d >= 100 else 900 for d in range(days)]
        return Record(days, {**r.tables, "runway": ints(day=range(days), runway_days=months), "contracts": ints(day=[0], customer=[1], change=[0], annual_cents=[5], failed=[None], delivered=[None])})

    def truth(self, recipe, number, days, plant):
        if number % 7 == 0:
            raise PlantRefused("no build team")
        failed = ({"day": plant.start + 90, "kind": "raise-failed"},) if self.fragile(number) else ()
        early = ({"day": plant.start - 1, "kind": "cut-decided"},)
        return replace(super().truth(recipe, number, days, plant), events={"planted": early + failed, "twin": early})


def test_the_study_screens_matches_builds_and_goes_on(tmp_path):
    source = Edge()
    r = run(source, STUDY, tmp_path, say=lambda _: None)
    files = [json.loads(p.read_text()) for p in sorted((tmp_path / "families").glob("*.json"))]
    assert len(files) == 6 and all(f["plant"]["start"] == 100 for f in files)
    assert [f["plant"]["strength"] for f in files] == [6.0, 6.0, 10.0, 10.0, 6.0, 6.0]
    assert all(source.fragile(f["draw"]) == (f["stratum"] == "fragile") for f in files)
    weak, sound = r["cells"]["fake | fragile | all"], r["cells"]["fake | sound | all"]
    assert weak["any_break"]["planted_only"] == weak["built"] > 0                # the cut before the start does not count
    assert sound["any_break"] == {"planted_only": 0, "twin_only": 0, "both": 0, "p": None}
    assert "| fake, fragile, 6x |" in (tmp_path / "table.md").read_text()
    calls = len(source.calls)
    assert run(source, STUDY, tmp_path, say=lambda _: None) == r and len(source.calls) == calls
    with pytest.raises(ValueError, match="another study"):
        run(source, replace(STUDY, families=2), tmp_path)


def test_a_cell_counts_events_on_one_side_only():
    def family(planted, twin, gap=0.1):
        kinds = lambda side: [{"day": 9, "kind": k} for k in side]  # noqa: E731
        return {"refused": None, "events": {"planted": kinds(planted), "twin": kinds(twin)}, "gaps": {"revenue": [gap, 1], "people": [0.0, None]}}
    c = cell([family(["cut-decided"], []), family(["raise-failed", "cut-decided"], []), family(["cut-decided"], ["raise-failed"]),
              family([], ["cut-decided"], 0.5), family(["raise-started"], []), {"refused": "no"}])
    assert (c["families"], c["built"]) == (6, 5)
    assert c["any_break"] == {"planted_only": 2, "twin_only": 1, "both": 1, "p": 1.0}
    assert c["cut-decided"]["planted_only"] == 3 and c["raise-started"]["planted_only"] == 1 and c["revenue"]["max"] == 0.5
    assert cell([{"refused": "no"}])["revenue"] is None


def test_pairs_stop_at_the_smaller_group():
    seen = [{"start": 100, "sound": False, "draw": 1}, {"start": None, "sound": True, "draw": 2}, {"start": 95, "sound": False, "draw": 3}]
    assert [(f["draw"], f["plant"].start) for f in matched(STUDY, "fake", seen)] == [(1, 100), (2, 100)]
    assert "never burned" in table({"cells": {}, "screened": {"fake": {"companies": 1, "fragile": 0, "sound": 1, "least_runway": None}}})


def test_the_worst_families_are_built_again_from_their_own_numbers(tmp_path):
    for i, gap in enumerate((50, 90, 70)):
        path = tmp_path / "truth" / "families" / f"{i}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "family": {"id": str(i), "recipe": "fake", "draw": 3 * i}, "events": {"planted": [], "twin": []},
            "plant": {"problem": "delivery-shock", "unit": 0, "start": 100, "duration": 60, "strength": 6.0, "extra_projects": None},
            "teams": [{"team": 0, "first": 0, "until": None}, {"team": 2, "first": 150, "until": None}],
            "outcomes": {"planted": {"revenue": [100] * 110 + [gap] * 10}, "twin": {"revenue": [100] * 120}}}))
    assert [f["family"]["id"] for f in worst(tmp_path, 2)] == ["0", "2"]
    source = Edge()
    c = rebuild(source, worst(tmp_path, 1)[0])
    assert (c["worst_gap"], c["worst_day"], c["at_start"]["customers"]) == (0.5, 110, 1)
    assert source.calls == [(0, 120, "planted"), (0, 120, "twin")]


def test_a_renewal_states_no_value_and_moves_none():
    # One customer worth 100 renews and grows to 130; one worth 50 renews as it was; one worth 40 leaves; one signs for 7.
    r = Record(20, {"contracts": ints(day=[0, 0, 0, 10, 10, 11, 12, 13], customer=[1, 2, 3, 1, 1, 2, 3, 4], change=[0, 0, 0, 1, 2, 1, 3, 0],
                                      annual_cents=[100, 50, 40, None, 130, None, None, 7])})
    assert {k: (v["count"], v["value"]) for k, v in flows(r, 5, 19).items() if v["count"]} == {
        "signed": (1, 7), "renewed": (2, 0), "expanded": (1, 30), "lost": (1, -40)}


def test_the_registered_study_reads():
    s = Study.read(Path(__file__).parents[1] / "releases" / "fragile.json")
    assert s.window[1] + s.duration <= s.horizon and s.families == 150 and s.strengths == (6.0, 10.0)
    assert s.runway_months == (0, 6) and s.sound_above == 18


def test_both_shocks_take_turns_and_sound_is_a_longer_runway():
    both = replace(STUDY, problems=("delivery-shock", "service-shock"), sound_above=24)
    seen = [{"start": 100, "sound": False, "draw": i} for i in range(4)] + [{"start": None, "sound": True, "draw": 9 + i} for i in range(4)]
    more = replace(both, families=4)
    assert [(f["plant"].strength, f["plant"].problem) for f in matched(more, "fake", seen)][::2] == [
        (6.0, "delivery-shock"), (6.0, "service-shock"), (10.0, "delivery-shock"), (10.0, "service-shock")]
    line = np.full(130, 20.0)
    assert verdict(line, both)["sound"] is False and verdict(line, STUDY)["sound"] is True and verdict(line, both)["start"] is None
