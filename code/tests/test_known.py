"""What was known when a model rang: the evidence against the program's own weights, a watch written by hand, and an open run read whole."""
import json
from dataclasses import replace

import numpy as np
import pytest
from fake import FakeCompanies
from test_run import SIBLINGS, acting, run

from topaus_bench import changes, known, results
from topaus_bench.design import KEYS, families
from topaus_bench.env import Report
from topaus_bench.answers import standing
from topaus_bench.scoring import Planted, Quiet
from topaus_bench.signals import Watch
from topaus_bench.times import Times

NAMES = ("customers-harder-to-keep", "sales-stop-closing")
LOST, SIGNED = "select day, count(*) from contracts where change = 3 group by day", "select count(*) from contracts where change = 0"
SHOCK = next(f for f in families(replace(SIBLINGS, recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"development": 12}}), "development", KEYS["development"])
             if f.plant.problem == "delivery-shock")


def test_the_evidence_is_the_programs_own_weight_with_its_prior_taken_out():
    names = ("delivery-shock", "sales-stop-closing")
    watch = Watch(FakeCompanies().record("fake", 3, 360, SHOCK.plant, "planted"), range(90, 361))
    said = known.evidence(changes.posterior(watch, names))
    for i, problem in enumerate(names):
        begun = np.array([sum(s < d for s in changes.ANY.starts) for d in watch.days]) * changes.STEP / changes.ANY.among
        own = changes.weigh(watch, problem, betting=False).evidence
        some = (begun > 0) & (np.abs(own) < 60)
        assert some.sum() > 50 and np.allclose(np.log(said[some, i]), own[some] - np.log(begun[some]), atol=1e-6)
    assert (said[0] == 1).all()
    assert [known.band(x) for x in (0.5, 1, 9.9, 10, 99, 100, 1e30)] == [0, 1, 1, 2, 2, 3, 3]


def test_a_question_reaches_a_count_when_it_could_bring_it_back():
    assert known.reached(LOST, "customers-harder-to-keep") and not known.reached(LOST, "sales-stop-closing")
    assert known.reached("select * from contracts", "sales-stop-closing") and known.reached("select * from contracts", "customers-harder-to-keep")
    building = "select sum(a.failed) from activity a join queues q on q.queue = a.entity where a.what = 1 and q.kind = 0"
    assert known.reached(building, "delivery-shock") and not known.reached(building, "service-shock")


def program(level, chances):
    """The registered program's stored answers on days 90 to 200: its chance of each of two problems in stretches of days."""
    days = np.arange(90, 201)
    said = known.Answers(days, np.zeros(len(days)), np.zeros(len(days), bool), np.zeros(len(days), int), NAMES, np.zeros((len(days), 0), bool), np.full(len(days), -1),
                         np.ones(len(days), bool), np.tile([0.98, 0.01, 0.01], (len(days), 1)), ("none", *NAMES))
    for first, (lost, sales) in chances.items():
        said.chances[days >= first] = 1 - lost - sales, lost, sales
    said.level[days >= 160] = level
    return said


def episode(*looks):
    """Looks as (day, the questions with how many rows each brought, the problem named, whether it rang)."""
    events, reports = [], []
    for day, questions, what, alarm in looks:
        events += [{"visit": day, "action": {"type": "query", "sql": sql}, "observation": {"ok": True, "rows": rows}} for sql, rows in questions]
        reports.append({"visit": day, "what": what, "alarm": alarm})
    return {"events": events, "reports": reports}


def case(watched, problem=None, readable=None):
    said = standing([Report(visit=r["visit"], probability=0.5, alarm=r["alarm"], what=r["what"], teams=None, start_day=None) for r in watched["reports"]], range(90, 201), NAMES)
    if problem is None:
        return Quiet("q", "fake", "twin", False, said, "q")
    return Planted("s", "fake", problem, "2x", 2.0, 0, (), 300, Times(120, None, readable, None, None, None), said, None, "s")


def prior(day):
    begun = sum(s < day for s in changes.ANY.starts) * 5 / 630
    return begun / 4 / (1 - begun / 2)


def test_one_watch_read_by_hand():
    said = program(0.9, {130: (0.4, 0.1), 150: (0.85, 0.05)})
    went = episode((90, [(LOST, 3)], NAMES[1], False), (130, [(LOST, 9), (SIGNED, 0)], NAMES[0], False), (150, [(SIGNED, 1)], NAMES[0], True), (170, [(LOST, 2)], NAMES[0], True))
    row = known.watch(case(went, NAMES[0], 160), went, said, 0.8, {})
    call = row["call"]
    assert (call["verdict"], call["day"], call["from_start"], call["from_evidence"], call["since_last_look"]) == ("right", 150, 30, -10, 20)
    # It last had the lost customers on day 130, so the evidence is that day's, and not what the program held when the model rang.
    assert call["asked_days_before"] == 20 and call["evidence"] == pytest.approx(0.4 / 0.5 / prior(130)) and call["evidence_that_day"] == pytest.approx(0.85 / 0.1 / prior(150))
    assert (call["questions"], call["questions_that_day"], call["counts_that_day"], call["counts"], call["program_had_rung"]) == (4, 1, 1, 2, False)
    assert [(x["band"], x["rang"]) for x in row["looks"]] == [(None, False), (2, False), (3, True)] and row["let_pass"] == 1      # nothing after the first call counts
    assert known.watch(case(went, NAMES[1], 160), went, said, 0.8, {})["call"]["verdict"] == "wrong name"


def test_a_false_call_says_whether_the_company_had_done_it_by_itself_and_a_question_without_rows_asked_nothing():
    said = program(0.9, {})
    went = episode((90, [], NAMES[0], False), (175, [(LOST, 0)], NAMES[0], True))
    call = known.watch(case(went), went, said, 0.8, {NAMES[0]: {"day": 40, "size": 2.0}})["call"]
    assert call["verdict"] == "false" and call["evidence"] is None and call["own_change"] is True and call["program_had_rung"] and call["from_start"] is None
    assert known.watch(case(went), went, said, 0.8, {NAMES[0]: {"day": 176, "size": 2.0}})["call"]["own_change"] is False
    quiet = episode((90, [(LOST, 1)], NAMES[0], False))
    rows = [known.watch(case(went), went, said, 0.8, {}), known.watch(case(quiet), quiet, said, 0.8, {})]
    told = known.totals(rows)
    assert told["quiet"] == 2 and told["at_the_call"]["false"]["calls"] == told["at_the_call"]["false"]["never_asked"] == 1 and rows[1]["call"] is None
    with pytest.raises(ValueError, match="not the one that is scored"):
        known.watch(case(quiet), went, said, 0.8, {})


def test_an_open_run_is_read_whole_and_any_other_is_refused(tmp_path):
    design = replace(SIBLINGS, rival="change-posterior", recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"development": 12, "rehearsal": {"fake": 6}}})
    frozen = results.score(run(tmp_path / "development", key=KEYS["development"], release=design))["frozen"]
    out = run(tmp_path / "rehearsal", split="rehearsal", key=KEYS["rehearsal"], release=design, models={"opus-graded": acting("team-detector"), "haiku-graded": acting("always")})
    scored = results.score(out, frozen)
    found = {m: known.watches(out, m) for m in ("opus-graded", "haiku-graded")}
    for model, rows in found.items():
        told, stored = known.totals(rows), scored["investigators"][model]["as_declared"]
        assert told["at_the_call"]["false"]["calls"] == stored["false_alarms"]["count"] and told["quiet"] == stored["false_alarms"]["of"]
        assert told["at_the_call"]["before the start"]["calls"] == stored["alarms_before_start"]["count"] and told["struck"] == stored["alarms_before_start"]["of"]
        assert sum(x["rang"] for x in told["looks_by_band"]) + told["looks_before_any_evidence"]["rang"] == told["at_every_call"]["calls"] == len(known.points(rows))
        assert not {r["company"] for r in rows} & set(json.dumps([told, known.points(rows)]).split('"'))
    beside = known.same_companies(found)["opus-graded and haiku-graded"]
    assert beside["false_both"] + beside["false_only_first"] == known.totals(found["opus-graded"])["at_the_call"]["false"]["calls"]
    with pytest.raises(ValueError, match="not an open rehearsal"):
        known.watches(tmp_path / "development", "opus-graded")


def test_the_file_in_the_repository_holds_totals_that_agree_and_no_company():
    kept = json.loads((known.Path(known.__file__).parents[2] / "data" / "known-when-it-rang.json").read_text())
    assert kept["models"]["first"].keys() == set(known.FIRST) == kept["points"].keys()
    for model, told in kept["models"]["first"].items():
        assert (told["struck"], told["readable"], told["quiet"]) == (14, 13, 30)
        verdicts = {v: sum(p["verdict"] == v for p in kept["points"][model]) for v in known.VERDICTS}
        assert verdicts == {v: told["at_the_call"][v]["calls"] for v in known.VERDICTS}
        assert told["before_the_evidence_day"] + told["on_it"] + told["after_it"] + told["right_and_never_readable"] == verdicts["right"]
        assert told["struck"] == told["never_called_in_a_struck_company"] + sum(verdicts.values()) - verdicts["false"]
    companies = json.loads((known.Path(known.__file__).parents[2] / "data" / "practice-companies.json").read_text())["companies"]
    assert not any(c in json.dumps(kept) for c in companies)
