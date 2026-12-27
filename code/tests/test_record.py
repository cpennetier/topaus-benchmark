import json

import numpy as np
import pyarrow as pa
import pytest
from fake import FakeCompanies, ints

from topaus_bench import observables
from topaus_bench.design import Plant
from topaus_bench.record import ROW_KINDS, Record, apart, differing_rows, explained, leaks, only_struck, patterns, standing

SHOCK = Plant("delivery-shock", 0, 40, 30, strength=8.0)


def record(days=3, **tables):
    return Record(days, tables)


def test_every_decision_has_a_reason():
    data = json.loads(observables.PATH.read_text())
    for name, f in data["files"].items():
        assert f["why"].strip(), name
        assert bool(f["table"]) == f["permitted"], name
        for column, decision in f.get("columns", {}).items():
            assert decision["why"].strip() and isinstance(decision["permitted"], bool), (name, column)
    tables = [f["table"] for f in data["files"].values() if f["table"]]
    assert len(tables) == len(set(tables))


def test_a_served_column_nobody_decided_on_stops_the_run():
    with pytest.raises(observables.Undecided, match="plant"):
        FakeCompanies(extra_column=True).record("x", 1, 3, None, "twin")
    with pytest.raises(observables.Undecided, match="causes.arrow"):
        Record.of_served(1, {"causes.arrow": ints(day=[0])})


def test_withheld_columns_and_files_never_reach_the_record():
    shown = Record.of_served(1, {
        "commands.arrow": ints(index=[1], submitted_day=[0], outcome_day=[0], group=[None]),
        "health.arrow": ints(day=[0], distress=[1], runway_days=[9]),
        "customer_retention.arrow": ints(anything=[1]),
    })
    assert shown.tables["decisions"].column_names == ["submitted_day", "outcome_day", "decision_group"]
    assert shown.tables["runway"].column_names == ["day", "runway_days"]
    assert len(shown.tables) == 2


def test_what_stood_on_a_day_is_what_was_built_to_it():
    source = FakeCompanies()
    long, lists = source.record("x", 1, 60, SHOCK, "planted"), source.lists("x", 1, 60, SHOCK, "planted", 44)
    then = standing(long, 45, lists)
    assert apart(source.record("x", 1, 45, SHOCK, "planted"), then) == [] and then.digest == source.record("x", 1, 45, SHOCK, "planted").digest
    assert apart(source.record("x", 1, 45, SHOCK, "twin"), then) == ["activity", "finances", "ledger"]
    with pytest.raises(ValueError, match="after it"):
        standing(long, 61, lists)


def test_a_week_is_shown_once_it_has_ended():
    built, long = record(10, weekly_contacts=ints(week=[0, 1], n=[4, 1])), record(14, weekly_contacts=ints(week=[0, 1], n=[4, 3]))
    assert standing(long, 10, {}).column("weekly_contacts", "n").tolist() == [4] and apart(built, standing(long, 10, {})) == []
    assert apart(record(10, weekly_contacts=ints(week=[0, 1], n=[5, 1])), standing(long, 10, {})) == ["weekly_contacts"]


def test_a_project_is_listed_from_its_arrival_and_its_end_is_not_told_early():
    long = record(30, company_log=ints(day=[3, 12, 12], kind=[8, 8, 5], subject=[0, 1, 7]),
                  projects=ints(project=[0, 1], opened=[5, 15], closed=[20, None], outcome=[1, None]))
    lists = {d: standing(long, d, {}).tables["projects"].to_pylist() for d in (3, 4, 20, 21)}
    assert lists[3] == [] and lists[4] == [{"project": 0, "opened": 5, "closed": None, "outcome": None}]
    assert [p["closed"] for p in lists[20]] == [None, None] and lists[21][0]["closed"] == 20 and lists[21][0]["outcome"] == 1


def test_rows_out_of_order_are_cut_by_their_day():
    long = record(9, people=ints(day=[4, 1, 7, 2], person=[1, 2, 3, 4]))
    assert standing(long, 5, {}).column("people", "person").tolist() == [1, 2, 4] and standing(long, 9, {}).column("people", "person").tolist() == [1, 2, 3, 4]


def test_differing_rows_are_counted_on_their_day_from_both_sides():
    a = record(3, people=ints(day=[0, 1, 1, 2], person=[1, 2, 2, None]))
    b = record(3, people=ints(day=[0, 1, 2, 2], person=[1, 2, 0, None]))
    # Day 1: the second (1, 2) has no partner. Day 2: person 0 is not an empty cell.
    assert differing_rows(a, b).tolist() == [0, 1, 1]
    assert differing_rows(a, a).tolist() == [0, 0, 0]


def test_a_missing_table_and_text_and_reals_differ_too():
    left = record(2, x=pa.table({"day": [0, 1], "t": ["a", "b"], "r": [0.5, 1.5]}))
    right = record(2, x=pa.table({"day": [0, 1], "t": ["a", "c"], "r": [0.5, 1.5]}))
    assert differing_rows(left, right).tolist() == [0, 2]
    assert differing_rows(left, record(2)).tolist() == [1, 1]


def test_a_leak_is_a_kind_of_row_no_twin_has():
    law = ints(day=[1], change=[2], serial=[7])
    plant = ints(day=[1, 1], change=[2, 2], serial=[None, 8])
    twin, planted = patterns(record(3, people=law)), patterns(record(3, people=plant))
    assert planted == {"people": ["change=2", "change=2 serial=empty"]}
    assert leaks(only_struck([planted], [twin])) == {"people": ["change=2 serial=empty"]}
    # A twin of another family that has such a row clears it.
    assert only_struck([planted], [twin, planted]) == []
    assert leaks(only_struck([planted], [{}])) == {"people": ["change=2", "change=2 serial=empty", "this table"]}


def test_a_kind_is_a_leak_until_untouched_companies_are_shown_to_have_it():
    struck, kind = {"people": ["change=2 serial=empty"]}, ("people", "change=2 serial=empty")
    twin = {"people": []}
    verdict = lambda known: only_struck([struck, twin], [twin], known)[0]  # noqa: E731
    natural = verdict({kind: {"why": "a law writes it", "untouched": {"growth-product@1": 3}}})
    assert (natural["verdict"], natural["why"], natural["struck"], natural["of"]) == ("consequence", "a law writes it", 1, 2)
    assert leaks([natural]) == {}
    for known in ({}, {kind: {"why": "said, not shown", "untouched": {}}}, {("teams", kind[1]): {"why": "another table", "untouched": {"growth-product@1": 3}}}):
        found = verdict(known)
        assert found["verdict"] == "leak" and leaks([found]) == {"people": [kind[1]]}


def test_every_explained_kind_can_occur_and_was_counted():
    data = json.loads(ROW_KINDS.read_text())
    of, tables = data["counted_in"]["untouched"], {f.table: f for f in observables.files().values() if f.permitted}
    assert len(explained()) == len(data["kinds"])       # none twice
    for k in data["kinds"]:
        assert k["why"].strip() and 0 < sum(k["untouched"].values()) and all(0 < n <= of[r] for r, n in k["untouched"].items()), k
        shown = {tables[k["table"]].shown(c): c for c, d in tables[k["table"]].columns.items() if d["permitted"]}
        for column, value in (cell.split("=") for cell in k["kind"].split()):
            assert column in shown and (value == "empty" or value in tables[k["table"]].codes[column]), k


def test_digest_sees_one_changed_cell():
    a, b = record(1, x=ints(day=[0], v=[1])), record(1, x=ints(day=[0], v=[2]))
    assert a.digest == record(1, x=ints(day=[0], v=[1])).digest != b.digest
    others = [record(1, y=ints(day=[0], v=[1])), record(1, x=ints(day=[0], w=[1])), record(1, x=ints(day=[0], v=[None])), record(1, x=ints(day=[0, 0], v=[1, 1]))]
    assert len({r.digest for r in (a, b, *others)}) == 6
    assert isinstance(np.asarray(a.column("absent", "v")), np.ndarray)


def test_every_table_is_compared_whatever_stands_before_it():
    a = record(2, activity=ints(day=[0], n=[1]), people=ints(day=[0], n=[1]), roster=ints(person=[1]), skills=ints(person=[1]))
    b = record(2, activity=ints(day=[0], n=[1]), people=ints(day=[1], n=[1]), roster=ints(person=[2]), skills=ints(person=[2]))
    assert differing_rows(a, b).tolist() == [1, 1]
    # An empty cell and a zero, and a week counted on its last day.
    assert differing_rows(record(9, x=ints(week=[0], n=[0])), record(9, x=ints(week=[0], n=[None]))).tolist() == [0] * 6 + [2, 0, 0]
    assert differing_rows(record(15, x=ints(week=[1], n=[0])), record(15, x=ints(week=[1], n=[1]))).tolist() == [0] * 13 + [2, 0]


def test_kinds_of_row_keep_every_pair_apart():
    table = ints(day=[0] * 4, what=[0, 0, 1, 1], owner=[0, 1, 0, 1])
    assert patterns(record(1, activity=table))["activity"] == [f"what={w} owner={o}" for w in (0, 1) for o in (0, 1)]
