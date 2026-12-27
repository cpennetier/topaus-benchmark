"""An episode's own numbers: they hide who belongs with whom, and change nothing else."""
import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest
from fake import FakeCompanies, ints
from test_run import RELEASE, acting, plan

from topaus_bench import results
from topaus_bench.design import Plant
from topaus_bench.investigators import READING, Planted, reference
from topaus_bench.numbers import HOLDS, KINDS, Numbers
from topaus_bench.record import Record
from topaus_bench.run import Built, run_split
from topaus_bench.scoring import Stay
from topaus_bench.signals import Watch

# Columns of permitted tables that hold no team, person or queue. A new column must join one list or the other.
PLAIN = """
people: day change function band until serial cause
company_log: day kind b amount until figure
decisions: submitted_day effect_day outcome_day source act arg2 arg3 function decision_group outcome
operations_events: day kind
activity: day what owner kind n outside across_inside across_outside asked done failed returned lapsed
hours: day scope used_for minutes
headcount: day present teams customers
contracts: day customer change annual_cents ask asked delivered failed
ledger: day posting scope cents
finances: day revenue pay cash
runway: day runway_days burn_cents
reporting_lines: day
weekly_contacts: week channel n
projects: project opened seats closed outcome
project_staff: day project change
customer_teams: day customer
founder_skills: skill
queues: day owner_family kind
roster: function band arrival
teams: kind status size
customers: customer
"""


def test_every_permitted_column_is_known_to_hold_such_a_number_or_not():
    files = json.loads((Path(__file__).parents[1] / "data" / "observables.json").read_text())["files"]
    plain = {(line.split(":")[0], c) for line in PLAIN.strip().splitlines() for c in line.split(":")[1].split()}
    held = {(t, c) for t, columns in HOLDS.items() for c in columns}
    permitted = {(f["table"], spec.get("as", c)) for f in files.values() if f["permitted"] for c, spec in f["columns"].items() if spec["permitted"]}
    assert not plain & held and plain | held == permitted


def books() -> Record:
    """Three teams of two people in the engine's order: people 0 and 1 in team 0, and so on. Queue t is team t's."""
    return Record(9, {
        "roster": ints(person=range(6), team=[0, 0, 1, 1, 2, 2]),
        "teams": ints(team=[0, 1, 2], lead=[0, 2, 4], size=[2, 2, 2]),
        "queues": ints(day=[0] * 4, queue=[0, 1, 2, 3], owner_family=[1, 1, 1, 2], owner=[0, 1, 2, 0], kind=[0] * 4),
        "projects": pa.table({"project": pa.array([0], pa.int64()), "queues": pa.array([[3, 1]], pa.list_(pa.int64()))}),
        "activity": ints(day=[1, 1, 1, 2], what=[0, 1, 1, 1], owner=[0, 2, 2, 2], entity=[2, 0, 1, 1], n=[5, 6, 7, 8]),
        "operations_events": ints(day=[3, 4], kind=[1, 2], entity=[2, 2], arg=[(1 << 16) | 4, 1]),
        "decisions": ints(submitted_day=[1, 1, 1, 1], act=[8, 3, 0, 9], target=[2, 2, 2, 2], arg0=[0, 4, None, 1], arg1=[4, None, None, None], actor=[None, 5, 4, None]),
        "company_log": ints(day=[1, 2], kind=[7, 5], subject=[2, 2], a=[4, 4]),
        "weekly_contacts": ints(week=[0, 0], person_a=[0, 5], person_b=[5, 0], channel=[1, 0], n=[1, 2]),
    })


FIXED = Numbers({"team": (2, 0, 1), "person": (5, 4, 3, 2, 1, 0), "queue": (1, 2, 3, 0)})


def test_each_number_changes_where_it_stands_for_one_and_nowhere_else():
    shown = {name: t.to_pydict() for name, t in FIXED.relabel(books()).tables.items()}
    assert shown["roster"] == {"person": list(range(6)), "team": [1, 1, 0, 0, 2, 2]}
    assert shown["teams"] == {"team": [0, 1, 2], "lead": [3, 1, 5], "size": [2, 2, 2]}
    assert shown["queues"] == {"day": [0] * 4, "queue": [0, 1, 2, 3], "owner_family": [2, 1, 1, 1], "owner": [0, 2, 0, 1], "kind": [0] * 4}
    assert shown["projects"]["queues"] == [[0, 2]]
    # A team's talk (owner 0) takes the team's number and a queue's work (owner 2) the queue's.
    assert shown["activity"] == {"day": [1, 1, 1, 2], "what": [0, 1, 1, 1], "owner": [0, 2, 2, 2], "entity": [1, 1, 2, 2], "n": [5, 6, 7, 8]}
    # The manager is the low half of `arg`; a renewal's customer and answer are no such number.
    assert shown["operations_events"] == {"day": [3, 4], "kind": [1, 2], "entity": [3, 2], "arg": [(1 << 16) | 1, 1]}
    by_act = {act: (t, a, b, who) for act, t, a, b, who in zip(*(shown["decisions"][c] for c in ("act", "target", "arg0", "arg1", "actor")), strict=True)}
    assert by_act == {8: (2, 5, 1, None), 3: (1, 1, None, 0), 0: (3, None, None, 1), 9: (2, 1, None, None)}
    assert shown["company_log"] == {"day": [1, 2], "kind": [7, 5], "subject": [1, 2], "a": [1, 4]}
    # A meeting's pair is written lower number first; who opened a conversation stays who opened it.
    pairs = set(zip(*(shown["weekly_contacts"][c] for c in ("channel", "person_a", "person_b")), strict=True))
    assert pairs == {(1, 0, 5), (0, 0, 5)}


def test_the_order_of_the_rows_tells_nothing():
    r = books()
    turned = Record(9, {name: t.take(list(range(t.num_rows))[::-1]) for name, t in r.tables.items()})
    assert FIXED.relabel(r).digest == FIXED.relabel(turned).digest


def test_a_move_to_no_team_in_particular_is_no_team():
    # The engine writes 65535 there. Taken for a team, it would stretch the shuffle over 65,536 numbers.
    r = Record(9, {**books().tables, "decisions": ints(submitted_day=[1], act=[2], target=[0], arg0=[65535], arg1=[None], actor=[None])})
    drawn = Numbers.draw(r, 7)
    assert drawn.shown == Numbers.draw(books(), 7).shown and drawn.shown["team"] != () and max(drawn.shown["team"]) == 2
    assert drawn.relabel(r).column("decisions", "arg0").tolist() == [65535]


def test_a_shuffle_covers_what_is_in_use_and_goes_back():
    drawn = Numbers.draw(books(), 7)
    assert {k: sorted(v) for k, v in drawn.shown.items()} == {"team": [0, 1, 2], "person": list(range(6)), "queue": [0, 1, 2, 3]}
    assert all(drawn.true(kind, drawn.show(kind, n)) == n for kind in KINDS for n in range(9))
    assert drawn.show("team", 3) == 3 and drawn == Numbers.draw(books(), 7) != Numbers.draw(books(), 8)
    assert Numbers.draw(Record(1, {}), 1).shown == {"team": (), "person": (), "queue": ()}


@pytest.mark.parametrize("name", [*READING, "reference-reader"])
def test_a_program_says_the_same_of_the_company_under_any_numbers(name):
    # Weak enough for no reading to reach the top of the scale, where teams would tie.
    record = FakeCompanies().record("fake", 5, 270, Plant("delivery-shock", 1, 200, 90, strength=1.4), "planted")
    numbers = Numbers.draw(record, 3)
    assert numbers.shown["team"] != (0, 1, 2, 3)
    stays = (Stay(1, 0, None), Stay(3, 0, None))
    told = tuple(Stay(numbers.show("team", s.team), s.first, s.until) for s in stays)

    def says(r, teams):
        watch = Watch(r, [150, 270])
        return reference(watch, Planted("delivery-shock", teams)) if name == "reference-reader" else READING[name](watch, ("delivery-shock",))
    plain, shown = says(record, stays), says(numbers.relabel(record), told)
    assert shown.level == pytest.approx(plain.level) and (shown.since == plain.since).all()
    assert sorted(numbers.true("team", t) for t in shown.named(270)) == list(plain.named(270))


def test_an_episode_keeps_its_numbers_and_the_score_reads_through_them(tmp_path):
    todo, everyone = plan(tmp_path, models={"bold": acting("team-detector")})
    built = Built.open(FakeCompanies(), everyone[1], RELEASE)
    early, late = (built.shown("planted", d).tables["activity"] for d in RELEASE.visits[:2])
    assert late.slice(0, early.num_rows).equals(early)                     # a day once shown is shown the same again
    assert built.numbers("planted") != built.numbers("twin")
    assert run_split(FakeCompanies(), todo, everyone, {"engine": "fake"})
    r = results.score(tmp_path)
    # The model named teams as its episode showed them; read back, they are teams of the struck unit.
    told = r["investigators"]["bold"]["as_declared"]["teams_precision"]
    assert told["families"] > 0 and told["value"] == 1.0
    named = [tuple(rep["teams"] or ()) for p in (tmp_path / "episodes" / "bold").iterdir() for rep in json.loads(p.read_text())["reports"] if rep["alarm"]]
    assert set(named) != {(0,), (1,), (2,), (3,)} or len(named) > 4
