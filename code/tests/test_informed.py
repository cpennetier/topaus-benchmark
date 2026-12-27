"""The exploratory program: its level comes from the companies that set every level, it stops when the registered program does not come out as
frozen, and it is compared by the scorer's own functions."""
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fake import FakeCompanies
from test_run import SIBLINGS, acting, run

from topaus_bench import informed, results
from topaus_bench.design import KEYS

DESIGN = replace(SIBLINGS, rival="change-posterior", recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"development": 12, "rehearsal": {"fake": 6}}})


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    folder = tmp_path_factory.mktemp("informed")
    scored = results.score(run(folder / "development", key=KEYS["development"], release=DESIGN))
    source = FakeCompanies()
    source.drawn = None
    level = informed.set_level(source, DESIGN, scored, scored["frozen"], folder / "answers", 1)
    out = run(folder / "rehearsal", split="rehearsal", key=KEYS["rehearsal"], release=DESIGN, models={"opus-graded": acting("team-detector")})
    return SimpleNamespace(folder=folder, scored=scored, source=source, level=level, out=out, kept=results.score(out, scored["frozen"]))


def test_the_level_is_set_by_the_rule_of_every_program_on_the_same_companies(made):
    """The registered program goes the same way beside it, from the companies without a change alone, and comes out at its frozen level."""
    assert made.level["name"] == informed.NAME and made.level["quiet"] == len(made.scored["frozen"]["rival_levels"]) - 1 == len(made.level["levels"]) - 1
    assert made.level["struck"] == sum(f["family"] in set(made.scored["frozen"]["families"]) and not f["identical"] for f in made.scored["families"])
    other = made.scored["frozen"] | {"rival_levels": made.scored["frozen"]["rival_levels"][:-1] + [0.1]}
    with pytest.raises(ValueError, match="does not come out at its frozen level"):
        informed.set_level(made.source, DESIGN, made.scored, other, made.folder / "answers", 1)


def test_it_is_compared_as_the_registered_program_was(made):
    answers = made.folder / "met"
    informed.answer(made.source, made.out, answers, 1)
    said = informed.compare(made.out, answers, made.level, made.scored["frozen"])
    assert said["against"][informed.REGISTERED]["timely"]["opus-graded"] == made.kept["primary"]["opus-graded"]
    assert said["against"][informed.REGISTERED]["by_end"]["opus-graded"] == made.kept["primary_by_end"]["opus-graded"]
    assert said["against"][informed.NAME]["timely"]["opus-graded"]["model"] == made.kept["primary"]["opus-graded"]["model"]
    ours, met = said["own_rate"][informed.REGISTERED], made.kept["same_companies"]["opus-graded"][informed.REGISTERED]
    assert json.loads(json.dumps(ours)) == met and said["own_rate"][informed.NAME]["false_alarms"]["of"] == ours["false_alarms"]["of"]


def test_it_stops_when_the_company_is_not_the_one_that_was_met(made, tmp_path):
    split = results.Split(made.out)
    episode = split.episodes(next(iter(split.siblings.values()))[0])["twin"]
    stored = made.out / "programs" / informed.REGISTERED / f"{episode}.npz"
    kept, said = stored.read_bytes(), results.Answers.read(stored)
    replace(said, level=said.level + 0.01).keep(stored)
    try:
        with pytest.raises(ValueError, match="not the company that was met"):
            informed.answer(made.source, made.out, tmp_path, 1)
    finally:
        stored.write_bytes(kept)


def test_on_the_other_half_both_are_read_beside_each_other_and_the_registered_one_as_it_is_stored(made):
    frozen, answers = made.scored["frozen"], made.folder / "other"
    r = informed.develop(made.source, DESIGN, made.scored, frozen, made.level, answers, 1)
    stored = made.scored["investigators"][informed.REGISTERED]["at_budget"]
    ours = r["all versions"]["own_level"]["own"][informed.REGISTERED]
    for field in ("timely", "identified_by_end"):
        assert ours[field] == stored[field]
    assert ours["middle_delay"] == stored["delay_days"]["median"] and ours["false_alarms"]["count"] == stored["false_alarms"]["count"]
    # The difference is of the two programs' hits, over the same versions; one side of each company is shown to a model.
    less = r["all versions"]["own_level"]["informed_less_registered"]["timely"]
    own = r["all versions"]["own_level"]["own"]
    assert less["versions"] == own[informed.NAME]["timely"]["families"]
    assert less["value"] == pytest.approx(own[informed.NAME]["timely_as_said"]["value"] - own[informed.REGISTERED]["timely_as_said"]["value"])
    shown = r["as a model is shown them"]["own_level"]["own"][informed.NAME]
    assert shown["identified_by_end"]["families"] + shown["false_alarms"]["of"] <= 6 < own[informed.NAME]["identified_by_end"]["families"]
    assert set(r["all versions"]["matched"]["first run"]) == set(r["all versions"]["matched"]["rehearsal"]) == {"opus-graded", "sonnet-graded", "haiku-graded"}
    # Another outcome stored for one version stops it.
    kept = json.loads(json.dumps(made.scored))
    kept["investigators"][informed.REGISTERED]["at_budget"]["families"][0]["alarm"] = -1
    with pytest.raises(ValueError, match="outcomes that are stored"):
        informed.develop(made.source, DESIGN, kept, frozen, made.level, answers, 1)


def test_the_rates_are_those_of_the_first_run_as_its_totals_say():
    from topaus_bench.replay import FIRST
    models = json.loads(FIRST.read_text())["models"]
    assert {m: (models[m]["false_alarms"]["count"], models[m]["false_alarms"]["of"]) for m in models} == informed.RATES["first run"]


def test_two_runs_on_the_same_companies_are_read_beside_both_programs_and_only_as_they_were_read(made, tmp_path):
    """The second run's model meets the companies of the first in a folder of its own. The registered program's half is the one that was read."""
    other = run(tmp_path / "other", split="rehearsal", key=KEYS["rehearsal"], release=DESIGN, models={"sol-graded": acting("company-test")})
    kept = results.score(other, made.scored["frozen"])
    before = {p: p.read_bytes() for folder in (made.out, other) for p in folder.rglob("*") if p.is_file()}
    informed.answer(made.source, made.out, tmp_path / "said", 1, other)
    for folder, model, scored in ((made.out, "opus-graded", made.kept), (other, "sol-graded", kept)):
        row = informed.beside(folder, [model], tmp_path / "said", made.level)[model]
        stored, ours = scored["primary"][model], row["in_time"]
        assert ours[informed.REGISTERED]["value"] == stored["value"] and ours[informed.REGISTERED]["interval"] == {k: stored[k] for k in ("low", "high")}
        assert row["before_the_end"][informed.REGISTERED]["value"] == scored["primary_by_end"][model]["value"]
        assert ours[informed.NAME]["model"] == ours[informed.REGISTERED]["model"] and ours[informed.NAME]["families"] == stored["families"]
        assert row["false_alarms"] == scored["investigators"][model]["as_declared"]["false_alarms"]["count"] and row["quiet"] == stored["quiet_companies"]
        for one in ours.values():
            assert one["joint"]["low"] <= one["interval"]["low"] <= one["interval"]["high"] <= one["joint"]["high"]
        # Totals only: no company, family or episode is named.
        assert not set(json.loads((folder / "truth" / "key.json").read_text())) & set(json.dumps(row).split('"'))
        # A run whose stored comparison is another stops it.
        moved = json.loads((folder / "results.json").read_text())
        moved["primary"][model]["value"] += 0.01
        (folder / "results.json").write_text(json.dumps(moved))
        with pytest.raises(ValueError, match="does not come out as it was read"):
            informed.beside(folder, [model], tmp_path / "said", made.level)
        (folder / "results.json").write_bytes(before[folder / "results.json"])
        # A run read before the scorer wrote every program on the models' companies has no such row to compare, and gives the same.
        older = json.loads(before[folder / "results.json"])
        del older["same_companies"]
        (folder / "results.json").write_text(json.dumps(older))
        assert informed.beside(folder, [model], tmp_path / "said", made.level)[model] == row
        (folder / "results.json").write_bytes(before[folder / "results.json"])
    assert before == {p: p.read_bytes() for folder in (made.out, other) for p in folder.rglob("*") if p.is_file()}


def test_the_sealed_companies_are_computed_once_from_the_runs_that_were_read(made, tmp_path, monkeypatch):
    monkeypatch.setattr(informed, "committed", lambda *a: {})
    asked = informed.ROOT / "releases" / "panel.json", made.out, made.out, tmp_path, b""
    with pytest.raises(ValueError, match="does not hold the results that were read"):
        informed.sealed(*asked, tmp_path)
    digest = informed.hashlib.sha256((made.out / "results.json").read_bytes()).hexdigest()
    monkeypatch.setattr(informed, "READ", ((digest, ()), (digest, ())))
    informed.sealed(*asked, tmp_path)
    with pytest.raises(ValueError, match="nothing is written into a sealed run"):
        informed.sealed(*asked, made.out / "answers")
    (tmp_path / "sealed.json").write_text("{}")
    with pytest.raises(ValueError, match="computed once"):
        informed.sealed(*asked, tmp_path)


def test_the_two_runs_that_were_read_are_those_of_the_protocol():
    protocol = (informed.ROOT / "PROTOCOL.md").read_text()
    assert all(digest in protocol for digest, _ in informed.READ) and len({m for _, models in informed.READ for m in models}) == 6


def test_the_open_command_takes_no_sealed_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["informed", "rehearsal", "--run", str(tmp_path / "sealed"), "--out", str(tmp_path)])
    with pytest.raises(SystemExit):
        informed.main()
    assert "reads the open rehearsal and no other run" in capsys.readouterr().err


def test_the_level_in_the_release_is_of_the_program_as_specified():
    kept = json.loads(informed.LEVEL.read_text())
    assert kept["stories"] == {"starts": [120, 450, 5], "factors": [1.5, 1.8, 2.5, 3.5, 5.0, 8.0], "days": 180} and kept["quiet"] == len(kept["levels"]) - 1 == 244
    assert kept["level"] in kept["levels"] and sum(x > kept["level"] for x in kept["levels"]) <= 0.1 * kept["quiet"]
