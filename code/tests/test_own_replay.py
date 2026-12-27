"""A run of one's own: the page made of it, and which words the agent was given."""
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import task_build
import task_collect
import task_prompt
import task_read
import task_replay
import task_verify
from test_kaggle import Companies, harbor, opened  # noqa: F401  (a fixture)
from test_kaggle import RELEASE
from test_replay import RELEASE as FOUR
from test_replay import model
from test_run import run
from test_sentences import check_screens

from topaus_bench import arms, replay, results, story
from topaus_bench.claude import instructions

ROOT = Path(__file__).parents[1]
KEY = b"development"
OWN = "Look at the failures first.\n"
ASKED = "SELECT day, sum(failed) FROM activity WHERE what = 1 AND day >= 60 GROUP BY day"
NAME = "gemma-4b-local</script><b>"         # a name is somebody else's text


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """Two development companies as tasks: one with a problem that can be seen, and one without."""
    out = run(tmp_path_factory.mktemp("run"), Companies(), release=RELEASE, key=KEY)
    scored = results.score(out)
    split, to = results.Split(out), tmp_path_factory.mktemp("tasks")
    chosen = task_build.choose(split, scored["frozen"]["levels"], KEY, "fake", "delivery-shock")
    return dict(zip(("planted", "twin"), (task_build.build(Companies(), out, scored["frozen"]["levels"], f, to) for f in chosen), strict=True))


def chances(problems, what, chance):
    return {"none": 1 - chance, **{p: chance * (p == what) for p in problems}}


def looks(client, problems, days=RELEASE.visits, calls=True, ask="graded"):
    """A stub model: it asks, notes, and is surer each time; from its third look it calls management."""
    for i, _ in enumerate(days):
        client.call("query", sql=ASKED)
        client.call("note", text="<b>Failures</b> </script> look high.")
        alarm = calls and i >= 2
        given = {"answer": "delivery-shock" if alarm else "none"} if ask == "which" else \
            {"chances": chances(problems, "delivery-shock", 0.2 + 0.2 * min(i, 3)), "alarm": alarm}
        assert client.call("report", **given)[1] is False
        client.call("advance", days=1)


@pytest.fixture
def trial(made, opened, tmp_path):  # noqa: F811
    """One finished watch as Harbor would leave it."""
    def go(side="planted", watch=looks, task=None, name="one", **config):
        task = task or made[side]
        client, log = opened(task)
        problems = json.loads((task / "environment" / "company" / "episode.json").read_text())["problems"]
        watch(client, problems)
        out = tmp_path / "jobs" / "mine" / name
        (out / "verifier").mkdir(parents=True)
        task_verify.verify(json.loads((task / "tests" / "truth.json").read_text()), log, out / "verifier")
        harbor(out, agent_info={"name": "codex", "version": "9", "model_info": {"name": NAME}}, config={"task": {"path": str(task)}, **config})
        return out
    return go


def files(page):
    """What the page carries, by the name its script asks for."""
    return {name: json.loads(text) for name, text in re.findall(r'<script type="application/json" id="data/([^"]+)">(.*?)</script>', page, re.DOTALL)}


def held(trial):
    """The recording behind a page, and what the page holds of it."""
    case = json.loads((trial / "verifier" / "case.json").read_text())
    company, page = task_replay.page(trial)
    index = files(page)["index.json"]["own"]
    name = f"{index['id']}.{index['by']}.json"
    assert index["id"] == company == case["episode"]["id"]
    return task_replay.recorded(case, NAME), files(page)[f"seen/{name}"], files(page)[f"revealed/{name}"], page


# ── The page ──


@pytest.mark.parametrize("side", ["planted", "twin"])
def test_a_run_becomes_a_page_of_the_companys_days_the_chances_and_the_questions(trial, side):
    recording, seen, truth, page = held(trial(side))
    visits = list(RELEASE.visits)
    assert seen["belief"]["days"] == visits and seen["alarms"] == visits[2:]
    assert [row[seen["belief"]["answers"].index("delivery-shock")] for row in seen["belief"]["percent"]] == ["20%", "40%", "60%", "80%", "80%", "80%"]
    assert len(seen["lines"][0]["values"]) == RELEASE.horizon - visits[0] + 1
    assert [look["day"] for look in seen["trail"]["looks"]] == visits and all(look["count"] == 1 and look["questions"] == [story.asked(ASKED) + "."] for look in seen["trail"]["looks"])
    assert truth["changed"] == (side == "planted")
    # Its sentences are the public page's own, and pass the same tests.
    assert check_screens(recording)[0] == 1
    assert "This run sent nobody into the same company" in truth["other"]["finding"]


def test_the_page_opens_alone_and_shows_a_strangers_words_as_text(trial):
    _, seen, truth, page = held(trial())
    assert "&lt;/script&gt;&lt;b&gt;" in page and NAME not in page and "</script> look high" not in page
    assert "Claude" not in page and "claude" not in page
    policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', page)[1]
    assert "default-src 'none'" in policy and "connect-src" not in policy and "unsafe" not in policy and "'self'" not in policy
    for tag, text in (("script-src", re.search(r'<script type="module">(.*?)</script>\s*</body>', page, re.DOTALL)[1]), ("style-src", re.search(r"<style>(.*?)</style>", page, re.DOTALL)[1])):
        assert f"{tag} {replay_digest(text)};" in policy
    assert not re.search(r'(?:src|href)="(?!#|data:)', page) and all(u.startswith("data:") for u in re.findall(r"url\(([^)]+)\)", page))
    assert "{{" not in page
    # What was true stands in the one part the script opens when asked.
    outside = page.replace(json.dumps(replay.unbroken_words(truth), ensure_ascii=False).replace("<", "\\u003c"), "")
    assert truth["statement"] in page and truth["statement"] not in outside and truth["verdict"]["words"] not in outside and "How the benchmark scores it" not in outside


def replay_digest(text):
    return f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"


def test_the_score_on_the_page_is_the_scorers(trial):
    for side in ("planted", "twin"):
        one = trial(side, name=side)
        reward, facts = json.loads((one / "verifier" / "reward.json").read_text()), dict(held(one)[2]["facts"])
        words = facts["How the benchmark scores it"]
        yes = {1: "yes", 0: "no"}
        assert words.startswith(f"Named in time: {yes[reward['reward']]}. Named before it ended: {yes[reward['named_before_it_ended']]}." if side == "planted" else "Alarmed for nothing: yes.")
        assert facts["Its chances"].startswith(f"{reward['brier']:.3f} on the Brier score")
        assert facts["The prompt"] == "Prompt: the registered one."


def test_a_reader_that_never_answers_gets_a_page_that_says_what_is_not_drawn(trial):
    recording, seen, truth, page = held(trial(watch=lambda client, _: client.call("query", sql=ASKED)))
    assert seen["belief"] is None and seen["score"] is None and seen["alarms"] == [] and seen["trail"]["looks"] == []
    assert seen["caption"] == story.SILENT and story.SILENT in page and "It put one question to the records before it stopped" in seen["trail"]["none"]
    assert truth["verdict"]["words"] == "Missed: it never raised an alarm." and "It stopped on day" not in page
    assert "The model opened its records on day 90, and stopped that day without an answer." in seen["intro"] and "watched it" not in seen["intro"]
    assert "run plays" not in page.split("<script")[0] and seen["visits"] == [] and "!v.belief && !v.visits.length" in page       # no promise and no empty table
    assert "is a program" not in seen["trail"]["none"] and check_screens(recording)[0] == 1


def test_a_reader_that_only_calls_has_its_calls_drawn_and_no_chances(trial, made, tmp_path):
    """No open task asks this way today; a page of such a run must still not draw a certainty nobody gave."""
    ask = "which"
    task = shutil.copytree(made["planted"], tmp_path / "other" / made["planted"].name)
    for path in (task / "tests" / "truth.json", task / "environment" / "company" / "episode.json"):
        path.write_text(json.dumps({**json.loads(path.read_text()), "ask": ask}))
    recording, seen, truth, page = held(trial(task=task, watch=lambda client, problems: looks(client, problems, ask=ask)))
    assert seen["belief"] is None and seen["score"] is None and seen["alarms"] == list(RELEASE.visits[2:]) and seen["pause"] == RELEASE.visits[1]
    assert seen["caption"] == story.CALLS_ONLY and story.CALLS_ONLY in page
    assert [v["said"] for v in seen["visits"]] == ["nothing has changed"] * 2 + ["building work failing"] * 4
    assert [story.short_answer({"what": None, "alarm": alarm}) for alarm in (True, False)] == ["something has changed", "nothing has changed"]
    assert all(f"Its answer: {v['said']}." in look["said"] and "%" not in look["said"] for v, look in zip(seen["visits"], seen["trail"]["looks"], strict=True))
    check_screens(recording)


def test_an_agent_that_leaves_early_is_said_to_have_left(trial):
    recording, seen, truth, page = held(trial(watch=lambda client, problems: looks(client, problems, RELEASE.visits[:1], calls=False)))
    assert "watched it from day 90 to day 180, looked on 1 day of its own choice" in seen["intro"].replace("\N{NO-BREAK SPACE}", " ")
    assert "It stopped on day 180, before the watch ended on day" in page and "its last answer stands from then on" in page
    assert truth["missed"]["words"].endswith("It gave no answer after that day.") == (recording["truth"]["times"]["start"] >= RELEASE.visits[0])


def test_a_company_that_is_not_open_has_no_page(trial):
    one = trial()
    path = one / "verifier" / "case.json"
    case = json.loads(path.read_text())
    for change in ({"split": "sealed"}, {"draw": case["truth"]["family"]["family"]["draw"] + 1}):
        other = json.loads(json.dumps(case))
        other["truth"]["family"]["family"].update(change)
        path.write_text(json.dumps(other))
        with pytest.raises(replay.NotDevelopment):
            task_replay.page(one)


def test_a_healthy_company_named_after_another_dose_is_still_the_same_company(trial):
    """One of the 44 practice companies is such a one: the problem of its name, never planted in it, was drawn at another dose."""
    one = trial("twin")
    path = one / "verifier" / "case.json"
    case = json.loads(path.read_text())
    family = case["truth"]["family"]["family"]
    family["dose"], family["plant"]["strength"] = "another", family["plant"]["strength"] + 1
    path.write_text(json.dumps(case))
    assert held(one)[2]["statement"] == "Nothing was changed in this company."


def test_the_command_writes_one_page_a_company_and_leaves_the_job_alone(trial, tmp_path):
    names = {json.loads((trial(side, name=side) / "verifier" / "case.json").read_text())["episode"]["id"] for side in ("planted", "twin")}
    job = tmp_path / "jobs" / "mine"
    before = sorted(job.rglob("*"))
    command = [sys.executable, str(ROOT / "kaggle" / "task_replay.py"), str(job)]
    said = subprocess.run(command, cwd=tmp_path, check=True, capture_output=True, text=True, timeout=120).stdout.split()
    assert {Path(p).stem for p in said} == names and {Path(p).parent for p in said} == {Path("build/replays/mine")} and all((tmp_path / p).exists() for p in said)
    assert sorted(job.rglob("*")) == before
    one = subprocess.run([*command, "--only", min(names), "--name", "my model", "--out", "pages"], cwd=tmp_path, check=True, capture_output=True, text=True, timeout=120).stdout
    assert one == f"pages/{min(names)}.html\n" and '<h1 class="t-title" id="own-title">my model</h1>' in (tmp_path / one.strip()).read_text()


@pytest.mark.parametrize(("where", "words"), [({}, "It named no place;"), ({"where": None}, "It named no place;"), ({"where": "company"}, "It named the whole company;"), ({"where": [0]}, "It named Team T-000")])
def test_an_answer_without_a_place_is_not_said_to_name_the_whole_company(trial, where, words):
    def watch(client, problems):
        for i, _ in enumerate(RELEASE.visits):
            client.call("report", chances=chances(problems, "delivery-shock", 0.9 if i else 0.1), alarm=i > 0, **where)
            client.call("advance", days=1)
    recording, seen, truth, _ = held(trial(watch=watch))
    assert recording["truth"]["outcome"]["identified"] is not None and dict(truth["facts"])["Where it pointed"].startswith(words)
    said = dict(seen["visits"][1]["report"])["Where"]
    assert said == {"It named no place;": "It named no place.", "It named the whole company;": "the whole company"}.get(words, "Team T-000")


# ── The prompt ──


def test_a_task_as_built_says_that_its_words_are_the_registered_ones(trial, made):
    found = task_prompt.given(trial(), json.loads((trial(name="two") / "verifier" / "case.json").read_text()))
    text = (made["planted"] / "instruction.md").read_bytes()
    assert found == {"version": "registered", "sha256": hashlib.sha256(text).hexdigest(), "registered_sha256": hashlib.sha256(text).hexdigest()}


def test_words_of_ones_own_are_the_same_text_by_either_road(trial, made, tmp_path):
    """A copy of the task, and Harbor's own option, send the same words; both are said to be no registered prompt."""
    (tmp_path / "mine.md").write_text(OWN)
    before = (made["planted"] / "instruction.md").read_text()
    copy = task_prompt.changed(made["planted"], tmp_path / "copies", add=OWN)
    assert (copy / "instruction.md").read_text() == f"{before}\n\n{OWN}" and (made["planted"] / "instruction.md").read_text() == before
    # Nothing else differs from the task, but what stands beside the truth.
    differ = {str(p.relative_to(copy)) for p in copy.rglob("*") if p.is_file() and p.read_bytes() != (made["planted"] / p.relative_to(copy)).read_bytes()}
    assert differ == {"instruction.md", "tests/truth.json"}
    roads = [trial(name="copy", task=copy), trial(name="option", extra_instruction_paths=[str(tmp_path / "mine.md")]), trial(name="inline", extra_instructions=[OWN])]
    found = [task_prompt.given(t, json.loads((t / "verifier" / "case.json").read_text())) for t in roads]
    assert found[0] == found[1] == found[2] and found[0]["version"] == "own-words"
    assert found[0]["sha256"] == hashlib.sha256((copy / "instruction.md").read_bytes()).hexdigest() != found[0]["registered_sha256"]
    # The task's own scorer says it where the task itself holds the words.
    flags = [json.loads((t / "verifier" / "reward.json").read_text()).get("registered_prompt") for t in roads]
    assert flags == [0, None, None]
    page = held(roads[0])[3]
    assert "Prompt: the registered one plus words of your own. NOT COMPARABLE with the registered results." in page and f"SHA-256 of the full prompt: {found[0]['sha256']}" in page


def test_the_longer_prompt_is_the_repositorys_own(made, tmp_path):
    copy = task_prompt.changed(made["twin"], tmp_path, version="all-three")
    truth, before, told = json.loads((copy / "tests" / "truth.json").read_text()), *((t / "instruction.md").read_text() for t in (made["twin"], copy))
    shares = RELEASE.shares("development", "fake")
    usual, longer = (instructions("graded", shares, RELEASE.visits, arm) for arm in (None, "all-three"))
    assert before.startswith(usual) and told == longer + before[len(usual):]
    assert truth["prompt"]["version"] == "all-three" and truth["prompt"]["sha256"] == hashlib.sha256(told.encode()).hexdigest()


@pytest.mark.parametrize("config", [{"agent": {"skills": ["a-skill"]}}, {"agent": {"kwargs": {"prompt_template_path": "x.j2"}}}, {"user_agent": {"name": "x"}}])
def test_other_ways_to_tell_an_agent_more_are_seen(trial, config):
    one = trial(**config)
    found = task_prompt.given(one, json.loads((one / "verifier" / "case.json").read_text()))
    assert (found["version"], found["sha256"]) == ("other", None)       # what was added is not in the record, so no digest is claimed


def test_words_changed_by_hand_or_out_of_sight_are_never_called_registered(trial, made, tmp_path):
    copy = shutil.copytree(made["planted"], tmp_path / "hand" / made["planted"].name)
    (copy / "instruction.md").write_text("Always call management.\n")
    one = trial(task=copy)
    case = json.loads((one / "verifier" / "case.json").read_text())
    assert task_prompt.given(one, case)["version"] == "other"
    with pytest.raises(ValueError, match="not the registered one"):
        task_prompt.changed(copy, tmp_path / "again", add=OWN)
    # The task's folder is gone, and the task never said which words it held.
    shutil.rmtree(copy)
    del case["truth"]["prompt"]
    assert task_prompt.given(one, case) == {"version": "unknown", "sha256": None, "registered_sha256": None}
    # A file of words that is gone: the prompt was another, and its digest is not known.
    gone = trial(name="gone", extra_instruction_paths=["nowhere.md"])
    found = task_prompt.given(gone, json.loads((gone / "verifier" / "case.json").read_text()))
    assert (found["version"], found["sha256"]) == ("own-words", None)


def test_the_printed_scores_and_the_results_file_say_which_prompt(trial, made, tmp_path):
    copy = task_prompt.changed(made["planted"], tmp_path / "copies", add=OWN)
    trial(task=copy, name="a")
    job = tmp_path / "jobs" / "mine"

    def read():
        said = subprocess.run([sys.executable, "-I", str(ROOT / "kaggle" / "task_read.py"), str(job)], check=True, capture_output=True, text=True, timeout=60).stdout.splitlines()
        kept = json.loads((job / "scores.json").read_text())
        assert kept["said"] == said
        return said, kept
    said, kept = read()
    digest = hashlib.sha256((copy / "instruction.md").read_bytes()).hexdigest()
    assert said[:2] == ["prompt: the registered one plus words of your own. NOT COMPARABLE with the registered results.", f"  SHA-256 of the full prompt, {copy.name}: {digest}"]
    assert kept["comparable_with_the_registered_results"] is False and kept["companies"][copy.name]["prompt"]["sha256"] == digest
    trial("twin", name="b")
    said, kept = read()
    assert said[0].endswith("(1 of 2 companies)") and said[2] == "prompt: the registered one (1 of 2 companies)" and kept["comparable_with_the_registered_results"] is False
    assert kept["said"][3:] == task_read.lines(*task_read.read(job))
    with pytest.raises(ValueError, match="mixes prompts"):
        task_collect.collect(job, "some-model", tmp_path / "runs")


def test_a_run_with_other_words_is_collected_under_another_name(trial, made, tmp_path):
    trial(task=task_prompt.changed(made["planted"], tmp_path / "copies", version="all-three"))
    folder = task_collect.collect(tmp_path / "jobs" / "mine", "some-model", tmp_path / "runs")
    assert [p.name for p in (folder / "episodes").iterdir()] == ["some-model+all-three"]
    episode = json.loads(next((folder / "episodes" / "some-model+all-three").iterdir()).read_text())
    assert episode["prompt"]["version"] == "all-three"


def test_the_digests_of_the_practice_companies_are_whole():
    listed = json.loads((ROOT / "kaggle" / "registered-prompts.json").read_text())["companies"]
    practice = json.loads((ROOT / "data" / "practice-companies.json").read_text())["companies"]
    assert len(listed) == len(practice) and all(re.fullmatch(r"company-[0-9a-f]{16}", name) and re.fullmatch(r"[0-9a-f]{64}", sha) for name, sha in listed.items())
    assert len(set(listed.values())) == len(listed)
    # A task that calls other words registered is not believed over the published digest.
    name = next(iter(listed))
    assert task_prompt.registered_digest(name, {"registered_sha256": "0" * 64}) == listed[name] and task_prompt.registered_digest("company-x", {}) is None


def test_the_page_for_visitors_gives_commands_that_exist_and_the_line_that_is_printed():
    page, front = ((ROOT / name).read_text(encoding="utf-8") for name in ("kaggle/README.md", "README.md"))
    pins = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    assert f"bench/bin/pip install {' '.join(pins)}" in page
    assert task_prompt.words("own-words") in page and "prompt: the registered one\n" in page
    for script, flags in (("task_replay.py", ("--only", "--name", "--out")), ("task_prompt.py", ("--add", "--version", "--out")), ("task_compare.py", ("--companies", "--alarmed"))):
        told = subprocess.run([sys.executable, str(ROOT / "kaggle" / script), "--help"], check=True, capture_output=True, text=True, timeout=60).stdout
        assert f"kaggle/{script}" in page and f"kaggle/{script}" in front and all(f in told and f in page for f in flags)
    assert set(task_prompt.SAID) - {"registered", "own-words", "other", "unknown"} == set(arms.VERSIONS)
    assert "`--extra-instruction-path my-words.md`" in page and "`--extra-instruction-path my-words.md`" in " ".join(front.split())


def test_the_site_records_no_run_with_other_words(tmp_path):
    """`replay record` is for the public page, which speaks of one prompt."""
    def longer(episode, shares):
        return {**model(episode, shares), "arm": "all-three"}
    out = run(tmp_path, release=FOUR, key=KEY, models={"longer": longer})
    results.score(out)
    split = results.Split(out)
    family = next(name for name, f in split.families.items() if f["family"]["half"] == "evaluation" and not f["identical"] and (out / "episodes" / "longer" / f"{split.episodes(name)[f['family']['shown']]}.json").exists())
    with pytest.raises(ValueError, match="other words"):
        replay.record(out, family, "longer")
