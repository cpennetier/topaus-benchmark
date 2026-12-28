"""The story page: no number is typed, nothing is asked of the network, and each section's case follows its rule."""
import ast
import json
import re
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import pytest
from test_replay import as_read, build, quiet, recording, run, shock  # noqa: F401  (fixtures)

from topaus_bench import replay, results, story
from topaus_bench.env import NONE

SITE = replay.SITE
SVG = "http://www.w3.org/2000/svg"


# ── No number is typed ──


def typed(source: str) -> list[str]:
    """The digits a module would put on the page by itself: in its words, and in its code outside its named constants."""
    tree = ast.parse(source)
    constants = {id(n) for a in tree.body if isinstance(a, ast.Assign | ast.AnnAssign) and all(
        isinstance(t, ast.Name) and t.id.isupper() for t in (a.targets if isinstance(a, ast.Assign) else [a.target])) for n in ast.walk(a)}
    skipped = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FormattedValue) and f.format_spec for n in ast.walk(f.format_spec)}
    skipped |= {id(d.body[0].value) for d in ast.walk(tree) if isinstance(d, ast.Module | ast.FunctionDef) and d.body
                and isinstance(d.body[0], ast.Expr) and isinstance(d.body[0].value, ast.Constant)}
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in skipped or isinstance(node.value, bool):
            continue
        if isinstance(node.value, str) and re.search(r"\d", node.value):
            found.append(node.value)
        if isinstance(node.value, int | float) and id(node) not in constants and node.value not in (0, 1, 2):
            found.append(repr(node.value))
    return found


def test_the_story_types_no_number():
    assert typed((Path(story.__file__)).read_text(encoding="utf-8")) == []


def test_a_typed_number_is_caught():
    assert typed('def f(day):\n    return f"Within 30 days of day {day:.0%}."\n') == ["Within 30 days of day "]
    assert typed("LIMIT = 30\n\ndef f(x):\n    return x > 45\n") == ["45"]


class Words(HTMLParser):
    """The text a visitor reads in a page, without its drawings."""

    def __init__(self):
        super().__init__()
        self.words, self.inside = [], 0

    def handle_starttag(self, tag, attributes):
        self.inside += tag in ("svg", "script", "style")

    def handle_endtag(self, tag):
        self.inside -= tag in ("svg", "script", "style")

    def handle_data(self, data):
        if not self.inside:
            self.words.append(data)


def test_the_page_types_no_number():
    page = Words()
    page.feed((SITE / "index.html").read_text(encoding="utf-8"))
    assert not re.search(r"\d", "".join(page.words))


def sentences(script: str) -> list[str]:
    """What a script would say by itself: a quoted text that holds a digit among words."""
    quoted = re.findall(r"'([^'\n]*)'|`([^`]*)`", re.sub(r"(^|\s)//\s.*$", "", script, flags=re.MULTILINE))
    return [text for pair in quoted for text in pair if re.search(r"\d", re.sub(r"\$\{[^}]*\}", "", text)) and re.search(r"[A-Za-z]{2,} [A-Za-z0-9]", text)]


def test_the_script_says_nothing_of_its_own():
    assert sentences((SITE / "site.js").read_text(encoding="utf-8")) == []
    assert sentences("draw(svg, 'text', {}, `In time within 30 days`);") == ["In time within 30 days"]


def test_a_number_on_the_page_moves_with_the_run(run, shock):
    r = as_read(replay.record(run[0], shock, "model"))
    before = replay.view(r, "planted")
    assert before["leaning"][0] == "Day 90: 80% that nothing has changed, 10% on building work failing."
    r["companies"]["planted"]["reports"][0]["chances"] = {NONE: 0.55, "delivery-shock": 0.31, "unit-under-load": 0.14}
    after = replay.view(r, "planted")
    assert after["leaning"][0] == "Day 90: 55% that nothing has changed, 31% on building work failing."
    assert after["belief"]["chances"][0] == [0.55, 0.31, 0.14] and after["leaning"][1:] == before["leaning"][1:]
    # The clock holds where the belief moved by more than a tenth: here the second answer now differs from the first.
    assert before["beats"] == [270, 360] and after["beats"] == [180, 270, 360]


# ── Nothing is asked of the network ──


def test_the_built_page_reaches_nothing_outside_its_folder(run, shock, tmp_path):
    build(run, [shock], ["model", "team-detector"], tmp_path)
    out = tmp_path / "out"
    page = (out / "index.html").read_text(encoding="utf-8")
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)[1]
    assert "default-src 'none'" in policy and "connect-src 'self'" in policy and "script-src 'self'" in policy and "unsafe" not in policy and "http" not in policy
    for path in out.rglob("*"):
        if path.suffix not in (".html", ".js", ".css", ".json") or "vendor" in path.parts:
            continue
        text = path.read_text(encoding="utf-8").replace(SVG, "")
        assert not re.search(r"https?:|//[a-z0-9-]+\.[a-z]", text, re.IGNORECASE), path
    assert all(not a.startswith(("/", "data:text")) for a in re.findall(r'(?:src|href)="([^"]*)"', page) if a != "data:,")
    script = (out / "site.js").read_text(encoding="utf-8")
    # One fetch, of a file of its own folder, wherever the page is served from: the address is read from the script's own.
    assert re.findall(r"fetch\(([^;]*)\)\.then", script) == ["new URL(`data/${path}`, import.meta.url)"]
    assert not re.search(r"localStorage|sessionStorage|cookie|sendBeacon|XMLHttpRequest|WebSocket|import\(", script)
    for sheet in out.rglob("*.css"):
        assert all(not u.strip("'\"").startswith(("/", "http", "data:")) for u in re.findall(r"url\(([^)]*)\)", sheet.read_text(encoding="utf-8"))), sheet


# ── What was said, day by day ──


def test_belief_is_the_chances_as_they_were_given(run, shock):
    r = replay.record(run[0], shock, "model")
    told = story.belief(r["companies"]["planted"])
    assert told["answers"] == [NONE, "delivery-shock", "unit-under-load"] and told["days"] == [90, 180, 270, 360]
    assert told["chances"] == [[0.8, 0.1, 0.1], [0.8, 0.1, 0.1], [0.1, 0.7, 0.2], [0.8, 0.1, 0.1]]
    program = replay.record(run[0], shock, "team-detector")["companies"]["planted"]
    said = results.Split(run[0]).says("team-detector", shock, "planted")
    assert story.belief(program) is None
    assert story.score(program)["days"] == said.days.tolist() and story.score(program)["values"] == pytest.approx(said.level.tolist(), abs=1e-4)


def test_the_page_stops_before_the_first_alarm_or_where_it_doubted_most(run, shock):
    company = as_read(replay.record(run[0], shock, "model"))["companies"]["planted"]
    assert company["alarms"] == [270] and story.pause(company) == 180
    company["alarms"] = []
    assert story.pause(company) == 270
    company["alarms"] = [90]
    assert story.pause(company) == 90


def test_what_is_seen_first_tells_nothing_of_the_truth(run, shock, quiet):
    for family, side in ((shock, "planted"), (quiet, "twin")):
        v = replay.view(replay.record(run[0], family, "model"), side)
        assert [o["key"] for o in v["ask"]["options"]] == [NONE, "delivery-shock", "unit-under-load"]
        assert [line["name"] for line in v["lines"]] == list(story.LINES.values())
        assert all(len(line["values"]) == v["days"] - v["first"] + 1 for line in v["lines"])
        assert not {"answer", "gold", "yours", "pair", "window"} & set(v)
    one, other = (replay.view(replay.record(run[0], f, "model"), s) for f, s in ((shock, "planted"), (quiet, "twin")))
    assert one["ask"]["options"] == other["ask"]["options"] and one["labels"] == other["labels"] and one["titles"].keys() == other["titles"].keys()


@pytest.mark.parametrize(("pick", "day", "words"), [
    (NONE, 100, "You were right, that day: nothing had begun. It began 20 days later."),
    (NONE, 150, "The problem had begun 30 days before. The yardstick program, told in advance what to look for, saw it only from day 180. "
                "Saying nothing before the yardstick sees a problem is not counted against you."),
    (NONE, 180, "The problem had begun 60 days before. Day 180 was the first day the yardstick program, told in advance what to look for, saw it. "
                "Not calling yet was fair: the benchmark gives 30 days from that day."),
    (NONE, 200, "The problem had begun 80 days before. The yardstick program, told in advance what to look for, had seen it for 20 days: "
                "the benchmark’s 30 days were still running, and not calling was not yet a miss."),
    (NONE, 211, "You missed it: the yardstick program, told in advance what to look for, had seen it for 31 days, more than the 30 days the benchmark gives."),
    ("a", 100, "A false alarm: you called before anything had changed. The benchmark calls that luck, and does not pay for it."),
    ("b", 150, "A change had begun, but not that one. It was building work failing."),
    ("a", 150, "You named it on day 150, 60 days before the model."),
    ("a", 211, "You named it on day 211, one day after the model."),
])
def test_the_visitors_call_is_judged_as_an_investigators(pick, day, words):
    pick = {"a": "delivery-shock", "b": "service-shock"}.get(pick, pick)
    assert story.yours(pick, day, "delivery-shock", 120, 180, 210, "the model") == words


def test_a_call_on_a_quiet_company():
    assert story.yours(NONE, 100, None, None, None, None, "the model") == "You were right: nothing was changed in this company."
    assert story.yours("delivery-shock", 100, None, None, None, None, "the model").startswith("A false alarm: nothing was changed")


def test_the_reveal_holds_the_answer_the_window_and_the_pair(run, shock, quiet):
    r = replay.record(run[0], shock, "model")
    t = replay.truth(r, "planted")
    times = r["truth"]["times"]
    assert t["answer"] == "delivery-shock" and t["gold"] == r["truth"]["outcome"]["identified"]
    assert t["window"] == (None if times["readable"] is None else {"from": times["readable"], "to": t["window"]["to"]})
    assert t["pair"]["start"] == times["start"] and [line["name"] for line in t["pair"]["lines"]] == [story.LINES[n] for n in story.PAIR]
    assert set(t["yours"]) == {NONE, "delivery-shock", "unit-under-load"}
    calm = replay.truth(replay.record(run[0], quiet, "model"), "twin")
    assert calm["answer"] == NONE and calm["pair"] is None and calm["gold"] is None


# ── Each section's case, by its rule ──


def made(family, chances, problem="a", start=100, identified=None, alarms=(), by="model", side="planted", days=(90, 180, 270, 360)):
    """A recording with only what the rules read."""
    reports = [{"visit": day, "chances": c and dict(zip((NONE, "a", "b"), c, strict=True)), "probability": 0.5} for day, c in zip(days, chances, strict=True)]
    company = {"id": f"company-{family}", "by": by, "reports": reports, "alarms": list(alarms), "level": 0.9}
    other = {"id": f"other-{family}", "by": by if by != "model" else "team-detector", "reports": [], "alarms": [], "level": 0.9}
    return {"family": {"id": family}, "investigator": {"name": by}, "release": {"horizon": 360},
            "companies": {side: company, "twin" if side == "planted" else "planted": other},
            "truth": {"plant": {"problem": problem}, "times": {"start": start}, "outcome": {"identified": identified}}}


@pytest.fixture(autouse=True)
def short(monkeypatch):
    monkeypatch.setitem(story.SHORT, "a", "problem a")
    monkeypatch.setitem(story.SHORT, "b", "problem b")
    monkeypatch.setitem(story.SHORT, "c", "problem c")
    monkeypatch.setitem(story.SHOWS_IN, "a", ("the records of a", (("contracts", 0),)))
    monkeypatch.setitem(story.SHOWS_IN, "b", ("the records of b", (("contracts", 3),)))


# ── The scene: the company a visitor plays ──


def panel(calls, quiet=("q1", "q2", "q3"), unreadable=("b",)):
    """A scored run of three models and their rival, with only what the scene's rule and the readers' figure read.
    `calls` gives, for each company with a problem, each model's first call as (day, name, in time)."""
    def model(n, rang):
        found = [{"family": f, "alarm": c[n][0], "first": c[n][1], "timely": c[n][2]} for f, c in calls.items()]
        # What each company cost: more for each later model, and far more on the company whose problem the records never showed, which is not counted.
        spent = lambda f: {"tokens_in": (n + 1) * (9_000_000 if f in unreadable else 1_000_000), "tokens_out": (n + 1) * 100_000, "looks": 10 * (n + 1), "minutes": 2.4 * (n + 1)}  # noqa: E731
        met = [{"family": f, "side": "planted", **spent(f)} for f in calls] + [{"family": q, "side": "twin", **spent(q)} for q in quiet]
        return {"kind": "model", "reading": "as_declared", "cost": {"companies": met}, "as_declared": {"families": found, "false_alarms": {"count": len(rang), "of": len(quiet)}},
                "wrong_alarms": {"alarms": [{"family": q, "side": "twin"} for q in rang]}}

    # The program read every company under the name of the family it was drawn in: a quiet company has another name there.
    program = {"kind": "program", "reading": "at_budget", "at_budget": {"families": [{"family": f, "timely": f == "c"} for f in calls], "false_alarms": {"count": 2, "of": 9}},
               "wrong_alarms": {"alarms": [{"family": "drawn-q2", "side": "twin"}, {"family": "elsewhere", "side": "twin"}]}, "cost": None}
    pair = {**model(0, []), "cost": {"companies": [{"family": "a", "side": "planted"}]}}
    return {"investigators": {"m1": model(0, ["q1"]), "m2": model(1, ["q1", "q3"]), "m3": model(2, []), "m1~2": model(0, []), "m1-calls-m2": pair, "reader": program},
            "frozen": {"rival": "reader"}, "price_of_time": [{"investigator": "reader", "looks": 631}, {"investigator": "m1", "looks": 10}], "times": {f: {"readable": None if f in unreadable else 200} for f in calls},
            "families": [*({"family": f, "company": f"co-{f}"} for f in (*calls, *quiet)), {"family": "drawn-q2", "company": "co-q2"}, {"family": "elsewhere", "company": "co-z"}]}


CALLS = {
    "a": [(200, "x", True), (300, "y", False), (None, None, False)],      # two names, a hundred days apart
    "b": [(200, "x", True), (204, "x", True), (206, "x", True)],          # the same morning, the same name
    "c": [(207, "x", True), (200, "y", False), (240, "x", False)],        # seven days apart, two names: the first that qualifies
    "d": [(200, "x", False), (208, "y", False), (201, "y", True)],        # one day apart, two names
}


def test_the_company_a_visitor_plays_follows_the_registered_rule():
    found = story.chosen(panel(CALLS))
    assert found["family"] == "c"
    assert found["words"] == ("The company you play was not picked by hand. Among the 4 companies with a problem that all 3 models read, taken in the alphabetical order of their "
                              "random names, it is the first on which two models first call management within 7 days of each other and name different problems. 2 of the 4 qualify.")
    # Eight days apart is not the same morning, and a second run of a model or a pair of models is not a model of the panel.
    late = {**CALLS, "c": [(208, "x", True), (200, "y", False), (240, "x", False)]}
    assert story.chosen(panel(late))["family"] == "d" and story.panel(panel(CALLS)) == ["m1", "m2", "m3"]
    assert story.chosen(panel({"b": CALLS["b"]})) is None


def test_record_takes_the_scenes_company_from_a_scored_run(tmp_path):
    (tmp_path / "results.json").write_text(json.dumps(panel(CALLS)))
    family, words = replay.scene(tmp_path)
    assert family == "c" and words.endswith("2 of the 4 qualify.")
    (tmp_path / "results.json").write_text(json.dumps(panel({"b": CALLS["b"]})))
    with pytest.raises(ValueError, match="no company of this run"):
        replay.scene(tmp_path)


def test_every_reader_is_counted_once_on_the_same_companies_joined_by_company():
    found = story.readers(panel(CALLS), {"m1": "model one", "m2": "model two", "m3": "model three", "reader": "the reader"}.__getitem__, "c")
    rows = {row["words"]: row for row in found["rows"]}
    # Three companies with a problem the records could show (b's never could), the same three quiet ones for everybody.
    assert [row["words"] for row in found["rows"]] == ["Model one", "Model three", "Model two", "The reader"]
    assert rows["Model one"]["struck"] == [1, 1, 0] and rows["Model two"]["struck"] == [0, 0, 0] and rows["The reader"]["struck"] == [0, 1, 0]
    assert rows["Model two"]["quiet"] == [1, 0, 1] and rows["Model two"]["rang"] == "Raised a false alarm in 2 of the 3 companies where nothing was wrong."
    # The program's list names the second quiet company by another family; joined by family it would have rung nowhere, and its other alarm is on a company no model met.
    assert rows["The reader"]["quiet"] == [0, 1, 0] and rows["The reader"]["named"] == "Named the problem in time in 1 of the 3 companies that had one."
    assert found["shown"] == 1
    assert found["title"] == ("4 readers, the same 6 companies. They named the problem in time in 0 to 2 of the 3 that had one, and raised a false alarm in 0 to 2 of the 3 that had none.")
    assert found["doubt"].startswith("Read it with care. 3 companies is few: one company more or fewer moves a row by 33 points.")
    assert all(len(row["struck"]) == 3 and len(row["quiet"]) == 3 for row in found["rows"])
    # How much each read of one company, at the middle of the same six companies; the program calls no model.
    assert rows["Model one"]["read"] == "For the middle company: 10 looks, 2 minutes and 1.1 million tokens." and rows["Model three"]["tokens"] == 3_300_000
    assert rows["The reader"]["read"] == "Reads a company on each of its 631 days. It is a program: it calls no AI model." and rows["The reader"]["tokens"] == 0
    # The middle company is said once, where its figures first appear, and what it is: half of the companies took more, half less.
    assert found["shows"].endswith("are those of the middle company: put the companies in order of that measure, and half of them took more, half took less.")
    # Nothing is said of money: tokens say who read more, and no word of the figure speaks of a price or a cost.
    assert found["reading"].startswith("Model three went through the most tokens for one company, and Model one named the most problems in time. 3 companies cannot separate the models.")
    said = [found[key] for key in ("title", "shows", "caption", "doubt", "reading", "status")] + [row[key] for row in found["rows"] for key in ("named", "rang", "read")]
    assert "$" not in " ".join(said) and "dollar" not in " ".join(said)
    assert not re.search(r"\b(price|cost)s?\b", " ".join(said), re.IGNORECASE)


def test_the_page_says_once_what_the_practice_runs_allowed_and_whom_it_stopped():
    names = {"m1": "model one", "m2": "model two", "m3": "model three", "reader": "the reader"}.__getitem__
    scored = panel(CALLS)
    for name, ended in (("m1", {"finished": 9}), ("m2", {"finished": 5, "turns": 4}), ("m3", {"finished": 9})):
        scored["investigators"][name]["cost"].update(ended=ended, episodes=9)
    limit = story.Budget().actions
    assert story.readers(scored, names, turns=150)["status"] == (
        "In practice a model was stopped after 150 turns, a turn being one message from the model. "
        f"4 of the 9 companies that Model two met were cut there, and are counted as they ended. On the closed companies the limit was another: {limit} uses of a tool (a question put to the records, a note, an answer). "
        "One turn can hold several, so the two limits are not the same measure. "
        "The result on the closed companies, higher on this page, is from other companies, which stay closed.")
    scored["investigators"]["m2"]["cost"]["ended"] = {"finished": 9}
    assert "No model was stopped there." in story.readers(scored, names, turns=150)["status"]
    # The program is explained in the words it is given, once, under the figure.
    assert "The reader is a short program with no AI model in it, the rival of the result above, at its usual setting. Each day it does this. " in story.readers(scored, names, does="Each day it does this.")["caption"]


def test_a_models_false_alarms_must_be_the_runs_own_count():
    scored = panel(CALLS)
    scored["investigators"]["m2"]["as_declared"]["false_alarms"]["count"] = 3
    with pytest.raises(ValueError, match="m2: 2 of 3 quiet companies joined, and the run counts 3 of 3"):
        story.readers(scored, str)


def adviser(name, said, identified=None, corrected=None, start=150, problem="a"):
    """A model's recording of the scene's company: each answer as (day, chance of nothing, what it names, the chance it gives it, whether it calls)."""
    reports = [{"visit": day, "what": what, "alarm": alarm, "evidence": [], "chances": {NONE: nothing, what: chance, "c": round(1 - nothing - chance, 2)}} for day, nothing, what, chance, alarm in said]
    company = {"id": "company-s", "by": name, "reports": reports, "alarms": [r["visit"] for r in reports if r["alarm"]],
               "events": [{"visit": r["visit"], "action": {"type": "report"}, "observation": {}} for r in reports]}
    lost = [0] * start + [100_000 * n for n in range(1, 360 - start + 1)]
    return {"family": {"id": "s"}, "scene": True, "chosen": "By rule.", "investigator": {"name": name}, "release": {"horizon": 360},
            "companies": {"planted": company, "twin": {"id": "other-s", "by": "team-detector"}},
            "truth": {"plant": {"problem": problem, "start": start, "duration": 150}, "times": {"start": start, "readable": 190}, "lost": lost,
                      "outcome": {"identified": identified, "corrected": corrected}}}


SCENE = [
    adviser("early", [(90, 0.9, "a", 0.05, False), (180, 0.3, "a", 0.6, True), (270, 0.1, "a", 0.8, True)], identified=180),
    adviser("wrong", [(90, 0.9, "b", 0.05, False), (120, 0.6, "b", 0.3, False), (150, 0.9, "b", 0.05, False), (183, 0.2, "b", 0.7, True), (200, 0.8, "b", 0.1, False),
                      (300, 0.1, "a", 0.8, True)], corrected=300),
    adviser("patient", [(90, 0.95, "a", 0.02, False), (185, 0.7, "b", 0.2, False), (215, 0.1, "a", 0.85, True)], identified=215),
]
WORDS = {"a": "the first thing going wrong", "b": "the second thing going wrong"}


def scene():
    return story.scene(SCENE, lambda investigator: f"model {investigator['name']}", WORDS)


def test_the_scene_stops_on_the_day_two_advisers_disagree_and_offers_what_they_say():
    seen = scene()["seen"]
    assert seen["stop"] == 183 and seen["question"] == "Day 183. Whom do you believe?"
    assert [a["by"] for a in seen["advisers"]] == ["early", "wrong", "patient"]
    assert seen["choices"] == [{"key": "a", "words": "Believe Model early: problem a."}, {"key": "b", "words": "Believe Model wrong: problem b."},
                               {"key": "wait", "words": "Wait, as Model patient does."}]
    # The title names the advisers whose call stands that day, and nobody else.
    assert seen["titles"] == [
        [90, "From day 90, Model early, Model wrong and Model patient read the same company’s records. Nobody has called management."],
        [180, "Day 180. Model early calls management."],
        [183, "Day 183. Model early and Model wrong call management, and they do not name the same problem."],
        [200, "Day 200. Model early calls management. Model wrong has taken its call back."],
        [215, "Day 215. Model early and Model patient call management, for the same problem. Model wrong has taken its call back."],
        [300, "Day 300. Model early, Model wrong and Model patient call management, for the same problem."]]
    assert seen["advisers"][1]["says"] == ["Nothing has changed, 90%.", "Nothing has changed, 60%. Its first suspect: problem b, 30%.", "Nothing has changed, 90%.",
                                           "Calls management: problem b, 70%.", "Has taken its call back. Nothing has changed, 80%. Its first suspect: problem b, 10%.",
                                           "Calls management: problem a, 80%."]


def test_what_is_seen_of_the_scene_reads_nothing_of_the_truth():
    other = deepcopy(SCENE)
    for r in other:
        r["truth"] = {"plant": {"problem": "b", "start": 100, "duration": 30}, "times": {"start": 100, "readable": None}, "lost": [7] * 360,
                      "outcome": {"identified": None, "corrected": None}}
    assert story.scene(other, lambda investigator: f"model {investigator['name']}", WORDS)["seen"] == scene()["seen"]


def test_the_opening_follows_the_adviser_who_waits_to_the_day_of_the_scene():
    watch = scene()["seen"]["watch"]
    assert watch["by"] == "patient" and [(s["from"], s["to"]) for s in watch["steps"]] == [(90, 183), (183, 183)]
    wobbling = deepcopy(SCENE)
    wobbling[2]["companies"]["planted"]["reports"][1:1] = [
        {"visit": day, "what": "b", "alarm": False, "chances": {NONE: nothing, "b": round(0.9 - nothing, 2), "c": 0.1}} for day, nothing in ((100, 0.9), (120, 0.6), (140, 0.85), (160, 0.8))]
    steps = story.scene(wobbling, lambda investigator: f"model {investigator['name']}", WORDS)["seen"]["watch"]["steps"]
    # One doubt taken back: the clock runs from the first day to the answer before the doubt, to the day it stood highest again, to the day of the scene.
    assert [(s["from"], s["to"]) for s in steps] == [(90, 100), (100, 140), (140, 183)]
    assert steps[0]["title"] == "For 10 days, nothing." and steps[0]["words"].endswith("Until day 100 its answer is no, at 90% or more.")
    assert steps[1]["words"] == "Day 120: 60% that nothing has changed, 30% on problem b. By day 140 it is back at 85%."
    assert steps[2]["words"].endswith("On day 183, Model early and Model wrong call management, and they do not name the same problem. You run this company. It is your decision.")


def test_each_choice_has_its_verdict_from_the_run():
    verdicts = scene()["revealed"]["verdicts"]
    assert verdicts["a"] == {"title": "You moved on day 183, on the right problem.",
                             "words": "From day 150 the company had a problem nobody announced: the first thing going wrong. The yardstick program, told in advance what to look for, saw it only from day 190. You were 7 days ahead of it. "
                                      "Model wrong called for another problem, took its call back on day 200 and named the right one on day 300. Model patient needed 32 days more to say the same. "
                                      "By day 183 the problem had cost $33,000 of revenue; left alone to day 360, $210,000."}
    # Each verdict says what happened and what it cost.
    assert all(re.search(r"\$[\d,]+", verdict["words"]) for verdict in verdicts.values())
    assert verdicts["b"] == {"title": "You went after the wrong problem.",
                             "words": "Problem b was not what had changed. From day 150 it was this: the first thing going wrong. Model wrong took its call back on day 200 and named the right "
                                      "problem on day 300. By day 300 the company had earned $150,000 less than the same company without the problem."}
    assert verdicts["wait"] == {"title": "You waited 32 days, and then you knew.",
                                "words": "Model patient called management on day 215 with the right name, at 85%. From day 150 the problem was this: the first thing going wrong. "
                                         "While you waited, the revenue it had cost went from $33,000 to $65,000. Waiting also spared you the call Model wrong made for another problem."}


def test_the_cost_is_told_day_by_day_and_the_last_title_names_who_named_it():
    revealed = scene()["revealed"]
    assert [(row["day"], row["cost"]) for row in revealed["cost"]["rows"]] == [
        (150, "$0"), (180, "$30,000"), (183, "$33,000"), (190, "$40,000"), (200, "$50,000"), (215, "$65,000"), (300, "$150,000"), (360, "$210,000")]
    said = {row["day"]: row["words"] for row in revealed["cost"]["rows"]}
    assert said[150] == "The problem starts: the first thing going wrong. Nobody is told." and said[183] == "Model wrong calls management for another problem: problem b."
    assert said[200] == "Model wrong takes its call back." and said[300] == "Model wrong names it. The problem ends." and said[360] == "Last day of the watch."
    # One gold point for each adviser the title gives a day to.
    assert revealed["title"] == "The problem was named at the first call by Model early on day 180 and Model patient on day 215. Model wrong first called for another problem."
    assert revealed["named"] == 2 and revealed["title"].count(" on day ") == 2


def test_a_scene_needs_two_advisers_who_disagree():
    assert story.scene(SCENE[:1], lambda investigator: investigator["name"], WORDS) is None
    assert story.scene([{**r, "scene": False} for r in SCENE], lambda investigator: investigator["name"], WORDS) is None


def test_lost_revenue_adds_the_days_own_gaps():
    # Sums over the last 30 days: a company that earns 1 less a day from day 40 on has lost 1 by day 40 and 31 by day 70.
    twin = [None] * 29 + [300.0] * 71
    planted = [None] * 29 + [300.0] * 10 + [300.0 - min(n, 30) for n in range(1, 62)]
    lost = replay._lost({"planted": {"revenue": planted}, "twin": {"revenue": twin}})
    assert lost[38] == 0 and lost[39] == 1 and lost[69] == 31 and lost[99] == 61


def test_the_cue_the_caption_and_the_table_speak_of_the_readers_own_kind(run, shock):
    program, model = (replay.view(as_read(replay.record(run[0], shock, by)), "planted") for by in ("team-detector", "model"))
    # A program gives a score, never a chance: the cue beside Play and the caption under the figure say the same thing of it.
    assert "its score, which is not a probability" in program["cue"] and "chance" not in program["cue"] and "not a probability" in program["caption"]
    assert "its chance that nothing has changed" in model["cue"] and "score" not in model["cue"]
    # Its table is a selection of the days it read, and says so; its last column is the score against the level, on every listed day alike.
    assert program["table"].startswith("A selection of days. The team detector read the company on every day; this table lists one day in every 42,")
    assert program["labels"]["alarm"] == "At or above its level" and model["labels"]["alarm"] == "Calls management" and model["table"].startswith("Every answer the model gave")
    level = program["level"]["value"]
    assert all(visit["alarm"] == (visit["score"] >= level) for visit in program["visits"])


def test_a_company_whose_records_empty_is_said_to_have_closed(run, shock):
    r = as_read(replay.record(run[0], shock, "model"))
    assert story.closed(r["companies"]["planted"]) is None and replay.view(r, "planted")["closed"] is None
    assert not any(term == "The company closed" for term, _ in replay.truth(r, "planted")["facts"])
    for side in ("planted", "twin"):
        for name in story.LINES:
            r["companies"][side]["lines"][name][299:] = [0.0] * (len(r["companies"][side]["lines"][name]) - 299)
    seen = replay.view(r, "planted")
    # Empty from day 300 to the last day: said in the records' own terms, with the day, before any truth is asked for.
    assert seen["closed"]["day"] == 300 and seen["closed"]["words"].startswith("By day 300 this company’s records are empty: it had closed.")
    assert dict(replay.truth(r, "planted")["facts"])["The company closed"] == (
        "By day 300 its records are empty, and so are those of the same company without the change: it closed in both versions, so its closing is not something the change cost.")
    # Only this run closed: the other is said to be still running.
    r["companies"]["twin"]["lines"]["revenue"][-1] = 5.0
    assert dict(replay.truth(r, "planted")["facts"])["The company closed"] == "By day 300 its records are empty. The same company without the change was still running on the last day."
    # In the run where nothing was changed, the change is named as the other run's.
    r["companies"]["twin"]["lines"]["revenue"][-1] = 0.0
    assert dict(replay.truth(r, "twin")["facts"])["The company closed"] == (
        "By day 300 its records are empty, and so are those of the other version of this company, the one in which a change was made: it closed in both, so its closing is no effect of that change.")
    # A day of nothing in the middle of a life is not a closing.
    r["companies"]["planted"]["lines"]["people"][-1] = 3.0
    assert story.closed(r["companies"]["planted"]) is None


def test_a_percentage_is_rounded_once_a_half_going_up_and_the_page_is_given_it_written():
    # 96.5% is written 97% wherever it stands: in the sentence, and in the list the script prints from without rounding again.
    assert [story.percent(x) for x in (0.965, 0.975, 0.005, 0.004, 1, 0)] == ["97%", "98%", "1%", "0%", "100%", "0%"]
    told = story.belief({"reports": [{"visit": 142, "chances": {NONE: 0.965, "a": 0.035}}]})
    assert told["percent"] == [["97%", "4%"]] and story.leaning(told, 0) == "Day 142: 97% that nothing has changed, 4% on problem a."
    assert story._moved(-0.0305) == "−3.1%" and story._moved(0.0004) == "no change" and story._moved(0.2) == "+20.0%"
    # The script holds one rounding, for the three marks of a scale, and prints the data's percentages as given.
    script = (SITE / "site.js").read_text(encoding="utf-8")
    assert script.count("Math.round(100 * share)") == 2 and "toFixed(3)" not in script and "percent(drawn" not in script and "percent(now" not in script


def test_no_sentence_says_the_records_could_not_show_what_a_reader_named(tmp_path):
    replay.build(replay.RECORDINGS, tmp_path / "out")
    data = tmp_path / "out" / "data"
    early = 0
    for path in sorted((data / "revealed").glob("*.json")):
        found = json.loads(path.read_text())
        text = json.dumps(found, ensure_ascii=False)
        # The day the truth is dated from is the yardstick's day, never the day "the records could show it".
        assert not re.search(r"records (could|can)( not)? show|could not show it yet|readable,", text), path.name
        when = dict(found["facts"]).get("When the yardstick saw it", "")
        seen, named = re.search(r"saw it only from day (\d+)", when), found.get("gold")
        if seen and named is not None and named < int(seen[1]):
            early += 1
            assert f"This reader named it {'1 day' if int(seen[1]) - named == 1 else f'{int(seen[1]) - named} days'} before the yardstick could." in when.replace("\N{NO-BREAK SPACE}", " "), path.name
    assert early > 0
    page = (tmp_path / "out" / "index.html").read_text() + (data / "scene.json").read_text() + (data / "after" / "scene.json").read_text()
    assert not re.search(r"records (could|can)( not)? show", page) and "the yardstick program, told in advance what to look for" in page


def test_a_models_name_is_written_as_its_maker_writes_it():
    assert replay.model_words("claude-opus-5-6") == "Claude Opus 5.6" and replay.model_words("claude-test-1") == "Claude Test 1"
    assert replay.named({"name": "team-detector"}) == "the team detector" and replay.named({"name": "x", "model": "some-model"}) == "Some Model"
    # In the list of readers too: its maker's name and how it was asked, never a file's name.
    assert replay._title({"name": "x", "model": "claude-opus-5-6", "ask": "graded"}) == "Claude Opus 5.6, asked how likely each answer is"


def test_the_later_cuts_are_counted_on_the_cut_that_spared_most():
    row = lambda decision, department, companies, without, with_it, spared, brought: {  # noqa: E731
        "decision": decision, "department": department, "companies": companies, "cut_without_it": without, "cut_with_it": with_it, "spared": spared, "brought": brought}
    scored = {"later_cuts": [row("a third of a department", "build", 200, 30, 20, 10, 0), row("a third of a department", "build", 207, 22, 10, 12, 0),
                             row("a third of a department", "sell", 267, 17, 15, 2, 0), row("a third of a department", None, 900, 90, 60, 30, 2)]}
    assert story.later(scored) == ("An early cut can stand in for a later one. Of 407 companies, 52 decided a cut of their own within the year when nothing was done first; "
                                   "30 did after a third of the building department was cut early; the early cut pushed no company into a later cut it would not have made anyway.")
    assert story.later({}) is None


def test_the_build_writes_what_each_section_reads(run, shock, quiet, tmp_path):
    build(run, [shock, quiet], ["model", "team-detector"], tmp_path)
    data = tmp_path / "out" / "data"
    index = json.loads((data / "index.json").read_text())
    assert index["figure"] and "planted" not in json.dumps(index) and "twin" not in json.dumps(index)
    # One model alone disagrees with nobody: there is no company to play, and the page says so to its script.
    assert index["scene"] is False and not (data / "scene.json").exists()
    for case in index["cases"]:
        for by in case["by"]:
            assert (data / "revealed" / f"{case['id']}.{by['name']}.json").exists()


def test_the_recordings_of_the_repository_build(tmp_path):
    assert any(replay.RECORDINGS.glob("*.json"))
    replay.build(replay.RECORDINGS, tmp_path / "out")
    data = tmp_path / "out" / "data"
    index = json.loads((data / "index.json").read_text())
    assert index["scene"] and deepcopy(index)["cases"]
    seen, revealed = json.loads((data / "scene.json").read_text()), json.loads((data / "after" / "scene.json").read_text())
    # What is read before the choice names no truth: not what was planted, not when, not what it cost.
    assert not {"verdicts", "cost", "statement"} & set(seen) and set(revealed["verdicts"]) == {c["key"] for c in seen["choices"]}
    for adviser in seen["advisers"]:
        view = json.loads((data / "seen" / f"{adviser['case']}.{adviser['by']}.json").read_text())
        assert len(adviser["says"]) == len(view["belief"]["days"])
    page = (tmp_path / "out" / "index.html").read_text()
    assert "{{" not in page and 'class="watch__step"' in page and page.count('class="reader"') == 4
    # The words that are not a manager's never reach the page.
    words = Words()
    words.feed(page)
    text = " ".join(words.words) + json.dumps([seen, revealed])
    assert not re.search(r"\b(struck|quiet|twin|sealed|readable day)\b", text, re.IGNORECASE)


def test_full_addresses_are_an_option_that_is_off(run, shock, tmp_path):
    build(run, [shock], ["never"], tmp_path)
    plain = (tmp_path / "out" / "index.html").read_text()
    assert 'href="vendor/identity/tokens/tokens.css"' in plain and 'src="site.js"' in plain and "<base" not in plain and 'class="c-footer__legal"' not in plain
    replay.build(tmp_path / "in", tmp_path / "out", "/topaus", [("Aquia", "/"), ("Privacy", "/privacy"), ("Legal", "/legal")])
    under = (tmp_path / "out" / "index.html").read_text()
    assert 'href="/topaus/vendor/identity/tokens/tokens.css"' in under and 'src="/topaus/site.js"' in under and 'href="/topaus/site.css"' in under and "<base" not in under
    assert 'href="/topaus" aria-label' in under and '<a class="t-nav" href="/privacy">Privacy</a>' in under
    assert not re.search(r'(?:href|src)="(?!/|#|data:,)', under)
    with pytest.raises(ValueError, match="not a path"):
        replay.build(tmp_path / "in", tmp_path / "out", "topaus/")


PICTURE = b"\x89PNG\r\n\x1a\n and the rest"


def head(page):
    """Every tag a link preview is made of, by its name, in the order of the page."""
    found = []

    class Tags(HTMLParser):
        def handle_starttag(self, tag, attrs):
            given = dict(attrs)
            name = given.get("property") or given.get("name") or ""
            if tag == "meta" and name.startswith(("og:", "twitter:")):
                found.append((name, given["content"]))
    Tags().feed(page)
    return found


def test_a_link_preview_is_an_option_that_is_off(run, shock, tmp_path):
    build(run, [shock], ["never"], tmp_path)
    out = tmp_path / "out"
    plain = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert head(plain[Path("index.html")].decode()) == []
    cover = tmp_path / "my cover.PNG"
    cover.write_bytes(PICTURE)
    replay.build(tmp_path / "in", out, preview=(cover, "https://example.org/topaus/"))
    made = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    page = made.pop(Path("index.html")).decode()
    # The page's own title, and the first of its own sentences.
    title, said = (re.search(pattern, page)[1] for pattern in (r"<title>(.*?)</title>", r'<meta name="description" content="(.*?)">'))
    first = "A company starts to go wrong on a day nobody announces."
    assert said.startswith(first + " ") and first in page.split("<body>")[1]
    assert head(page) == [("og:title", title), ("og:description", first), ("og:image", "https://example.org/topaus/cover.png"), ("og:type", "website"),
                          ("twitter:card", "summary_large_image")]
    # Nothing else moved: without the five tags the page is the plain one, and the picture is the only new file.
    assert re.sub(r'\n  <meta (?:property="og:|name="twitter:)[^>]*>', "", page).encode() == plain.pop(Path("index.html"))
    assert made.pop(Path("cover.png")) == PICTURE and made == plain


@pytest.mark.parametrize(("cover", "address", "why"), [
    ("nowhere.png", "https://example.org/topaus", "there is no cover image at"), ("cover.svg", "https://example.org/topaus", "is not a PNG or JPEG image"),
    ("text.png", "https://example.org/topaus", "is not a PNG or JPEG image"), ("cover.jpg", "https://example.org/topaus", "is not a PNG or JPEG image"),
    ("cover.png", "/topaus", "is not the full public address"), ("cover.png", 'https://example.org/"', "is not the full public address")])
def test_a_preview_that_would_show_nothing_is_refused(tmp_path, cover, address, why):
    for name in ("cover.png", "cover.svg", "cover.jpg"):       # the last is a PNG under a JPEG's name
        (tmp_path / name).write_bytes(PICTURE)
    (tmp_path / "text.png").write_text("not a picture")
    with pytest.raises(ValueError, match=why):
        replay.build(replay.RECORDINGS, tmp_path / "out", preview=(tmp_path / cover, address))
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(("given", "why"), [(["--cover", "nowhere.png"], "--cover and --address go together"),
                                            (["--cover", "nowhere.png", "--address", "https://example.org"], "there is no cover image at nowhere.png")])
def test_the_command_refuses_in_plain_words(tmp_path, monkeypatch, capsys, given, why):
    monkeypatch.setattr("sys.argv", ["replay", "build", "--out", str(tmp_path / "out"), *given])
    with pytest.raises(SystemExit):
        replay.main()
    assert why in capsys.readouterr().err and not (tmp_path / "out").exists()


# ── What a decision does ──


def study():
    """Three companies of one kind, two decisions, a year of days: only what the roads read."""
    days = 361

    def company(name, day, cut, department):
        flat = lambda level: [level] * days  # noqa: E731
        return {"company": name, "recipe": "fake-kind@1", "day": day, "without": {"revenue": flat(100.0), "work_delivered": flat(50.0)},
                "decisions": {"a tenth of a department": {"let_go": 4, "share": 0.1, "department": department, "revenue": [100.0] * 90 + [100.0 * cut] * (days - 90),
                                                           "work_delivered": [45.0] * 60 + [50.0] * (days - 60)},
                              "one ordinary person": {"let_go": 1, "share": 0.025, "department": None, "revenue": flat(100.0), "work_delivered": flat(50.0)}}}
    cell = lambda decision, department, value: {"recipe": "fake-kind@1", "horizon": 360, "outcome": "revenue", "decision": decision, "department": department,  # noqa: E731
                                                "relative": {"mean": {"value": value, "low": value - 0.01, "high": value + 0.01, "families": 2}}}
    return {"study": {"horizons": [90, 360], "decisions": {"a tenth of a department": {"among": "department"}, "one ordinary person": {"among": "ordinary"}}},
            "followed": [company("x", 200, 0.9, "sell"), company("y", 210, 0.7, "sell"), company("z", 220, 0.5, "build")],
            "cells": [cell("a tenth of a department", "sell", -0.2), cell("a tenth of a department", "build", -0.02), cell("a tenth of a department", None, -0.1),
                      cell("one ordinary person", None, 0.0)]}


def test_the_company_on_its_roads_is_chosen_by_rule_and_every_figure_is_the_studys():
    found = story.roads(study())
    # The costliest roads cost 10%, 30% and 50%: the middle one is shown.
    assert found["seen"]["intro"].startswith("A simulated company of 40 people, on day 210.")
    assert found["seen"]["question"] == "Which road costs the most revenue 360 days later?"
    assert [o["words"] for o in found["seen"]["options"]] == ["A tenth of the selling department.", "One ordinary person."]
    assert "gaps" not in json.dumps(found["seen"])
    r = found["revealed"]
    assert r["days"] == list(range(361)) and r["ticks"] == [0, 90, 360] and r["worst"] == "a tenth of a department"
    cut = next(road for road in r["roads"] if road["key"] == r["worst"])
    # The work fell at once and came back; the revenue fell later and stayed: each day compares the last 30 days of the two.
    assert cut["gaps"]["work_delivered"][0] == pytest.approx(-0.1) and cut["gaps"]["work_delivered"][120] == 0.0
    assert cut["gaps"]["revenue"][89] == 0.0 and cut["gaps"]["revenue"][90] == pytest.approx(-0.01) and cut["gaps"]["revenue"][360] == pytest.approx(-0.3)
    assert r["title"] == "A tenth of the selling department: −30.0% of revenue, 360 days later."
    assert r["yours"]["one ordinary person"] == "Not that one: no change of revenue. A tenth of the selling department: −30.0%."
    costs = found["costs"]
    assert [row["words"] for row in costs["rows"]] == ["A tenth of the selling department", "A tenth of the building department", "One ordinary person"]
    assert costs["title"] == "A tenth of the selling department cost the most: −20.0% of revenue 360 days later. One ordinary person: no change."
    assert costs["people"].endswith("Which department is cut does: for a tenth of a department, from −20.0% to −2.0%.")
    # A cut of another size is compared apart: what a larger cut costs more is not the department's doing.
    larger = study()
    larger["study"]["decisions"]["half of a department"] = {"among": "department"}
    larger["cells"] += [{**c, "decision": "half of a department", "relative": {"mean": {**c["relative"]["mean"], "value": -0.4, "low": -0.41, "high": -0.39}}} for c in larger["cells"][:2]]
    for c in larger["followed"]:
        c["decisions"]["half of a department"] = c["decisions"]["a tenth of a department"]
    assert story.roads(larger)["costs"]["people"] == costs["people"]


def test_a_study_of_another_engine_than_the_releases_is_refused(tmp_path, monkeypatch):
    bound = replay.of_the_release(json.loads(replay.ROADS.read_text())["engine"], "the site's study")
    (tmp_path / "results.json").write_text(json.dumps(study()))
    monkeypatch.setattr(replay, "ROADS", tmp_path / "roads.json")
    (tmp_path / "engine.json").write_text(json.dumps({"engine": "d2796b5fa56c38caeaa0cb8d4119881d8be41b35"}))
    with pytest.raises(replay.OtherEngine, match=f"made by engine d2796b5fa; the page shows studies of the release's engine, {bound[:9]}"):
        replay.roads(tmp_path)
    assert not (tmp_path / "roads.json").exists()
    (tmp_path / "engine.json").write_text(json.dumps({"engine": bound}))
    assert json.loads(replay.roads(tmp_path).read_text())["engine"] == bound
    # The build checks again: a study file that names another engine, or none, stops it before anything is written.
    for engine in ({"engine": "d2796b5fa56c38caeaa0cb8d4119881d8be41b35"}, {}):
        (tmp_path / "roads.json").write_text(json.dumps({**engine, **story.roads(study())}))
        with pytest.raises(replay.OtherEngine):
            replay.build(replay.RECORDINGS, tmp_path / "out")
        assert not (tmp_path / "out").exists()


def test_the_limit_says_what_the_check_shows_and_leaves_its_counts_to_the_protocol(tmp_path):
    checked = json.loads(replay.CHECKED.read_text())
    words = story.limit(checked, "five")
    kept = [k["verdict"] for k in checked["kept_out"]]
    assert set(kept) == {"passed", "missed", "inconclusive"} and "Of those kept aside, some agree today, others do not yet and a few cannot be settled." in words
    # The kinds are the check's own number, and the test's own: nine made, five used.
    release = json.loads((replay.ROOT / "releases" / "panel.json").read_text())
    assert checked["kinds"] == 9 and len(release["recipes"]) == 5 == len(replay.outcome.KINDS) and "The simulator makes nine kinds of company" in words and "this test uses five of them" in words
    # No count in the passage, nor anywhere on the page; they are where it sends the reader.
    assert not re.search(r"\d", words) and words.endswith("The exact counts are in the written rules of the test (PROTOCOL.md).")
    protocol = " ".join(replay.PROTOCOL.read_text(encoding="utf-8").split())
    assert f"{checked['fitted']['of']} fitted comparisons held on fresh companies; of {len(kept)} comparisons held out, {kept.count('passed')} passed, {kept.count('missed')} missed and {kept.count('inconclusive')} were inconclusive." in protocol
    replay.build(replay.RECORDINGS, tmp_path / "out")
    page = " ".join(re.sub(r"<[^>]+>", " ", (tmp_path / "out" / "index.html").read_text(encoding="utf-8")).replace("\N{NO-BREAK SPACE}", " ").split())
    assert words in page and not re.search(r"\b(?:133|91) (?:such|of them)|\b24 comparisons|matched 10|missed 8", page)
    # The page's list of limits says the same of the companies as the passage does.
    assert "They behave like companies" not in page and ("some of those comparisons do not agree yet" in page) == ("missed" in kept)
    # Every way the check can come out has its words, and none of them says or implies that it is passed while a comparison is open.
    says = {("passed",): "all agree today.", ("missed",): "none agrees today: others do not yet.", ("inconclusive",): "none agrees today: others cannot be settled yet.",
            ("passed", "missed"): "some agree today, others do not yet.", ("passed", "inconclusive"): "some agree today, others cannot be settled yet.",
            ("missed", "inconclusive"): "none agrees today: others do not yet and a few cannot be settled.", ("passed", "missed", "inconclusive"): "some agree today, others do not yet and a few cannot be settled."}
    for verdicts, end in says.items():
        said = story.limit({"kinds": 9, "kept_out": [{"verdict": v} for v in verdicts]}, "five")
        assert f"Of those kept aside, {end}" in said and "The companies are plausible. They are not real, and no amount of agreement would make them so." in said and ("That is where the work is" in said) == (verdicts != ("passed",))
        assert "shows only that the tuning worked" in said and not re.search(r"validat|proven|realistic|\baccurate", said, re.IGNORECASE)


def test_the_header_is_the_wordmark_alone_and_the_limit_is_filled(run, shock, tmp_path):
    build(run, [shock], ["model", "team-detector"], tmp_path)
    page = (tmp_path / "out" / "index.html").read_text()
    assert "{{" not in page and "compare with others that were kept aside" in page and 'class="wordmark">TOPAUS<' in page and "c-header__mark" not in page and "c-footer__mark" not in page
