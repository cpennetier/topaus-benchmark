"""`kaggle/task_compare.py`: the program read from a task is the one the run stored, the comparison is the scorer's own, and only open companies are read."""
import hashlib
import json
import shutil
from dataclasses import dataclass

import numpy as np
import pytest
import task_compare
import task_prompt
from test_kaggle import KEY, direct, tasks  # noqa: F401 - fixtures

from topaus_bench.answers import Answers
from topaus_bench.design import KEYS
from topaus_bench.results import primary
from topaus_bench.run import write_json


@pytest.fixture
def drawn(monkeypatch):
    """The key that drew these hand-made companies, as if it were the public one."""
    monkeypatch.setitem(KEYS, "development", KEY)


@pytest.fixture
def job(tasks, tmp_path):  # noqa: F811
    """A finished Harbor job of an agent that said nothing."""
    for task in tasks.iterdir():
        trial = tmp_path / "job" / task.name
        write_json(trial / "verifier" / "case.json", task_compare.nobody(task))
        write_json(trial / "verifier" / "reward.json", {})
        write_json(trial / "result.json", {"config": {"task": {"path": str(task)}}})
    return tmp_path / "job"


def told(trial, **more):
    """Change what Harbor wrote of one trial."""
    path = trial / "result.json"
    write_json(path, {**json.loads(path.read_text()), **more})


@pytest.fixture(scope="module")
def said(tasks):  # noqa: F811
    return {p.name: task_compare.program(p) for p in tasks.iterdir()}


def test_the_program_reads_from_a_task_what_it_read_in_the_run(direct, said):  # noqa: F811
    for name, answers in said.items():
        stored = Answers.read(direct[0] / "programs" / "change-posterior" / f"{name}.npz")
        assert np.abs(answers.level - stored.level).max() < 1e-3 and (answers.what == stored.what).all(), name


def test_a_job_is_compared_by_the_scorers_function(tasks, job, said, drawn, capsys):  # noqa: F811
    cases, _ = task_compare.met(job)
    planted, quiet, _ = task_compare.cases(cases)
    theirs = task_compare.rival(planted, quiet, {(c["truth"]["family"]["family"]["id"], c["truth"]["side"]): said[c["episode"]["id"]] for c in cases})
    levels = json.loads(task_compare.LEVELS.read_text())["levels"]
    task_compare.main([str(job), "--companies", str(tasks)])
    printed = capsys.readouterr().out
    # An agent that says nothing is set beside the program at its strictest level: no healthy company among 244.
    expected = primary(planted, quiet, "change-posterior", theirs, levels, 10_000)
    assert expected["rival_level"] == levels[0]
    assert f"In time, your agent less the program: {task_compare.points(expected['value'])} points" in printed and "0 of" in printed


def test_the_levels_are_the_frozen_ones():
    kept, committed = (json.loads((task_compare.ROOT / name).read_text()) for name in ("data/rival-levels.json", "releases/panel-commitment.json"))
    assert kept["frozen_sha256"] == committed["frozen_sha256"] and kept["own_level"] in kept["levels"]
    # Compared level by level with the frozen file of that digest, which is kept outside this repository, on 26 December 2026. Since then the bytes may not move.
    assert hashlib.sha256(task_compare.LEVELS.read_bytes()).hexdigest() == "9a9084fc8d436b156e4b35a6049dda0e204e760e81b783fa79b4a0a8badaa327"
    assert len(kept["levels"]) == 245 and kept["levels"] == sorted(kept["levels"], reverse=True)


def test_not_comparable_is_said_exactly_when_the_prompt_is_not_the_registered_one(tasks, job, drawn, tmp_path, capsys):  # noqa: F811
    def printed():
        task_compare.main([str(job), "--companies", str(tasks)])
        return capsys.readouterr().out
    assert printed().startswith("prompt: the registered one\n") and "NOT COMPARABLE" not in printed()
    one = min(job.iterdir())
    (tmp_path / "mine.md").write_text("Look twice.\n")
    config = json.loads((one / "result.json").read_text())["config"]
    told(one, config={**config, "extra_instruction_paths": [str(tmp_path / "mine.md")]})
    assert f"{task_prompt.words(task_prompt.OWN)} (1 of {len(list(job.iterdir()))} companies)\n  SHA-256 of the full prompt, {one.name}: " in printed()
    # A trial that broke is not an answer: neither it nor its prompt counts.
    told(one, reward_valid=False)
    assert len(task_compare.met(job)[0]) == len(list(job.iterdir())) - 1
    assert printed().startswith("prompt: the registered one\n") and "NOT COMPARABLE" not in printed()


@pytest.mark.parametrize("lost", ["the record", "its config", "the task"])
def test_a_prompt_that_nothing_shows_is_not_called_registered(tasks, job, drawn, tmp_path, capsys, lost):  # noqa: F811
    """What is left is the task's own word, from when it was built, that it holds the registered prompt."""
    one = min(job.iterdir())
    assert json.loads((one / "verifier" / "case.json").read_text())["truth"]["prompt"]["version"] == task_prompt.REGISTERED
    if lost == "the record":
        (one / "result.json").unlink()
    elif lost == "its config":
        write_json(one / "result.json", {})
    else:
        told(one, config={"task": {"path": str(tmp_path / "gone")}})
    task_compare.main([str(job), "--companies", str(tasks)])
    printed = capsys.readouterr().out
    assert f"{task_prompt.words(task_prompt.UNKNOWN)} (1 of " in printed and f"{one.name}: not known" in printed and "NOT COMPARABLE" in printed


def test_a_company_that_no_public_key_draws_is_refused_before_its_records_are_read(tasks, job, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(task_compare, "program", lambda task: pytest.fail("read"))
    for asked in ([str(job)], ["--alarmed", "0"]):      # these companies were drawn by a key of their own
        with pytest.raises(SystemExit):
            task_compare.main([*asked, "--companies", str(tasks)])
        assert "not one the open key draws" in capsys.readouterr().err
    monkeypatch.delitem(KEYS, "development")            # as a sealed split, whose key is nowhere here
    with pytest.raises(SystemExit):
        task_compare.main([str(job), "--companies", str(tasks)])
    said = capsys.readouterr()
    assert "only an open company" in said.err and said.out == ""


def test_a_name_the_open_key_does_not_give_the_company_is_refused(tasks, job, drawn, monkeypatch, capsys):  # noqa: F811
    """The records are found by the name, so an open company's truth must not open another folder."""
    monkeypatch.setattr(task_compare, "program", lambda task: pytest.fail("read"))
    one, other = sorted(job.iterdir())[:2]
    path = one / "verifier" / "case.json"
    case = json.loads(path.read_text())
    case["episode"]["id"] = other.name
    write_json(path, case)
    shutil.rmtree(other)
    with pytest.raises(SystemExit):
        task_compare.main([str(job), "--companies", str(tasks)])
    assert f"{other.name} is not the name the open key gives" in capsys.readouterr().err


@pytest.mark.parametrize(("part", "value"), [("release", {}), ("engine", {"commit": "another"}), ("pace", [2, 3])])
def test_a_job_of_two_runs_is_refused(job, part, value):
    path = min(job.iterdir()) / "verifier" / "case.json"
    case = json.loads(path.read_text())
    case["truth"][part] = value
    write_json(path, case)
    with pytest.raises(ValueError, match="the job mixes"):
        task_compare.met(job)


def test_a_company_watched_twice_or_not_at_hand_is_refused(tasks, job, drawn, tmp_path, capsys):  # noqa: F811
    with pytest.raises(SystemExit):
        task_compare.main([str(job), "--companies", str(tmp_path)])
    assert "does not hold company-" in capsys.readouterr().err
    shutil.copytree(min(job.iterdir()), job / "again")
    with pytest.raises(SystemExit):
        task_compare.main([str(job), "--companies", str(tasks)])
    assert "watched twice" in capsys.readouterr().err


def test_the_two_versions_of_a_company_keep_their_own_answers():
    @dataclass(frozen=True)
    class Case:
        family: str
        said: object = None
        twin: object = None

    planted, quiet = task_compare.rival([Case("one")], [Case("one")], {("one", "planted"): "struck", ("one", "twin"): "calm"})
    assert planted[0].said == "struck" and quiet[0].said == "calm"


def test_without_a_job_only_the_program_is_shown(tasks, drawn, monkeypatch, capsys):  # noqa: F811
    task_compare.main(["--alarmed", "0", "--companies", str(tasks)])
    printed = capsys.readouterr().out
    assert "your agent" not in printed and "change-posterior" in printed
    monkeypatch.setattr(task_compare, "program", lambda task: pytest.fail("read"))      # refused before the records are
    with pytest.raises(SystemExit):
        task_compare.main(["--alarmed", "999", "--companies", str(tasks)])
    with pytest.raises(SystemExit):
        task_compare.main(["--companies", str(tasks)])
