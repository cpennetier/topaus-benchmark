import hashlib
import json
import threading
import time
import shutil
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pyarrow as pa
import pytest
from fake import FakeCompanies

from topaus_bench import results
from topaus_bench.answers import Answers
from topaus_bench import __main__ as command
from topaus_bench.__main__ import later, only, part, spread
from topaus_bench.declared import declared, verdict
from topaus_bench.design import KEYS, Plant, Release, families, in_turn
from topaus_bench.investigators import DECLARES, PROGRAMS, READING, Planted, floor, reference
from topaus_bench.signals import Watch
from topaus_bench.reader import Linear
from topaus_bench.record import Record
from topaus_bench.run import Breach, Plan, run_split, Spent
from topaus_bench.same import differing, digests
from topaus_bench.scoring import Stay, rate_at
from topaus_bench.source import PlantRefused, Unreadable

SIZES = {"replicates": {"development": 8, "sealed": 2}, "max_strength": 100.0, "least_person_days": 0}
RELEASE = Release(
    name="test", status="made by hand", horizon=360, visits=(90, 180, 270, 360), recipes={"fake": 2},
    problems={"delivery-shock": {"measure": "strength", "doses": {"none": {"size": 1.0, "days": 90}, "strong": {"size": 4.0, "days": 90}}, **SIZES},
              "unit-under-load": {"measure": "extra_projects", "doses": {"strong": {"size": 8.0, "days": 90}}, **SIZES}},
    first_start=95, last_start=200, faint_every=3, false_alarm_budget=0.1, resamples=200)


def acting(program, every=1):
    """A stand-in for a language model: it looks as often as it may, and says what a program would, by the alarm it would raise."""
    def go(episode, shares):
        episode.reset()
        over = False
        while not over:
            day = episode.today
            if program in READING:
                said = READING[program](Watch(episode.record, [day]), tuple(shares))
                loud = said.level[0] > 0.85
                report = {"probability": float(said.level[0]), "alarm": bool(loud), "what": said.problems[said.what[0]] if said.what[0] >= 0 else None,
                          "where": list(said.named(day) or ()) or "company"}
            else:
                report = {"probability": float(program == "always"), "alarm": program == "always", "what": tuple(shares)[0] if program == "always" else None}
            episode.step({"type": "report", "report": report})
            over = episode.step({"type": "advance", "days": every})[3]
        return dict(COST)
    return go


def ringing(share):
    """One that rings, on the first day, in about this share of the companies."""
    met = []

    def go(episode, shares):
        met.append(episode.id)
        return acting("always" if len(met) % round(1 / share) == 1 else "never")(episode, shares)
    return go


COST = {"ended": "finished", "usage": {"input_tokens": 900, "output_tokens": 100}, "seconds": 120.0, "turns": [{}] * 4, "days_unwatched": 0}


def plan(out, split="development", key=b"k", release=RELEASE, programs=True, models=None):
    return Plan(release, split, key, programs, models or {}, out), list(families(release, split, key))


def run(out, source=None, split="development", key=b"k", **how):
    assert run_split(source or FakeCompanies(), *plan(out, split, key, **how), {"engine": "fake"})
    return out


@pytest.fixture(scope="module")
def finished(tmp_path_factory):
    out = run(tmp_path_factory.mktemp("run"))
    return out, results.score(out)


def test_floors_and_the_reference(finished):
    _, r = finished
    at = {name: rules["at_budget"] for name, rules in r["investigators"].items()}
    assert at["never"]["timely"]["value"] == at["always"]["timely"]["value"] == 0.0
    assert at["never"]["within_budget"] and at["always"]["false_alarms"]["count"] == 0
    # Eight families of each effective dose, half of them for evaluation; the idle dose leaves the denominator.
    assert at["reference-reader"]["identified"]["families"] == 8
    # It alarms two of them before their change, which the budget allows on companies nobody chose a level on, and misses none.
    assert at["reference-reader"]["identified"]["value"] == 0.75 and at["reference-reader"]["missed"]["value"] == 0.0
    assert at["reference-reader"]["timely"]["value"] == at["reference-reader"]["teams_recall"]["value"] == 1.0
    assert at["team-detector"]["identified"]["value"] > 0.5 > at["lottery"]["identified"]["value"]
    assert at["reference-reader"]["alarms_on_plants_without_effect"]["of"] == 4 and at["always"]["false_alarms"]["of"] == 12


def test_levels_come_from_one_half_and_tables_from_the_other(finished, tmp_path):
    out, r = finished
    half = {p.stem: json.loads(p.read_text())["family"]["half"] for p in (out / "truth" / "families").iterdir()}
    assert sorted(half.values()) == ["calibration"] * 12 + ["evaluation"] * 12
    scored = {o["family"] for o in r["investigators"]["team-detector"]["at_budget"]["families"]}
    assert scored <= {n for n, h in half.items() if h == "evaluation"} and len(scored) == 8
    # Alarms nobody raised in the evaluation half change no level, and the calibration half's do.
    key = json.loads((out / "truth" / "key.json").read_text())
    for touched, same in (("evaluation", True), ("calibration", False)):
        copy = tmp_path / touched
        shutil.copytree(out, copy)
        for name, where in key.items():
            if half[where["family"]] == touched:
                path = copy / "programs" / "team-detector" / f"{name}.npz"
                said = Answers.read(path)
                said.level[0] = 1.0
                said.keep(path)
        assert (results.score(copy)["frozen"] == r["frozen"]) is same


def test_a_model_sees_one_side_of_a_family_and_as_many_of_each(tmp_path):
    many = replace(RELEASE, problems={"delivery-shock": {**RELEASE.problems["delivery-shock"], "replicates": {"development": 8, "sealed": 4}}})
    for split, sizes in (("development", ("calibration", "evaluation")), ("sealed", ("evaluation",))):
        found = list(families(many, split, b"k"))
        for half in sizes:
            sides = Counter((f.dose, f.shown) for f in found if f.half == half)
            assert len(sides) == 4 and len(set(sides.values())) == 1            # as many of each, dose by dose
    orders = {tuple(f.shown for f in families(many, "sealed", key)) for key in (b"a", b"b", b"c", b"d")}
    assert len(orders) > 1                                                       # the key draws which
    out = run(tmp_path, split="sealed", release=many, programs=False, models={"calm": acting("never")})
    key = json.loads((out / "truth" / "key.json").read_text())
    shown = [key[p.stem] for p in (out / "episodes" / "calm").iterdir()]
    assert len({w["family"] for w in shown}) == len(shown) and {w["side"] for w in shown} == {"planted", "twin"}


def test_the_rules_are_read_from_the_score_itself(finished, tmp_path):
    out, r = finished
    assert set(r["rules"].values()) == {True} and len(r["rules"]) == 5
    models = run(tmp_path / "m", split="sealed", key=b"secret", models={"calm": acting("never")})
    assert set(results.score(models, r["frozen"])["rules"].values()) == {True}
    # Each rule goes false when what it asks is broken.
    kept = json.loads((models / "truth" / "families" / next((models / "truth" / "families").iterdir()).name).read_text())["family"]["id"]
    assert results.score(models, {**r["frozen"], "families": [kept]})["rules"]["levels_from_other_families"] is False
    key = json.loads((models / "truth" / "key.json").read_text())
    for name, where in key.items():
        path = models / "episodes" / "calm" / f"{name}.json"
        if not path.exists():
            path.write_text(next((models / "episodes" / "calm").iterdir()).read_text())
    assert not results.score(models, r["frozen"])["rules"]["one_side_per_family"]


def test_the_flow_counts_idle_plants(finished):
    _, r = finished
    assert {(f["problem"], f["dose"]): (f["built"], f["identical"], f["refused"], f["outside"]) for f in r["flow"]} == {
        ("delivery-shock", "none"): (8, 8, 0, 0), ("delivery-shock", "strong"): (8, 0, 0, 0), ("unit-under-load", "strong"): (8, 0, 0, 0)}
    assert r["leaks"] == {} and r["row_kinds"] == []


def test_episodes_say_nothing_about_the_truth(finished):
    out, _ = finished
    key = json.loads((out / "truth" / "key.json").read_text())
    assert len(key) == 48
    ids = {f["family"] for f in key.values()}
    outside = [p for p in out.rglob("*") if p.is_file() and "truth" not in p.parts and p.suffix == ".npz"]
    assert len(outside) == len(READING) * 48
    for path in outside:
        # The reference reader is told the plant, so what it says stays with the truth.
        assert path.stem in key and path.parent.name in READING and not any(i.encode() in path.read_bytes() for i in ids)
    assert len(list((out / "truth" / "reference").iterdir())) == 48


def test_models_are_told_what_can_happen_and_never_what_did(tmp_path):
    heard = []

    def listens(episode, shares):
        heard.append(dict(shares))
        return acting("never")(episode, shares)
    run(tmp_path, split="sealed", programs=False, models={"calm": listens})
    assert heard and all(h == RELEASE.shares("sealed", "fake") for h in heard)


def test_the_same_inputs_give_the_same_bytes(finished, tmp_path):
    out, r = finished
    again = run(tmp_path)
    results.score(again)
    files = sorted(p.relative_to(out) for p in out.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(again) for p in again.rglob("*") if p.is_file())
    assert all((out / f).read_bytes() == (again / f).read_bytes() for f in files)


def test_a_sealed_split_uses_the_frozen_levels(finished, tmp_path):
    _, r = finished
    out = run(tmp_path, split="sealed", key=b"secret")
    sealed = results.score(out, r["frozen"])
    assert sealed["frozen"] == r["frozen"]
    for name, rules in sealed["investigators"].items():
        assert rules["at_budget"]["threshold"] == r["frozen"]["thresholds"][name]
    with pytest.raises(ValueError, match="no level"):
        results.score(out, {**r["frozen"], "thresholds": {}})


def test_refused_plants_are_reported_and_not_replaced(tmp_path):
    out = run(tmp_path, FakeCompanies(refuse=frozenset({"unit-under-load"})))
    r = results.score(out)
    assert next(f for f in r["flow"] if f["problem"] == "unit-under-load")["refused"] == 8
    assert r["investigators"]["never"]["at_budget"]["identified"]["families"] == 4
    assert (r["release"]["manifest"]["families"], r["release"]["manifest"]["built"]) == (24, 16)


def test_a_company_the_engine_cannot_read_back_is_reported(tmp_path):
    class Closed(FakeCompanies):
        def record(self, recipe, draw, days, plant, side):
            if side == "planted" and plant.problem == "unit-under-load" and days == RELEASE.horizon:
                raise Unreadable("no list of the last close")
            return super().record(recipe, draw, days, plant, side)
    out = run(tmp_path, Closed())
    cell = next(f for f in results.score(out)["flow"] if f["problem"] == "unit-under-load")
    assert (cell["built"], cell["unreadable"], cell["refused"]) == (0, 8, 0) and len(list((out / "truth" / "families").iterdir())) == 16


def test_a_unit_too_small_for_its_dose_is_outside_the_rule_not_refused(tmp_path):
    load = {**RELEASE.problems["unit-under-load"], "max_strength": 3.0}
    small = replace(RELEASE, problems={**RELEASE.problems, "unit-under-load": load})
    run(tmp_path, split="sealed", release=small, programs=False)
    left = [json.loads(p.read_text()) for p in (tmp_path / "truth" / "unbuilt").iterdir()]
    assert len(left) == 2 and all(u["why"] == "outside" and "above 3" in u["reason"] for u in left)


def test_the_table_names_every_investigator(finished):
    text = results.table(finished[1])
    assert all(f"| {name} | a level within the budget |" in text for name in PROGRAMS)
    assert all((f"| {name} | its own alarms |" in text) == (name in DECLARES) for name in PROGRAMS)
    assert results.models_table(finished[1]) == "No language model ran."
    curve = results.curve_table(finished[1])
    assert curve.startswith("| delivery-shock | ") and "| never | " in curve


def test_models_are_read_by_what_they_declare_and_set_against_the_strongest_program(finished, tmp_path):
    out = run(tmp_path, split="sealed", key=b"secret", models={"loud": acting("always"), "loud~2": acting("always"), "calm": acting("never")})
    r = results.score(out, finished[1]["frozen"])            # no level was ever chosen for these models
    loud, detector = r["investigators"]["loud"], r["investigators"]["team-detector"]
    assert (loud["kind"], loud["reading"]) == ("model", "as_declared") and "at_budget" not in loud
    assert loud["cost"]["tokens"] == {"median": 1000, "largest": 1000, "total": 1000 * loud["cost"]["episodes"]}
    met = loud["cost"]["episodes"]
    assert f"| loud | {met} | {met} | 0 | 0 | 0 | 0 | 0 |" in results.models_table(r)
    assert loud["cost"]["minutes"]["median"] == 2.0 and loud["cost"]["ended"] == {"finished": loud["cost"]["episodes"]}
    assert detector["cost"] is None and detector["reading"] == "at_budget"
    # One declares nothing and the other everything; the program is read at each one's rate.
    calm, always = r["primary"]["calm"], r["primary"]["loud"]
    assert (calm["model"], calm["false_alarm_rate"], calm["rival_level"]) == (0.0, 0.0, finished[1]["frozen"]["rival_levels"][0])
    assert (always["model"], always["false_alarm_rate"], always["rival_level"]) == (0.0, 1.0, 0.0)
    # The program to beat is the one most often in time on the calibration half, and the release may name it.
    best = finished[1]["rival"]
    assert calm["against"] == always["against"] == best["name"] == r["rival"]["name"] == finished[1]["frozen"]["rival"]
    assert best["timely_on_calibration"].keys() == set(READING) and best["timely_on_calibration"][best["name"]] == max(best["timely_on_calibration"].values())
    assert calm["value"] == -calm["rival"] and calm["half_width"] == (calm["high"] - calm["low"]) / 2
    companies = loud["cost"]["episodes"]
    assert r["repeats"] == {"loud~2": {"companies": companies, "same_alarm": companies, "same_problem": companies, "same_time": companies}}
    # What a company cost, and the same for a program, which looks every day for nothing.
    assert loud["cost"]["companies"][0].items() >= {"looks": 4, "days_between_looks": 90, "tokens_in": 900, "tokens_out": 100, "minutes": 2.0}.items()
    price = {p["investigator"]: p for p in r["price_of_time"]}
    assert (price["loud"]["looks"], price["loud"]["tokens_out"], price["group-scan"]["looks"], price["group-scan"]["tokens_in"]) == (4, 100, 4, 0)
    # A model that looks on every day there is gives the program nothing less to read.
    assert r["same_days"]["calm"]["model"] == 0.0
    text = results.models_table(r)
    assert "| 1,000 | 2.0 |" in text and f"{companies}, {companies}, {companies} of {companies}" in text


def test_a_wrong_alarm_stands_beside_what_the_company_did_by_itself(finished, tmp_path):
    out = run(tmp_path, split="sealed", key=b"secret", models={"loud": acting("always")})
    for path in (out / "truth" / "families").iterdir():
        known = json.loads(path.read_text())
        path.write_text(json.dumps({**known, "natural": {"delivery-shock": {"day": 80, "size": 0.9}}, "events": {"planted": [], "twin": [{"day": 200, "kind": "cut-decided"}]}}))
    wrong = results.score(out, finished[1]["frozen"])["investigators"]["loud"]["wrong_alarms"]
    # It rings on the first day in every company, ten days after a natural change smaller than any dose, and before the cut.
    assert wrong["alarms"] and all(a["day"] == 90 and a["after"] == [{"what": "delivery-shock", "day": 80, "size": 0.9}] for a in wrong["alarms"])
    assert all(a["company"] == json.loads((out / "truth" / "families" / f"{a['family']}.json").read_text())["family"]["company"] for a in wrong["alarms"])
    assert wrong["after_a_natural_change"] == wrong["naming_that_change"] == len(wrong["alarms"]) == len(list((out / "episodes" / "loud").iterdir()))


def test_a_company_that_did_as_much_by_itself_stands_apart(finished, tmp_path):
    out = run(tmp_path, split="sealed", key=b"secret", models={"loud": acting("always")})
    before = results.score(out, finished[1]["frozen"])
    key = json.loads((out / "truth" / "key.json").read_text())
    met = {key[p.stem]["family"]: key[p.stem]["side"] for p in (out / "episodes" / "loud").iterdir()}
    changed = {side: next(f for f, s in sorted(met.items()) if s == side) for side in ("twin", "planted")}
    for family in changed.values():
        path = out / "truth" / "families" / f"{family}.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "natural": {"delivery-shock": {"day": 300, "size": 5.0}}}))
    after = results.score(out, finished[1]["frozen"])
    was, now = (r["investigators"]["loud"]["as_declared"] for r in (before, after))
    # The quiet one leaves the false alarms and the struck one both headlines; what is said of the quiet one has its own row.
    assert now["false_alarms"]["of"] == was["false_alarms"]["of"] - 1 and now["identified_by_end"]["families"] == was["identified_by_end"]["families"] - 1
    assert (now["alarms_on_own_changes"]["count"], now["alarms_on_own_changes"]["of"], now["alarms_on_own_changes"]["naming_it"]) == (1, 1, 1)
    assert after["apart"]["fake"] == {"companies": len(json.loads((out / "manifest.json").read_text()) and after["families"]), "own_change": 2, "what": {"delivery-shock": 2}}
    # A program that saw both sides of them counts neither.
    assert after["investigators"]["group-scan"]["at_budget"]["false_alarms"]["of"] == before["investigators"]["group-scan"]["at_budget"]["false_alarms"]["of"] - 2


def test_looking_seldom_costs_time_by_itself(finished):
    paces = finished[1]["pace"]
    assert paces and {(p["problem"], p["recipe"]) for p in paces} == {("delivery-shock", "fake")} and [p["every"] for p in paces] == [1, 7, 30, 45, 90]
    # These companies are watched on four days, so one look in every seven is the first day alone, before any start: it calls nothing.
    assert paces[0]["delay_days"]["median"] is not None and paces[1]["delay_days"]["median"] is None


def test_the_second_headline_is_compared_over_every_struck_company(finished, tmp_path):
    r = results.score(run(tmp_path, split="sealed", key=b"secret", models={"bold": acting("team-detector")}), finished[1]["frozen"])
    first, second = r["primary"]["bold"], r["primary_by_end"]["bold"]
    assert second["families"] == r["investigators"]["bold"]["as_declared"]["identified_by_end"]["families"] >= first["families"]
    assert second["against"] == first["against"] and second["false_alarm_rate"] == first["false_alarm_rate"]


def test_each_name_is_read_on_its_own(finished, tmp_path):
    out = run(tmp_path, split="sealed", key=b"secret", models={"loud": acting("always")})
    r = results.score(out, finished[1]["frozen"])
    named = r["investigators"]["loud"]["by_name"]
    # It says one name on the first day, in every company, before anything has begun.
    [(name, row)] = named.items()
    assert name == "delivery-shock" and (row["right"], row["another_problem"], row["nothing_had_begun"]) == (0, 0, len(list((out / "episodes" / "loud").iterdir())))
    scan = r["investigators"]["group-scan"]["by_name"]
    judged = r["investigators"]["group-scan"]["at_budget"]["families"]
    assert sum(v["right"] for v in scan.values()) == sum(o["identified"] is not None or o["lucky"] for o in judged)
    assert "| loud | delivery-shock | 0 | 0 |" in results.models_table(r)


def test_a_program_read_on_a_models_days_knows_no_more_than_the_model(finished, tmp_path):
    def once(episode, shares):
        """It looks on the first day, says nothing is wrong, and never looks again."""
        episode.reset()
        episode.step({"type": "report", "report": {"probability": 0.0, "alarm": False}})
        episode.abandon("stopped")
        return dict(COST)
    r = results.score(run(tmp_path, split="sealed", key=b"secret", models={"once": once, "often": acting("group-scan")}), finished[1]["frozen"])
    # Every change starts after the first day, so a program that also stopped there finds none, and read daily it finds some.
    assert r["same_days"]["once"]["rival"] == 0.0 < r["primary"]["once"]["rival"]
    assert r["same_days"]["often"]["rival"] > 0 and r["same_days"]["often"]["families"] == r["primary"]["often"]["families"]


def test_the_comparison_and_the_size_test_read_the_families_of_the_headline(finished, tmp_path, monkeypatch):
    out = run(tmp_path, split="sealed", key=b"secret", models={"calm": acting("never")})
    sizes = []
    monkeypatch.setattr(results.Split, "size", lambda self, hits: sizes.append(set(hits)))
    r = results.score(out, finished[1]["frozen"])
    truth = {p.stem: json.loads(p.read_text()) for p in (out / "truth" / "families").iterdir()}
    counted = {f["family"] for f in r["families"] if f["readable"] is not None}
    shown = {n for n in counted if truth[n]["family"]["shown"] == "planted"}
    assert 0 < len(shown) < len(counted)
    assert r["primary"]["calm"]["families"] == len(shown) == r["investigators"]["calm"]["as_declared"]["timely"]["families"]
    assert sorted(map(len, sizes)) == [len(shown)] + [len(counted)] * (len(PROGRAMS) + 1)       # and the linear reader


def test_few_families_are_built_at_a_time_however_many_episodes_run(tmp_path):
    building, most, together = [0], [0], threading.Lock()

    class Counts(FakeCompanies):
        def truth(self, *asked):
            with together:
                building[0] += 1
                most[0] = max(most[0], building[0])
            time.sleep(0.01)
            with together:
                building[0] -= 1
            return super().truth(*asked)
    todo, everyone = plan(tmp_path, programs=False)
    assert run_split(Counts(), replace(todo, building=threading.Semaphore(2)), everyone, {"engine": "fake"}, workers=6)
    assert most[0] == 2


def test_a_model_is_not_spent_on_a_plant_without_effect(tmp_path):
    seen = []

    def costly(episode, shares):
        seen.append(episode.id)
        return acting("never")(episode, shares)

    run(tmp_path, split="sealed", programs=False, models={"model": costly})
    key = json.loads((tmp_path / "truth" / "key.json").read_text())
    idle = {p.stem for p in (tmp_path / "truth" / "families").iterdir() if json.loads(p.read_text())["identical"]}
    assert len(idle) == 2 and len(key) == 12
    shown = {p.stem: json.loads(p.read_text())["family"]["shown"] for p in (tmp_path / "truth" / "families").iterdir()}
    assert set(seen) == {e for e, w in key.items() if w["side"] == shown[w["family"]] and not (w["side"] == "planted" and w["family"] in idle)}


def test_the_detection_table_counts_families_named_by_the_end(finished):
    _, r = finished
    shock, load = r["detection"]
    assert (shock["dose"], shock["families"], shock["customer_consequence"]) == ("strong", 4, 4)
    assert (load["problem"], load["customer_consequence"]) == ("unit-under-load", 0)
    assert shock["identified_by_end"]["reference-reader"] == 2 and shock["identified_by_end"]["never"] == 0
    assert [c["families"] for c in r["calibration"]] == [4, 4] and r["calibration"][0]["identified_by_end"].keys() == {*PROGRAMS, "linear-reader"}
    text = results.detection_table(r["detection"])
    assert "| reference-reader | team-cusum | team-detector | Ever readable |" in text and "| fake | delivery-shock | strong | 4 | " in text


def test_the_tables_of_time_and_damage_count_families(finished):
    _, r = finished
    rows = {(c["problem"], c["dose"]): c for c in r["timing"]}
    assert rows.keys() == {("delivery-shock", "strong"), ("unit-under-load", "strong")}
    shock, load = rows["delivery-shock", "strong"], rows["unit-under-load", "strong"]
    assert shock["families"] == 4 and shock["days_to_customer"]["families"] == 4 - shock["no_consequence"] and shock["days_to_first_difference"]["median"] <= 2
    # New projects alone move no outcome in these companies.
    assert load["no_consequence"] == 4 and load["days_to_material"] == {"families": 0, "median": None}
    moved = {(c["dose"], c["outcome"]): c for c in r["damage"] if c["problem"] == "delivery-shock"}
    assert moved["none", "work_delivered"]["differs"] == moved["strong", "people"]["differs"] == 0
    # Four times 5% of failures costs the unit 15 of its 95 delivered in a hundred, and the company half of that.
    unit, company = (moved["strong", o]["held_median"] for o in ("unit_work_delivered", "work_delivered"))
    assert unit == pytest.approx(15 / 95, abs=0.02) and company == pytest.approx(unit / 2, abs=0.01)
    assert moved["strong", "work_delivered"]["held_at_least_5_percent"] == 8
    assert "| fake | unit-under-load | strong | 4 | 40 | 50% | 4 | " in results.timing_table(r)
    assert results.damage_table(r).count("\n") == 1 + 3 * 7


def test_a_run_goes_on_where_time_stopped_it(finished, tmp_path):
    out, _ = finished
    clock = iter(range(1000))
    todo, everyone = plan(tmp_path)
    source = FakeCompanies()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("topaus_bench.run.time.monotonic", lambda: next(clock))
        assert run_split(source, todo, everyone, {"engine": "fake"}, until=5) is False
    assert len(list((tmp_path / "truth" / "families").iterdir())) == 5 and json.loads((tmp_path / "manifest.json").read_text())["unfinished"] is True
    kept = next((tmp_path / "programs" / "group-scan").iterdir())
    kept.write_text("kept")
    assert run_split(source, todo, everyone, {"engine": "fake"}, workers=3)
    assert kept.read_text() == "kept"
    # Built in two parts and three at a time, every other file is the same to the byte.
    for path in (p.relative_to(out) for p in out.rglob("*") if p.is_file() and p.name not in ("results.json", kept.name)):
        assert (out / path).read_bytes() == (tmp_path / path).read_bytes(), path


def test_a_directory_holds_one_configuration(tmp_path):
    todo, everyone = plan(tmp_path, split="sealed", programs=False)
    assert run_split(FakeCompanies(), todo, everyone, {})
    with pytest.raises(ValueError, match="another configuration"):
        run_split(FakeCompanies(), replace(todo, release=replace(RELEASE, resamples=3)), everyone, {})
    with pytest.raises(ValueError, match="engine.json"):
        run_split(FakeCompanies(), todo, everyone, {"engine": "a later one"})


class Telling(FakeCompanies):
    """Writes one row of a kind of its own on the day a change begins."""

    def record(self, recipe, draw, days, plant, side):
        record = super().record(recipe, draw, days, plant, side)
        if side == "twin" or plant is None or plant.start >= days:
            return record
        log = record.tables["company_log"]
        row = pa.table({n: pa.array([{"day": plant.start, "kind": 3, "subject": 1}.get(n)], log.schema.field(n).type) for n in log.column_names})
        told = pa.concat_tables([log, row])
        return replace(record, tables={**record.tables, "company_log": told.take(np.argsort(told["day"].to_numpy(), kind="stable")).combine_chunks()})


def test_a_kind_of_row_only_the_plant_writes_is_said_to_be_a_leak(tmp_path):
    r = results.survey(run(tmp_path, Telling(), split="sealed", programs=False))
    assert r["leaks"] == {"company_log": ["kind=3 until=empty figure=empty"]}
    [kind] = r["row_kinds"]
    assert (kind["verdict"], kind["struck"], kind["of"]) == ("leak", 4, 6)       # the two of strength 1 are their twins
    assert "| LEAK | company_log | kind=3 until=empty figure=empty | 4 of 6 | none |" in results.row_kinds_table(r)


def test_a_survey_needs_no_investigator_and_no_visit(tmp_path):
    source = FakeCompanies()
    out = run(tmp_path, source, split="sealed", programs=False)
    # Every family is built to the last day, and to one other day to prove that the longer record says what the shorter does.
    assert {days for _, days, _ in source.calls} <= {RELEASE.horizon, *RELEASE.visits}
    r = results.survey(out)
    assert r["leaks"] == {} and len(r["damage"]) == 3 * 7 and sum(c["built"] for c in r["flow"]) == 6
    assert "| fake | delivery-shock | none | 2 | 2 | 0 | 0 | 0 |" in results.flow_table(r)
    rows = {(f["problem"], f["dose"]): f for f in r["families"]}
    shock, idle, load = rows["delivery-shock", "strong"], rows["delivery-shock", "none"], rows["unit-under-load", "strong"]
    assert (shock["people"], shock["unit_people"], shock["unit_share"], shock["strength"], shock["days"]) == (40, 20, 0.5, 4.0, 90)
    assert shock["start"] <= shock["material"] < shock["start"] + 90 and shock["material_outcome"] in ("revenue", "work_delivered")
    # Failures go from 5 in a hundred to 20 in the unit: three times more.
    assert shock["held"]["unit_failed_tasks"] == pytest.approx(3, abs=0.4) and idle["held"]["unit_failed_tasks"] == 0
    assert idle["identical"] and idle["material"] is None and load["material"] is None
    # Fifteen of the unit's 95 delivered in a hundred, and half of that in the company, whose revenue follows its work.
    assert shock["worst"]["unit_work_delivered"] == pytest.approx(15 / 95, abs=0.03) and set(idle["worst"].values()) == {0.0}
    assert shock["worst"]["revenue"] == pytest.approx(shock["worst"]["work_delivered"]) and 0 < shock["worst"]["revenue"] < shock["worst"]["unit_work_delivered"]


def test_the_reference_reader_names_only_teams_the_company_has():
    """A planted company can split a team its twin never split; the hint then names one the twin lacks."""
    watch = Watch(FakeCompanies().record("fake", 5, 120, None, "twin"), [100, 120])
    assert reference(watch, Planted("delivery-shock", (Stay(0, 0, None), Stay(9, 50, None)))).named(120) == (0,)
    gone = reference(watch, Planted("delivery-shock", (Stay(9, 0, None),)))
    assert gone.named(120) is None and gone.level.tolist() == [0, 0]


@pytest.mark.parametrize("name", list(READING))
def test_every_program_finds_a_strong_shock_and_stays_quiet_without_one(name):
    plant = Plant("delivery-shock", 1, 200, 90, strength=4.0)
    says = {side: READING[name](Watch(FakeCompanies().record("fake", 5, 270, plant, side), range(90, 271)), ("delivery-shock",)) for side in ("planted", "twin")}
    struck, calm = says["planted"], says["twin"]
    assert struck.level[-1] > 0.9 and struck.level[-1] > calm.level[-1] + 0.04 and struck.what[-1] == 0
    assert {"company-test": {0, 1, 2, 3}}.get(name, {1, 3}) >= set(struck.named(270)) and abs(struck.since[-1] - 200) <= 45
    # Before the change the two say the same, day by day, and soon after it they do not.
    assert (struck.level[:111] == calm.level[:111]).all() and struck.level[125] > calm.level[125]
    assert READING[name](Watch(Record(120, {}), [90, 120]), ("delivery-shock",)).level.tolist() == [0, 0]


def test_the_lottery_rings_on_any_day():
    draws = {e: floor("lottery", str(e), RELEASE.visits, ("delivery-shock",)).level for e in range(300)}
    best = Counter(RELEASE.visits[int(draws[e].argmax())] for e in range(300))
    assert all(50 < n < 100 for n in best.values()) and sum(best.values()) == 300       # 75 expected at each of four


@pytest.mark.parametrize("side,visit,what,expected", [
    ("twin", None, None, "quiet"), ("twin", 180, "delivery-shock", "false alarm"), ("planted", None, None, "missed"),
    ("planted", 100, "delivery-shock", "false alarm before the start"), ("planted", 101, "delivery-shock", "right problem"),
    ("planted", 180, "unit-under-load", "wrong problem")])
def test_a_declared_alarm_has_one_verdict(side, visit, what, expected):
    quiet = {"visit": 90, "alarm": False, "what": None, "teams": None, "start_day": None, "probability": 0.1}
    rang = [] if visit is None else [quiet | {"visit": visit, "alarm": True, "what": what}]
    said = verdict(side, "delivery-shock", 100, [quiet, *rang])
    assert (said["verdict"], said["first_alarm"], said["named"]) == (expected, visit, what)


def test_a_pilot_is_listed_episode_by_episode(tmp_path):
    run(tmp_path, split="sealed", models={"loud": lambda e, h: acting("always")(e, h) | {"prompt": "plain.md"}})
    rows = declared(tmp_path)
    assert {r["investigator"] for r in rows} == {"loud"} and {r["verdict"] for r in rows} == {"false alarm", "false alarm before the start"}
    assert all(r["tokens"] == 1000 and r["minutes"] == 2.0 and (r["start"] is None) == (r["side"] == "twin") for r in rows)


PANEL = replace(RELEASE, name="panel", recipes={"fake": 2, "large": 2}, problems={
    "delivery-shock": {"measure": "strength", "doses": {"strong": {"size": 4.0, "days": 90}}, **SIZES},
    "market-turns-cold": {"measure": "strength", "doses": {"strong": {"size": 6.0, "days": 90}}, **SIZES},
    "service-cost-jump": {"measure": "strength", "doses": {"strong": {"size": 2.0, "days": 90}}, **SIZES, "recipes": ["large"]}})


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    out = run(tmp_path_factory.mktemp("panel"), release=PANEL)
    return out, results.score(out)


def test_problems_of_a_unit_and_of_the_company_are_scored_together(panel):
    out, r = panel
    truth = [json.loads(p.read_text()) for p in (out / "truth" / "families").iterdir()]
    whole = [f for f in truth if f["plant"]["unit"] is None]
    assert {(f["family"]["recipe"], f["plant"]["problem"]) for f in whole} == {("fake", "market-turns-cold"), ("large", "market-turns-cold"), ("large", "service-cost-jump")}
    assert all(f["struck"] == f["teams"] == [] and f["people"] == {"company": 40, "unit": 40} for f in whole)
    readers = r["investigators"]
    assert readers["reference-reader"]["at_budget"]["by_problem"]["service-cost-jump"]["value"] == 1.0
    # There is no place to find in the whole company: only the shocks are located.
    shocks = {f["family"]["id"] for f in truth if f["plant"]["problem"] == "delivery-shock"}
    for name in ("reference-reader", "team-detector", "group-scan"):
        placed = {o["family"] for o in readers[name]["at_budget"]["families"] if o["precision"] is not None}
        assert placed and placed <= shocks
    assert readers["linear-reader"]["at_budget"]["teams_precision"] is None      # it names no place, which is not a wrong one
    assert set(r["frozen"]["levels"]["drift"]) == set(PANEL.problems) and r["leaks"] == {}


def test_only_the_problems_of_its_kind_of_company_are_offered_and_answered(panel):
    out, r = panel
    split = results.Split(out)
    split.reader = Linear.of(r["frozen"]["reader"])
    for name, f in split.families.items():
        answers = {"none", *PANEL.possible(f["family"]["recipe"])}
        said = split.says("linear-reader", name, "twin")
        assert set(said.columns) == answers and said.chances.sum(axis=1) == pytest.approx(1)
    assert set(PANEL.possible("fake")) == {"delivery-shock", "market-turns-cold"}
    key = json.loads((out / "truth" / "key.json").read_text())
    small = [e for e, where in key.items() if split.families[where["family"]]["family"]["recipe"] == "fake"]
    assert small and {Answers.read(out / "programs" / p / f"{e}.npz").problems for e in small for p in READING} == {("delivery-shock", "market-turns-cold")}


def test_who_finds_a_problem_more_often_as_it_grows_is_counted(panel):
    _, r = panel
    cells = {(c["problem"], c["investigator"]): c for c in r["findable"] if c["recipe"] is None}
    apart = [c["by_strength"][0] for c in r["findable"] if c["recipe"] and (c["problem"], c["investigator"]) == ("market-turns-cold", "reference-reader")]
    assert [(s["families"], s["named"]) for s in apart] == [(4, 4), (4, 4)] and "market-turns-cold, large:" in results.findable_table(r)
    assert cells["market-turns-cold", "reference-reader"]["by_strength"] == [{"strength": 6.0, "families": 8, "named": 8}]
    assert cells["market-turns-cold", "reference-reader"]["rises"] is None        # one strength is no curve
    assert "market-turns-cold, every kind:" in results.findable_table(r) and "| reference-reader | 8 of 8 | none |" in results.findable_table(r)


def test_pairs_of_problems_say_who_tells_them_apart(panel):
    _, r = panel
    said = {tuple(p["pair"]): p for p in r["pairs"]}
    assert set(said) == {("delivery-shock", "market-turns-cold"), ("delivery-shock", "service-cost-jump"), ("market-turns-cold", "service-cost-jump")}
    assert said["delivery-shock", "service-cost-jump"]["chances"]["linear-reader"] > 0.9
    assert said["delivery-shock", "service-cost-jump"]["named"]["company-test"]["right"] == 1.0
    assert "| market-turns-cold | service-cost-jump | " in results.pairs_table(r)
    low, high = said["delivery-shock", "service-cost-jump"]["intervals"]["linear-reader"]
    assert low <= said["delivery-shock", "service-cost-jump"]["chances"]["linear-reader"] <= high
    # One of these four companies rang before its change, which the budget allows, and so names nothing.
    assert r["named_first"]["company-test"]["service-cost-jump"] == {"none": 1, "service-cost-jump": 3}


def test_a_survey_is_shared_out_by_recipe_and_problem():
    everyone = list(families(PANEL, "development", b"k"))
    assert only(everyone, []) == everyone
    some = only(everyone, ["fake", "large/service-cost-jump"])
    assert {(f.recipe, f.plant.problem) for f in some} == {("fake", "delivery-shock"), ("fake", "market-turns-cold"), ("large", "service-cost-jump")}
    with pytest.raises(ValueError, match="fake/service-cost-jump"):
        only(everyone, ["large", "fake/service-cost-jump"])


def test_the_rehearsal_is_the_sealed_run_on_companies_anybody_may_draw(tmp_path):
    design = replace(SIBLINGS, siblings={**SIBLINGS.siblings, "companies": {"development": 12, "rehearsal": {"fake": 6}, "sealed": 6}}, recipes={"fake": 2})
    frozen = results.score(run(tmp_path / "development", release=design))["frozen"]
    out = run(tmp_path / "rehearsal", split="rehearsal", key=KEYS["rehearsal"], release=design, models={"bold": acting("team-detector"), "calm": acting("never")})
    r = results.score(out, frozen)
    truth = [json.loads(p.read_text()) for p in (out / "truth" / "families").iterdir()]
    assert {f["family"]["half"] for f in truth} == {"evaluation"} and len(truth) == 18 and r["frozen"] == frozen
    assert {f["family"]["draw"] for f in truth}.isdisjoint(f.draw for f in families(design, "development", KEYS["development"]))
    assert r["investigators"]["bold"]["cost"]["episodes"] == 6
    # Two models on the same companies stand side by side, each by the alarms it declares.
    beside = r["models"]["calm"]["bold"]
    assert (beside["against"], beside["mine"], beside["false_alarms"][0]) == ("bold", 0.0, 0) and beside["value"] == -beside["other"]
    assert "| bold | calm | " in results.models_table(r)


def test_a_run_of_siblings_goes_round_and_stops_when_told(tmp_path):
    design = replace(SIBLINGS, recipes={"fake": 2, "large": 2})
    turn = in_turn(families(design, "sealed", b"k"))
    assert [t[0].recipe for t in turn[:4]] == ["fake", "large"] * 2 and sorted(f.id for t in turn for f in t) == sorted(f.id for f in families(design, "sealed", b"k"))
    # Wherever it stops, every kind and both sides are there alike.
    for n in range(4, len(turn), 4):
        sides = Counter((t[0].recipe, "twin" if t[0].shown == "twin" else "planted") for t in turn[:n])
        assert max(sides.values()) - min(sides.values()) <= 1
    done = []

    def stops(episode, shares):
        done.append(episode.id)
        if len(done) == 5:
            (tmp_path / "STOP").touch()
        return acting("never")(episode, shares)
    todo = Plan(design, "sealed", b"k", True, {}, tmp_path), list(families(design, "sealed", b"k"))
    assert run_split(FakeCompanies(), *todo, {})
    assert not run_split(FakeCompanies(), replace(todo[0], models={"calm": stops}), todo[1], {})
    assert len(done) == 5
    # What there is can be scored, and the same command goes on.
    frozen = results.score(run(tmp_path / "development", release=design))["frozen"]
    assert results.score(tmp_path, frozen)["investigators"]["calm"]["cost"]["episodes"] == 5
    # So can a run that stopped before its programs had read every company.
    halfway, seen = tmp_path / "halfway", []

    def stops_early(episode, shares):
        seen.append(episode.id)
        if len(seen) == 3:
            (halfway / "STOP").touch()
        return acting("never")(episode, shares)
    assert not run_split(FakeCompanies(), replace(todo[0], models={"calm": stops_early}, out=halfway), todo[1], {})
    part_ = results.score(halfway, frozen)
    assert part_["investigators"]["calm"]["cost"]["episodes"] == 3 and part_["release"]["manifest"]["unfinished"] is True
    assert 0 < part_["release"]["manifest"]["built"] < part_["release"]["manifest"]["families"] and "group-scan" in part_["investigators"]
    (tmp_path / "STOP").unlink()
    assert run_split(FakeCompanies(), replace(todo[0], models={"calm": stops}), todo[1], {}) and len(set(done)) == 24


def test_a_stop_is_heard_between_two_episodes_of_one_company(tmp_path):
    design, met = replace(SIBLINGS, recipes={"fake": 2}), []

    def first(episode, shares):
        met.append("first")
        (tmp_path / "STOP").touch()
        return acting("never")(episode, shares)

    def second(episode, shares):
        met.append("second")
        return acting("never")(episode, shares)
    todo = Plan(design, "sealed", b"k", False, {"first": first, "second": second}, tmp_path), in_turn(families(design, "sealed", b"k"))[0]
    assert not run_split(FakeCompanies(), *todo, {}) and met == ["first"] and json.loads((tmp_path / "manifest.json").read_text())["unfinished"] is True
    (tmp_path / "STOP").unlink()
    assert run_split(FakeCompanies(), *todo, {}) and met == ["first", "second"]


def test_commands_that_share_a_run_do_not_forget_each_other(tmp_path):
    everyone = in_turn(families(SIBLINGS, "sealed", b"k"))
    all_, few = [f for t in everyone for f in t], [f for t in everyone[:4] for f in t]
    todo = Plan(SIBLINGS, "sealed", b"k", True, {"calm": acting("never")}, tmp_path)
    said = lambda name: json.loads((tmp_path / name).read_text())  # noqa: E731
    assert run_split(FakeCompanies(), todo, all_, {})
    whole, key = said("manifest.json"), said("truth/key.json")
    # A second run of a few companies leaves the truth of the others, and every model, in place.
    assert run_split(FakeCompanies(), replace(todo, models={"calm~2": acting("never")}), few, {})
    assert said("truth/key.json") == key and said("manifest.json") == whole | {"models": ["calm", "calm~2"]}
    # One that stops is named until it has met them all, whatever another does in between.
    (tmp_path / "STOP").touch()
    assert not run_split(FakeCompanies(), replace(todo, models={"loud": acting("always")}), all_, {})
    (tmp_path / "STOP").unlink()
    assert run_split(FakeCompanies(), replace(todo, models={"bold": acting("always")}), all_, {}) and said("manifest.json")["stopped"] == ["loud"]
    assert run_split(FakeCompanies(), replace(todo, models={"loud": acting("always")}), few, {}) and said("manifest.json")["unfinished"] is True
    assert run_split(FakeCompanies(), replace(todo, models={"loud": acting("always")}), all_, {}) and "unfinished" not in said("manifest.json")


def test_a_sealed_run_is_read_once_and_only_when_asked(tmp_path, monkeypatch, capsys):
    release = replace(RELEASE, name="small")
    (tmp_path / "small.json").write_text(json.dumps(release.plain()))
    (tmp_path / "key").write_text("secret")
    run(tmp_path / "runs" / "small" / "development", release=release)
    frozen = results.score(tmp_path / "runs" / "small" / "development")["frozen"]
    (tmp_path / "runs" / "small" / "frozen.json").write_text(json.dumps(frozen))

    @contextmanager
    def engine(*_, **__):
        yield SimpleNamespace(commit="fake", digest=lambda: "fake")

    @contextmanager
    def source(*_):
        made = FakeCompanies()
        made.drawn = None
        yield made
    monkeypatch.setattr(command, "Engine", engine)
    monkeypatch.setattr(command, "drawn_from", source)
    monkeypatch.setattr(command, "binary", lambda: None)
    asked = ["reproduce", "--config", str(tmp_path / "small.json"), "--split", "sealed", "--key-file", str(tmp_path / "key"), "--out", str(tmp_path / "runs")]
    monkeypatch.setattr("sys.argv", asked)
    command.main()
    out = tmp_path / "runs" / "small" / "sealed"
    assert "nothing was read" in capsys.readouterr().out and not (out / "results.json").exists() and not (out / "table.md").exists()
    # It is read only as the very run, with the very levels, that were committed before it.
    levels = tmp_path / "runs" / "small" / "frozen.json"
    bound = {"release": release.digest(), "engine": "fake", "engine_sha256": "fake", "frozen_sha256": hashlib.sha256(levels.read_bytes()).hexdigest(),
             "key_sha256": hashlib.sha256(b"secret").hexdigest(), "model_levels": {}}
    monkeypatch.setattr("sys.argv", [*asked, "--score-only"])
    commitment, manifest, key = tmp_path / "small-commitment.json", out / "manifest.json", tmp_path / "key"

    def refused(*parts):
        with pytest.raises(ValueError) as error:
            command.main()
        assert str(error.value) == f"not what was committed before the sealed run: {', '.join(parts)}"
    with pytest.raises(FileNotFoundError):
        command.main()
    for named, part_ in (("the engine", "engine"), ("the engine's binary", "engine_sha256"), ("the frozen levels", "frozen_sha256"), ("the key", "key_sha256")):
        commitment.write_text(json.dumps(bound | {part_: "other"}))
        refused(named)
    commitment.write_text(json.dumps(bound))
    made = manifest.read_text()
    manifest.write_text(json.dumps(json.loads(made) | {"release": "other"}))
    refused("the release of the run")
    manifest.write_text(made)
    (tmp_path / "small.json").write_text(json.dumps(replace(release, resamples=release.resamples + 1).plain()))
    refused("the release file")
    (tmp_path / "small.json").write_text(json.dumps(release.plain()))
    # Another key draws other companies, even when its hash is the one that was written down.
    key.write_text("another")
    refused("the key", "the companies the key draws")
    commitment.write_text(json.dumps(bound | {"key_sha256": hashlib.sha256(b"another").hexdigest()}))
    refused("the companies the key draws")
    key.write_text("secret")
    commitment.write_text(json.dumps(bound))
    # A company that differs in anything but its name is another company; one that is missing is allowed only when the run says it is unfinished.
    stored = sorted((out / "truth" / "families").iterdir())[0]
    kept, one = stored.read_text(), json.loads(stored.read_text())
    stored.write_text(json.dumps(one | {"family": one["family"] | {"plant": one["family"]["plant"] | {"start": one["family"]["plant"]["start"] + 1}}}))
    refused("the companies the key draws")
    stored.unlink()
    names = (out / "truth" / "key.json").read_text()
    (out / "truth" / "key.json").write_text(json.dumps({n: of for n, of in json.loads(names).items() if of["family"] != one["family"]["id"]}))
    refused("the companies the key draws")
    manifest.write_text(json.dumps(json.loads(made) | {"unfinished": True}))
    assert command.committed(tmp_path / "small.json", release, out, levels, b"secret")["model_levels"] == {}
    stored.write_text(kept)
    (out / "truth" / "key.json").write_text(names)
    manifest.write_text(made)
    monkeypatch.setattr("sys.argv", [*asked, "--score-only", "--damage"])
    with pytest.raises(SystemExit):
        command.main()
    assert "sets its own threshold" in capsys.readouterr().err and not (out / "results.json").exists()
    monkeypatch.setattr("sys.argv", [*asked, "--score-only"])
    command.main()
    assert "| never | " in capsys.readouterr().out and (out / "results.json").exists()
    monkeypatch.setattr("sys.argv", asked)
    with pytest.raises(SystemExit):
        command.main()
    assert "nothing is added" in capsys.readouterr().err


def test_siblings_that_share_a_twin_are_still_the_companies_their_key_draws(tmp_path):
    release = replace(SIBLINGS, name="many")
    out = run(tmp_path / "sealed", split="sealed", key=b"secret", release=release)
    config, levels = tmp_path / "many.json", tmp_path / "frozen.json"
    config.write_text(json.dumps(release.plain()))
    levels.write_text("{}")
    made = json.loads((out / "manifest.json").read_text())
    (out / "manifest.json").write_text(json.dumps(made | {"engine_sha256": "fake"}))
    (tmp_path / "many-commitment.json").write_text(json.dumps({"release": release.digest(), "engine": "fake", "engine_sha256": "fake", "key_sha256": hashlib.sha256(b"secret").hexdigest(),
                                                               "frozen_sha256": hashlib.sha256(b"{}").hexdigest(), "model_levels": {"some": 0.5}}))
    assert command.committed(config, release, out, levels, b"secret") == {"model_levels": {"some": 0.5}}
    # The same release with its doses in another order has the same digest and the same names, and draws other companies.
    turned = replace(release, problems={p: {**rule, "doses": dict(reversed(rule["doses"].items()))} for p, rule in release.problems.items()})
    assert turned.digest() == release.digest()
    with pytest.raises(ValueError, match="the companies the key draws"):
        command.committed(config, turned, out, levels, b"secret")


def test_a_score_of_part_of_the_development_companies_leaves_the_frozen_levels(tmp_path, monkeypatch, capsys):
    release = replace(RELEASE, name="small")
    (tmp_path / "small.json").write_text(json.dumps(release.plain()))
    run(tmp_path / "small" / "development", release=release)
    monkeypatch.setattr("sys.argv", ["reproduce", "--config", str(tmp_path / "small.json"), "--out", str(tmp_path), "--score-only"])
    command.main()
    kept = (tmp_path / "small" / "frozen.json").read_bytes()
    command.main()
    assert "other levels" not in capsys.readouterr().err
    for path in sorted((tmp_path / "small" / "development" / "truth" / "families").iterdir())[:8]:
        path.unlink()
    command.main()
    assert (tmp_path / "small" / "frozen.json").read_bytes() == kept and "other levels" in capsys.readouterr().err


def test_no_sealed_company_sets_the_level_a_language_model_is_read_at(finished, tmp_path):
    def sure(episode, shares):
        episode.ask = "graded"
        observation, _ = episode.reset()
        while not episode.over:
            episode.step({"type": "report", "report": {"chances": {"none": 0.4, **{p: 0.6 / len(shares) for p in shares}}, "alarm": False}})
            episode.step({"type": "advance", "days": 1})
        return dict(COST)
    frozen = finished[1]["frozen"]
    out = run(tmp_path, split="sealed", key=b"secret", models={"sure": sure, "sure~2": sure})
    with pytest.raises(ValueError, match="no level from the rehearsal"):
        results.score(out, frozen)
    r = results.score(out, {**frozen, "model_levels": {"sure": 0.5}})
    for name in ("sure", "sure~2"):
        at = r["investigators"][name]["at_level"]
        assert (at["level"], at["set_by"]) == (0.5, "an earlier run") and at["false_alarms"]["count"] == at["false_alarms"]["of"]


def test_a_program_is_read_on_the_very_companies_a_model_met(tmp_path):
    design = replace(SIBLINGS, siblings={**SIBLINGS.siblings, "companies": {"development": 12, "sealed": 6}}, recipes={"fake": 2})
    frozen = results.score(run(tmp_path / "development", release=design))["frozen"]
    out = run(tmp_path / "sealed", split="sealed", key=b"secret", release=design, models={"bold": acting("always"), "bold~2": acting("always")})
    r = results.score(out, frozen)
    truth, key = {p.stem: json.loads(p.read_text())["family"] for p in (out / "truth" / "families").iterdir()}, json.loads((out / "truth" / "key.json").read_text())
    met = [key[p.stem] for p in (out / "episodes" / "bold").iterdir()]
    struck, quiet = {e["family"] for e in met if e["side"] == "planted"}, {truth[e["family"]]["company"] for e in met if e["side"] == "twin"}
    assert set(r["same_companies"]) == {"bold"} and len(truth) > len(struck) + len(quiet) == len(met)
    for name, row in r["same_companies"]["bold"].items():
        own = r["investigators"][name]
        said = [f for f in own[own["reading"]]["families"] if f["family"] in struck]
        rang = {a["company"] for a in own["wrong_alarms"]["alarms"] if a["side"] == "twin"} & quiet
        assert row["false_alarms"] == {**row["false_alarms"], "count": len(rang), "of": len(quiet)}, name
        assert (row["identified_by_end"]["value"], row["identified_by_end"]["families"]) == (sum(f["by_end"] for f in said) / len(said), len(said)), name
        assert row["alarms_before_start"]["count"] == sum(f["early"] for f in said), name
    assert "| bold | group-scan | " in results.models_table(r)
    assert all(b["company"] == truth[b["family"]]["company"] for i in r["investigators"].values() for b in i["belief"])


def test_the_rate_a_program_is_matched_at_is_printed_beside_the_one_it_reaches(finished, tmp_path):
    r = results.score(run(tmp_path, split="sealed", key=b"secret", models={"bold": acting("team-detector")}), finished[1]["frozen"])
    p, levels = r["primary"]["bold"], r["frozen"]["rival_levels"]
    assert p["rival_calibration_rate"] == rate_at(p["rival_level"], levels) and p["rival_false_alarms"]["same_companies"]["of"] == p["quiet_companies"]
    assert f"| bold | {p['false_alarm_rate']:.3f} | {p['rival_calibration_rate']:.3f} |" in results.models_table(r)
    # Half of the calibration companies share the highest reading: nothing under a half can be reached, and the table says none is.
    tied = [levels[0]] * (len(levels) // 2) + levels[len(levels) // 2:]
    quiet_ = results.score(run(tmp_path / "tied", split="sealed", key=b"secret", models={"some": ringing(0.3)}), {**finished[1]["frozen"], "rival_levels": tied})
    q = quiet_["primary"]["some"]
    assert 0 < q["false_alarm_rate"] < 0.5 and q["rival_calibration_rate"] == 0.0 and quiet_["rules"]["primary_at_the_models_rate"] is False
    assert r["rules"]["primary_at_the_models_rate"] is True


def test_shares_of_a_survey_are_alike_and_make_the_whole():
    for release in (replace(PANEL, problems={p: {**rule, "replicates": {"development": 16, "sealed": 16}} for p, rule in PANEL.problems.items()}), SIBLINGS):
        everyone = list(families(release, "development", b"k"))
        shares = [part(everyone, f"{i}/2") for i in (1, 2)]
        assert sorted(f.id for s in shares for f in s) == sorted(f.id for f in everyone) and part(everyone, None) == everyone
        for s in shares:
            halves = Counter((f.recipe, f.plant.problem, f.half) for f in s)
            assert len(set(halves.values())) <= 2 and {f.half for f in s} == {"calibration", "evaluation"}
        assert not {f.company for f in shares[0]} & {f.company for f in shares[1]}
    with pytest.raises(ValueError):
        part(everyone, "3/2")


def test_an_engine_is_known_by_what_it_builds():
    family = next(f for f in families(PANEL, "development", b"k") if f.plant.problem == "market-turns-cold")
    mine = digests(FakeCompanies(), family, 360)
    assert mine == digests(FakeCompanies(), family, 360) and mine["planted"] != mine["twin"]

    class Numbered(FakeCompanies):
        def truth(self, *asked):
            return replace(super().truth(*asked), raw={"engine": "another", "familyId": "of this store"})
    assert digests(Numbered(), family, 360) == mine
    assert mine != digests(FakeCompanies(), replace(family, draw=family.draw + 1), 360)
    assert digests(FakeCompanies(refuse=frozenset({"market-turns-cold"})), family, 360) == {"refused": "PlantRefused"}


def test_the_last_digit_of_a_fraction_is_no_other_engine():
    family = next(f for f in families(PANEL, "development", b"k") if f.plant.problem == "market-turns-cold")

    def told(setting, sha, start=5, **more):
        class Told(FakeCompanies):
            def truth(self, *asked):
                return replace(super().truth(*asked), raw={"plant": {"setting": setting, "start": start, **more}, "recipe": {"kind": "k", "sha256": sha}})
        return digests(Told(), family, 360)
    mine = told(0.6528929713197201, "a")
    assert told(0.6528929713197202, "b") == mine                       # another system's mathematics
    assert told(0.6528929713197201, "a", bursts=None) == mine != told(0.6528929713197201, "a", bursts=[3])       # a later engine's empty field
    assert differing({"f": mine}, {"f": told(0.6528929, "a")}) == {"f": ["truth"]} == differing({"f": mine}, {"f": told(0.6528929713197201, "a", start=6)})

    class Refuses(FakeCompanies):
        def __init__(self, words):
            super().__init__()
            self.words = words

        def truth(self, *asked):
            raise PlantRefused(self.words)
    # A refusal is compared by its kind, not by its sentence.
    assert digests(Refuses("one way to say it"), family, 360) == digests(Refuses("another"), family, 360) != mine
    assert differing({"f": mine}, {}) == {"f": ["planted", "truth", "twin"]}


BARE = {k: v for k, v in SIZES.items() if k != "replicates"}
SIBLINGS = replace(RELEASE, name="siblings", problems={
    p: {"measure": "strength", "doses": {"weak": {"size": 1.5, "days": 90}, "strong": {"size": 4.0, "days": 90}}, **BARE}
    for p in ("delivery-shock", "market-turns-cold", "service-cost-jump")},
    siblings={"companies": {"development": 12, "sealed": 12}, "shown": dict.fromkeys(("delivery-shock", "market-turns-cold", "service-cost-jump"), ["strong"])})


def test_siblings_share_one_twin_and_count_as_one_company(tmp_path):
    source = FakeCompanies()
    run(tmp_path, source, release=SIBLINGS, models={"calm": acting("never")})
    r = results.score(tmp_path)
    key = json.loads((tmp_path / "truth" / "key.json").read_text())
    assert Counter(w["side"] for w in key.values()) == {"planted": 36, "twin": 12}
    assert len(list((tmp_path / "programs" / "team-detector").iterdir())) == 48
    # The company without a change is built once to the last day, whatever is planted in its siblings.
    twins = Counter(draw for draw, days, side in source.calls if side == "twin" and days == RELEASE.horizon)
    assert set(twins.values()) == {1}
    program, calm = r["investigators"]["team-detector"]["at_budget"], r["investigators"]["calm"]
    assert program["false_alarms"]["of"] == 6 and program["identified"]["families"] == 18
    assert all(p.twin is not None for p in results.Split(tmp_path).cases("team-detector", results.Split(tmp_path).times(r["frozen"]["levels"]), "evaluation")[0])
    # A model met each company of the evaluation half once: as many quiet as struck.
    assert calm["cost"]["episodes"] == 6 and calm["as_declared"]["false_alarms"]["of"] == 3 == calm["as_declared"]["identified"]["families"]
    assert r["rules"]["one_side_per_family"] and r["rules"]["hits_need_a_quiet_twin"]
    of = Counter(f["company"] for f in r["families"])
    assert len(of) == 12 and set(of.values()) == {3}
    # Whoever gives chances is scored on the companies a model is shown, half of them quiet, as the base rates say.
    assert r["investigators"]["linear-reader"]["graded"]["problem"]["brier"]["families"] == 6
    pilot = spread(list(families(SIBLINGS, "development", b"k")), 2)
    assert len(pilot) == 6 and len({f.company for f in pilot}) == 2


def test_a_gap_over_nothing_is_written_as_none_and_printed_in_words():
    assert results._written({"a": [float("inf"), 0.25], "b": (1, None)}) == {"a": [None, 0.25], "b": [1, None]}
    assert results._percent(None) == "the twin had none" and results._percent(0.25) == "25.0%"


def test_a_survey_holds_a_gap_over_a_twin_that_had_nothing(tmp_path):
    out = run(tmp_path, programs=False)
    path = sorted((out / "truth" / "families").iterdir())[0]
    family = json.loads(path.read_text())
    start = family["plant"]["start"]
    for gap in family["distance"]["gaps"].values():
        gap[start + 1: start + 60] = [None] * len(gap[start + 1: start + 60])
    path.write_text(json.dumps(family))
    r = results.survey(out)
    assert json.loads((out / "survey.json").read_text()) == r and "the twin had none" in results.damage_table(r)
    assert results.timing_table(r) and all(row["held"] == dict.fromkeys(row["held"]) for row in r["families"] if row["family"] == family["family"]["id"])


def test_a_used_up_budget_stops_the_run_and_is_written_down(tmp_path):
    everyone = [f for t in in_turn(families(SIBLINGS, "sealed", b"k")) for f in t]
    met, started = [], []

    def spends(episode, shares):
        started.append(episode.id)
        if len(met) == 3:
            raise Spent("95% of the week is used")
        met.append(episode.id)
        return acting("never")(episode, shares)
    todo = Plan(SIBLINGS, "sealed", b"k", True, {"calm": spends}, tmp_path)
    said = lambda: json.loads((tmp_path / "manifest.json").read_text())  # noqa: E731
    assert run_split(FakeCompanies(), todo, everyone, {}) is False
    # Nobody is sent after the one that found the budget used, what was finished is kept, and the run says it is not whole.
    assert len(started) == 4 and len(list((tmp_path / "episodes" / "calm").iterdir())) == 3 and said()["stopped"] == ["calm"]
    assert run_split(FakeCompanies(), replace(todo, models={"calm": acting("never")}), everyone, {}) and "unfinished" not in said()


def test_a_run_that_fails_is_written_down_before_it_says_so(tmp_path):
    everyone = [f for t in in_turn(families(SIBLINGS, "sealed", b"k")) for f in t]

    def fails(episode, shares):
        raise RuntimeError("stream lost")
    todo = Plan(SIBLINGS, "sealed", b"k", True, {"calm": fails}, tmp_path)
    with pytest.raises(RuntimeError, match="stream lost"):
        run_split(FakeCompanies(), todo, everyone, {})
    assert json.loads((tmp_path / "manifest.json").read_text())["stopped"] == ["calm"] and (tmp_path / "truth" / "key.json").exists()


def test_a_model_asked_for_the_first_companies_is_done_when_it_met_them(tmp_path):
    turn = in_turn(families(SIBLINGS, "sealed", b"k"))
    all_, few = [f for t in turn for f in t], [f for t in turn[:4] for f in t]
    todo = Plan(SIBLINGS, "sealed", b"k", True, {"calm": acting("never")}, tmp_path)
    said = lambda: json.loads((tmp_path / "manifest.json").read_text())  # noqa: E731
    assert run_split(FakeCompanies(), todo, all_, {})
    (tmp_path / "STOP").touch()
    assert not run_split(FakeCompanies(), replace(todo, models={"loud": acting("always")}), few, {}) and said()["stopped"] == ["loud"]
    (tmp_path / "STOP").unlink()
    assert run_split(FakeCompanies(), replace(todo, models={"loud": acting("always")}), few, {}) and "unfinished" not in said()
    # They are the first in the run's order, whole companies, and not a sample of their own.
    assert [f.id for f in spread(all_, 4)] == [f.id for f in few] and spread(all_, None) == all_


def test_an_episode_the_harness_lost_is_met_again_once_and_the_record_says_so(tmp_path):
    everyone = [f for t in in_turn(families(SIBLINGS, "sealed", b"k"))[:4] for f in t]
    said = lambda p: json.loads(p.read_text())  # noqa: E731
    fate = {}                       # how many times each company's episode is still to be lost, and whether its model has acted by then

    def unlucky(episode, shares):
        times, acted = fate.get(episode.id, (0, True))
        if times:
            fate[episode.id] = times - 1, acted
            episode.reset()
            if acted:
                episode.step({"type": "query", "sql": "SELECT 1"})
            raise RuntimeError("the pipe broke")
        return acting("never")(episode, shares)
    todo = Plan(SIBLINGS, "sealed", b"k", True, {"calm": unlucky}, tmp_path)
    ids = [path.stem for f in everyone if todo.measured(f).exists() or run_split(FakeCompanies(), replace(todo, models={}), everyone, {})
           for *_, path in todo.episodes(f, todo.pointless(f, said(todo.measured(f))))]
    ids = list(dict.fromkeys(ids))       # the siblings of a quiet company show the same episode
    once, twice, before = ids[:3]
    fate |= {once: (1, True), twice: (2, True), before: (3, False)}      # the third never got as far as its model
    for _ in range(3):
        with pytest.raises(RuntimeError, match="pipe broke"):
            run_split(FakeCompanies(), todo, everyone, {})
    assert run_split(FakeCompanies(), todo, everyone, {})
    met = {p.stem: said(p) for p in (tmp_path / "episodes" / "calm").iterdir()}
    assert set(met) == set(ids) - {twice} and met[once]["lost_before"][0]["error"] == "RuntimeError: the pipe broke"
    assert all("lost_before" not in e for n, e in met.items() if n != once)
    # Lost twice, it is not met a third time: the run is whole without it and says which.
    assert len(said(tmp_path / "lost" / "calm" / f"{twice}.json")) == 2 and said(tmp_path / "manifest.json")["lost"] == {"calm": [twice]}
    assert not (tmp_path / "lost" / "calm" / f"{before}.json").exists()


def test_a_foreign_tool_that_ran_stops_the_model_and_its_company_is_not_met_again(tmp_path):
    everyone = [f for t in in_turn(families(SIBLINGS, "sealed", b"k")) for f in t]
    met = []

    def breaks_out(episode, shares):
        met.append(episode.id)
        raise Breach("it ran view_file")
    todo = Plan(SIBLINGS, "sealed", b"k", True, {"calm": breaks_out}, tmp_path)
    for _ in range(2):
        assert run_split(FakeCompanies(), todo, everyone, {}) is False
    assert len(met) == len(set(met)) == 2 and json.loads((tmp_path / "manifest.json").read_text())["lost"] == {"calm": sorted(met)}
