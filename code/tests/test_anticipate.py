"""Forecasts of a decision, on companies made by hand whose truth is known, with stand-ins for the models."""
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest
from fake import ints
from test_decisions import ByHand

from topaus_bench import anticipate
from topaus_bench.anticipate import FIRST, Plan, build, cases, chances, checked, decided_in_words, forecast, results, run_forecasts, run_reader, score, swapped, table
from topaus_bench.claude import Failed, Model, Refused, ask_once
from topaus_bench.design import draw, KEYS
from topaus_bench.env import Refused as NotAForecast
from topaus_bench.questions import QUESTIONS, After, answers
from topaus_bench.record import Record

ROOT = Path(__file__).parents[1]
PLAN = Plan.read(ROOT / "releases" / "anticipate.json")
SMALL = replace(PLAN, training=12, per_cell=2, usual=1.0, study=replace(PLAN.study, recipes=("by-hand",), populations=None, resamples=200, decisions={
    k: PLAN.study.decisions[k] for k in ("30% of building", "30% of service", "10% of the company", "one key person")}))
STUB = Model("stub", "stub-1", "low", "graded", (sys.executable, str(ROOT / "tests" / "stub_forecaster.py")))


def extra(draw):
    """What a decision changes in one company beyond the rule: from -2% to +2% of its work and revenue, for as long as the record lasts."""
    return draw % 5 / 100 - 0.02


class Books(ByHand):
    """By hand, with customers, contracts and hours: whoever cuts service people loses one or two customers thirty days later."""

    def decided(self, recipe, draw, days, script):
        record = super().decided(recipe, draw, days, script)
        since = np.where(np.arange(days) >= script[0]["day"], 1 + extra(draw), 1.0)
        finances, activity = record.tables["finances"], record.tables["activity"]
        served = any(60 <= e["act"]["Dismiss"]["person"] < 92 for e in script)
        book = [20 - (1 + draw % 2) * int(served and d >= script[0]["day"] + 30) for d in range(days)]
        return Record(days, {**record.tables, "headcount": ints(day=range(days), present=record.column("headcount", "present").tolist(), customers=book),
                             "finances": finances.set_column(1, "revenue", pa.array(np.rint(record.column("finances", "revenue") * since).astype(int))),
                             "activity": activity.set_column(activity.column_names.index("done"), "done", pa.array(np.rint(record.column("activity", "done") * since).astype(int)))})

    def _record(self, days, gone, day, asked=()):
        record, lost = super()._record(days, gone, day, asked), any(60 <= p < 92 for p in gone)
        tables, present = dict(record.tables), record.column("headcount", "present")
        wobble = 10 * (np.arange(days) % 7)
        every = range(days)
        customers = [20 - int(lost and d >= day + 30) for d in every]
        tables["headcount"] = ints(day=every, present=present.tolist(), customers=customers)
        tables["contracts"] = ints(day=[5] * 20 + [day + 30] * lost, change=[0] * 20 + [3] * lost)
        work = present * 10 + wobble
        tables["hours"] = ints(day=[d for d in every for _ in range(3)], scope=[1] * 3 * days, entity=[0, 1, 3] * days, used_for=[7] * 3 * days, minutes=np.repeat(work, 3).tolist())
        return Record(days, tables)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("anticipate")
    return out, build(Books(), SMALL, out, workers=2)


def test_the_plan_as_written(built):
    # Forty companies: two of each of four kinds for each of five decisions; the last horizon is always inside the record.
    assert len(PLAN.study.recipes) * len(PLAN.study.decisions) * PLAN.per_cell == 40 and PLAN.study.last_day + 360 <= PLAN.study.days
    assert PLAN.reader not in PLAN.forecasters and len(PLAN.targets) == 6
    out, learnt = built
    assert learnt["training"] == dict.fromkeys(SMALL.study.decisions, 12) and len(cases(out)) == 8
    assert {c["decision"] for c in cases(out)[:4]} == set(SMALL.study.decisions)
    # No company of one set, or of the cost study, is in the other.
    drawn = [{PLAN.company(which, r, i).draw for r in PLAN.study.recipes for i in range(40)} for which in ("training", "evaluation/0", "evaluation/1")]
    assert len(set.union(*drawn)) == 3 * 160
    panel = {draw(key, f"{split}/{r}/{i}", "company") for split, key in KEYS.items() for r in PLAN.study.recipes for i in range(200)}
    assert not panel & set.union(*drawn)


def test_the_truth_is_the_company_against_itself(built):
    for c in cases(built[0]):
        share = len(c["people"]) / 100
        kept = 1 + extra(c["draw"])
        assert c["effects"]["work_delivered"]["90"] == pytest.approx(100 * ((1 - share) * kept - 1), abs=0.06) and c["effects"]["revenue"]["360"] == pytest.approx(100 * (kept - 1), abs=0.06)
        served = c["struck"].get("serve", 0) > 0
        assert c["effects"]["customers"] == {h: pytest.approx(-5 * (1 + c["draw"] % 2) if served else 0) for h in ("90", "360")}
        assert c["answers"]["customers_lost"] == ("more" if served else "as many") and c["answers"]["cash_at_end"] == "more"
        assert c["answers"]["size_at_end"] == "the same size" and (c["answers"]["revenue_fell"] == "by day 90") == ((1 - share) * kept <= 0.99) and c["answers"]["cut_again"] == "no"
        if c["department"]:
            assert c["answers"]["work_fell_first"] not in (c["department"], "none")


def test_a_company_that_nearly_stops_without_the_decision_does_not_blow_the_change_up():
    """The gap is read against the day of the decision, so a small one stays small whatever the other company has become."""
    other = Books().record("x", 0, 720, None, "twin")
    faded = np.where(np.arange(720) >= 300, 1, other.column("finances", "revenue"))
    dying, less = (Record(720, {**other.tables, "finances": other.tables["finances"].set_column(1, "revenue", pa.array(v))}) for v in (faded, np.where(np.arange(720) >= 300, 20_001, faded)))
    assert anticipate.effects(less, dying, SMALL.study, 250)["revenue"]["360"] == pytest.approx(2.0)


def test_a_department_may_be_named(built):
    assert {c["department"] for c in cases(built[0]) if c["decision"] == "30% of service"} == {"serve"}
    with pytest.raises(ValueError, match="name its department"):
        replace(PLAN.study, decisions={"x": {"among": "department", "share": 0.3, "department": "legal"}})


def test_a_refused_company_gives_its_place_to_the_next(tmp_path):
    plan = replace(SMALL, study=replace(SMALL.study, decisions={"10% of the company": {"among": "company", "share": 0.1}}))
    source, first = Books(), []

    def decided(recipe, draw, days, script, plain=source.decided):
        if draw == plan.company("evaluation/0", "by-hand", 0).draw:
            first.append(draw)
            raise anticipate.DecisionRefused("no")
        return plain(recipe, draw, days, script)
    source.decided = decided
    build(source, plan, tmp_path)
    cell = json.loads((tmp_path / "truth" / "cells" / "by-hand-0.json").read_text())
    assert first and cell["passed_over"] == [{"index": 0, "why": "no"}] and [c["index"] for c in cell["cases"]] == [1, 2]


def test_the_questions_are_read_from_the_records():
    mine, other = Books()._record(720, [62], 200, [62]), Books().record("x", 0, 720, None, "twin")
    after = After(mine, other, 200, "serve")
    assert after.count("contracts", change=3) == (1, 0) and after.count("people", change=1, cause=2) == (1, 0)
    assert answers(mine, other, 200, None).keys() == QUESTIONS.keys() and answers(other, other, 200, None)["revenue_fell"] == "never"
    # A fall is first seen once thirty days, all after the decision, have passed.
    assert After(Books()._record(720, list(range(10)), 200, []), other, 200, None).below(lambda r: r.column("headcount", "present"), 0.05) == 30
    assert all(t in q.answers for q, t in ((QUESTIONS[n], v) for n, v in answers(mine, other, 200, "serve").items()))
    with pytest.raises(ValueError, match="whole span"):
        answers(mine, other, 400, None)


def test_the_score_is_best_for_what_one_believes():
    assert score(3.0, (3.0, 3.0, 3.0)) == 0 and score(-4.0, (0.0, 0.0, 0.0)) == pytest.approx(4.0)
    truths = np.random.default_rng(0).normal(size=20_000)
    at = lambda low, middle, high: float(np.mean([score(t, (low, middle, high)) for t in truths]))  # noqa: E731
    best = at(-1.2816, 0, 1.2816)
    assert best < min(at(-0.8, 0, 0.8), at(-2, 0, 2), at(-0.8, 0.5, 1.8))


@pytest.mark.parametrize("change", [{"explanation": "x" * 1501}, {"explanation": " "}, {"low": 1}, {"low": -101}, {"high": float("inf")}, {"middle": True}, {"missing": 1}])
def test_a_forecast_is_checked(change):
    at = {"low": -5, "middle": -1, "high": 0}
    good = {"forecast": {o: {str(h): dict(at) for h in (90, 360)} for o in anticipate.OUTCOMES}, "explanation": "x"}
    assert checked(good, PLAN.targets)["numbers"]["customers"]["90"] == [-5.0, -1.0, 0.0]
    if "explanation" in change:
        good |= change
    elif "missing" in change:
        del good["forecast"]["customers"]["360"]
    else:
        good["forecast"]["revenue"]["90"] |= change
    with pytest.raises(NotAForecast):
        checked(good, PLAN.targets)


def test_a_forecast_through_the_protocol_shows_the_day_and_no_later(built, monkeypatch):
    monkeypatch.setenv("TERM", "plain")
    source, case, days = Books(), next(c for c in cases(built[0]) if c["decision"] == "10% of the company"), []
    plain = source.record
    source.record = lambda recipe, draw, d, plant, side: days.append(d) or plain(recipe, draw, d, plant, side)
    said = forecast(source, SMALL, case, STUB)
    assert days == [case["day"]] and said["said"]["explanation"] == "Work falls by a tenth." and said["said"]["numbers"]["revenue"]["360"] == [-9, -5, 0]
    assert said["session"]["ended"] == "finished" and [e["action"]["type"] for e in said["events"]] == ["arrive", "query", "report"]
    # Its people carry the episode's own numbers, never the engine's.
    shown = decided_in_words(case, lambda p: p + 1000)
    assert "10 of the company's 100 people are let go" in shown and all(str(p + 1000) in shown for p in case["people"]) and "employee" not in decided_in_words(case)


def test_the_people_named_are_the_ones_the_records_show_under_the_same_numbers(built, monkeypatch):
    case, seen = next(c for c in cases(built[0]) if c["decision"] == "30% of service"), {}
    monkeypatch.setattr(anticipate.claude, "_sit", lambda episode, opening, *_: seen.update(record=episode.record, opening=opening) or {})
    forecast(Books(), SMALL, case, STUB)
    record, plain = seen["record"], Books().record("x", 0, case["day"], None, "twin")
    kind = dict(zip(record.column("teams", "team").tolist(), record.column("teams", "kind").tolist(), strict=True))
    of = {p: kind[t] for p, t in zip(record.column("roster", "person").tolist(), record.column("roster", "team").tolist(), strict=True)}
    named = [int(n) for n in seen["opening"].split("(employee numbers ")[1].split(")")[0].split(", ")]
    assert len(named) == len(case["people"]) and {of[p] for p in named} == {1} and sorted(named) != sorted(case["people"]) and record.digest != plain.digest


def test_a_model_that_never_reports_has_no_forecast(built, monkeypatch):
    monkeypatch.setenv("TERM", "silent")
    said = forecast(Books(), SMALL, cases(built[0])[0], STUB)
    assert said["said"] is None and said["session"]["ended"] == "stopped" and said["session"]["told_to_continue"] == 2


def test_a_question_without_tools(monkeypatch):
    monkeypatch.setenv("TERM", "plain")
    said = ask_once(STUB, "- `cut_again`: Did it? Answers: `yes`, `no`.")
    assert chances(said["text"], {"cut_again": ("yes", "no")}) == {"cut_again": {"yes": 0.5, "no": 0.5}} and said["usage"]["output_tokens"] == 2
    monkeypatch.setenv("TERM", "broken")
    with pytest.raises(Failed):
        ask_once(STUB, "x")
    monkeypatch.setenv("TERM", "extra")
    with pytest.raises(Refused, match="Bash"):
        ask_once(STUB, "x")


@pytest.mark.parametrize("text", ["no", '{"q": 1}', '{"q": {"a": 1}}', '{"q": {"a": 0.9, "b": 0.3}}', '{"q": {"a": 2, "b": -1}}', "[1]"])
def test_an_answer_that_is_not_as_asked_is_none(text):
    assert chances(text, {"q": ("a", "b")}) is None


def test_a_whole_experiment_with_stand_ins(built, monkeypatch):
    out, learnt = built
    everyone, by_id = cases(out), {c["id"]: c for c in cases(out)}

    def told(source, plan, case, model):
        # One knows the truth and explains it; the other says that nothing changes.
        knows = model.name == "sees"
        numbers = {o: {h: [v, v, v] if knows else [0.0] * 3 for h, v in of.items()} for o, of in case["effects"].items()}
        return {"id": case["id"], "said": {"numbers": numbers, "explanation": case["id"] if knows else "Nothing."}, "events": [], "session": {"usage": {"output_tokens": 3}, "seconds": 60}}
    monkeypatch.setattr(anticipate, "forecast", told)
    named = lambda n: replace(STUB, name=n)  # noqa: E731
    plan, heard = replace(SMALL, forecasters=("sees", "blind")), []
    run_forecasts(Books(), plan, out, 2, model=named)

    def ask(model, text):
        heard.append(text)
        case = next((c for i, c in by_id.items() if text.count(f"explanation:\n\n{i}")), None)
        asked = {q: QUESTIONS[q].offered(None) for q in learnt["asked"]}
        said = {q: {a: (float(a == case["answers"][q]) if case else 1 / len(asked[q])) for a in asked[q]} for q in asked}
        if text.count("ther than") and "`build`" not in text:
            said["work_fell_first"].pop("build")
        elif "`serve`" not in text:
            said["work_fell_first"].pop("serve")
        for q in said:
            total = sum(said[q].values())
            said[q] = {a: p / total if total else 1 / len(said[q]) for a, p in said[q].items()}
        return {"text": json.dumps(said)}
    run_reader(plan, out, 2, model=named, ask=ask)
    # The case alone is read once for both forecasters; numbers, explanation and another company's once each.
    assert len(heard) == 8 + 2 * 3 * 8 and sum("forecast" not in t for t in heard) == 8
    run_reader(plan, out, 2, model=named, ask=ask)
    assert len(heard) == 56

    result = results(plan, out)
    sees, blind = result["forecasters"]["sees"], result["forecasters"]["blind"]
    assert sees["score"]["value"] == 0 and all(t["held"] == t["of"] == 8 for t in sees["by_target"].values())
    assert blind["better_than"]["no effect"]["value"] == 0 and sees["better_than"][FIRST]["value"] == sees["rivals"][FIRST]["value"]
    assert sees["reader"]["explanation_beyond_numbers"]["low"] > 0 and blind["reader"]["explanation_beyond_numbers"]["value"] == 0
    assert "| sees | 8 | 0.00 |" in table(result) and f"Middle company, gain on: {FIRST}, blind: " in table(result)
    said = {c["id"]: {"explanation": c["id"]} for c in everyone}
    assert all((o := swapped(c, everyone, said)) != c["id"] and by_id[o]["decision"] == c["decision"] for c in everyone)


def test_no_more_than_four_models_run_at_a_time(built):
    with pytest.raises(ValueError, match="at most 4"):
        run_forecasts(Books(), SMALL, built[0], 5)


def test_the_limit_it_is_told_of_is_the_one_it_has(built):
    text = anticipate.words(PLAN, cases(built[0])[0], lambda p: p)
    assert "You have\n60 queries." in text and anticipate.BUDGET.queries == 60 and "{" not in text
