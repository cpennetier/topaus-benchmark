import hashlib
import json
from copy import deepcopy
from dataclasses import asdict, replace

import pytest
from fake import FakeCompanies
from test_run import RELEASE

from topaus_bench import replay, results
from topaus_bench.design import PROBLEMS, episode_id, families
from topaus_bench.env import ASKS, NONE
from topaus_bench.numbers import Numbers
from topaus_bench.investigators import PROGRAMS
from topaus_bench.run import Plan, run_split
from topaus_bench.scoring import first_alarm

DEVELOPMENT = b"development"
VISITS = list(RELEASE.visits)


def model(episode, shares):
    """Stands for a language model: it reads, notes, cites, and alarms at the third visit."""
    episode.ask = "graded"
    episode.reset()
    for number, day in enumerate(VISITS):
        episode.step({"type": "query", "sql": "SELECT row, day, failed FROM activity WHERE day >= 80 AND day < 85 LIMIT 3"})
        if number == 0:
            episode.step({"type": "query", "sql": "SELECT nothing FROM activity"})
            episode.step({"type": "note", "text": "Failures look steady."})
        report = {"chances": {"none": 0.8, "delivery-shock": 0.1, "unit-under-load": 0.1}, "alarm": False}
        if number == 2:         # it always rings, on a changed company and on a quiet one
            report = {"chances": {"none": 0.1, "delivery-shock": 0.7, "unit-under-load": 0.2}, "alarm": True, "where": [0, 2], "start_day": 100,
                      "evidence": [{"table": "activity", "rows": [320, 321]}]}
        episode.step({"type": "report", "report": report})
        episode.step({"type": "advance", "days": 1})
    return {"model": "claude-test-1", "effort": "high", "ask": "graded", "turns": [{"text": "private thoughts"}],
            "ended": "finished", "seconds": 60.0, "days_unwatched": 0, "usage": {"input_tokens": 1, "output_tokens": 1}}


def made(out, split="development", key=DEVELOPMENT):
    plan = Plan(RELEASE, split, key, True, {"model": model}, out)
    assert run_split(FakeCompanies(), plan, list(families(RELEASE, split, key)), {"engine": "fake"})
    return out


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = made(tmp_path_factory.mktemp("run"))
    return out, results.score(out)


@pytest.fixture(scope="module")
def shock(run):
    """A family whose delivery shock had an effect."""
    return next(f for f in _strong(run) if _family(run, f)["shown"] == "planted")


@pytest.fixture(scope="module")
def quiet(run):
    """A family of which a language model is shown the twin."""
    return next(f for f in _strong(run) if _family(run, f)["shown"] == "twin")


def _truth(run, name):
    return json.loads((run[0] / "truth" / "families" / f"{name}.json").read_text())


def _family(run, name):
    return _truth(run, name)["family"]


def _strong(run):
    return [f["family"] for f in run[1]["families"]
            if f["problem"] == "delivery-shock" and f["dose"] == "strong" and _family(run, f["family"])["half"] == "evaluation"]


@pytest.fixture(scope="module")
def recording(run, shock):
    return replay.record(run[0], shock, "team-detector")


def as_read(value):
    return json.loads(json.dumps(value))


# ── Development companies only ──


def test_a_development_family_is_accepted(recording):
    replay.check_development(as_read(recording))


def test_a_sealed_family_is_refused_even_under_a_false_label(tmp_path, run):
    out = made(tmp_path / "sealed", split="sealed", key=b"a secret")
    results.score(out, run[1]["frozen"])
    family = next(p.stem for p in sorted((out / "truth" / "families").iterdir()) if not json.loads(p.read_text())["identical"])
    with pytest.raises(replay.NotDevelopment):
        replay.record(out, family, "never")
    # Relabelled by hand, in the family and in the folder's name, it is still not one the public key draws.
    path = out / "truth" / "families" / f"{family}.json"
    truth = json.loads(path.read_text())
    truth["family"]["split"] = "development"
    path.write_text(json.dumps(truth))
    with pytest.raises(replay.NotDevelopment):
        replay.record(out, family, "never")


@pytest.mark.parametrize("change", [
    lambda r: r["family"].update(split="sealed"),
    lambda r: r["family"].update(draw=r["family"]["draw"] + 1),
    lambda r: r["companies"]["twin"].update(id="company-0000000000000000"),
    lambda r: r["companies"].update(planted=r["companies"]["twin"], twin=r["companies"]["planted"]),
    lambda r: r["release"].update(first_start=96),
])
def test_the_build_checks_every_recording_again(recording, tmp_path, change):
    changed = as_read(recording)
    change(changed)
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "x.json").write_text(json.dumps(changed))
    with pytest.raises(replay.NotDevelopment):
        replay.build(tmp_path / "in", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_every_recording_in_the_repository_is_a_development_case():
    for path in replay.RECORDINGS.glob("*.json"):
        replay.check_development(json.loads(path.read_text(encoding="utf-8")))


def test_a_run_without_its_score_is_not_replayed(tmp_path, shock):
    out = made(tmp_path)
    with pytest.raises(ValueError, match="not scored"):
        replay.record(out, shock, "never")


def test_a_plant_that_changed_nothing_is_not_replayed(run):
    idle = next(f["family"] for f in run[1]["families"] if f["identical"])
    with pytest.raises(ValueError, match="identical"):
        replay.record(run[0], idle, "never")


def test_a_family_that_chose_the_levels_is_not_replayed(run):
    learned = next(f["family"] for f in run[1]["families"] if not f["identical"] and _family(run, f["family"])["half"] == "calibration")
    with pytest.raises(ValueError, match="chose the alarm levels"):
        replay.record(run[0], learned, "never")


# ── Nothing of the truth before the click ──


@pytest.mark.parametrize("side", ["planted", "twin"])
@pytest.mark.parametrize("name", ["team-detector", "model"])
def test_the_view_does_not_depend_on_the_truth(run, shock, side, name):
    before = replay.record(run[0], shock, name)
    after = deepcopy(before)
    other = "twin" if side == "planted" else "planted"
    after["truth"] = {"nonsense": 1}
    after["family"] = {"id": "x"}
    after["chosen"] = "x"
    after["companies"][other] = {"id": "x"}
    assert json.dumps(replay.view(before, side)) == json.dumps(replay.view(after, side))


@pytest.mark.parametrize("side", ["planted", "twin"])
def test_the_view_holds_exactly_these_fields(recording, side):
    v = replay.view(recording, side)
    assert set(v) == {"id", "by", "days", "intro", "failed", "level", "visits", "who", "first", "belief", "leaning", "answers", "base", "score", "alarms", "beats", "lines",
                      "note", "pause", "ask", "caption", "called", "shows", "legend", "trail", "standing", "titles", "labels", "name", "cue", "closed", "table"}
    assert {k for visit in v["visits"] for k in visit} == {"day", "finding", "looked", "notebook", "score", "said", "alarm", "report", "cited"}
    text = json.dumps(v)
    f = recording["family"]
    assert not any(str(word) in text for word in (f["id"], f["draw"], f["dose"], "twin", "planted"))


def test_the_index_does_not_say_which_company_was_changed(run, shock, tmp_path):
    build(run, [shock], ["team-detector"], tmp_path)
    index = json.loads((tmp_path / "out" / "data" / "index.json").read_text())
    assert [set(c) for c in index["cases"]] == [{"id", "label", "by"}] * 2
    ids = [c["id"] for c in index["cases"]]
    assert ids == sorted(ids) and [c["label"] for c in index["cases"]] == ["Company 1", "Company 2"]
    assert "planted" not in json.dumps(index) and "twin" not in json.dumps(index)


# ── What is said is what was recorded ──


def test_alarms_are_the_scorers(run, shock):
    for name in ("team-detector", "reference-reader", "model"):
        r = replay.record(run[0], shock, name)
        level = None if name == "model" else run[1]["frozen"]["thresholds"][name]
        for side in replay.met(r):
            assert r["companies"][side]["level"] == level
            rang = [v["day"] for v in replay.view(r, side)["visits"] if v["alarm"]]
            assert (rang or [None])[0] == first_alarm(results.Split(run[0]).says(name, shock, side), level)


def outcome(**given):
    return {"alarm": None, "early": False, "called": False, "lucky": False, "detected": None, "identified": None, "timely": False, "before_customers": False} | given


RIGHT = {"alarm": 180, "detected": 180, "identified": 180}


@pytest.mark.parametrize(("found", "readable", "customer", "words", "good"), [
    (outcome(**RIGHT, timely=True), 135, 200, "In time: it named the right problem on day 180. That was 20 days before the first lost sale.", True),
    (outcome(**RIGHT, timely=True), 135, 181, "In time: it named the right problem on day 180. That was 1 day before the first lost sale.", True),
    (outcome(**RIGHT, timely=True), 135, 180, "In time: it named the right problem on day 180. That was the day of the first lost sale.", True),
    (outcome(**RIGHT, timely=True), 135, 170, "In time: it named the right problem on day 180. That was 10 days after the first lost sale.", True),
    (outcome(**RIGHT, before_customers=True), 135, 500, "Too late: it named the right problem on day 180. That was 320 days before the first lost sale.", False),
    (outcome(**RIGHT, timely=True), 135, None, "In time: it named the right problem on day 180. It never cost a sale.", True),
    (outcome(**RIGHT), None, None, "It named the right problem on day 180, though the yardstick program, told in advance what to look for, never saw it. It never cost a sale.", None),
    (outcome(alarm=90, early=True), 135, 200, "A false alarm: it first rang on day 90, before anything had changed.", False),
    (outcome(alarm=180, detected=180, lucky=True), 135, 200, "Luck: it rang on day 180, but it had also rung in the same company without the change.", False),
    (outcome(alarm=180, detected=180), 135, 200, "It rang on day 180 but never named the right problem.", False),
    (outcome(alarm=180, detected=180, corrected=300), 135, 200, "It rang on day 180 for another problem, and named the right one on day 300. Only the name given at the first call counts.", False),
    (outcome(), 135, 200, "Missed: it never raised an alarm.", False),
])
def test_every_verdict_has_its_sentence(found, readable, customer, words, good):
    assert replay.verdict(found, readable, customer) == {"words": words, "good": good}


def test_the_reveal_states_the_recorded_times(run, recording):
    family = recording["family"]["id"]
    times = run[1]["times"][family]
    t = replay.truth(recording, "planted")
    assert t["changed"] and t["span"] == [times["start"], times["start"] + 90]
    assert {m["kind"]: m["day"] for m in t["marks"]} == {
        k: v for k, v in (("start", times["start"]), ("readable", times["readable"]), ("customer", times["customer"])) if v is not None}
    assert len(t["unit"]["company"]) == len(t["unit"]["twin"]) == len(t["shortfall"]) == RELEASE.horizon
    # Worked by hand from the run: the largest shortfall of revenue, in percent of the twin's.
    measured = json.loads((run[0] / "truth" / "families" / f"{family}.json").read_text())["distance"]["shortfall"]
    assert max(t["shortfall"]) == pytest.approx(100 * max(measured), abs=1e-3)
    assert f"{100 * max(measured):.2g}%" in dict(t["facts"])["What it cost"]
    assert t["other"]["id"] == recording["companies"]["twin"]["id"]


def test_a_company_of_one_unit_is_not_said_to_hold_a_part(recording):
    changed = as_read(recording)
    assert dict(replay.truth(changed, "planted")["facts"])["The change"].startswith(
        "Building work was made to fail 4 times as often in one unit, 20 of the company’s 40 people. It lasted")
    changed["truth"]["people"]["unit"] = 40
    assert "in the company’s only unit, all 40 of its people." in dict(replay.truth(changed, "planted")["facts"])["The change"]


def test_the_twin_says_nothing_was_changed(recording):
    t = replay.truth(recording, "twin")
    rang = any(v["alarm"] for v in replay.view(recording, "twin")["visits"])
    assert t["changed"] is False and "span" not in t and "marks" not in t and "unit" not in t
    assert t["verdict"]["good"] is not rang and t["other"]["id"] == recording["companies"]["planted"]["id"]


def test_a_quiet_company_that_rang_is_a_false_alarm(run, quiet):
    r = replay.record(run[0], quiet, "model")
    assert replay.met(r) == ["twin"]
    assert replay.truth(r, "twin")["verdict"] == {
        "words": "A false alarm: it first rang on day 270, and nothing was changed in this company.", "good": False}


def test_the_side_a_model_never_met_is_a_programs_and_said_so(run, shock, tmp_path):
    r = replay.record(run[0], shock, "model")
    assert replay.met(r) == ["planted"] and r["companies"]["twin"]["by"] == "team-detector"
    other = replay.truth(r, "planted")["other"]
    assert other["by"] is None and other["lane"] == "a program’s reports without the change"
    assert "The model was never shown that company, so these are the reports of the team detector, a program." in other["finding"]
    build(run, [shock], ["model"], tmp_path)
    assert [p.name for p in (tmp_path / "out" / "data" / "seen").iterdir()] == [f"{r['companies']['planted']['id']}.model.json"]
    # A program met both, and speaks for itself.
    mine = replay.truth(replay.record(run[0], shock, "team-detector"), "planted")["other"]
    assert mine["by"] == "team-detector" and mine["lane"] == "its reports without the change" and "never shown" not in mine["finding"]


def test_every_investigator_and_problem_has_its_words():
    assert replay.PROGRAMS.keys() == set(PROGRAMS)
    assert replay.PROBLEMS.keys() == {*PROBLEMS, NONE}
    assert replay.ASKED.keys() == set(ASKS)


def test_the_page_shows_the_numbers_the_investigator_saw_and_judges_the_teams_they_stand_for(run, shock):
    known = json.loads((run[0] / "truth" / "families" / f"{shock}.json").read_text())
    r = replay.record(run[0], shock, "reference-reader")
    own, day = Numbers(known["numbers"]["planted"]), r["truth"]["outcome"]["identified"]
    struck = [s["team"] for s in known["struck"]]
    # The reference reader is told the struck teams, so what it shows is exactly their numbers in this episode.
    said = next(x["teams"] for x in r["companies"]["planted"]["reports"] if x["visit"] == day)
    assert sorted(said) == sorted(own.show("team", t) for t in struck)
    assert dict(replay.truth(r, "planted")["facts"])["Where it pointed"] == "It named 2 teams. 2 of them are among the 2 teams the change touched."
    # Were the numbers read as the engine's, a shuffle that moves the unit's teams would be judged wrong.
    moved = as_read(r)
    moved["truth"]["shown"]["planted"] = [1, 0, 3, 2]
    for x in moved["companies"]["planted"]["reports"]:
        x["teams"] = [{0: 1, 1: 0, 2: 3, 3: 2}[t] for t in struck]
    assert dict(replay.truth(moved, "planted")["facts"])["Where it pointed"] == "It named 2 teams. 2 of them are among the 2 teams the change touched."


@pytest.mark.parametrize(("ask", "alarm", "words"), [
    ("whether", True, "Alarm. It says yes, something has changed."), ("whether", False, "No alarm. It says no, nothing has changed."),
    ("which", True, "Alarm. It names a problem."), ("which", False, "No alarm. It names none.")])
def test_a_yes_or_a_name_is_not_told_as_a_chance(ask, alarm, words):
    report = {"probability": float(alarm), "alarm": alarm, "what": None, "teams": None, "start_day": None, "evidence": [], "chances": {}}
    assert replay._said(report, alarm, ask)[0] == ["Its answer", words]


def test_a_model_asked_only_whether_is_not_blamed_for_not_naming():
    said = replay.verdict(outcome(alarm=180, detected=180, called=True), 135, 200, "whether")
    assert said == {"words": "In time: it said on day 180 that something had changed. It was not asked what.", "good": True}


def test_a_models_visit_is_told_in_plain_words(run, shock):
    r = replay.record(run[0], shock, "model")
    assert "private thoughts" not in json.dumps(r)
    first, _, third, last = replay.view(r, "planted")["visits"]
    assert first["looked"][0]["say"] == "Read activity from day 80 to day 84."
    assert first["looked"][0]["result"] == "3 rows came back."
    assert first["looked"][0]["head"].splitlines()[0] == "row\tday\tfailed"
    assert first["looked"][1]["result"].startswith("It failed: SQL error")
    assert first["notebook"] == third["notebook"] == "Failures look steady."
    assert first["finding"] == "By day 90, the model has raised no alarm."
    assert third["finding"] == "On day 270, the model raises its first alarm."
    assert last["finding"] == "The model raised its first alarm on day 270."
    said = dict(third["report"])
    assert said["Its answer"] == "Alarm. 90% likely that a change has begun."
    assert said["Its chances"].startswith("the work of building what the company sells failing more often in one unit, 70%; ")
    assert said["What"] == "the work of building what the company sells failing more often in one unit"
    assert said["Where"] == "Team T-000 and Team T-002"
    assert said["Since"] == "day 100"
    assert said["On which rows"] == "activity, rows 320, 321"
    # Row 320 is the first queue's 200 tasks of day 80 (four queues a day).
    assert third["cited"].splitlines()[0].startswith("activity, row 320: day 80, ") and len(third["cited"].splitlines()) == 2
    assert first["cited"] is None


def test_an_older_episode_shows_the_numbers_of_the_rows_it_cited(run, shock):
    r = replay.record(run[0], shock, "model")
    for event in r["companies"]["planted"]["events"]:
        event["observation"].pop("evidence", None)
    third = replay.view(r, "planted")["visits"][2]
    assert third["cited"] is None and dict(third["report"])["On which rows"] == "activity, rows 320, 321"


def test_a_programs_score_is_not_called_a_probability(recording):
    v = replay.view(recording, "planted")
    answer = dict(v["visits"][0]["report"])["Its answer"]
    assert "likely" not in answer and "from 0 to 1" in answer
    assert v["visits"][0]["looked"][0]["say"] == replay.PROGRAMS["team-detector"][1]


@pytest.mark.parametrize(("sql", "words"), [
    ("SELECT * FROM people", "Read people."),
    ('SELECT a.day FROM "activity" a JOIN queues q ON q.queue = a.entity', "Read activity and queues."),
    ("select * from finances where day >= 100", "Read finances from day 100."),
    ("select * from finances where day between 10 and 20", "Read finances from day 10 to day 20."),
    ("select * from finances where day < 50 or day > 90", "Read finances."),
    ("with x as (select * from teams) select * from x", "Read teams."),
    ("select 1", "Asked a question that reads no table."),
])
def test_a_query_in_words_claims_only_what_it_names(sql, words):
    assert replay.query_words(sql) == words


# ── The first case, and the folder ──


def test_the_explained_case_follows_the_registered_rule(run):
    chosen = replay.explained(run[0], "team-detector")
    assert _family(run, chosen)["half"] == "evaluation"
    rows = {f["family"]: f for f in run[1]["families"]}
    found = {o["family"]: o for o in run[1]["investigators"]["team-detector"]["at_budget"]["families"]}
    top = max(rows[f]["strength"] for f in found)
    delays = sorted((o["delay"], f) for f, o in found.items() if rows[f]["strength"] == top and o["delay"] is not None)
    assert chosen == delays[(len(delays) - 1) // 2][1]


# What the build writes besides the cases: the study of decisions in its two files, and the totals of the first run.
AFTER = 2 * replay.ROADS.exists() + 2      # and the totals of the two runs


def build(run, chosen, names, tmp_path):
    (tmp_path / "in").mkdir()
    for family in chosen:
        for name in names:
            replay.write(tmp_path / "in", replay.record(run[0], family, name))
    replay.build(tmp_path / "in", tmp_path / "out")


def test_adding_a_case_is_adding_a_file(run, shock, tmp_path):
    build(run, [shock], ["team-detector", "reference-reader"], tmp_path)
    data = tmp_path / "out" / "data"
    index = json.loads((data / "index.json").read_text())
    assert [[b["name"] for b in c["by"]] for c in index["cases"]] == [["reference-reader", "team-detector"]] * 2
    for case in index["cases"]:
        for by in case["by"]:
            assert json.loads((data / "seen" / f"{case['id']}.{by['name']}.json").read_text())["id"] == case["id"]
            assert (data / "revealed" / f"{case['id']}.{by['name']}.json").exists()
    assert len(list(data.rglob("*.json"))) == 1 + AFTER + 2 * 4
    page = (tmp_path / "out" / "index.html").read_text()
    assert "<noscript>" in page and "{{" not in page
    again = tmp_path / "out"
    before = {p: p.read_bytes() for p in again.rglob("*") if p.is_file()}
    replay.build(tmp_path / "in", again)
    assert before == {p: p.read_bytes() for p in again.rglob("*") if p.is_file()}


def test_the_build_never_replaces_a_folder_it_did_not_make(run, shock, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "mine.txt").write_text("keep")
    with pytest.raises(ValueError, match="not a replay site"):
        build(run, [shock], ["never"], tmp_path)
    assert (tmp_path / "out" / "mine.txt").read_text() == "keep"


def test_a_recording_it_cannot_read_leaves_the_last_site_whole(run, shock, tmp_path):
    build(run, [shock], ["never"], tmp_path)
    path = next((tmp_path / "in").iterdir())
    broken = json.loads(path.read_text())
    del broken["truth"]["outcome"]
    path.write_text(json.dumps(broken))
    with pytest.raises(KeyError):
        replay.build(tmp_path / "in", tmp_path / "out")
    assert (tmp_path / "out" / "index.html").exists() and len(list((tmp_path / "out" / "data").rglob("*.json"))) == 1 + AFTER + 4


def test_the_page_links_to_nothing_that_does_not_exist(run, shock, tmp_path, monkeypatch):
    build(run, [shock], ["never"], tmp_path)
    page = (tmp_path / "out" / "index.html").read_text()
    assert 'href="http' not in page
    monkeypatch.setattr(replay, "LINKS", [("See the tasks", "https://example.org/tasks")])
    replay.build(tmp_path / "in", tmp_path / "out")
    assert 'href="https://example.org/tasks">See the tasks</a>' in (tmp_path / "out" / "index.html").read_text()


def test_the_identity_is_the_vendored_one_unedited():
    root = replay.SITE / "vendor" / "identity"
    manifest = json.loads((root / "MANIFEST.json").read_text())
    files = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file() and p.name != "MANIFEST.json"}
    assert files == manifest["files"]


def test_ids_are_the_benchmarks(recording):
    family = next(f for f in families(RELEASE, "development", DEVELOPMENT) if f.id == recording["family"]["id"])
    assert recording["family"] == as_read(asdict(family))
    assert recording["companies"]["planted"]["id"] == episode_id(DEVELOPMENT, family, "planted")
    assert replace(family) == family
