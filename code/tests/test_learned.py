"""The rival with learned rates: its laws against sums and against rates that were drawn, its evidence against the two likelihoods written out, one level per
problem against a hand-made example, and the comparison read by the functions that read the informed program."""
import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from fake import FakeCompanies
from scipy.integrate import quad
from scipy.stats import beta, binom, gamma, poisson
from test_changes import Streams, stream
from test_run import SIBLINGS, run

from topaus_bench import changes, informed, learned, results
from topaus_bench.answers import simple
from topaus_bench.design import KEYS
from topaus_bench.learned import INFORMED, NAME, REGISTERED, TERMS
from topaus_bench.scoring import Planted, Quiet, first_alarm
from topaus_bench.times import Times

DESIGN = replace(SIBLINGS, rival="change-posterior", recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"development": 12}})


# ── The usual rates ──


def test_the_laws_find_the_rates_that_were_drawn():
    draw = np.random.default_rng(1)
    chances = draw.integers(200, 2000, 4000).astype(float)
    a, b = learned.gamma_law(draw.poisson(draw.gamma(4, 0.05 / 4, 4000) * chances).astype(float), chances)
    assert a == pytest.approx(4, rel=0.1) and a / b == pytest.approx(0.05, rel=0.03)
    ended = draw.integers(50, 400, 4000)
    a, b = learned.beta_law(draw.binomial(ended, draw.beta(3, 9, 4000)).astype(float), ended.astype(float))
    assert a == pytest.approx(3, rel=0.1) and b == pytest.approx(9, rel=0.1)


def test_places_that_differ_no_more_than_chance_give_a_law_at_its_bound_and_one_without_chances_counts_for_nothing():
    chances = np.full(50, 1000.0)
    law = learned.gamma_law(np.full(50, 30.0), chances)
    assert law[0] == pytest.approx(1e4, rel=1e-6) and law[0] / law[1] == pytest.approx(0.03, rel=1e-3)
    draw = np.random.default_rng(2).poisson(30, 50).astype(float)
    assert learned.gamma_law(np.append(draw, 0), np.append(chances, 0)) == learned.gamma_law(draw, chances)
    a, b = learned.gamma_law(np.zeros(5), chances[:5])              # nothing ever happened: a small rate, and no failure
    assert 0 < a / b < 1e-3


def test_with_a_learned_law_every_day_of_a_place_is_evidence():
    x, law = np.random.default_rng(0).poisson(0.4, 720), (3.0, 10.0)
    counts = changes._Counts(Streams({"unit-under-load": stream(x, 1)}), "unit-under-load", law)
    guess, start, day = gamma(law[0], scale=1 / law[1]).pdf, 120, 400
    like = lambda rate, times: np.exp(poisson.logpmf(np.concatenate([x[:start], x[300:day]]), rate).sum() + poisson.logpmf(x[start:300], times * rate).sum() + 300)  # noqa: E731
    changed, same = (quad(lambda r, t=t: guess(r) * like(r, t), 0.05, 2, points=[0.3, 0.4, 0.5], epsabs=0, epsrel=1e-10, limit=200)[0] for t in (2.5, 1))
    assert counts.changed(start, np.array([day]), np.array([2.5]), 180)[0, 0, 0] == pytest.approx(np.log(changed / same), rel=1e-5)


def test_losses_are_read_as_tosses_against_the_two_likelihoods_written_out():
    draw, law, start = np.random.default_rng(3), (3.0, 9.0), 120
    ended = draw.integers(0, 3, 720)
    lost = draw.binomial(ended, 0.25)
    terms = learned._Terms(Streams({TERMS: stream(lost, ended)}), TERMS, law)
    guess = beta(*law).pdf(learned.USUAL)
    for day in (150, 300, 460):
        inside = (np.arange(720) >= start) & (np.arange(720) < min(day, start + 180))
        outside = (np.arange(720) < day) & ~inside
        like = lambda p, times, inside=inside, outside=outside: np.exp(  # noqa: E731
            binom.logpmf(lost[outside], ended[outside], p).sum() + binom.logpmf(lost[inside], ended[inside], min(p * times, 0.99)).sum() + 300)
        changed, same = (sum(g * like(p, t) for g, p in zip(guess, learned.USUAL, strict=True)) for t in (2.5, 1))
        assert terms.changed(start, np.array([day]), np.array([1.5, 2.5]), 180)[0, 1, 0] == pytest.approx(np.log(changed / same), rel=1e-8)


def test_the_score_is_the_leading_problems_chance_over_the_chance_of_nothing():
    family = next(f for f in learned.families(DESIGN, "development", KEYS["development"]) if f.plant.problem == "delivery-shock")
    names = ("delivery-shock", "market-turns-cold", "sales-stop-closing")
    watch = learned.Watch(FakeCompanies().record("fake", 5, 360, family.plant, "planted"), range(90, 361))
    known = {p: (2.0, 40.0) for p in names}
    said, plain = learned.learned(watch, names, known), changes.posterior(watch, names, changes.TOLD, lambda w, p: changes._Counts(w, p, known[p]))
    led = said.what >= 0
    assert led.any() and not led.all() and (said.level[~led] == 0).all() and np.array_equal(said.what, plain.what)
    r = 2 * said.level[led] - 1
    at = np.flatnonzero(led)
    odds = np.log(plain.chances[at, plain.what[at] + 1] / plain.chances[at, 0])
    assert np.allclose(r / (1 - np.abs(r)), odds, rtol=1e-6, atol=1e-6)


def test_it_says_on_a_day_what_it_would_say_with_the_record_of_that_day_alone():
    family = next(f for f in learned.families(DESIGN, "development", KEYS["development"]) if f.plant.problem == "delivery-shock")
    names, source = ("customers-harder-to-keep", "delivery-shock", "market-turns-cold", "sales-stop-closing"), FakeCompanies()
    known = {p: (2.0, 30.0) for p in names}
    whole = learned.learned(learned.Watch(source.record("fake", 5, 360, family.plant, "planted"), range(90, 361)), names, known)
    for day in (150, 240, 310):
        alone = learned.learned(learned.Watch(source.record("fake", 5, day, family.plant, "planted"), [day]), names, known)
        assert alone.level[0] == pytest.approx(whole.level[day - 90], rel=1e-9) and alone.what[0] == whole.what[day - 90]


# ── One level for each problem ──


def said(*days, names=("a", "b")):
    """What a program with two problems says on days 90, 91 ...: the problem that leads and its level."""
    out = simple(range(90, 90 + len(days)), names, np.array([v for _, v in days], dtype=float), np.array([names.index(p) for p, _ in days]))
    return out


def quiet(name, *days):
    return Quiet(name, "fake", "twin", False, said(*days), name)


def struck(name, problem, *days):
    return Planted(name, "fake", problem, "2x", 2.0, 0, (), 200, Times(90, None, 92, None, None, None), said(*days), None, name)


CALM = [quiet("q1", ("a", 0.9), ("b", 0.2), ("b", 0.1)), quiet("q2", ("a", 0.5), ("b", 0.6), ("a", 0.1)), quiet("q3", ("b", 0.3), ("b", 0.4), ("b", 0.1))]


def test_a_step_lets_one_more_quiet_company_ring_and_counts_what_the_problem_alone_names_in_time():
    cases = [struck("s1", "a", ("a", 0.1), ("a", 0.6), ("a", 0.7)),            # named from the level 0.7 down, until its own start day rings, at 0.1
             struck("s2", "a", ("a", 0.8), ("a", 0.95), ("a", 0.2)),           # at 0.95 only: lower than 0.8 it rang before the start
             struck("s3", "a", ("b", 0.1), ("b", 0.99), ("b", 0.99))]          # the other problem leads: never
    levels, named = learned.steps_of("a", cases, CALM)
    assert levels == [np.nextafter(0.9, 1), np.nextafter(0.5, 1), 0.0] and named == [1, 1, 0]
    levels, named = learned.steps_of("b", cases, CALM)
    assert levels == [np.nextafter(v, 1) for v in (0.6, 0.4, 0.2)] + [0.0] and named == [0, 0, 0, 0]


def test_what_a_quiet_company_buys_is_the_slope_of_the_least_concave_curve():
    assert learned.bought([1, 1, 5, 6, 6, 4]) == [2, 2, 1, 0, -2]
    assert learned.bought([3]) == []
    counts = np.random.default_rng(0).integers(0, 30, 40).tolist()
    slopes = learned.bought(counts)
    curve = np.array([float(counts[0] + sum(slopes[:k])) for k in range(len(counts))])
    assert slopes == sorted(slopes, reverse=True) and (curve >= np.array(counts) - 1e-9).all() and curve[-1] == counts[-1]
    # The least such curve touches the counts wherever it bends.
    assert all(curve[k] == pytest.approx(counts[k]) for k in range(1, len(slopes)) if slopes[k - 1] != slopes[k])


def test_the_steps_stand_in_one_order_and_a_rung_is_one_level_for_each_problem():
    cases = [struck("s1", "a", ("a", 0.1), ("a", 0.6), ("a", 0.7)), struck("s4", "b", ("b", 0.1), ("b", 0.5), ("b", 0.5)), struck("s5", "b", ("b", 0.1), ("b", 0.5), ("b", 0.5))]
    ladder = learned.rungs(cases, CALM)
    # b's first step names two more, a's first one more; what is left loses a and b their cases.
    assert ladder["b"]["named"] == [0, 2, 2, 0] and ladder["a"]["named"] == [0, 1, 0] and ladder["b"]["rungs"][1] == 1 and ladder["a"]["rungs"][1] == 2
    assert sorted(r for one in ladder.values() for r in one["rungs"][1:]) == [1, 2, 3, 4, 5]
    for rung in range(6):
        held = {p: max(v for v, r in zip(one["levels"], one["rungs"], strict=True) if r == max(x for x in one["rungs"] if x <= rung)) for p, one in ladder.items()}
        for case in (*cases, *CALM):
            on = [case.said.level[i] > 0 and case.said.level[i] >= held[case.said.problems[case.said.what[i]]] for i in range(3)]
            scale = learned.on_one_scale(case.said, ladder)
            assert (scale.level >= 1 - rung / 6 - 1e-12).tolist() == on
            assert np.array_equal(scale.what, case.said.what)
    # Each rung lets in one problem's alarm on one more quiet company, so no more companies ring than rungs were taken.
    assert all(sum(first_alarm(learned.on_one_scale(q.said, ladder), 1 - rung / 6 - 1e-12) is not None for q in CALM) <= rung for rung in range(6))


# ── The two halves ──


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    folder = tmp_path_factory.mktemp("learned")
    scored = results.score(run(folder / "development", key=KEYS["development"], release=DESIGN))
    source = FakeCompanies()
    source.drawn = None
    told = json.loads(json.dumps(informed.set_level(source, DESIGN, scored, scored["frozen"], folder / "informed", 1)))
    level = json.loads(json.dumps(learned.set_all(source, DESIGN, scored, scored["frozen"], told, folder / "calibration", 1)))
    return SimpleNamespace(folder=folder, scored=scored, source=source, informed=told, level=level)


def test_the_half_that_sets_the_levels_is_the_registered_programs_and_no_company_makes_its_own_law(made, monkeypatch):
    assert made.level["quiet"] == made.informed["quiet"] == len(made.level["levels"]) - 1 and made.level["struck"] == made.informed["struck"]
    assert made.level["laws"].keys() == {"fake"} and made.level["laws"]["fake"].keys() == set(DESIGN.possible("fake"))
    assert sum(v > made.level["level"] for v in made.level["levels"]) <= 0.1 * made.level["quiet"]
    used = {}
    monkeypatch.setattr(informed, "_versions", lambda source, release, out, siblings, programs: used.setdefault(siblings[0].company, programs[NAME].keywords["known"]))
    monkeypatch.setattr(learned, "_cases", lambda *a: (_ for _ in ()).throw(StopIteration))
    with pytest.raises((StopIteration, RuntimeError)):
        learned.set_all(made.source, DESIGN, made.scored, made.scored["frozen"], made.informed, made.folder / "calibration", 1)
    seen = {p.stem: json.loads(p.read_text()) for p in (made.folder / "calibration" / "totals").glob("*.json")}
    calm = [c for c in seen if not learned.stands_apart(json.loads((made.folder / "calibration" / "natural" / f"{c}.json").read_text()), DESIGN, "fake")]
    assert used.keys() == seen.keys() and len(calm) > 2
    for company, known in used.items():
        assert known == learned.laws([seen[c] for c in sorted(calm) if c != company])


def test_it_stops_when_the_informed_program_is_not_the_one_that_was_set(made):
    with pytest.raises(ValueError, match="does not come out at its level"):
        learned.set_all(made.source, DESIGN, made.scored, made.scored["frozen"], {**made.informed, "level": 0.1}, made.folder / "calibration", 1)


def test_the_three_programs_are_read_beside_each_other_by_the_functions_that_read_the_informed_one(made):
    scored, frozen, levels = made.scored, made.scored["frozen"], {INFORMED: made.informed, NAME: made.level}
    cases = learned.read_half(made.source, DESIGN, scored, frozen, levels, made.folder / "other", 1)
    own = {REGISTERED: frozen["thresholds"][REGISTERED], **{n: one["level"] for n, one in levels.items()}}
    steps = {REGISTERED: frozen["rival_levels"], **{n: one["levels"] for n, one in levels.items()}}
    rows = {r["family"] for r in scored["families"]} - set(frozen["families"])
    found = learned.compare(cases, own, steps, learned.sides(learned._drawn(made.source, DESIGN, rows)), 200)
    stored, r = scored["investigators"][REGISTERED]["at_budget"], found["all versions"]["each at its own level"]["every problem"]
    assert r["own"][REGISTERED]["timely"]["value"] == stored["timely"]["value"] and r["own"][REGISTERED]["false_alarms"]["count"] == stored["false_alarms"]["count"]
    older = informed.develop(made.source, DESIGN, scored, frozen, made.informed, made.folder / "older", 1)["all versions"]
    assert r["own"][INFORMED]["timely"]["value"] == older["own_level"]["own"][INFORMED]["timely"]["value"]
    for other in (REGISTERED, INFORMED):
        less = r[f"{NAME}_less_{'registered' if other == REGISTERED else 'informed'}"]["timely"]
        assert less["value"] == pytest.approx(r["own"][NAME]["timely_as_said"]["value"] - r["own"][other]["timely_as_said"]["value"])
    # The level that is matched is looked up as in the primary comparison, by each program's own list.
    assert found["levels"]["Opus, first run"] == {n: learned.level_for(15 / 116, steps[n]) for n in cases}
    said = learned.answer(found)
    first = said["gain over"]["the registered program"]
    assert said["verdict"] == ("stronger" if first["low"] > 0 else "weaker" if first["high"] < 0 else "no gain shown")
    shown = found["as a model is shown them"]["each at its own level"]["every problem"]["own"][NAME]
    assert shown["identified_by_end"]["families"] + shown["false_alarms"]["of"] <= 6


def test_the_reading_waits_for_the_digest_in_the_protocol_and_happens_once(tmp_path, monkeypatch, capsys):
    (tmp_path / "scored.json").write_text('{"families": []}')
    (tmp_path / "level.json").write_text("{}")
    monkeypatch.setattr(learned, "LEVEL", tmp_path / "level.json")
    monkeypatch.setattr("sys.argv", ["learned", "read", "--scored", str(tmp_path / "scored.json"), "--frozen", str(tmp_path / "level.json"), "--out", str(tmp_path)])
    with pytest.raises(SystemExit):
        learned.main()
    assert "does not hold the digest" in capsys.readouterr().err
    monkeypatch.setattr(learned, "LEVEL", learned.informed.LEVEL)              # a file whose digest the protocol holds
    (tmp_path / "learned.json").write_text("{}")
    with pytest.raises(SystemExit):
        learned.main()
    assert "is read once" in capsys.readouterr().err


def test_the_levels_in_the_release_are_of_the_program_as_specified():
    kept = json.loads(learned.LEVEL.read_text())
    assert learned.hashlib.sha256(learned.LEVEL.read_bytes()).hexdigest() in (learned.ROOT / "PROTOCOL.md").read_text()
    assert kept["quiet"] == len(kept["levels"]) - 1 == 244 and sum(v > kept["level"] for v in kept["levels"]) <= 24
    for one in kept["ladder"].values():
        assert len(one["levels"]) == len(one["rungs"]) == len(one["named"]) and one["levels"] == sorted(one["levels"], reverse=True) and one["rungs"] == sorted(one["rungs"])
    for law in (law for kind in kept["laws"].values() for law in kind.items()):
        assert (0.05 if law[0] == TERMS else 0.5) * 0.999 <= law[1][0] <= 1e4 * 1.001


# ── Above the strictest level, and the sealed command ──


def test_scores_above_a_problems_strictest_level_are_told_apart_and_nothing_below_moves():
    cases = [struck("s1", "a", ("a", 0.1), ("a", 0.6), ("a", 0.7)), struck("s4", "b", ("b", 0.1), ("b", 0.5), ("b", 0.5))]
    ladder = learned.rungs(cases, CALM)
    high = learned.on_one_scale(said(("a", 0.91), ("a", 0.95), ("b", 0.7), ("a", 0.9), ("a", 1.0)), ladder).level
    # The strictest levels stand just above 0.9 and 0.6, that is at scores of 4 and 0.25.
    assert 1 <= high[0] < high[1] < high[4] < 2 and high[2] == pytest.approx(1 + (2 / 3 - 0.25) / (1 + 2 / 3 - 0.25)) and high[3] < 1
    assert high[1] == pytest.approx(1 + (9 - 4) / (1 + 9 - 4))


def test_the_list_that_matches_a_rate_can_be_met_at_astras_and_is_the_protocols():
    kept, protocol = json.loads(learned.MATCHED.read_text()), (learned.ROOT / "PROTOCOL.md").read_text()
    assert learned._digest(learned.MATCHED) in protocol and kept["level_sha256"] == learned._digest(learned.LEVEL) and kept["quiet"] == len(kept["levels"]) - 1 == 249
    for (rang, of), allowed in (((2, 57), 8), ((15, 116), 32)):
        level = learned.level_for(rang / of, kept["levels"])
        assert sum(np.nextafter(v, -np.inf) >= level for v in kept["levels"][:-1]) == allowed and level < 2


def test_no_level_of_the_published_open_results_lies_where_the_scale_was_repaired():
    """The repair acts from 1 up. Below, an alarm at a level is the same whether all of that counts as 1, as it did, or not; and every level those results used is below."""
    mine, matched = json.loads(learned.LEVEL.read_text()), json.loads(learned.MATCHED.read_text())
    own = json.loads((learned.ROOT / "releases" / "informed.json").read_text())["quiet"]
    assert own == mine["quiet"] == 244
    # Its own level; the registered program's own rate (24 of 244), Opus's and Astra's on the list of 244; the first two again on the 249 quiet companies themselves.
    used = [mine["level"], *(learned.level_for(share, mine["levels"]) for share in (24 / 244, 15 / 116, 2 / 57)), *(learned.level_for(share, matched["levels"]) for share in (24 / 244, 15 / 116))]
    assert max(used) < 1 <= learned.level_for(2 / 57, matched["levels"])
    draw = np.random.default_rng(0)
    for _ in range(40):
        days = [(str(p), float(v)) for p, v in zip(draw.choice(["a", "b"], 50), draw.uniform(0.01, 0.99, 50), strict=True)]
        ladder = {"a": {"levels": [0.9, 0.5, 0.0], "rungs": [0, 2, 3], "named": [0, 0, 0]}, "b": {"levels": [0.6, 0.0], "rungs": [0, 1], "named": [0, 0]}}
        now = learned.on_one_scale(said(*days), ladder)
        before = replace(now, level=np.minimum(now.level, 1.0))
        assert (now.level > 1).any() and all(np.array_equal(now.at(level), before.at(level)) for level in (*used, 1.0))

@pytest.fixture(scope="module")
def two(made):
    from test_run import acting
    design = replace(DESIGN, siblings={**DESIGN.siblings, "companies": {"development": 12, "rehearsal": {"fake": 6}}})
    out = [run(made.folder / name, split="rehearsal", key=KEYS["rehearsal"], release=design, models={model: acting(program)})
           for name, model, program in (("one", "opus-graded", "team-detector"), ("two", "sol-graded", "company-test"))]
    for folder in out:
        results.score(folder, made.scored["frozen"])
    return [(folder, [model]) for folder, model in zip(out, ("opus-graded", "sol-graded"), strict=True)]


def test_two_runs_give_one_table_and_only_when_what_was_read_comes_out_again(made, two):
    levels, matched = {INFORMED: made.informed, NAME: made.level}, {"levels": made.level["levels"]}
    before = [learned.state(run) for run, _ in two]
    found = learned.both_runs(made.source, two, made.folder / "met", levels, matched, None, 1)
    kept = {"models": {m: row for run, models in two for m, row in json.loads(json.dumps(informed.beside(run, models, made.folder / "met", made.informed))).items()}}
    assert found == learned.both_runs(made.source, two, made.folder / "met", levels, matched, kept, 1) and before == [learned.state(run) for run, _ in two]
    for model, row in found["models"].items():
        for score in ("in_time", "before_the_end"):
            one = row[score]["deciding"]
            assert one == row[score]["secondary"] and one["value"] == pytest.approx((one["model"] - one["matched"]) / one["families"])
            assert one["joint"]["low"] <= one["interval"]["low"] <= one["interval"]["high"] <= one["joint"]["high"] and one["model"] - one["matched"] == one["model_only"] - one["program_only"]
            assert one["families"] == kept["models"][model][score][INFORMED]["families"] and one["model"] == kept["models"][model][score][INFORMED]["model"]
        assert row["false_alarms"] == kept["models"][model]["false_alarms"] and found["words"][model] == learned.word(row["in_time"]["deciding"])
    keys = {k for run, _ in two for k in json.loads((run / "truth" / "key.json").read_text())}
    assert not keys & set(json.dumps(found).split('"'))
    kept["models"]["opus-graded"]["in_time"][INFORMED]["matched"] += 1
    with pytest.raises(ValueError, match="do not come out as they were read"):
        learned.both_runs(made.source, two, made.folder / "met", levels, matched, kept, 1)


def test_the_words_are_those_that_were_fixed():
    protocol = " ".join((learned.ROOT / "PROTOCOL.md").read_text().split())
    said_ = [learned.word({"interval": {"low": low, "high": high}}) for low, high in ((0.01, 0.2), (0.0, 0.2), (-0.1, 0.0), (-0.2, -0.01))]
    assert said_[1] == said_[2] and len(set(said_)) == 3 and all(f'"{w}"' in protocol for w in said_)


def test_the_sealed_command_refuses_another_run_and_a_second_time(two, tmp_path, monkeypatch):
    from topaus_bench.design import Release
    release = Release.read(learned.ROOT / "releases" / "panel.json")
    asked = SimpleNamespace(run=two[0][0], second=two[1][0], frozen=learned.LEVEL, out=tmp_path)
    with pytest.raises(ValueError, match="not what was committed"):
        learned._sealed(asked, release)
    monkeypatch.setattr(learned, "bound", lambda *a: None)
    with pytest.raises(ValueError, match="does not hold the results that were read"):
        learned._sealed(asked, release)
    (tmp_path / "trained-sealed.json").write_text("{}")
    with pytest.raises(ValueError, match="computed once"):
        learned._sealed(asked, release)
    monkeypatch.setattr(learned, "MATCHED", learned.ROOT / "pyproject.toml")
    with pytest.raises(ValueError, match="does not name"):
        learned._sealed(asked, release)
