"""The Kaggle package, run as plain processes: the same episode gives the same score inside and outside it."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import tomllib
import urllib.error
import urllib.request
import uuid
from dataclasses import asdict, replace
from pathlib import Path

import pyarrow as pa
import pytest
import task_baselines
import task_build
import task_collect
import task_company
import task_read
import task_verify
from fake import FakeCompanies
from test_run import RELEASE as FOUR_VISITS
from test_run import COST, run

from topaus_bench import mcp, results, stats
from topaus_bench.answers import standing
from topaus_bench.claude import Caps, instructions
from topaus_bench.design import Release, families
from topaus_bench.env import FARTHEST, TOOLS, Budget, Pace, Report
from topaus_bench.graded import STRUCK
from topaus_bench.investigators import READING
from topaus_bench.numbers import Numbers
from topaus_bench.record import Record
from topaus_bench.run import Built, play
from topaus_bench.scoring import TIMELY_DAYS, Planted, judge
from topaus_bench.signals import Watch
from topaus_bench.sql import Limits
from topaus_bench.times import Times

ROOT = Path(__file__).parents[1]
KEY = b"k"
RELEASE = replace(FOUR_VISITS, visits=(90, 180, 225, 270, 315, 360))      # room for an answer that comes too late
LATE = 100               # days before customers react, so that somebody can be in time


class Companies(FakeCompanies):
    """The hand-made companies, whose customers pay for work delivered `LATE` days before. As an engine does, each start of
    this one names the same family otherwise."""

    def __init__(self):
        super().__init__()
        self.store = uuid.uuid4().hex

    def truth(self, *asked):
        told = super().truth(*asked)
        return replace(told, raw={**told.raw, "familyId": self.store})

    def record(self, *asked):
        made = super().record(*asked)
        finances = made.tables["finances"]
        paid = [finances["revenue"][0].as_py()] * min(LATE, made.days) + finances["revenue"].to_pylist()[: max(0, made.days - LATE)]
        at = finances.column_names.index("revenue")
        return Record(made.days, {**made.tables, "finances": finances.set_column(at, "revenue", pa.array(paid, pa.int64()))})


def certain(problem, problems):
    return {"none": float(problem is None), **{p: float(p == problem) for p in problems}}


def bold(record, problems):
    """The team detector, answering as a language model is asked to: a chance for nothing and for each problem."""
    said = READING["team-detector"](Watch(record, [record.days]), problems)
    level, what = float(said.level[0]), problems[said.what[0]]
    return {"chances": {"none": 1 - level, **{p: level * (p == what) for p in problems}}, "alarm": level > 0.85,
            "where": list(said.named(record.days) or ()) or "company", "start_day": int(said.since[0])}


ENTRANTS = {"loud": lambda record, problems: {"chances": certain(problems[0], problems), "alarm": True},
            "calm": lambda record, problems: {"chances": certain(None, problems), "alarm": False}, "bold": bold}
QUIET = {"chances": {"none": 1.0, **dict.fromkeys(sorted(RELEASE.problems), 0.0)}, "alarm": False}


def entrant(answer):
    """An outside entrant, for the repository's own runner: a program that also says what it cost."""
    def go(episode, shares):
        episode.ask = "graded"
        episode.reset()
        over = False
        while not over:
            episode.step({"type": "report", "report": answer(episode.record, tuple(shares))})
            over = episode.step({"type": "advance", "days": 1})[3]
        return COST
    return go


@pytest.fixture(scope="module")
def direct(tmp_path_factory):
    """A whole split played and scored by the repository alone."""
    out = run(tmp_path_factory.mktemp("direct"), Companies(), release=RELEASE, models={n: entrant(answer) for n, answer in ENTRANTS.items()})
    return out, results.score(out)


@pytest.fixture(scope="module")
def tasks(direct, tmp_path_factory):
    """Every company the split shows an entrant, as a task."""
    out, scored = direct
    made = tmp_path_factory.mktemp("tasks")
    for family in families(RELEASE, "development", KEY):
        task_build.build(Companies(), out, scored["frozen"]["levels"], family, made)
    return made


@pytest.fixture(scope="module")
def pair(direct, tasks):
    """The two companies the package would choose: a planted one, and the twin of another family."""
    out, scored = direct
    split = results.Split(out)
    chosen = {f.id for f in task_build.choose(split, scored["frozen"]["levels"], KEY, "fake", "delivery-shock")}
    return {where["side"]: tasks / name for name, where in split.key.items() if where["family"] in chosen and (tasks / name).exists()}


class Client:
    """An agent's side of the wire: the address of the company and nothing else."""

    def __init__(self, url):
        self.url = url

    def send(self, message, method="POST"):
        body = message if isinstance(message, bytes) else json.dumps(message).encode()
        request = urllib.request.Request(self.url, body, {"content-type": "application/json"}, method=method)
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.status, reply.read()

    def call(self, name, **given):
        _, body = self.send({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": given}})
        result = json.loads(body)["result"]
        return result["content"][0]["text"], result["isError"]


@pytest.fixture
def opened(tmp_path):
    """Serve a task's company; the log lands in the test's folder."""
    running = []

    def start(task):
        log = tmp_path / f"{len(running)}.jsonl"
        server = task_company.serve(task / "environment" / "company", log, ("127.0.0.1", 0))
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        running.append(server)
        return Client(f"http://127.0.0.1:{server.server_port}/mcp"), log

    yield start
    for server in running:
        server.shutdown()
        server.server_close()


def chosen(direct):
    out, scored = direct
    return task_build.choose(results.Split(out), scored["frozen"]["levels"], KEY, "fake", "delivery-shock")


def answers(client, answer, task, visits):
    """Send a program's answers over the wire, from the records the task holds."""
    truth = json.loads((task / "tests" / "truth.json").read_text())
    after = task_company.opened(task / "environment" / "company" / "records", RELEASE.visits[-1])
    for day in visits:
        assert client.call("report", **answer(after(day), tuple(sorted(truth["release"]["problems"])))) == ('{"accepted": true}', False)
        assert client.call("advance", days=1)[1] is False


def verified(task, log, logs):
    """The verifier's files, from a log and the task's own truth."""
    logs.mkdir(parents=True)
    task_verify.verify(json.loads((task / "tests" / "truth.json").read_text()), log, logs)
    return json.loads((logs / "reward.json").read_text())


def test_the_package_and_the_repository_give_the_same_episodes_and_score(direct, tasks, opened, tmp_path):
    out, scored = direct
    shutil.copytree(out, tmp_path / "runs" / RELEASE.name / "development")
    again = tmp_path / "runs" / RELEASE.name / "development"
    for name, answer in ENTRANTS.items():
        shutil.rmtree(again / "episodes" / name)
        for task in sorted(tasks.iterdir()):
            client, log = opened(task)
            answers(client, answer, task, RELEASE.visits)
            verified(task, log, tmp_path / name / task.name / "verifier")
            harbor(tmp_path / name / task.name)
        assert task_collect.collect(tmp_path / name, name, tmp_path / "runs") == again
        for path in (out / "episodes" / name).iterdir():
            theirs, ours = (json.loads((folder / "episodes" / name / path.name).read_text()) for folder in (out, again))
            assert ours.pop("session") and theirs.pop("session") and ours == theirs
        assert len(list((again / "episodes" / name).iterdir())) == len(list(tasks.iterdir()))
    ours = results.score(again)
    for score in (ours, theirs := json.loads(json.dumps(scored))):
        for name in ENTRANTS:
            del score["investigators"][name]["cost"]
        score["price_of_time"] = [p for p in score["price_of_time"] if p["investigator"] not in ENTRANTS]      # Harbor counts what it spent
    assert json.loads(json.dumps(ours)) == theirs
    assert ours["rules"]["one_side_per_family"] and ours["primary"]["bold"]["model"] > ours["primary"]["loud"]["model"] == 0
    for path in ("manifest.json", "truth/key.json", "release.json", "engine.json"):
        assert (again / path).read_bytes() == (out / path).read_bytes()


def test_a_family_gives_one_task_for_the_side_the_key_shows(direct, tasks):
    out, _ = direct
    split = results.Split(out)
    made = {split.key[t.name]["family"]: split.key[t.name]["side"] for t in tasks.iterdir()}
    assert len(made) == len(list(tasks.iterdir()))                      # no family twice
    idle = {n for n, f in split.families.items() if f["identical"] and f["family"]["shown"] == "planted"}
    read = {n for n, f in split.families.items() if f["family"]["half"] == "evaluation" and n not in idle}
    assert idle and len(read) < len(split.families) and made == {n: split.families[n]["family"]["shown"] for n in read}
    # What the repository sends a language model is what the package holds.
    assert {t.name for t in tasks.iterdir()} == {p.stem for p in (out / "episodes" / "calm").iterdir()}


@pytest.mark.parametrize("why", ["neither", "own change"])
def test_a_company_no_model_is_sent_to_gives_no_task(direct, tmp_path, monkeypatch, why):
    """A sibling that is not the one shown; and a company that did by itself what a problem of its kind does."""
    out, scored = direct
    family = chosen(direct)[0]
    if why == "neither":
        family = replace(family, shown="neither")
    else:
        monkeypatch.setattr(results.Split, "own", lambda self, name: ["delivery-shock"])
    assert task_build.build(Companies(), out, scored["frozen"]["levels"], family, tmp_path / "tasks") is None
    assert not (tmp_path / "tasks").exists()


def test_the_wrong_side_of_a_family_is_refused(pair, opened, tmp_path):
    client, log = opened(pair["twin"])
    answers(client, ENTRANTS["calm"], pair["twin"], RELEASE.visits)
    verified(pair["twin"], log, tmp_path / "job" / "one" / "verifier")
    path = tmp_path / "job" / "one" / "verifier" / "case.json"
    case = json.loads(path.read_text())
    case["truth"]["side"] = "planted"
    path.write_text(json.dumps(case))
    with pytest.raises(ValueError, match="one side"):
        task_collect.collect(tmp_path / "job", "never", tmp_path / "runs")
    assert not (tmp_path / "runs").exists()


def test_what_the_package_shows_is_what_the_repository_showed(direct, tasks):
    out, _ = direct
    for task in tasks.iterdir():
        path = out / "episodes" / "calm" / f"{task.name}.json"
        if path.exists():
            seen = [e["observation"] for e in json.loads(path.read_text())["events"] if e["action"]["type"] == "arrive"]
            after = task_company.opened(task / "environment" / "company" / "records", RELEASE.visits[-1])
            assert [(o["day"], o["record"]) for o in seen] == [(d, after(d).digest) for d in RELEASE.visits]


def test_a_build_from_another_company_is_refused(direct, tmp_path):
    out, scored = direct

    class Other(Companies):
        def record(self, recipe, draw, *rest):
            return super().record(recipe, draw + 1, *rest)

    with pytest.raises(ValueError, match="not the company"):
        task_build.build(Other(), out, scored["frozen"]["levels"], chosen(direct)[0], tmp_path)


def test_the_chosen_companies_are_the_first_that_fit_and_of_two_families(direct):
    out, scored = direct
    split, levels = results.Split(out), scored["frozen"]["levels"]
    times = split.times(levels)
    mine = [f for f in families(RELEASE, "development", KEY) if f.plant.problem == "delivery-shock" and f.half == "evaluation"]
    fit = [f.id for f in mine if f.shown == "planted" and f.id in times and times[f.id].readable]
    quiet = [f.id for f in mine if f.shown == "twin"]
    assert [f.id for f in chosen(direct)] == [fit[0], quiet[0]] and fit[0] != quiet[0]
    after = next(f.id for f in mine[[f.id for f in mine].index(fit[0]) + 1:] if f.shown == "planted" and not split.families[f.id]["identical"])
    split.times = lambda _: {**times, fit[0]: replace(times[fit[0]], readable=None), after: times[fit[0]]}
    assert task_build.choose(split, levels, KEY, "fake", "delivery-shock")[0].id == after
    del split.times
    with pytest.raises(ValueError, match="no two companies"):
        task_build.choose(split, levels, KEY, "fake", "service-shock")


def test_the_reference_answer_wins_on_both_companies_as_a_process(pair, opened, tmp_path):
    for side, task in pair.items():
        client, log = opened(task)
        subprocess.run(["sh", str(task / "solution" / "solve.sh")], check=True, timeout=60,
                       env={"PATH": os.pathsep.join([str(Path(sys.executable).parent), "/usr/bin", "/bin"]), "TOPAUS_COMPANY": client.url})
        reward = verified(task, log, tmp_path / side)
        base = reward.pop("brier_of_the_base_rates")
        struck = int(side == "planted")
        assert reward.pop("days_answered") <= 6 and base > 0
        assert reward == {"reward": 1, "named_before_it_ended": 1, "planted": struck, "readable": struck, "alarm_where_nothing_changed": 0, "brier": 0.0}
        # It answers in the numbers the episode shows, and the score reads them back.
        if side == "planted":
            truth, case = (json.loads(p.read_text()) for p in (task / "tests" / "truth.json", tmp_path / side / "case.json"))
            struck = {t["team"] for t in truth["family"]["struck"]}
            said = next(r["teams"] for r in case["episode"]["reports"] if r["alarm"])
            assert {Numbers(truth["family"]["numbers"]["planted"]).true("team", t) for t in said} == struck
            assert (case["outcome"]["precision"], case["outcome"]["recall"], case["outcome"]["start_error"]) == (1.0, 1.0, 0)


def test_the_trivial_policies_do_not_win_both(pair, opened, tmp_path):
    won = {}
    for name in ("loud", "calm"):
        for side, task in pair.items():
            client, log = opened(task)
            answers(client, ENTRANTS[name], task, RELEASE.visits)
            reward = verified(task, log, tmp_path / name / side)
            won[name, side] = reward["reward"], reward["named_before_it_ended"]
    assert won == {("loud", "planted"): (0, 0), ("loud", "twin"): (0, 0), ("calm", "planted"): (0, 0), ("calm", "twin"): (1, 1)}


def test_the_right_answer_too_late_does_not_count(pair, opened, tmp_path):
    task = pair["planted"]
    right = json.loads((task / "solution" / "answer.json").read_text())["report"]
    won = {}
    for named in RELEASE.visits:
        client, log = opened(task)
        for visit in RELEASE.visits:
            client.call("report", **({**right, "start_day": None} if visit == named else QUIET))
            client.call("advance", days=1)
        reward = verified(task, log, tmp_path / str(named))
        won[named] = reward["reward"], reward["named_before_it_ended"]
    case = json.loads((tmp_path / "360" / "case.json").read_text())
    start, readable = (case["times"][name] for name in ("start", "readable"))
    last, end = readable + 30, start + case["truth"]["family"]["plant"]["duration"]
    assert start < readable and any(v > last for v in RELEASE.visits) and any(v > end for v in RELEASE.visits)
    assert won == {v: (int(start < v <= last), int(start < v <= end)) for v in RELEASE.visits}


def test_only_the_name_at_the_first_alarm_counts(pair, opened, tmp_path):
    """And a struck company the reference reader never calls is out of the first headline, not of the second."""
    task = pair["planted"]
    right = json.loads((task / "solution" / "answer.json").read_text())
    wrong = {"chances": certain("unit-under-load", sorted(RELEASE.problems)), "alarm": True}
    client, log = opened(task)
    seen = 0
    for visit in RELEASE.visits:
        seen += visit >= right["day"]
        client.call("report", **(QUIET if not seen else wrong if seen == 1 else right["report"]))
        client.call("advance", days=1)
    reward = verified(task, log, tmp_path / "wrong first")
    assert seen > 1 and (reward["reward"], reward["named_before_it_ended"], reward["alarm_where_nothing_changed"]) == (0, 0, 0)
    client, log = opened(task)
    for visit in RELEASE.visits:
        client.call("report", **(right["report"] if visit >= right["day"] else QUIET))
        client.call("advance", days=1)
    truth = json.loads((task / "tests" / "truth.json").read_text())
    truth["times"]["readable"] = None
    (tmp_path / "unreadable").mkdir()
    task_verify.verify(truth, log, tmp_path / "unreadable")
    reward = json.loads((tmp_path / "unreadable" / "reward.json").read_text())
    assert (reward["reward"], reward["readable"], reward["named_before_it_ended"]) == (0, 0, 1)


def test_the_company_folder_runs_alone_and_its_verifier_too(pair, tmp_path):
    """What each image would hold is enough to run it, with no other source on the path."""
    task, log = pair["twin"], tmp_path / "events.jsonl"
    process = subprocess.Popen([sys.executable, "-IB", str(task / "environment" / "company" / "task_company.py"), "--log", str(log), "--host", "127.0.0.1", "--port", "0"],
                               cwd=tmp_path, env={}, stdout=subprocess.PIPE, text=True)
    try:
        client = Client(re.search(r"http://\S+", process.stdout.readline())[0])
        assert client.call("report", **QUIET)[1] is False
    finally:
        process.terminate()
        process.wait(10)
        process.stdout.close()
    (tmp_path / "out").mkdir()
    subprocess.run([sys.executable, "-IB", str(task / "tests" / "task_verify.py"), "--log", str(log), "--out", str(tmp_path / "out")],
                   check=True, cwd=tmp_path, env={}, timeout=60)
    assert json.loads((tmp_path / "out" / "reward.json").read_text())["days_answered"] == 1


def test_one_conversation_keeps_its_notebook_and_its_rules(pair, opened):
    client, log = opened(pair["twin"])
    hello = json.loads(client.send({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})[1])
    assert hello["result"]["serverInfo"]["name"] == mcp.NAME
    assert client.send({"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, b"")
    listed = json.loads(client.send({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})[1])["result"]["tools"]
    assert listed == mcp.described(sorted(RELEASE.problems), "graded")
    assert client.call("advance", days=1) == ("Report before you advance.", True)
    assert client.call("query", sql="SELECT max(day) FROM finances")[0].splitlines()[1] == "89"
    for _ in range(39):
        client.call("query", sql="SELECT 1")
    assert client.call("query", sql="SELECT 1") == ("No query is left today. Report, then advance.", True)
    client.call("note", text="team 3 looks odd")
    client.call("report", **QUIET)
    assert client.call("report", **QUIET)[1] is True
    text, _ = client.call("advance", days=1)
    assert text.startswith("Today is day 180.") and text.endswith("team 3 looks odd\n[554 actions left for the whole watch]")
    assert client.call("query", sql="SELECT max(day) FROM finances")[0].splitlines()[1] == "179"
    kinds = [json.loads(line)["action"]["type"] for line in log.read_text().splitlines()]
    assert kinds == ["arrive"] + ["query"] * 40 + ["note", "report", "arrive", "query"]


def test_everything_an_investigator_does_is_logged_as_the_repository_logs_it(direct, pair, opened, tmp_path):
    """Queries long and wrong, notes, refusals, citations: the same calls leave the same file."""
    task = pair["planted"]
    family = next(f for f in families(RELEASE, "development", KEY) if f.id == results.Split(direct[0]).key[task.name]["family"])
    cited = [{"table": "finances", "rows": list(range(30))}, {"table": "projects", "rows": [0]}]
    calls = [("query", {"sql": "SELECT * FROM activity"}), ("query", {"sql": "SELECT nothing"}), ("note", {"text": "é"}), ("advance", {"days": 1}),
             ("report", {"chances": {"none": 0.5}, "alarm": True}), ("report", {"probability": 1, "alarm": True, "what": "delivery-shock"}),
             ("report", {"chances": {"none": 0.3, "delivery-shock": 0.6, "unit-under-load": 0.11}, "alarm": True, "where": [3, 1], "evidence": cited}),
             ("advance", {"days": 1}), ("query", {"sql": "SELECT 1"}), ("report", {**QUIET, "start_day": 5})]

    def by_hand(episode, shares):
        episode.ask = "graded"
        episode.reset()
        tools = mcp.Tools(episode)
        for name, given in calls:
            said.append(tools.answer({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": given}})["result"])
        episode.abandon("unfinished")

    said = []
    built = Built.open(Companies(), family, RELEASE)
    expected = play(built, "planted", task.name, by_hand, RELEASE.shares("development", "fake"))
    client, log = opened(task)
    assert [client.call(name, **given) for name, given in calls] == [(r["content"][0]["text"], r["isError"]) for r in said]
    verified(task, log, tmp_path / "v")
    got, want = json.loads((tmp_path / "v" / "case.json").read_text())["episode"], json.loads(json.dumps(expected))
    for i, (a, b) in enumerate(zip(got["events"], want["events"], strict=True)):
        assert a == b, i
    assert got == want


def test_a_malformed_message_changes_nothing(pair, opened):
    client, log = opened(pair["twin"])
    before = log.read_bytes()
    for bad in (b"{", b"[]", b"3", b'{"id": 1, "method": "tools/call", "params": []}', b'{"id": 1, "method": "tools/call", "params": {"name": "note", "arguments": 3}}',
                b'{"id": 1, "method": "tools/call", "params": {"name": ["note"]}}', b"x" * (task_company.LARGEST + 1)):
        with pytest.raises(urllib.error.HTTPError) as error:
            client.send(bad)
        assert error.value.code in (400, 413)
        error.value.close()
    for method, url in (("GET", client.url), ("POST", client.url + "/events.jsonl")):
        with pytest.raises(urllib.error.HTTPError) as error:
            Client(url).send(b"{}", method)
        assert error.value.code in (404, 405)
        error.value.close()
    assert log.read_bytes() == before and client.call("note", text="still here")[1] is False


def test_a_company_is_visited_once(pair, opened, tmp_path):
    opened(pair["twin"])
    with pytest.raises(FileExistsError):
        task_company.serve(pair["twin"] / "environment" / "company", tmp_path / "0.jsonl", ("127.0.0.1", 0))


def test_the_last_answer_stands_when_the_agent_leaves(pair, opened, tmp_path):
    client, log = opened(pair["planted"])
    client.call("report", chances={"none": 0.7, "delivery-shock": 0.3, "unit-under-load": 0.0}, alarm=False)
    client.call("advance", days=1)
    reward = verified(pair["planted"], log, tmp_path / "v")
    assert (reward["reward"], reward["days_answered"]) == (0, 1)
    episode = json.loads((tmp_path / "v" / "case.json").read_text())["episode"]
    assert [(r["visit"], round(r["probability"], 9)) for r in episode["reports"]] == [(90, 0.3)]
    assert episode["events"][-1]["action"] == {"type": "abandon"}


def test_a_missing_or_broken_log_gives_no_reward(pair, opened, tmp_path):
    """A failure of the machinery is run again; it is never scored as an answer."""
    with pytest.raises(FileNotFoundError):
        verified(pair["twin"], tmp_path / "none.jsonl", tmp_path / "a")
    other, _ = opened(pair["twin"])
    del other
    (tmp_path / "empty.jsonl").write_text("")
    with pytest.raises(ValueError, match="never opened"):
        verified(pair["twin"], tmp_path / "empty.jsonl", tmp_path / "b")
    # The log of another company is not this one's.
    _, log = opened(pair["planted"])
    wrong = json.loads(log.read_text().splitlines()[0])
    wrong["observation"]["day"] = wrong["visit"] = 91
    (tmp_path / "wrong.jsonl").write_text(json.dumps(wrong) + "\n")
    with pytest.raises(ValueError, match="days"):
        verified(pair["twin"], tmp_path / "wrong.jsonl", tmp_path / "c")
    assert not list(tmp_path.glob("[abc]/reward.*"))


def test_nothing_the_agent_can_reach_says_which_company_it_is(direct, tasks):
    out, _ = direct
    split = results.Split(out)
    for task in tasks.iterdir():
        f = split.families[split.key[task.name]["family"]]
        both = [name for name, where in split.key.items() if where["family"] == f["family"]["id"]]
        secrets = [f["family"]["id"], f["family"]["company"], str(f["family"]["draw"]), *map(str, f["family"]["numbers"].values()), *both]
        for path in [task / "instruction.md", *(p for p in (task / "environment").rglob("*") if p.is_file())]:
            assert not any(s.encode() in path.read_bytes() or s in str(path.relative_to(task)) for s in secrets), path
        # Two companies differ in their names, their records and their truth, and in nothing else.
        assert json.loads((task / "environment" / "company" / "episode.json").read_text()) == {"visits": list(RELEASE.visits), "problems": sorted(RELEASE.problems), "ask": "graded", "pace": [1, 90]}
        modules = {p.stem for p in (task / "environment" / "company" / "src" / "topaus_bench").iterdir()}
        assert modules == set(task_build.COMPANY) and not modules & {"source", "scoring", "times", "results"}
        assert not any(line.startswith(("COPY", "ADD")) for line in (task / "environment" / "Dockerfile").read_text().splitlines())


def test_a_truth_left_in_the_environment_stops_the_build(direct, tmp_path, monkeypatch):
    out, scored = direct
    family = chosen(direct)[0]
    family = replace(family, company="c0" * 8)
    path = tmp_path / "run" / "truth" / "families" / f"{family.id}.json"
    shutil.copytree(out, tmp_path / "run")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"family": asdict(family)}))
    for told in (family.id, family.company):
        monkeypatch.setattr(mcp, "arrival", lambda seen, told=told: f"This is {told}.")
        with pytest.raises(ValueError, match="instruction.md"):
            task_build.build(Companies(), tmp_path / "run", scored["frozen"]["levels"], family, tmp_path / "tasks")
    assert not list((tmp_path / "tasks").iterdir())


def test_the_instruction_is_the_plain_prompt_and_the_first_arrival(pair, opened):
    text = (pair["planted"] / "instruction.md").read_text()
    prompt = instructions("graded", RELEASE.shares("development", "fake"), RELEASE.visits)
    assert text.startswith(prompt + "\n\nToday is day 90. The records run from day 0 to day 89.") and text.endswith("(empty)\n")


def test_the_task_file_says_what_harbor_needs(pair):
    for task in pair.values():
        said = tomllib.loads((task / "task.toml").read_text())
        assert said["schema_version"] == "1.4" and said["task"]["name"] == f"topaus/{task.name}"
        assert said["artifacts"] == [{"source": "/var/log/company/events.jsonl", "service": "company"}]
        assert said["verifier"]["environment_mode"] == "separate" and said["verifier"]["environment"]["network_mode"] == "no-network"
        assert said["agent"] == {"timeout_sec": Caps().seconds, "network_mode": "allowlist", "allowed_hosts": ["company"]}
        [server] = said["environment"]["mcp_servers"]
        assert server == {"name": mcp.NAME, "transport": "streamable-http", "url": "http://company:8000/mcp"}
        # Harbor builds each image from its own folder: whatever a Dockerfile copies must be there.
        for folder in (task / "environment", task / "environment" / "company", task / "tests"):
            lines = (folder / "Dockerfile").read_text().splitlines()
            assert re.fullmatch(r"FROM python:3\.13\.3-slim-bookworm@sha256:[0-9a-f]{64}", lines[0])
            assert all((folder / line.split()[1]).exists() for line in lines if line.startswith("COPY"))
        # What stopped the first runs in real containers. Harbor refuses a service with ports once it guards the network, and
        # gives a name only to one that declares its network; the runner that Kaggle publishes builds without BuildKit.
        compose = (task / "environment" / "docker-compose.yaml").read_text()
        assert not re.search(r"^\s*(expose|ports):", compose, re.M) and re.search(r"^  company:\n(?:    .*\n)*?    networks:\n      - default$", compose, re.M)
        assert not any(re.search(r"--(chmod|mount|link|parents)|<<", path.read_text()) for path in task.rglob("Dockerfile"))
        # The public pairing would give the answer away: a family has one company with a change and one without.
        assert "family" not in (task / "task.toml").read_text()


def test_whoever_runs_a_container_can_read_what_was_copied_into_it(pair):
    """The company runs as nobody, and an image keeps the modes of the files it copies."""
    for task in pair.values():
        for path in task.rglob("*"):
            assert path.stat().st_mode & 0o777 == (0o755 if path.is_dir() or path.suffix == ".sh" else 0o644), path


def test_a_runner_that_cannot_guard_the_network_gets_a_task_that_says_so(direct, tmp_path):
    out, scored = direct
    task = task_build.build(Companies(), out, scored["frozen"]["levels"], chosen(direct)[0], tmp_path, network="open")
    assert tomllib.loads((task / "task.toml").read_text())["agent"] == {"timeout_sec": Caps().seconds, "network_mode": "public"}


def test_the_baseline_agent_is_quiet_to_the_last_day(every_day, opened, tmp_path):
    """The script that `harbor_agents:Quiet` puts into the agent's container, against both companies."""
    root, _, split = every_day
    for task in (root / "tasks").iterdir():
        client, log = opened(task)
        said = subprocess.run([sys.executable, "-I", str(ROOT / "kaggle" / "agent_quiet.py")], check=True, timeout=120, capture_output=True, text=True,
                              env={"TOPAUS_COMPANY": client.url}).stdout
        assert said.endswith("That was the last day. The work is finished; stop here.\n")
        side, reward = split.key[task.name]["side"], verified(task, log, tmp_path / task.name)
        assert (reward["reward"], reward["days_answered"], reward["alarm_where_nothing_changed"]) == (int(side == "twin"), 10, 0)


def test_the_same_inputs_build_the_same_bytes(direct, tasks, tmp_path):
    out, scored = direct
    task_build.build(Companies(), out, scored["frozen"]["levels"], chosen(direct)[0], tmp_path)
    made = [p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file()]
    assert len(made) > 20 and all((tmp_path / p).read_bytes() == (tasks / p).read_bytes() for p in made)


def harbor(trial, valid=True, **more):
    """Harbor's own files of a trial, in the shape of its version 0.31 (`TrialResult`, ATIF)."""
    (trial / "agent").mkdir()
    (trial / "agent" / "trajectory.json").write_text(json.dumps({"steps": [
        {"source": "user", "message": "the prompt"},
        {"source": "agent", "message": "Looking.", "tool_calls": [{"tool_call_id": "1", "function_name": "mcp__company__query", "arguments": {"sql": "SELECT 1"}}]}]}))
    (trial / "result.json").write_text(json.dumps({
        "agent_info": {"name": "claude-code", "version": "9", "model_info": {"name": "some-model"}}, "reward_valid": valid,
        "agent_result": {"n_input_tokens": 1000, "n_cache_tokens": 900, "n_output_tokens": 50},
        "agent_execution": {"started_at": "2026-12-23T10:00:00Z", "finished_at": "2026-12-23T10:02:00Z"}, **more}))


def test_a_language_models_job_is_read_as_a_language_models(direct, pair, opened, tmp_path):
    job = tmp_path / "job"
    for side, task in pair.items():
        client, log = opened(task)
        answers(client, ENTRANTS["loud"], task, RELEASE.visits[:1] if side == "twin" else RELEASE.visits)
        verified(task, log, job / side / "verifier")
        harbor(job / side, exception_info={"exception_type": "AgentTimeoutError"} if side == "twin" else None)
    # The same company again, after the provider failed: no answer, so it does not count as a second visit.
    client, log = opened(pair["twin"])
    verified(pair["twin"], log, job / "failed" / "verifier")
    harbor(job / "failed", valid=False)
    folder = task_collect.collect(job, "some-model", tmp_path / "runs")
    r = results.score(folder, direct[1]["frozen"])
    said = r["investigators"]["some-model"]
    assert (said["kind"], said["reading"]) == ("model", "as_declared") and said["as_declared"]["false_alarms"]["count"] == 1
    assert said["cost"]["tokens"]["median"] == 1050 and said["cost"]["minutes"]["median"] == 2.0 and said["cost"]["days_unwatched"] == 270
    assert said["cost"]["ended"] == {"finished": 1, "time": 1} and r["release"]["manifest"]["models"] == ["some-model"]
    # One that used up its actions before the last day says so, in the repository's word.
    events = [{"action": {"type": "abandon"}, "observation": {"days_left": 5}}]
    turns = {"steps": [{"source": "agent", "message": "", "tool_calls": [{"function_name": "mcp__company__query", "arguments": {}}] * 3}]}
    (job / "planted" / "agent" / "trajectory.json").write_text(json.dumps(turns))
    assert [task_collect.session(job / "planted", events, allowed)["ended"] for allowed in (3, 4)] == ["actions", "stopped"]
    episode = json.loads((folder / "episodes" / "some-model" / f"{pair['planted'].name}.json").read_text())
    assert episode["session"]["turns"] == [{"text": "Looking.", "calls": [{"name": "query", "input": {"sql": "SELECT 1"}}]}]


def test_a_job_does_not_join_another_run_or_repeat_a_visit(direct, pair, opened, tmp_path):
    client, log = opened(pair["twin"])
    answers(client, ENTRANTS["calm"], pair["twin"], RELEASE.visits)
    verified(pair["twin"], log, tmp_path / "job" / "one" / "verifier")
    folder = task_collect.collect(tmp_path / "job", "never", tmp_path / "runs")
    with pytest.raises(ValueError, match="already visited"):
        task_collect.collect(tmp_path / "job", "never", tmp_path / "runs")
    # A run plans more families than it could build, and a job that joins it does not forget them.
    manifest = json.loads((folder / "manifest.json").read_text())
    (folder / "manifest.json").write_text(json.dumps(manifest | {"families": 30}))
    task_collect.collect(tmp_path / "job", "again", tmp_path / "runs")
    assert json.loads((folder / "manifest.json").read_text()) == manifest | {"families": 30, "programs": ["again", "never"]}
    (folder / "engine.json").write_text('{"engine": "another"}')
    with pytest.raises(ValueError, match="another run"):
        task_collect.collect(tmp_path / "job", "other", tmp_path / "runs")


def test_a_company_collected_twice_is_refused(pair, opened, tmp_path):
    client, log = opened(pair["twin"])
    answers(client, ENTRANTS["calm"], pair["twin"], RELEASE.visits)
    for trial in ("one", "two"):
        verified(pair["twin"], log, tmp_path / "job" / trial / "verifier")
    with pytest.raises(ValueError, match="twice"):
        task_collect.collect(tmp_path / "job", "never", tmp_path / "runs")
    with pytest.raises(ValueError, match="no finished"):
        task_collect.collect(tmp_path / "nowhere", "never", tmp_path / "runs")


def test_the_shuffle_differs_from_the_engines_numbers_somewhere(tasks):
    """So that a verifier that forgot to read the numbers back could not pass."""
    orders = [json.loads((t / "tests" / "truth.json").read_text()) for t in tasks.iterdir()]
    assert any(t["family"]["numbers"][t["side"]]["team"] != sorted(t["family"]["numbers"][t["side"]]["team"]) for t in orders)


def test_a_seed_that_undoes_the_shuffle_stops_the_build(direct, tmp_path, monkeypatch):
    out, scored = direct
    family = chosen(direct)[0]
    for seed in family.numbers.values():
        monkeypatch.setattr(mcp, "arrival", lambda seen, seed=seed: f"Drawn with {seed}.")
        with pytest.raises(ValueError, match="instruction.md"):
            task_build.build(Companies(), out, scored["frozen"]["levels"], family, tmp_path)


def test_tasks_averaged_give_the_benchmarks_own_brier_score(direct, tasks, opened, tmp_path):
    out, scored = direct
    split, mine = results.Split(out), {"brier": [], "brier_of_the_base_rates": []}
    for task in tasks.iterdir():
        if split.families[split.key[task.name]["family"]]["family"]["half"] == "evaluation":
            client, log = opened(task)
            answers(client, ENTRANTS["bold"], task, RELEASE.visits)
            reward = verified(task, log, tmp_path / task.name)
            for name, values in mine.items():
                values.append(reward[name])
    theirs = scored["investigators"]["bold"]["graded"]["problem"]
    assert len(mine["brier"]) == theirs["brier"]["families"] > 5
    for name, value in (("brier", theirs["brier"]), ("brier_of_the_base_rates", theirs["brier_base"])):
        assert sum(mine[name]) / len(mine[name]) == pytest.approx(value["value"], abs=1e-12)


def test_a_builder_may_impose_the_pace_and_its_results_are_named_apart(direct, tmp_path, opened):
    out, scored = direct
    family = next(f for f in chosen(direct) if f.shown == "twin")
    task = task_build.build(Companies(), out, scored["frozen"]["levels"], family, tmp_path / "tasks", Pace(1, 1))
    first, last = RELEASE.visits[0], RELEASE.visits[-1]
    looks = last - first + 1
    words, told = (task / "instruction.md").read_text(), tomllib.loads((task / "task.toml").read_text())
    assert "You look every day." in words and "`advance` by 1 day, the only step there is." in words and f"You have {600 + 2 * looks} actions" in words
    assert "You choose" not in words and "Looking often" not in words and told["agent"]["timeout_sec"] == Caps().seconds + 10 * looks
    client, log = opened(task)
    answers(client, ENTRANTS["calm"], task, RELEASE.visits[:1])
    client.call("report", **{"chances": {"none": 1.0, **dict.fromkeys(sorted(RELEASE.problems), 0.0)}, "alarm": False})
    assert client.call("advance", days=2) == ("Here 1 day passes at a time.", True)
    verified(task, log, tmp_path / "job" / "one" / "verifier")
    folder = task_collect.collect(tmp_path / "job", "calm", tmp_path / "runs")
    assert [p.name for p in (folder / "episodes").iterdir()] == ["calm@1-1"]


@pytest.fixture(scope="module")
def every_day(tmp_path_factory):
    """A small development run whose watch has every day, as the release's has, and the two tasks it gives."""
    release = replace(RELEASE, name="daily", visits=tuple(range(90, 361)), problems={"delivery-shock": {**RELEASE.problems["delivery-shock"], "replicates": {"development": 6}}})
    root = tmp_path_factory.mktemp("daily")
    out = run(root / "daily" / "development", Companies(), release=release)
    scored = results.score(out)
    split = results.Split(out)
    for family in task_build.choose(split, scored["frozen"]["levels"], KEY, "fake", "delivery-shock"):
        task_build.build(Companies(), out, scored["frozen"]["levels"], family, root / "tasks")
    (root / "daily.json").write_text(json.dumps(release.plain()))
    return root, release, split


def test_the_reference_answer_fits_the_actions_of_a_watch_of_every_day(every_day, opened, tmp_path):
    """And a job goes from the tasks to the tables by the package's own commands."""
    root, release, split = every_day
    path = {"PATH": os.pathsep.join([str(Path(sys.executable).parent), "/usr/bin", "/bin"])}
    assert len(release.visits) == 271 and 2 * len(release.visits) + 60 > 600
    for task in sorted((root / "tasks").iterdir()):
        client, log = opened(task)
        subprocess.run(["sh", str(task / "solution" / "solve.sh")], check=True, timeout=60, env={**path, "TOPAUS_COMPANY": client.url})
        trial = tmp_path / "job" / task.name / "verifier"
        trial.mkdir(parents=True)
        subprocess.run([sys.executable, "-IB", str(task / "tests" / "task_verify.py"), "--log", str(log), "--out", str(trial)], check=True, timeout=120, env={})
        reward = json.loads((trial / "reward.json").read_text())
        assert (reward["reward"], reward["named_before_it_ended"], reward["brier"]) == (1, 1, 0.0) and reward["days_answered"] < 10
        assert log.read_text().count("\n") < 30
        harbor(tmp_path / "job" / task.name)
    said = subprocess.run([sys.executable, str(ROOT / "kaggle" / "task_collect.py"), "--job", str(tmp_path / "job"), "--investigator", "stub", "--out", str(root)],
                          check=True, timeout=120, capture_output=True, text=True, env=path)
    assert Path(said.stdout.strip()) == split.directory
    subprocess.run([str(ROOT / "reproduce"), "--config", str(root / "daily.json"), "--out", str(root), "--score-only"],
                   check=True, timeout=300, capture_output=True, env=path)
    stub = json.loads((split.directory / "results.json").read_text())["investigators"]["stub"]["as_declared"]
    assert stub["timely"]["value"] == stub["identified_by_end"]["value"] == 1.0 and stub["false_alarms"]["count"] == 0 and stub["false_alarms"]["of"] == 1


def test_an_action_past_the_limit_ends_the_watch(every_day, opened, tmp_path):
    root, release, split = every_day
    task = next(t for t in (root / "tasks").iterdir() if split.key[t.name]["side"] == "planted")
    client, log = opened(task)
    quiet = json.loads((task / "solution" / "answer.json").read_text())["quiet"]
    assert client.call("report", **quiet)[1] is False
    for _ in range(599):
        client.call("note", text="n")
    assert client.call("advance", days=1) == ("No action is left. The watch ends here and your last answer stands; stop.", True)
    reward = verified(task, log, tmp_path / "v")
    assert (reward["days_answered"], reward["reward"], reward["alarm_where_nothing_changed"]) == (1, 0, 0)


def test_every_number_of_the_page_is_the_codes(pair):
    """What `kaggle/README.md` tells an entrant, against the release and the code that applies it."""
    page = (ROOT / "kaggle" / "README.md").read_text()
    flat = " ".join(page.split())
    release, budget, limits = Release.read(ROOT / "releases" / "panel.json"), Budget(), Limits()
    first, last = release.visits[0], release.visits[-1]
    toml = tomllib.loads((pair["twin"] / "task.toml").read_text())
    [days] = {dose["days"] for rule in release.problems.values() for dose in rule["doses"].values()}
    for said in (
            f"from day {first} to day {last}", f"every one of the {len(release.visits)} days",
            f"{budget.queries} a day it looks; {limits.rows} rows, {limits.characters:,} characters and {limits.seconds:.0f} seconds each",
            f"{budget.note_characters:,} characters", f"1 to {FARTHEST} days at a time", f"The benchmark is `1 {FARTHEST}`",
            f"It has {budget.actions} actions for the whole watch", f"within its {budget.actions} actions", f"{toml['agent']['timeout_sec']:,.0f} seconds for the whole watch",
            f"From 1 to {FARTHEST} days between two looks", f"{budget.queries} queries a day it looks", f"{limits.rows} rows, {limits.characters:,} characters and {limits.seconds:.0f} seconds a query",
            f"{budget.note_characters:,} characters of notebook", f"the last answer stands until day {last}", f"A {budget.queries + 1}st query", f"after the {budget.actions}th",
            f"between day {release.first_start} and day {release.last_start}, for {days} days", f"no later than {TIMELY_DAYS} days after the *readable day*",
            f"the comparison with the program `{release.rival}`"):
        assert said in flat, said
    assert release.visits == tuple(range(first, last + 1)) and STRUCK == 0.5 and "About half of the companies have nothing planted" in flat
    pace = Pace(1, 1)
    assert pace.budget(release.visits).actions - budget.actions == 2 * len(release.visits) and task_build.SECONDS == 10 and "two more actions and ten more seconds" in flat
    # The table of problems: every one the release plants, its kinds of company and the strengths an entrant may meet.
    names = {"series-a-product@1": "Series A product", "series-b-product@1": "Series B product", "growth-product@1": "Growth product",
             "growth-services@1": "Growth services", "mature-product@1": "Mature product"}
    assert set(names) == set(release.recipes)
    rows = re.findall(r"^\| `([a-z-]+)` \| ((?:Series|Growth|Mature)[^|]*) \| ([0-9, ]+) \|$", page, re.M)
    assert rows == [(p, ", ".join(n for r, n in names.items() if p in release.possible(r)),
                     ", ".join(f"{rule['doses'][d]['size']:g}" for d in release.siblings["shown"][p])) for p, rule in sorted(release.problems.items())]
    # The tools, and the fields of a task's result.
    assert re.findall(r"^\| `(query|note|report|advance)` \|", page, re.M) == list(TOOLS)
    assert all(f"`{field}`" in page for field in ("reward", "named_before_it_ended", "readable", "brier", "brier_of_the_base_rates", "days_answered"))


def test_the_page_names_every_file_of_a_task_and_commands_that_exist(pair):
    page = (ROOT / "kaggle" / "README.md").read_text()
    for name in re.findall(r"^\| `([^`]+)` \| [^|]+ \| [^|]+ \|$", page.split("**1. Install Harbor,**")[0], re.M):
        assert (pair["twin"] / name).exists(), name
    for script in ("task_build.py", "task_collect.py"):
        [line] = [line for line in page.splitlines() if line.startswith(f"python3 kaggle/{script}")]
        told = subprocess.run([sys.executable, str(ROOT / "kaggle" / script), "--help"], check=True, capture_output=True, text=True, timeout=60, env={}).stdout
        flags = re.findall(r"--[a-z]+", line.split("#")[0])
        assert len(flags) == 3 and all(flag in told for flag in flags)
    assert (ROOT / re.search(r"--config (releases/\S+)", page)[1]).exists()


# ── A stranger's first hour: the commands of the page, the worked example, the open companies, and what a refusal says ──


def page():
    return (ROOT / "kaggle" / "README.md").read_text()


def test_the_quickstart_prints_what_the_page_shows(pair, opened, tmp_path):
    """The reference answer and the silent agent, on both companies, read by the page's own command."""
    shown = re.findall(r"^```text\n(.*?)^```$", page(), re.M | re.S)
    assert len(shown) == 2
    for agent, expected in zip(("oracle", "quiet"), shown, strict=True):
        job = tmp_path / "jobs" / agent
        assert f"--job-name {agent}\npython3 kaggle/task_read.py jobs/{agent}\n" in page()
        for side, task in pair.items():
            client, log = opened(task)
            if agent == "oracle":
                subprocess.run(["sh", str(task / "solution" / "solve.sh")], check=True, timeout=60,
                               env={"PATH": os.pathsep.join([str(Path(sys.executable).parent), "/usr/bin", "/bin"]), "TOPAUS_COMPANY": client.url})
            else:
                subprocess.run([sys.executable, "-I", str(ROOT / "kaggle" / "agent_quiet.py")], check=True, timeout=60, capture_output=True, env={"TOPAUS_COMPANY": client.url})
            verified(task, log, job / side / "verifier")
        said = subprocess.run([sys.executable, "-I", str(ROOT / "kaggle" / "task_read.py"), str(job)], check=True, capture_output=True, text=True, timeout=60).stdout
        assert said == expected
    # Harbor's mean over the silent agent's two tasks, which the page warns about.
    rewards = [json.loads(p.read_text())["reward"] for p in job.glob("*/verifier/reward.json")]
    assert sum(rewards) / len(rewards) == 0.5 and "for the silent agent of step 3 that mean is 0.5" in page()


def test_a_job_is_read_as_two_shares_and_a_broken_trial_is_named(tmp_path):
    def trial(name, valid=True, company=None, **reward):
        folder = tmp_path / name / "verifier"
        folder.mkdir(parents=True)
        (folder / "case.json").write_text(json.dumps({"episode": {"id": company or name}}))
        (folder / "reward.json").write_text(json.dumps({"reward": 0, "named_before_it_ended": 0, "planted": 0, "readable": 0, "alarm_where_nothing_changed": 0, **reward}))
        (tmp_path / name / "result.json").write_text(json.dumps({"reward_valid": valid}))

    trial("a", planted=1, readable=1, reward=1, named_before_it_ended=1)
    trial("b", planted=1, readable=0, named_before_it_ended=1)          # never readable: out of the first share, in the second
    trial("c", planted=1, readable=1)
    trial("d", alarm_where_nothing_changed=1)
    trial("e", reward=1, named_before_it_ended=1)
    trial("f", valid=False, planted=1, readable=1)
    (tmp_path / "g").mkdir()
    (tmp_path / "result.json").write_text("{}")
    assert [line.split(":")[1].strip() for line in task_read.lines(*task_read.read(tmp_path))] == ["3", "1 of 2", "2 of 3", "2", "1 of 2", "f, g"]
    trial("h", company="a")
    said = subprocess.run([sys.executable, "-I", str(ROOT / "kaggle" / "task_read.py"), str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert said.returncode == 1 and said.stderr == "a was watched twice in this job; one watch a company counts\n"


def test_an_agent_that_never_answers_is_scored_as_a_silent_one(pair, opened, tmp_path):
    for side, task in pair.items():
        _, log = opened(task)
        reward = verified(task, log, tmp_path / side)
        assert (reward["reward"], reward["named_before_it_ended"], reward["days_answered"], "brier" in reward) == (int(side == "twin"), int(side == "twin"), 0, False)


BASELINES = json.loads((ROOT / "kaggle" / "baselines.json").read_text())


def test_the_worked_example_is_what_the_score_says():
    """The page's days and verdicts, from the answers the models gave and the code that judges them."""
    e, text = BASELINES["example"], page()
    release = Release.read(ROOT / "releases" / "panel.json")
    for day, what in ((e["start"], "The problem begins"), (e["readable"], "The *readable day*"), (e["readable"] + TIMELY_DAYS, "The last day that counts as **in time**"), (e["end"], "The problem ends")):
        assert f"| {day} | {what}" in text
    assert f"It has {e['people']:,} people, and customers began to ask for {e['strength']:g} times fewer projects" in text and e["problem"] == "fewer-projects"
    problems, verdicts = tuple(release.possible(e["recipe"])), {}
    for name, reports in e["said"].items():
        said = standing([Report(r["day"], r["chance"], r["alarm"], r["what"], None, None) for r in reports], release.visits, problems)
        case = Planted("f", e["recipe"], e["problem"], "6x", e["strength"], 1, (), e["end"], Times(e["start"], None, e["readable"], None, None, None), said)
        o = judge(case, None)
        verdicts[name] = o.timely, o.by_end
        rang = next(r for r in reports if r["alarm"])
        right = rang["what"] == e["problem"]
        late = rang["day"] - e["readable"] - TIMELY_DAYS
        timely = "Yes" if o.timely else f"No, {late} days late" if right else "No"
        assert f"| {task_baselines.NAMES[name]} | day {rang['day']} | `{rang['what']}`, {'right' if right else 'wrong'} | {timely} | {'Yes' if o.by_end else 'No'} |" in text
    assert verdicts == {"sonnet-graded": (True, True), "opus-graded": (False, True), "haiku-graded": (False, False)}
    later = next(r["day"] for r in e["said"]["haiku-graded"] if r["what"] == e["problem"] and r["alarm"])
    assert f"Haiku gave the right name from day {later}, and it earns nothing" in text and later <= e["readable"] + TIMELY_DAYS


def test_the_table_of_open_companies_is_the_file_and_the_file_is_the_rehearsals():
    text, of, reader = page(), BASELINES["of"], {r["name"]: r for r in BASELINES["readers"]}
    assert "\n".join(task_baselines.table(BASELINES)) in text and len(reader) == len(BASELINES["readers"])
    assert BASELINES["run"]["results_sha256"] in (ROOT / "PROTOCOL.md").read_text() and f"`{BASELINES['run']['engine'][:9]}`" in text
    assert f"the same {of['struck'] + of['quiet']} companies: {of['struck']} with a problem, {of['readable']} of them readable, and {of['quiet']} without" in text
    opus, rival = reader["opus-graded"], reader[Release.read(ROOT / "releases" / "panel.json").rival]
    assert f"Opus named {opus['timely']} of {of['readable']} in time and alarmed {opus['false_alarms']} of {of['quiet']} healthy companies." in " ".join(text.split())
    assert f"named {rival['timely']} and alarmed {rival['false_alarms']}." in text and rival["name"] == "change-posterior"
    low, high = stats.share_interval(opus["timely"], of["readable"])
    assert f"With {opus['timely']} of {of['readable']}, the true share could be anything from {low:.0%} to {high:.0%}" in text
    assert BASELINES["left_out"] == {"haiku-calls-opus": 20} and "met only 20 of the 44" in text
    assert {n: r["ended"] for n, r in reader.items() if r["kind"] == "model"} == {"opus-graded": {"finished": 44}, "sonnet-graded": {"finished": 44}, "haiku-graded": {"finished": 40, "turns": 4}}
    most = max(r["most_actions"] for r in reader.values() if r["kind"] == "model")
    assert "Four of Haiku's 44 watches were cut there" in text and f"No model came near {Budget().actions} actions: the most was {most}, without refused calls." in text
    # Silence and noise, as the table of two columns says.
    floors = {n: (reader[n]["timely"], reader[n]["by_end"], reader[n]["false_alarms"]) for n in ("never", "always")}
    assert floors == {"never": (0, 0, 0), "always": (0, 0, of["quiet"])}
    assert "These are development numbers, not the benchmark's result." in text and not re.search(r"[$€]|dollar", text)


def test_the_baselines_are_the_repositorys_scores_on_what_the_models_met(direct):
    """The same counts from the repository's own results, joined by hand; a quiet company by its `company`."""
    out, scored = direct
    split = results.Split(out)
    met = scored["investigators"]["calm"]["cost"]["companies"]
    struck = [m["family"] for m in met if m["side"] == "planted" and not split.families[m["family"]]["identical"]]
    calm = {split.company(m["family"]) for m in met if m["side"] == "twin"}
    kept = task_baselines.baselines(out, scored["frozen"], struck[0])
    for r in kept["readers"]:
        told = scored["investigators"][r["name"]]
        said = {o["family"]: o for o in told["as_declared" if r["name"] == "always" else told["reading"]]["families"]}
        readable = [f for f in struck if scored["times"][f]["readable"] is not None]
        assert (r["timely"], r["by_end"]) == (sum(said[f]["timely"] for f in readable), sum(said[f]["by_end"] for f in struck)), r["name"]
        if r["name"] == "always":
            assert r["false_alarms"] == len(calm)
        else:
            assert r["false_alarms"] == len({split.company(a["family"]) for a in told["wrong_alarms"]["alarms"] if a["side"] == "twin"} & calm), r["name"]
    assert kept["of"] == {"readable": len(readable), "struck": len(struck), "quiet": len(calm)} and {r["name"] for r in kept["readers"]} >= {*ENTRANTS, "never", "always", "linear-reader"}
    assert len({r["false_alarms"] for r in kept["readers"]}) > 2
    with pytest.raises(ValueError, match="no language model met"):
        task_baselines.baselines(out, scored["frozen"], "nobody")


def test_the_baselines_of_a_sealed_run_are_refused_before_a_file_is_opened(tmp_path):
    with pytest.raises(ValueError, match="open companies only"):
        task_baselines.baselines(tmp_path / "panel" / "sealed", {}, "any")


def refusals(problems, teams):
    """Every rule an agent can break in a call: what the page calls it, the call, and the sentence."""
    fine = {"chances": {"none": 1.0, **dict.fromkeys(problems, 0.0)}, "alarm": False}
    share = lambda **given: {**fine, "chances": {**fine["chances"], **given}}  # noqa: E731
    form = "A report has alarm and chances, and may have evidence, start_day, where."
    chances = f"chances holds a number from 0 to 1 for each of none, {', '.join(problems)}."
    return [
        ("`advance` by 0 or by 91 days", "advance", {"days": 0}, "advance has days, from 1 to 90."),
        ("`advance` by 0 or by 91 days", "advance", {"days": 91}, "advance has days, from 1 to 90."),
        ("`advance` before the day's report", "advance", {"days": 1}, "Report before you advance."),
        ("A report without its chances, or", "report", {"alarm": False}, form),
        ("A report without its chances, or", "report", {**fine, "comment": "?"}, form),
        ("Chances that miss a problem, or", "report", {"chances": {"none": 1.0}, "alarm": False}, chances),
        ("Chances that miss a problem, or", "report", share(none=2), chances),
        ("Chances that miss a problem, or", "report", share(none="much"), chances),
        ("Chances that miss a problem, or", "report", share(none=float("nan")), chances),
        ("Chances that add up to 1.5", "report", share(**{problems[0]: 0.5}), "The chances add up to 1, not 1.5."),
        ("An alarm that is neither yes nor no", "report", {**fine, "alarm": "yes"}, "alarm is true or false."),
        ("An alarm while every problem has no chance", "report", {**fine, "alarm": True}, "An alarm is about the likeliest problem, and none has a chance here."),
        ("A start that has not come yet", "report", {**fine, "start_day": 90}, "start_day is a day from 0 to 89, or null."),
        ("A team that does not exist", "report", {**fine, "where": [teams]}, f"This company has teams 0 to {teams - 1}."),
        ("Evidence from a table that does not exist", "report", {**fine, "evidence": [{"table": "secrets", "rows": [0]}]}, "There is no table secrets."),
        ("A tool that does not exist", "act", {"command": "hire"}, "There is no tool act."),
        ("A note that is too long", "note", {"text": "x" * 8001}, "A note is at most 8000 characters. It replaces the notebook."),
        ("SQL that would change a record", "query", {"sql": "DELETE FROM activity"}, "SQL error: not authorized"),
        ("SQL that names a column that does not exist", "query", {"sql": "SELECT colour FROM activity"}, "SQL error: no such column: colour"),
        ("Two SQL statements at once", "query", {"sql": "SELECT 1; SELECT 2"}, "SQL error: You can only execute one statement at a time."),
    ], fine


def row(text, what):
    [line] = [line for line in text.splitlines() if line.startswith(f"| {what}")]
    return line


def test_every_broken_rule_gets_the_sentence_of_the_page_and_costs_one_action(pair, opened):
    client, _ = opened(pair["twin"])
    text = page()
    teams = int(client.call("query", sql="SELECT count(*) FROM teams")[0].splitlines()[1])
    cases, fine = refusals(sorted(RELEASE.problems), teams)
    client.call("note", text="kept")
    used, told = 2, set()
    for what, tool, given, sentence in cases:
        reply, bad = client.call(tool, **given)
        used += 1
        assert bad and reply.split("\n[")[0] == sentence, what
        kept = sentence if sentence in text else sentence.split(" none, ")[0] + " none, …" if "none, " in sentence else sentence.rsplit(" ", 1)[0] + " …"
        assert f"`{kept}`" in row(text, what), what
        told.add(row(text, what))
    # Nothing was said or done by any of them: the day takes its report, and the notebook is the old one.
    assert client.call("report", **fine)[1] is False and client.call("report", **fine) == ("Today already has its report.", True)
    told.add(row(text, "A second report on one day"))
    came = client.call("advance", days=1)[0]
    assert "\nkept\n" in came and came.endswith(f"[{600 - used - 3} actions left for the whole watch]")
    for _ in range(40):
        client.call("query", sql="SELECT 1")
    reply, bad = client.call("query", sql="SELECT 1")
    assert bad and f"`{reply}`" in row(text, "A 41st query")
    told.add(row(text, "A 41st query"))
    # The last day, and then the last action.
    while not client.call("report", **fine)[1] and client.call("advance", days=90)[0].startswith("Today is day"):
        pass
    for what in ("Any action after the last day", "Any action after the 600th"):
        reply, bad = client.call("query", sql="SELECT 1")
        while what.endswith("600th") and reply == "The episode is over.":
            reply, bad = client.call("query", sql="SELECT 1")
        assert bad and f"`{reply}`" in row(text, what)
        told.add(row(text, what))
    listed = text.split("| It sends | It hears |")[1].split("\n\n")[0].strip().splitlines()[1:]
    assert set(listed) == told                      # the page lists no refusal that was not heard here


def test_a_day_to_come_has_no_row_and_the_agent_knows_which_days_it_has(pair, opened):
    client, _ = opened(pair["planted"])
    assert client.call("query", sql="SELECT day FROM finances WHERE day >= 90") == ("day\n[39 queries left today]", False)
    assert "`Today is day 90. The records run from day 0 to day 89.`" in page() and "Today is day 90. The records run from day 0 to day 89." in (pair["planted"] / "instruction.md").read_text()


def test_every_message_that_is_no_call_gets_the_sentence_of_the_page_and_costs_nothing(pair, opened):
    client, log = opened(pair["twin"])
    text, before, told = page(), log.read_bytes(), set()
    call = lambda params, **more: json.dumps({"id": 1, "method": "tools/call", "params": params, **more}).encode()  # noqa: E731
    huge = b'{"id": 1, "method": "tools/call", "params": {"name": "report", "arguments": {"chances": {"none": 1' + b"0" * 400 + b'}, "alarm": false}}}'
    for what, body, method, path in (
            ("Something that is not JSON", b"{", "POST", ""), ("Something that is not JSON", b"\xff", "POST", ""), ("A list, or a number", b"[]", "POST", ""), ("A list, or a number", b"3", "POST", ""),
            ("Params that are not an object", call([]), "POST", ""), ("A tool whose name is not text", call({"name": ["note"]}), "POST", ""),
            ("Arguments that are not an object", call({"name": "note", "arguments": 3}), "POST", ""),
            ("A call without an id", b'{"method": "tools/call", "params": {"name": "note", "arguments": {"text": "x"}}}', "POST", ""),
            ("A whole number of 19 digits", call({"name": "advance", "arguments": {"days": 10**18}}), "POST", ""), ("A whole number of 19 digits", huge, "POST", ""),
            ("Half of a character", call({"name": "note", "arguments": {"text": "\ud800"}}), "POST", ""),
            ("Brackets inside brackets", b"[" * 100_000, "POST", ""), ("More than a megabyte", b"x" * (task_company.LARGEST + 1), "POST", ""),
            ("Another address", b"{}", "POST", "/truth.json"), ("A GET", None, "GET", "")):
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(urllib.request.Request(client.url + path, body, method=method), timeout=30)
        said = json.loads(error.value.read())
        error.value.close()
        line = row(text, what)
        assert f"| {error.value.code} | `{said['error']['message']}` |" in line and (said["jsonrpc"], said["id"]) == ("2.0", None), what
        told.add(line)
    assert log.read_bytes() == before and set(text.split("| It sends | Status | It hears |")[1].split("\n\n")[0].strip().splitlines()[1:]) == told
    # None of them took an action.
    client.call("report", **QUIET)
    assert client.call("advance", days=1)[0].endswith("[598 actions left for the whole watch]")


def test_a_fault_of_the_company_is_said_and_written_down(pair, opened, monkeypatch, capfd):
    client, _ = opened(pair["twin"])

    def broken(self, message):
        raise MemoryError("no room")

    monkeypatch.setattr(mcp.Tools, "answer", broken)
    with pytest.raises(urllib.error.HTTPError) as error:
        client.call("query", sql="SELECT 1")
    said = json.loads(error.value.read())["error"]["message"]
    error.value.close()
    assert error.value.code == 500 and f"`{said}`" in page() and "MemoryError: no room" in capfd.readouterr().err
    monkeypatch.undo()
    assert client.call("query", sql="SELECT 1")[1] is False           # the next call finds the company standing


def test_what_is_not_proven_stands_on_the_page():
    text = page().split("**Not proven:**")[1].split("**In real containers**")[0]
    for said in ("No language model has been run inside a container.", "On the runner that Kaggle publishes, the entrant's internet is open.", "Nothing has run on Kaggle's own machines,"):
        assert said in text
