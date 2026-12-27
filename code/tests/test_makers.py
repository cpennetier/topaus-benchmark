import json
import signal
import sys
from pathlib import Path

import pytest
from fake import FakeCompanies

from topaus_bench import claude, makers, mcp
from topaus_bench.claude import Caps, Failed, Refused
from topaus_bench.env import Budget, Episode
from topaus_bench.makers import investigate, Maker, sent_problems

TESTS = Path(__file__).parent
SHARES = {"delivery-shock": 1.0}
CODEX = Maker("stub", "codex", "stub-1", "high", "graded", (sys.executable, str(TESTS / "stub_codex.py")))
AGY = Maker("stub", "antigravity", "stub-1", "high", "graded", (sys.executable, str(TESTS / "stub_agy.py")))
SHAPE = {"investigator", "model", "effort", "ask", "caps", "ended", "days_unwatched", "answered_by", "seconds", "usage", "compactions", "told_to_continue", "turns"}
boxed = pytest.mark.skipif(sys.platform != "darwin", reason="the sandbox is macOS's")


@pytest.fixture(autouse=True)
def limit():
    """No test here may outlast half a minute, whatever a program does."""
    def late(*_):
        raise TimeoutError("a test of a program hangs")
    before = signal.signal(signal.SIGALRM, late)
    signal.alarm(30)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


def play(monkeypatch, maker, how, caps=Caps(seconds=15), budget=Budget()):
    monkeypatch.setenv("TERM", how)
    monkeypatch.setenv("OPENAI_API_KEY", "never")
    monkeypatch.setenv("GEMINI_API_KEY", "never")
    source = FakeCompanies()
    e = Episode("company-1", (10, 20), lambda d: source.record("x", 1, d, None, "twin"), ("delivery-shock",), budget=budget)
    return e, investigate(e, SHARES, maker=maker, caps=caps)


@boxed
@pytest.mark.parametrize("maker,turns", [(CODEX, 9), (AGY, 7)])
def test_a_whole_episode_has_the_shape_of_a_claude_episode(monkeypatch, maker, turns):
    e, session = play(monkeypatch, maker, "plain")
    assert [(r.visit, r.probability, r.alarm) for r in e.reports] == [(10, pytest.approx(0.2), False), (20, pytest.approx(0.2), False)]
    assert (session["ended"], session["days_unwatched"], session["told_to_continue"], len(session["turns"])) == ("finished", 0, 0, turns)
    assert session["turns"][0]["calls"] == [{"name": "query", "input": {"sql": "SELECT count(*) FROM headcount"}}]
    assert session["turns"][0]["usage"] == {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 50, "output_tokens": 10}
    assert session["turns"][-1]["text"] == "done" and session["meter"]["before"] and session["meter"]["after"]
    visits = [t["visit"] for t in session["turns"]]
    assert visits == sorted(visits) and set(visits) == set(e.visits)
    assert SHAPE <= session.keys() and json.dumps(session)


@boxed
def test_a_program_in_its_sandbox_reads_no_file_and_starts_no_other(monkeypatch, tmp_path):
    home = tmp_path / ".codex"
    (home / "sessions").mkdir(parents=True)
    (home / "AGENTS.md").write_text("mine")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert play(monkeypatch, CODEX, "peeking")[1]["ended"] == "finished"


@boxed
@pytest.mark.parametrize("maker,how,why", [
    (CODEX, "extra", "apply_patch"), (CODEX, "instructed", "words"), (CODEX, "shell", "commandExecution"), (CODEX, "key", "apiKey"), (CODEX, "spent", "92%"),
    (AGY, "extra", "run_command"), (AGY, "leaking", "planted file"), (AGY, "instructed", "words"), (AGY, "shell", "run_command"), (AGY, "other", "it runs other"), (AGY, "low", "92%")])
def test_anything_beyond_the_four_tools_or_the_plan_is_refused(monkeypatch, maker, how, why):
    with pytest.raises(Refused, match=why):
        play(monkeypatch, maker, how)


@boxed
@pytest.mark.parametrize("maker,how,why", [(CODEX, "broken", "usage limit"), (AGY, "broken", "quota"), (AGY, "spent", "allowance")])
def test_a_failure_of_the_program_is_not_an_answer(monkeypatch, maker, how, why):
    with pytest.raises(Failed, match=why):
        play(monkeypatch, maker, how)


@boxed
def test_a_model_that_stops_is_told_to_go_on(monkeypatch):
    e, session = play(monkeypatch, CODEX, "lazy")
    assert (session["ended"], session["days_unwatched"], session["told_to_continue"]) == ("stopped", 10, 3)
    assert [(r.visit, r.probability) for r in e.reports] == [(10, pytest.approx(0.2))]
    _, session = play(monkeypatch, AGY, "pausing")
    assert (session["ended"], session["told_to_continue"]) == ("finished", 1)


@boxed
@pytest.mark.parametrize("caps,why", [(Caps(tokens=150, seconds=15), "tokens")])
def test_caps_end_the_episode(monkeypatch, caps, why):
    for maker in (CODEX, AGY):
        e, session = play(monkeypatch, maker, "plain", caps)
        assert session["ended"] == why and session["days_unwatched"] == 20 - (e.reports[-1].visit if e.reports else 10)


@boxed
@pytest.mark.parametrize("maker,one_day", [(CODEX, 4), (AGY, 3)])
def test_every_action_of_the_cap_is_the_models_own(monkeypatch, maker, one_day):
    # Just enough for the stand-in's first day, whose last action is to advance: what is checked before must take none of it.
    e, session = play(monkeypatch, maker, "plain", budget=Budget(actions=one_day))
    assert (session["ended"], session["days_unwatched"]) == ("actions", 10)
    assert [r.visit for r in e.reports] == [10] and e.today == 20


@boxed
def test_a_program_that_never_answers_is_ended(monkeypatch):
    monkeypatch.setattr(makers, "ANSWERS", 2)
    with pytest.raises(Failed, match="no answer"):
        play(monkeypatch, CODEX, "deaf")
    for maker in (CODEX, AGY):
        assert play(monkeypatch, maker, "asleep", Caps(seconds=2))[1]["ended"] == "time"


def test_a_recorded_request_must_hold_the_four_tools_and_the_words():
    def request(names, *said):
        return {"input": [{"type": "additional_tools", "tools": [{"type": "namespace", "name": "functions", "tools": [{"name": n} for n in names]}]},
                          *({"role": role, "content": [{"text": text}]} for role, text in said)]}
    own, words = ("developer", "own"), ("user", "words")
    assert sent_problems([request(mcp.TOOLS, own, words)], "own", "words") == []
    for bad in (request([*mcp.TOOLS, "exec"], own, words), request(mcp.TOOLS[:3], own, words), request(mcp.TOOLS, own, ("user", "x"), words), request(mcp.TOOLS, words)):
        assert sent_problems([bad], "own", "words"), bad
    assert sent_problems([], "own", "words")


@boxed
def test_it_leaves_no_project_of_its_folders_and_touches_no_other(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    projects = tmp_path / ".gemini" / "config" / "projects"
    projects.mkdir(parents=True)
    (projects / "mine.json").write_text('{"folderUri": "file:///private/tmp/tb-mine/empty"}')
    assert play(monkeypatch, AGY, "plain")[1]["ended"] == "finished"
    assert [p.name for p in projects.iterdir()] == ["mine.json"]


def test_every_investigator_has_its_driver_and_claude_keeps_its_own():
    listed = json.loads((claude.ROOT / "data" / "investigators.json").read_text())
    for name, given in listed.items():
        driver = makers.named(f"{name}~2")
        if "program" in given:
            assert driver.keywords["maker"].name == f"{name}~2" and given["program"] in makers.PROGRAMS and given["ask"] == "graded"
        else:
            assert driver.func is claude.investigate and driver.keywords["model"] == claude.Model.named(f"{name}~2")
