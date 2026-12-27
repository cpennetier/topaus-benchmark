"""The table beside the registered program: one arithmetic makes the printed table and every stricter and looser one, and both are read by the
functions that read the informed program."""
import json
from dataclasses import replace

import numpy as np
import pytest
from fake import FakeCompanies
from test_run import SIBLINGS, run

from topaus_bench import by_table, informed, results, table_rival
from topaus_bench.design import KEYS
from topaus_bench.signals import Watch
from topaus_bench.table_rival import GRADED, STEPS, TABLE, graded, strictest, tables, verdict

DESIGN = replace(SIBLINGS, rival="change-posterior", recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"development": 12}})
PRINTED = int(np.flatnonzero(STEPS == 0)[0])


def test_the_arithmetic_gives_the_printed_table_and_only_tightens_it():
    expected, up, down = tables()
    ours = by_table.printed()
    assert np.array_equal(expected, ours[0]) and all(np.array_equal(up[PRINTED, i], ours[i + 1]) for i in range(3)) and np.array_equal(down[PRINTED], ours[4])
    assert (np.diff(up, axis=0) >= 0).all() and (np.diff(down, axis=0) <= 0).all()


@pytest.mark.parametrize("places", [1, 6, 20])
@pytest.mark.parametrize("problem", ["customers-harder-to-keep", "sales-stop-closing"])
def test_a_count_passes_the_printed_table_when_its_step_is_at_least_that_one(problem, places):
    draw = np.random.default_rng(places)
    seen = set()
    for trial in range(60):
        chances = np.full((places, 720), 3.0)
        rate = np.full((places, 720), 0.15)
        rate[0, 400:] *= draw.uniform(0, 5)
        events, day = draw.poisson(rate).astype(float), int(draw.integers(420, 700))
        plain, found = by_table.passes(problem, events, chances, day), strictest(problem, events, chances, day)
        assert (plain is not None) == (found is not None and found[0] >= PRINTED)
        seen.add(plain is not None)
    assert seen == {True, False}


def test_at_the_printed_step_it_first_rings_when_the_printed_table_does():
    source = FakeCompanies()
    for number in range(6):
        for side in ("planted", "twin"):
            family = next(f for f in table_rival.families(DESIGN, "development", KEYS["development"]) if f.plant.problem == "delivery-shock")
            watch = Watch(source.record("fake", number, 360, family.plant, side), range(90, 361))
            plain, said = by_table.by_table(watch, ("delivery-shock",)), graded(watch, ("delivery-shock",))
            level = (PRINTED + 1) / (len(STEPS) + 1) - 1e-9
            assert plain.days[plain.alarm][:1].tolist() == said.days[said.level >= level][:1].tolist()


def test_the_comparison_reads_the_registered_program_as_it_is_stored(tmp_path):
    scored = results.score(run(tmp_path / "development", key=KEYS["development"], release=DESIGN))
    source = FakeCompanies()
    source.drawn = None
    r = table_rival.compare(source, DESIGN, scored, scored["frozen"], tmp_path / "out", 1)
    stored = scored["investigators"][informed.REGISTERED]["at_budget"]
    own = r["all versions"]["each_its_own"]["own"]
    assert own[informed.REGISTERED]["timely"] == stored["timely"] and own[TABLE]["false_alarms"]["count"] == r["table_rate"][0]
    less = r["all versions"]["each_its_own"][f"{TABLE}_less_registered"]["timely"]
    assert less["value"] == pytest.approx(own[TABLE]["timely_as_said"]["value"] - own[informed.REGISTERED]["timely_as_said"]["value"])
    assert set(r["all versions"]["at_a_models_rate"]["first run"]["opus-graded"]["own"]) == {informed.REGISTERED, GRADED}
    assert all(v in ("stronger", "weaker", "no difference shown") for of in r["answer"].values() for v in of.values())
    other = json.loads(json.dumps(scored))
    other["investigators"][informed.REGISTERED]["at_budget"]["families"][0]["alarm"] = -1
    with pytest.raises(ValueError, match="outcomes that are stored"):
        table_rival.compare(source, DESIGN, other, scored["frozen"], tmp_path / "out", 1)


def test_the_verdict_is_the_interval():
    assert [verdict({"low": a, "high": b}) for a, b in ((0.1, 2), (-1, 1), (-2, -0.1), (0, 1))] == ["stronger", "no difference shown", "weaker", "no difference shown"]
