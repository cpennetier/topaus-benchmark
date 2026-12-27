import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from fake import FakeCompanies

from topaus_bench import mcp
from topaus_bench.claude import arguments, Caps, environment, Failed, init_problems, instructions, investigate, Model, Refused
from topaus_bench.env import Budget, ASKS, Episode

ROOT = Path(__file__).parents[1]
STUB = Model("stub", "stub-1", "low", "graded", (sys.executable, str(ROOT / "tests" / "stub_claude.py")))
SHARES = {"delivery-shock": 1.0}


def play(monkeypatch, how, caps=Caps(), model=STUB, budget=Budget()):
    monkeypatch.setenv("TERM", how)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "never")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "never")
    source, events = FakeCompanies(), []
    e = Episode("company-1", (10, 20), lambda d: source.record("x", 1, d, None, "twin"), ("delivery-shock",), listen=events.append, budget=budget)
    return e, events, investigate(e, SHARES, model=model, caps=caps)


def test_a_whole_episode_through_the_protocol(monkeypatch):
    e, events, session = play(monkeypatch, "plain")
    assert [(r.visit, r.probability, r.alarm) for r in e.reports] == [(10, pytest.approx(0.2), False), (20, pytest.approx(0.2), False)]
    assert session["ended"] == "finished" and session["days_unwatched"] == 0
    times = [t["at"] for t in session["turns"]]
    assert times == sorted(times) and 0 <= times[0] <= times[-1] <= session["seconds"]
    visits = [t["visit"] for t in session["turns"]]
    assert visits == sorted(visits) and set(visits) == set(e.visits)
    assert session["told_to_continue"] == 0 and len(session["turns"]) == 10
    # A refused report changes nothing, so only what was accepted is in the log.
    assert [ev["action"]["type"] for ev in events] == ["arrive", "query", "note", "report"] * 2


def test_the_last_answer_of_an_unfinished_episode_stands_and_it_says_so(monkeypatch):
    e, _, session = play(monkeypatch, "lazy")
    assert session["ended"] == "stopped" and session["days_unwatched"] == 10 and session["told_to_continue"] == 3
    assert session["usage"] == {"input_tokens": 10, "output_tokens": 6, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
    assert [(r.visit, r.probability) for r in e.reports] == [(10, pytest.approx(0.2))]


def test_a_model_that_pauses_is_told_to_go_on(monkeypatch):
    _, _, session = play(monkeypatch, "pausing")
    assert (session["ended"], session["told_to_continue"], session["days_unwatched"]) == ("finished", 1, 0)


@pytest.mark.parametrize("how,caps,why", [("plain", Caps(tokens=150), "tokens"), ("asleep", Caps(seconds=2), "time")])
def test_caps_end_the_episode(monkeypatch, how, caps, why):
    e, _, session = play(monkeypatch, how, caps)
    assert session["ended"] == why and [r.visit for r in e.reports] == {"time": []}.get(why, [r.visit for r in e.reports]) and session["days_unwatched"] == 20 - (e.reports[-1].visit if e.reports else 10)


def test_the_last_action_ends_the_watch(monkeypatch):
    # Seven calls: a query, a note, a refused report, a report and a step on the first day; a query and a note on the second.
    e, events, session = play(monkeypatch, "plain", budget=Budget(actions=7))
    assert session["ended"] == "actions" and session["days_unwatched"] == 10 and [r.visit for r in e.reports] == [10]
    assert events[-1]["action"] == {"type": "abandon"} and events[-1]["observation"]["reason"] == "actions"


def test_what_is_left_is_told_and_a_refused_call_counts():
    source = FakeCompanies()
    e = Episode("c", (10, 20), lambda d: source.record("x", 1, d, None, "twin"), ("delivery-shock",), budget=Budget(actions=4))
    e.reset()
    over = []
    tools = mcp.Tools(e, lambda: over.append(True))

    def call(name, **given):
        said = tools.answer({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": given}})["result"]
        return said["content"][0]["text"], said["isError"]
    assert call("advance", days=1)[1] is True and call("report", probability=0.1, alarm=False)[1] is False
    assert call("advance", days=5)[0].endswith("[1 actions left for the whole watch]") and call("note", text="x")[1] is False and not over
    assert "No action is left" in call("note", text="y")[0] and over and e.notebook == "x"


def test_a_failure_of_the_process_is_not_an_answer(monkeypatch):
    with pytest.raises(Failed, match="usage limit"):
        play(monkeypatch, "broken")


def test_a_small_model_that_would_ring_calls_a_larger_one_and_that_report_counts(monkeypatch):
    pair = replace(STUB, name="pair", calls=replace(STUB, name="larger", model="stub-2"))
    e, events, session = play(monkeypatch, "calls", model=pair)
    # The small one is certain on both days; the larger one is not, and it is the larger one's report that is kept.
    assert [(r.visit, r.probability, r.alarm) for r in e.reports] == [(10, pytest.approx(0.2), False), (20, pytest.approx(0.2), False)]
    assert [c["day"] for c in session["calls"]] == [10, 20] and {c["model"] for c in session["calls"]} == {"stub-2"}
    assert session["answered_by"] == ["stub-1", "stub-2"] and session["ended"] == "finished"
    assert session["usage"]["output_tokens"] == session["usage_alone"]["output_tokens"] + sum(c["usage"]["output_tokens"] for c in session["calls"])
    # It was called with the notebook as it stood, looked for itself, and left no trace in the watch but its report.
    assert [ev["action"]["type"] for ev in session["calls"][1]["events"]] == ["arrive", "query", "note", "report"]
    assert [ev["action"]["type"] for ev in events] == ["arrive", "query", "note", "report"] * 2


def test_a_small_model_that_sees_nothing_calls_nobody(monkeypatch):
    _, _, session = play(monkeypatch, "plain", model=replace(STUB, calls=replace(STUB, model="stub-2")))
    assert session["calls"] == [] and session["answered_by"] == ["stub-1"] and session["usage"] == session["usage_alone"]


def test_a_larger_model_that_fails_leaves_no_answer(monkeypatch):
    broken = replace(STUB, model="stub-2", command=("false",))
    with pytest.raises(Failed, match="called model"):
        play(monkeypatch, "calls", model=replace(STUB, calls=broken))


def test_an_extra_tool_or_a_shared_plan_is_refused(monkeypatch):
    with pytest.raises(Refused, match="Bash"):
        play(monkeypatch, "extra")
    with pytest.raises(Refused, match="personal"):
        play(monkeypatch, "team")


def test_the_environment_passes_no_key():
    env = environment({"HOME": "/h", "ANTHROPIC_API_KEY": "k", "ANTHROPIC_BASE_URL": "u", "AWS_PROFILE": "p", "CLAUDE_CODE_SESSION_ID": "s"})
    assert env["HOME"] == "/h" and not {"ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "AWS_PROFILE", "CLAUDE_CODE_SESSION_ID"} & env.keys()


def test_the_command_line_removes_everything_else():
    args = arguments(STUB, Path("/c"))
    # The words are the first message, as for any maker's command line, so its own system prompt stays.
    assert "--system-prompt" not in args and args[args.index("--tools") + 1] == "" and args[args.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in args and json.loads(args[args.index("--settings") + 1])["disableAllHooks"] is True


def test_the_first_event_must_match():
    good = {"type": "system", "subtype": "init", "tools": [f"mcp__company__{name}" for name in mcp.TOOLS],
            "mcp_servers": [{"name": "company", "status": "connected"}], "model": "stub-1"}
    assert init_problems(good, "stub-1") == []
    own = {"name": "cc-plugin-verbs", "path": "builtin", "source": "cc-plugin-verbs@builtin"}
    assert init_problems({**good, "plugins": [own]}, "stub-1") == []
    for bad in ({"plugins": [{"name": "x", "path": "/x", "source": "x@y"}]}, {"plugins": [own, {**own, "path": "/elsewhere"}]}, {"skills": ["x"]}, {"apiKeySource": "ANTHROPIC_API_KEY"}, {"model": "other"}, {"tools": []},
                {"mcp_servers": [{"name": "company", "status": "failed"}]}, {"type": "assistant"}, {"memory_paths": {"auto": "/x"}}):
        assert init_problems({**good, **bad}, "stub-1"), bad


@pytest.mark.parametrize("ask,word", [("graded", "`chances`"), ("which", "or `none`"), ("whether", "`yes`")])
def test_the_words_name_the_releases_problems_and_no_other(ask, word):
    one = instructions(ask, {"delivery-shock": 1.0}, range(90, 721))
    assert "One kind of change is possible:\n\n- `delivery-shock`: from some day" in one and "service-shock" not in one and "unit-under-load" not in one
    two = instructions(ask, {"delivery-shock": 0.6, "service-shock": 0.4}, range(90, 721))
    assert "- `delivery-shock` (about 60% of the changes): " in two and "- `service-shock` (about 40% of the changes): " in two
    # The watch, the pace and its cost are said, and never the days between which a change may start.
    assert all("from day 90 to day 720" in t and "from 1 to 90" in t and "600 actions" in t and "stands on every day until" in t for t in (one, two))
    # What the protocol tells anybody, the words tell too: how large, how long, how many and between which days.
    assert all("at least one and a half times" in t and "half a year" in t and "between day 120 and day 450" in t for t in (one, two))
    assert all("{" not in t and "---" not in t and word in t for t in (one, two))


def test_the_investigators_differ_only_in_how_they_are_asked():
    named = [Model.named(n) for n, given in json.loads((ROOT / "data" / "investigators.json").read_text()).items() if not {"program", "arm"} & given.keys()]
    opus = [m for m in named if m.name.startswith("opus")]
    assert [m.ask for m in opus] == list(ASKS) and len({(m.model, m.effort) for m in opus}) == 1
    # The other models are asked in the primary way, with the same effort: only who answers differs.
    pair = next(m for m in named if m.calls)
    assert replace(pair, name="haiku-graded", calls=None) == Model.named("haiku-graded") and pair.calls == Model.named("opus-graded")
    others = [m for m in named if m not in opus and m is not pair]
    assert {(m.ask, m.effort) for m in others} == {("graded", opus[0].effort)} and len({m.model for m in (opus[0], *others)}) == 1 + len(others) == 4


def test_the_report_tool_asks_in_its_own_way_and_offers_the_releases_problems():
    two = ("delivery-shock", "service-shock")

    def report(ask):
        offered = {t["name"]: t for t in mcp.Tools(Episode("c", (1,), lambda d: None, two, ask)).answer({"id": 1, "method": "tools/list"})["result"]["tools"]}
        assert tuple(offered) == mcp.TOOLS
        return offered["report"]["inputSchema"]
    assert list(report("graded")["properties"]["chances"]["properties"]) == ["none", *two] and report("graded")["required"] == ["chances", "alarm"]
    assert report("which")["properties"]["answer"]["enum"] == ["none", *two] and report("whether")["properties"]["answer"]["enum"] == ["yes", "no"]
    assert not {"alarm", "chances"} & set(report("which")["properties"])


def test_a_second_run_is_the_same_model_under_its_own_name():
    first, second = Model.named("opus-graded"), Model.named("opus-graded~2")
    assert second.name == "opus-graded~2" and (second.model, second.effort, second.ask) == (first.model, first.effort, first.ask)


def test_the_arrival_shows_tables_codes_and_notebook():
    source = FakeCompanies()
    e = Episode("c", (10,), lambda d: source.record("x", 1, d, None, "twin"), ())
    text = mcp.arrival(e.reset()[0])
    assert "Today is day 10. The records run from day 0 to day 9." in text and "codes of kind:" in text and "(empty)" in text
    # On later days the tables are not described again.
    later = mcp.again(e.reset()[0])
    assert "Rows by table: activity 40, " in later and "codes of" not in later and len(later) < len(text) / 5


def test_unknown_methods_and_notifications():
    tools = mcp.Tools(Episode("c", (1,), lambda d: None, ()))
    assert tools.answer({"method": "notifications/initialized"}) is None
    assert tools.answer({"id": 1, "method": "x"})["error"]["code"] == -32601
    assert tools.answer({"id": 1, "method": "tools/call", "params": {"name": "act"}})["result"]["isError"] is True
