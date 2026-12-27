"""The words of the experiment of 25 December 2026: what was registered is untouched, what was added is what was committed, and
what is read of two versions is the scorer's."""
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from fake import FakeCompanies
from test_ablations import SIBLINGS, acting
from test_claude import SHARES, STUB, play

from topaus_bench import __main__ as command
from topaus_bench.arms import ARMS, VERSIONS
from topaus_bench.claude import Model, instructions
from topaus_bench.design import KEYS, Release, companies, families
from topaus_bench.results import Split
from topaus_bench.run import Plan, run_split
from topaus_bench.versions import FIRST, compare, price, table, watched

ROOT = Path(__file__).parents[1]
DAYS = range(90, 721)
PANEL = Release.read(ROOT / "releases" / "panel.json")
EXAMPLES = ("bfecdc0072e17ed3", "e0ab4214fb236d05", "1fb360e69681ad5f")      # the development companies of the worked examples


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_registered_words_are_untouched():
    of = {name: digest((ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8")) for name in ("watch", "graded")}
    assert of == {"watch": "b507750f97d262bc4d4b05657aa7a46af1ca8b3967ee9e44714f187ac64d3fe7", "graded": "25493fcf8ccdc629c7929df30e08d984f1b1a2392879749181080a95976b7d1d"}
    usual, again = Model.named("haiku-graded"), Model.named("haiku-graded~2")
    assert (usual.model, usual.effort, usual.ask, usual.arm) == ("claude-haiku-5-5", "high", "graded", None) and replace(again, name=usual.name) == usual
    assert not ARMS.keys() & VERSIONS.keys()


def test_the_added_words_are_those_of_the_protocol():
    protocol = (ROOT / "PROTOCOL.md").read_text(encoding="utf-8")
    for name in VERSIONS["all-three"].adds:
        text = (ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8")
        assert f"`prompts/{name}.md`, SHA-256 `{digest(text)}`:\n\n```text\n{text}```\n" in protocol, name


def test_all_three_only_adds_and_says_what_was_designed():
    shares = PANEL.shares("rehearsal", "growth-services@1")
    usual, said = (instructions("graded", shares, DAYS, arm) for arm in (None, "all-three"))
    added = "\n".join((ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8") for name in ("method", "normal", "examples")) + "\n"
    before, after = usual.split("On each day you look:")
    assert said == f"{before}{added}On each day you look:{after}"
    assert digest(said + "\n") == "dd51a2f153099b38694d009c2c976e61402ac6144de7f6a0f855a923fbf4c368"
    # The same additions in every kind of company.
    assert all(added in instructions("graded", PANEL.shares("rehearsal", r), DAYS, "all-three") for r in PANEL.recipes)
    for who in ("haiku", "sonnet"):
        model = Model.named(f"{who}-all-three")
        assert model.arm == "all-three" and replace(model, name=f"{who}-graded", arm=None) == Model.named(f"{who}-graded")


def test_a_watch_with_the_added_words_runs_through_the_protocol(monkeypatch):
    _, events, session = play(monkeypatch, "plain", model=replace(STUB, arm="all-three"))
    assert session["ended"] == "finished" and session["arm"] == "all-three" and "note" in [e["action"]["type"] for e in events]
    assert "How to work, step by step" in instructions("graded", SHARES, DAYS, "all-three")


def test_the_practice_companies_are_open_and_no_example_is_among_them():
    asked = json.loads((ROOT / "data" / "practice-companies.json").read_text(encoding="utf-8"))["companies"]
    of = {split: list(families(PANEL, split, KEYS[split], lambda recipe, number: 1)) for split in ("rehearsal", "development")}
    chosen = companies(command.named(of["rehearsal"], ROOT / "data" / "practice-companies.json"))
    assert len(asked) == len(set(asked)) == len(chosen) == 44
    shown = [{f.shown for f in siblings} - {"neither"} for siblings in chosen]
    assert shown.count({"twin"}) == 30 and shown.count({"planted"}) == 14
    development = {f.company: f.half for f in of["development"]}
    assert not set(asked) & development.keys() and [development[c] for c in EXAMPLES] == ["calibration"] * 3


def test_a_list_that_names_another_company_is_refused(tmp_path):
    (tmp_path / "list.json").write_text('{"companies": ["nobody"]}')
    with pytest.raises(ValueError, match="nobody"):
        command.named(list(families(SIBLINGS, "rehearsal", KEYS["rehearsal"])), tmp_path / "list.json")


def test_two_versions_are_held_company_by_company(tmp_path):
    out, names = tmp_path / "rehearsal", ("loud", "still")
    release = replace(SIBLINGS, recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"rehearsal": 8, "development": 8}})
    levels = {}
    for split, where, models in (("development", tmp_path / "development", {}), ("rehearsal", out, {"loud": acting("always"), "still": acting("never")})):
        assert run_split(FakeCompanies(), Plan(release, split, KEYS[split], True, models, where), list(families(release, split, KEYS[split])), {"engine": "fake"}, workers=2)
        levels = levels or Split(where).levels()
    for path in (out / "episodes").glob("*/*.json"):         # stand-ins have no turns
        episode = json.loads(path.read_text())
        path.write_text(json.dumps(episode | {"session": {**episode["session"], "turns": [{"calls": [1, 2]}, {"calls": [3]}], "ended": "finished"}}))
    loud, still = (watched(Split(out), n, levels) for n in names)
    quiet = [c for c, r in loud.items() if r["problem"] is None]
    assert loud.keys() == still.keys() and quiet and all(loud[c]["false_alarm"] and not loud[c]["right"] and still[c]["right"] for c in quiet)
    assert all(r["early"] and not r["in_time"] for r in loud.values() if r["problem"]) and not any(r["right"] for r in still.values() if r["problem"])
    assert all(r["actions"] == 3 for r in loud.values())
    result = compare(loud, still, 200)
    assert result["counts"]["false_alarm"]["usual"] == len(quiet) == result["counts"]["right"]["difference"]["value"] and result["counts"]["false_alarm"]["other"] == 0
    assert result["go_on"] == (len(quiet) >= 8) and "handled right" in table({"names": names, **result})
    with pytest.raises(ValueError, match="same companies"):
        compare(loud, {}, 200)
    first = price(out, names)
    assert first["watches"] == min(FIRST, 2 * len(loud)) and first["stop"] is False and price(out, names, {"tokens": 0, "minutes": 1})["stop"] is (2 * len(loud) >= FIRST) and first.keys() == {"watches", "tokens", "minutes", "stop"}


def test_going_on_needs_eight():
    row = {"looks": 1, "actions": 1, "tokens": 1, "written": 1, "minutes": 1, "in_time": None, "by_end": None, "early": None, "wrong": None, "visible": None}
    usual = {f"c{i}": {**row, "false_alarm": True, "right": False} for i in range(20)}
    for fewer, go in ((7, False), (8, True)):
        assert compare(usual, {c: {**row, "false_alarm": i >= fewer, "right": i < fewer} for i, c in enumerate(usual)}, 50)["go_on"] is go
    # More companies handled right is not enough for the confirmation: false alarms must fall.
    found = {c: {**row, "false_alarm": True, "right": True} for c in usual}
    result = compare(usual, found, 50)
    assert result["go_on"] is True and result["holds"] is False
