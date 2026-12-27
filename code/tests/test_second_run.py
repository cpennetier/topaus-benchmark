"""What was fixed for the second sealed run before it was read: its models' levels, and that they move nothing of the first run.

Two tests read the folders of open rehearsals, which this repository does not hold. They say so when they are not run:
TOPAUS_BENCH_RUNS=<the folder of all runs> python3 -m pytest tests/test_second_run.py"""
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

import pytest
from test_run import COST, finished, run  # noqa: F401  (finished is a fixture)

from topaus_bench import __main__ as command
from topaus_bench import lost, results
from topaus_bench.design import KEYS, Release

ROOT = Path(__file__).parents[1]
BOUND = json.loads((ROOT / "releases" / "panel-commitment.json").read_text())
FIRST = {"opus-graded": 0.798, "sonnet-graded": 0.98, "haiku-graded": 0.98}
SECOND = {"sol-graded": "rehearsal", "astra-graded": "rehearsal-astra", "luna-graded": "rehearsal-luna", "helium-graded": "rehearsal-google"}
RUNS = Path(os.environ.get("TOPAUS_BENCH_RUNS", "/nowhere"))
open_runs = pytest.mark.skipif(not RUNS.is_dir(), reason="NOT CHECKED: the open rehearsals are not in this repository; give their folder as TOPAUS_BENCH_RUNS")


def test_the_levels_are_those_that_section_8_wrote_before_each_models_first_sealed_episode():
    protocol = (ROOT / "PROTOCOL.md").read_text()
    assert set(BOUND["model_levels"]) == set(FIRST) | set(SECOND) and set(BOUND["second_run_levels_from"]) == set(SECOND)
    for name in SECOND:
        row = re.search(rf"^\| (?:Level of )?`{name}`.*\| (0\.\d+), from the rehearsal's `results.json` of (\d+) December 2026, ([\d:]+) UTC, SHA-256 `([0-9a-f]{{64}})` \|$", protocol, re.MULTILINE)
        said = BOUND["second_run_levels_from"][name]
        assert round(BOUND["model_levels"][name], 3) == float(row[1]), name
        assert (said["written"], said["results_sha256"], said["engine"]) == (f"2026-12-{row[2]}T{row[3]}Z", row[4], BOUND["engine"]), name
    for name, level in FIRST.items():
        assert round(BOUND["model_levels"][name], 3) == level and f"{level} for `{name}`" in protocol


def test_the_level_of_a_model_that_is_not_in_a_run_moves_no_value_of_it(finished, tmp_path):
    def sure(episode, shares):
        episode.ask = "graded"
        episode.reset()
        while not episode.over:
            episode.step({"type": "report", "report": {"chances": {"none": 0.4, **{p: 0.6 / len(shares) for p in shares}}, "alarm": False}})
            episode.step({"type": "advance", "days": 1})
        return dict(COST)
    out = run(tmp_path, split="sealed", key=b"secret", models={"sure": sure})
    alone = results.score(out, {**finished[1]["frozen"], "model_levels": {"sure": 0.5}})
    assert results.score(out, {**finished[1]["frozen"], "model_levels": {"sure": 0.5, "other": 0.7, "third": 0.99}}) == alone


def test_the_episodes_that_were_lost_are_counted_for_each_model(tmp_path):
    """By the run's own record. One company lost once and met again, one lost twice, one ended by a foreign tool, one still to be met again."""
    def write(where, what):
        (tmp_path / where).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / where).write_text(json.dumps(what))
    one = lambda why, breach=False: {"when": "2026-12-25T03:12:00Z", "error": f"RuntimeError: {why}", "breach": breach}  # noqa: E731
    write("episodes/calm/a.json", {"reports": []})
    write("episodes/calm/b.json", {"lost_before": [one("the pipe broke")]})
    write("episodes/other/a.json", {})
    for name, each in {"b": [one("the pipe broke")], "c": [one("no line"), one("no line")], "d": [one("a tool ran", True)], "e": [one("refused\nand more")], "f": [{"when": "", "error": "TimeoutError: ", "breach": False}]}.items():
        write(f"lost/calm/{name}.json", each)
    write("manifest.json", {"lost": {"calm": ["c", "d"]}})
    found = lost.losses(tmp_path)
    none = dict.fromkeys(("lost", "companies", "met_again", "given_up", "waiting", "foreign_tool"), 0)
    assert found == {"calm": {"kept": 2, "lost": 6, "companies": 5, "met_again": 1, "given_up": 2, "waiting": 2, "foreign_tool": 1}, "other": {"kept": 1, **none}}
    assert "| calm | 2 | 6 | 5 | 1 | 2 | 2 | 1 |" in lost.table(found) and "| other | 1 | 0 | 0 | 0 | 0 | 0 | 0 |" in lost.table(found)
    (tmp_path / "log").write_text("RuntimeError: the pipe broke\nRuntimeError: refused\nand more\nTimeoutError\n")
    assert lost.in_logs(tmp_path, [tmp_path / "log"]) == {"calm": (3, 6)}
    write("manifest.json", {"lost": {"calm": ["c"]}})
    with pytest.raises(ValueError, match="calm: the companies given up"):
        lost.losses(tmp_path)
    write("episodes/calm/b.json", {})
    with pytest.raises(ValueError, match="calm: the episodes that were kept"):
        lost.losses(tmp_path)


def _scored(folder: Path, levels: dict, tmp_path: Path) -> dict:
    """A copy of an open run, scored. The run itself is never written to."""
    copy = tmp_path / folder.name
    shutil.copytree(folder, copy)
    try:
        return results.score(copy, json.loads((folder.parent / "frozen.json").read_text()) | {"model_levels": levels})
    finally:
        shutil.rmtree(copy)


def _differs(old, new, where="") -> list[str]:
    """Every place of an older result whose value the newer one does not hold. What only the newer one has is no difference."""
    if isinstance(old, dict) and isinstance(new, dict):
        return [w for k, v in old.items() for w in (_differs(v, new[k], f"{where}/{k}") if k in new else [f"{where}/{k}"])]
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return [w for i, (a, b) in enumerate(zip(old, new, strict=True)) for w in _differs(a, b, f"{where}/{i}")]
    return [] if old == new else [where]


@open_runs
def test_the_four_levels_move_no_value_of_the_first_runs_models_on_their_open_rehearsal(tmp_path):
    folder = RUNS / "release-calibrated" / "panel" / "rehearsal"
    assert hashlib.sha256((folder / "results.json").read_bytes()).hexdigest() == BOUND["model_levels_from"]["results_sha256"]
    before, after = (_scored(folder, levels, tmp_path) for levels in ({n: BOUND["model_levels"][n] for n in FIRST}, BOUND["model_levels"]))
    assert set(FIRST) <= set(before["models"]) and before == after


@open_runs
def test_the_scorer_accepts_the_second_runs_models_on_their_open_rehearsals(tmp_path, monkeypatch):
    """The four rehearsals in one folder, dressed as a sealed run with a key and a commitment of its own, go through the scorer's own command. Each
    model must then read as it did alone: the same in everything but the level that the others no longer set."""
    own = {}
    out = tmp_path / "runs" / "panel" / "sealed"
    for name, kept in SECOND.items():
        folder = RUNS / "second-run" / kept / "panel" / "rehearsal"
        raw = (folder / "results.json").read_bytes()
        own[name] = json.loads(raw)
        assert hashlib.sha256(raw).hexdigest() == BOUND["second_run_levels_from"][name]["results_sha256"]
        assert own[name]["frozen"]["model_levels"] == {name: BOUND["model_levels"][name]}
        met = own[name]["investigators"][name]["cost"]["companies"]
        assert {k: BOUND["second_run_levels_from"][name][k] for k in ("companies", "quiet")} == {"companies": len(met), "quiet": sum(c["side"] == "twin" for c in met)}
        if not out.exists():
            shutil.copytree(folder, out, ignore=shutil.ignore_patterns("results.json", "table.md"))
            shutil.copy(folder.parent / "frozen.json", out.parent)
        else:
            shutil.copytree(folder / "episodes" / name, out / "episodes" / name)
    made = json.loads((out / "manifest.json").read_text())
    (out / "manifest.json").chmod(0o600)
    (out / "manifest.json").write_text(json.dumps(made | {"models": sorted(SECOND)}))
    key, config = tmp_path / "key", tmp_path / "panel.json"
    key.write_bytes(KEYS["rehearsal"])
    shutil.copy(ROOT / "releases" / "panel.json", config)
    bound = BOUND | {"key_sha256": hashlib.sha256(KEYS["rehearsal"]).hexdigest(), "frozen_sha256": hashlib.sha256((out.parent / "frozen.json").read_bytes()).hexdigest()}
    stored = {json.loads(p.read_text())["family"]["id"] for of in ("families", "unbuilt") for p in (out / "truth" / of).glob("*.json")}
    drawn = command.families
    monkeypatch.setattr(command, "families", lambda release, split, key, units=None: (f for f in drawn(release, "rehearsal", key, units) if f.id in stored))
    monkeypatch.setattr("sys.argv", ["reproduce", "--config", str(config), "--split", "sealed", "--key-file", str(key), "--out", str(tmp_path / "runs"), "--score-only"])
    # A model without a level is refused by name; so is another release, engine or company, as test_run.py shows.
    (tmp_path / "panel-commitment.json").write_text(json.dumps(bound | {"model_levels": {n: v for n, v in BOUND["model_levels"].items() if n != "luna-graded"}}))
    monkeypatch.setattr(results.Split, "part", "sealed")
    with pytest.raises(ValueError, match="luna-graded has no level from the rehearsal"):
        command.main()
    (tmp_path / "panel-commitment.json").write_text(json.dumps(bound))
    # None of these was lost. One of Sol's is given a loss, as the run writes it down: the reading prints it, and no score knows of it.
    again = sorted((out / "episodes" / "sol-graded").iterdir())[0]
    loss = [{"when": "2026-12-25T03:12:00Z", "error": "RuntimeError: the stream broke", "breach": False}]
    again.chmod(0o600)
    again.write_text(json.dumps(json.loads(again.read_text()) | {"lost_before": loss}))
    (out / "lost" / "sol-graded").mkdir(parents=True)
    (out / "lost" / "sol-graded" / again.name).write_text(json.dumps(loss))
    command.main()
    printed = (out / "table.md").read_text()
    assert "| sol-graded | 44 | 1 | 1 | 1 | 0 | 0 | 0 |" in printed
    assert all(f"| {name} | {kept} | 0 | 0 | 0 | 0 | 0 | 0 |" in printed for name, kept in (("astra-graded", 44), ("luna-graded", 44), ("helium-graded", 6)))
    together = json.loads((out / "results.json").read_text())
    assert made["release"] == Release.read(config).digest() and {n for n, i in together["investigators"].items() if i["kind"] == "model"} == set(SECOND)
    for name in SECOND:
        mine, alone = together["investigators"][name], own[name]["investigators"][name]
        assert mine["at_level"]["level"] == BOUND["model_levels"][name] and mine["at_level"]["set_by"] == "an earlier run"
        # The ends of some intervals rest on more resamples than when the rehearsals were scored, and Helium's folder held fewer quiet companies that no model met.
        assert not [w for part in ("primary", "primary_by_end") for w in _differs(own[name][part][name], together[part][name]) if w.rpartition("/")[2] not in ("low", "high", "half_width") and "/all_quiet/" not in w], name
        assert not _differs({k: v for k, v in alone.items() if k != "at_level"}, mine), name
