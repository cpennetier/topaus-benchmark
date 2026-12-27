"""Every sentence the page can show of a recorded company, held against the facts it was built from.

One test builds every recording of the repository, with every answer a visitor can give on every day of the watch, and
asserts what must hold between the sentences of one screen: two sentences that name a day for the same event give the same
day; "never" is said only where the fact is absent; "before", "after" and "on" agree with the days printed beside them;
every count of the main page is the count of the list or figure it describes."""
import html
import json
import math
import re
import sqlite3
import statistics

from topaus_bench import changes, design, observables, replay, signals, story, trail
from topaus_bench.env import NONE
from topaus_bench.scoring import TIMELY_DAYS

DAY = re.compile(r"\bday (\d+)")


def count(words: str) -> int:
    return 1 if words in ("one", "1") else int(words)


def recordings():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(replay.RECORDINGS.glob("*.json"))]


def first_right(outcome):
    """The day a reader named the right problem: at its first call, or after a first call for another problem."""
    return outcome.get("identified") if outcome.get("identified") is not None else outcome.get("corrected")


def check_call(words, pick, day, problem, start, readable, outcome, alarms, who, where):
    """One sentence about the visitor's call on one day, against the facts."""
    named, later = outcome.get("identified"), outcome.get("corrected")
    says = lambda pattern: re.search(pattern, words)  # noqa: E731
    if problem is None:
        assert ("A false alarm" in words) == (pick != NONE), where
        return
    false_alarm = pick != NONE and day <= start         # the scorer's rule: a day has seen only the days before it
    assert ("A false alarm" in words) == false_alarm, where
    # On the day a change starts nothing has changed "before": the call is a false alarm by the rule, and the sentence says the rule.
    assert ("before anything had changed" in words) == (false_alarm and day < start) and ("by the benchmark’s rule" in words) == (false_alarm and day == start), where
    if m := says(r"You named it on day (\d+)"):
        assert int(m[1]) == day and pick == problem and day > start, where
    if m := says(r"It began (\w+) days? later"):
        assert day + count(m[1]) == start, where
    if m := says(r"had begun (\w+) days? before"):
        assert day - count(m[1]) == start, where
    if m := says(r"saw it only from day (\d+)"):
        assert int(m[1]) == readable and day < readable, where
    if "never saw it" in words:
        assert readable is None, where
    if m := says(r"Day (\d+) was the first day the yardstick"):
        assert int(m[1]) == day == readable, where
    assert "That was the first day" not in words, where
    if m := says(r"had seen it for (\w+) days?"):
        assert day - count(m[1]) == readable, where
    assert ("You missed it" in words) == (pick == NONE and readable is not None and day > readable + TIMELY_DAYS), where
    if m := says(rf"(\w+) days? before {re.escape(who)}\."):
        assert named is not None and day + count(m[1]) == named, where
    if m := says(rf"(\w+) days? after {re.escape(who)}\."):
        assert named is not None and day - count(m[1]) == named, where
    if f"the day {who} did" in words:
        assert day == named, where
    if m := says(r"named the right one on day (\d+), which the benchmark does not count"):
        assert named is None and int(m[1]) == later, where
    if "never called management" in words:
        assert not alarms and named is None and later is None, where
    if "called management and never named it" in words:
        assert alarms and named is None and later is None, where
    assert not re.search(r"never did\b", words), where


def check_screens(r):
    """Every sentence of one recording's screens, against its facts and each other. How many screens, and how many calls of a visitor."""
    screens = calls = 0
    known, last = r["truth"], r["release"]["horizon"]
    times, plant = known["times"], known["plant"]
    for side in replay.met(r):
        company, where = r["companies"][side], f"{r['family']['id']} {r['investigator']['name']} {side}"
        other = r["companies"]["twin" if side == "planted" else "planted"]
        seen, found = replay.view(r, side), replay.truth(r, side)
        outcome = (known["outcome"] or {}) if side == "planted" else {}
        problem, who = (plant["problem"] if side == "planted" else None), seen["who"]
        start, readable = (times["start"], times["readable"]) if side == "planted" else (None, None)
        screens += 1

        # Every call a visitor could make on every day of the watch, and the one the page prints.
        for day in range(seen["first"], last + 1):
            for pick in [NONE, *company["possible"]]:
                words = story.yours(pick, day, problem, start, readable, outcome.get("identified"), who, outcome.get("corrected"), bool(company["alarms"]))
                check_call(words, pick, day, problem, start, readable, outcome, company["alarms"], who, f"{where} day {day} {pick}: {words}")
                calls += 1
        assert found["yours"] == {pick: story.yours(pick, seen["pause"], problem, start, readable, outcome.get("identified"), who, outcome.get("corrected"), bool(company["alarms"]))
                                  for pick in [NONE, *company["possible"]]}, where

        # Every day printed on the screen is a day of this company's own facts.
        shortfall = known["shortfall"]
        allowed = {seen["first"], last, seen["pause"], *company["alarms"], *other["alarms"], *(v["day"] for v in seen["visits"]),
                   *(x for x in (story.closed(company), story.closed(other)) if x)}
        if side == "planted":
            allowed |= {x for x in (start, plant["start"] + plant["duration"] - 1, readable, times["customer"], outcome.get("identified"), outcome.get("corrected"),
                                    outcome.get("detected"), outcome.get("alarm"), shortfall.index(max(shortfall))) if x is not None}
        sentences = [found["statement"], found["verdict"]["words"], *(words for _, words in found["facts"]), *(m["words"] for m in found.get("marks", [])),
                     found["other"]["finding"], *found["yours"].values(), *([seen["closed"]["words"]] if seen["closed"] else [])]
        for words in sentences:
            for day in map(int, DAY.findall(words)):
                assert day in allowed, f"{where}: day {day} is no fact of this company: {words}"

        verdict, facts = found["verdict"]["words"], dict(found["facts"])
        if side == "twin":
            assert found["statement"] == "Nothing was changed in this company." and ("stayed quiet" in verdict) == (not company["alarms"]), where
            assert all("change cost" not in words for words in facts.values()), where
            continue

        # The marks, the facts and the verdict name the same day for the same event.
        for mark in found["marks"]:
            assert mark["day"] == times[mark["kind"]] and mark["words"].endswith(f"day {mark['day']}"), where
        assert f"from day {plant['start']} to day {plant['start'] + plant['duration'] - 1}" in facts["The change"] and plant["start"] == start, where
        if m := re.search(r"saw it only from day (\d+)", facts["When the yardstick saw it"]):
            assert int(m[1]) == readable, where
        assert ("never saw it" in facts["When the yardstick saw it"]) == (readable is None), where
        right = first_right(outcome)
        earlier = re.search(r"(\w+) days? before the yardstick could", facts["When the yardstick saw it"])
        assert bool(earlier) == (right is not None and readable is not None and right < readable), where
        if earlier:
            assert count(earlier[1]) == readable - right, where
        if m := re.search(r"named the right problem on day (\d+)", verdict):
            assert int(m[1]) == outcome["identified"] == found["gold"], where
        if m := re.search(r"rang on day (\d+) for another problem, and named the right one on day (\d+)", verdict):
            assert outcome["identified"] is None and int(m[1]) == outcome["detected"] and int(m[2]) == outcome["corrected"], where
        if m := re.search(r"(\w+) days? (before|after) the first lost sale", verdict):
            assert times["customer"] - outcome["identified"] == (count(m[1]) if m[2] == "before" else -count(m[1])), where
        if "the day of the first lost sale" in verdict:
            assert times["customer"] == outcome["identified"], where
        assert found["gold"] == outcome.get("identified"), where

        # "Never" is said only where the fact is absent.
        for words in sentences:
            for clause in re.findall(r"[^.:;]*\bnever\b[^.:;]*", words):
                if "never raised an alarm" in clause or "never called management" in clause:
                    assert not company["alarms"], f"{where}: {clause}"
                elif "never named" in clause:
                    assert right is None, f"{where}: {clause}"
                elif "never saw it" in clause:
                    assert readable is None, f"{where}: {clause}"
                elif "never shown that company" in clause:
                    assert other["by"] != r["investigator"]["name"], f"{where}: {clause}"
                elif "never cost a sale" in clause:
                    assert times["customer"] is None, f"{where}: {clause}"
                else:
                    raise AssertionError(f"{where}: a 'never' with no fact behind it: {clause}")
    return screens, calls


def test_the_sentences_of_one_screen_agree_with_the_facts_and_with_each_other():
    counted = [check_screens(r) for r in recordings()]
    assert sum(screens for screens, _ in counted) > len(counted) and sum(calls for _, calls in counted) > 100_000


def test_the_scene_and_every_count_of_the_main_page_agree_with_their_lists(tmp_path):
    replay.build(replay.RECORDINGS, tmp_path / "out")
    data = tmp_path / "out" / "data"
    # A figure's spaces do not break on the page; here they are read as spaces.
    seen, revealed, index = (json.loads((data / name).read_text().replace("\N{NO-BREAK SPACE}", " ")) for name in ("scene.json", "after/scene.json", "index.json"))
    board = json.loads(replay.SCORES.read_text())
    played = {r["investigator"]["name"]: r for r in recordings() if r.get("scene")}
    stop, known = seen["stop"], next(iter(played.values()))["truth"]
    start, readable = known["times"]["start"], known["times"]["readable"]
    facts = {}
    for adviser in seen["advisers"]:
        r = played[adviser["by"]]
        company, outcome = r["companies"]["planted"], r["truth"]["outcome"]
        back = next((x["visit"] for x in company["reports"] if company["alarms"] and x["visit"] > company["alarms"][0] and x["visit"] not in company["alarms"]), None)
        facts[adviser["name"]] = {"first": company["alarms"][0] if company["alarms"] else None, "right": outcome["identified"], "later": outcome["corrected"], "back": back}

    # The title after the choice gives each adviser the day of its own first right call, and a day to nobody else.
    for name, fact in facts.items():
        said = re.search(rf"{re.escape(name)} on day (\d+)", revealed["title"])
        assert (int(said[1]) if said else None) == fact["right"], name
    assert revealed["named"] == sum(f["right"] is not None for f in facts.values())

    # Each verdict: its days are the advisers' own, and "ahead", "more" and "waited" agree with them.
    assert set(revealed["verdicts"]) == {c["key"] for c in seen["choices"]}
    for key, verdict in revealed["verdicts"].items():
        words = f"{verdict['title']} {verdict['words']}"
        assert re.search(r"\$[\d,]+", words), key
        for name, fact in facts.items():
            for pattern, value in ((r"took its call back on day (\d+)", fact["back"]), (r"called management on day (\d+)", fact["first"]),
                                   (r"named the right (?:one|problem) on day (\d+)", fact["later"]), (r"said the same on day (\d+)", fact["right"])):
                if m := re.search(rf"{re.escape(name)} (?:[\w ,]+?, )?{pattern}", words):
                    assert int(m[1]) == value, f"{key}: {name}: {m[0]}"
            if m := re.search(rf"{re.escape(name)} needed (\w+) days? more", words):
                assert stop + count(m[1]) == fact["right"], key
        if m := re.search(r"You moved on day (\d+)", words):
            assert int(m[1]) == stop, key
        if m := re.search(r"saw it only from day (\d+)\. You were (\w+) days? (ahead of|behind) it", words):
            assert int(m[1]) == readable and readable - stop == (count(m[2]) if m[3] == "ahead of" else -count(m[2])), key
        if m := re.search(r"You waited (\w+) days?", words):
            assert stop + count(m[1]) == min(f["first"] for f in facts.values() if f["first"] is not None and f["first"] > stop), key
        if m := re.search(r"From day (\d+)", words):
            assert int(m[1]) == start, key
        for clause in re.findall(r"[^.]*\bnever\b[^.]*", words):
            who = next(name for name in facts if name in clause)
            assert facts[who]["right" if "named" in clause else "first"] is None and (facts[who]["later"] is None or "took its call back" in clause), clause

    # What the problem had cost, day by day: the days in order, each a day of the scene's own facts.
    days = [row["day"] for row in revealed["cost"]["rows"]]
    own = {start, readable, stop, known["plant"]["start"] + known["plant"]["duration"], seen["last"], *(v for f in facts.values() for v in f.values() if v is not None)}
    assert days == sorted(days) and set(days) <= own

    # The counts of the main page are the counts of what they describe.
    rule = re.search(r"Among the (\d+) companies with a problem that all (\d+) models read.* (\d+) of the (\d+) qualify", seen["rule"])
    assert int(rule[2]) == len(seen["advisers"]) == sum(row["model"] for row in board["rows"]) and rule[1] == rule[4] and int(rule[3]) <= int(rule[1])
    struck, quiet = len(board["rows"][0]["struck"]), len(board["rows"][0]["quiet"])
    assert board["title"].startswith(f"{len(board['rows'])} readers, the same {struck + quiet} companies.")
    assert f"the same {struck} companies with a problem and the same {quiet} without" in board["shows"] and f"read {len(board['rows'])} times" in board["shows"]
    # The rule counts every company with a problem that the models read; the figure leaves out those the yardstick never saw, and says how many.
    left = re.search(r"(One company|\d+ companies) more had a problem that every model read and the yardstick program never saw", board["shows"])
    assert int(rule[1]) == struck + (0 if not left else 1 if left[1] == "One company" else int(left[1].split()[0]))
    for row in board["rows"]:
        assert len(row["struck"]) == struck and len(row["quiet"]) == quiet
        assert f"in {sum(row['struck'])} of the {struck} companies" in row["named"] and f"in {sum(row['quiet'])} of the {quiet} companies" in row["rang"]
    hits, calls = [sum(row["struck"]) for row in board["rows"]], [sum(row["quiet"]) for row in board["rows"]]
    assert f"in {min(hits)} to {max(hits)} of the {struck}" in board["title"] and f"in {min(calls)} to {max(calls)} of the {quiet}" in board["title"]

    # The list of replays says how many companies it holds and on how many each reader is recorded, counted from the list.
    assert index["replays"].replace("\N{NO-BREAK SPACE}", " ").startswith(f"{len(index['cases'])} practice companies are recorded here.")
    readers = {}
    for case in index["cases"]:
        for by in case["by"]:
            readers[by["words"].split(",")[0]] = readers.get(by["words"].split(",")[0], 0) + 1
    for name, companies in readers.items():
        assert f"{name} on {companies}" in index["replays"], name
    assert len(re.findall(r" on \d+", index["replays"])) == len(readers)


def built(tmp_path):
    """The built main page as a visitor reads it, its spaces made one, and its folder of data."""
    replay.build(replay.RECORDINGS, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style|svg|template)\b.*?</\1>", " ", page, flags=re.S)))
    return re.sub(r"\s+", " ", text), tmp_path / "out" / "data"


def test_the_page_promises_to_replay_only_what_is_recorded(tmp_path):
    text, data = built(tmp_path)
    board, index = json.loads(replay.SCORES.read_text()), json.loads((data / "index.json").read_text())
    met = {tuple(c) for c in board["companies"]}
    recorded, models = {}, {row["name"] for row in board["rows"] if row["model"]}
    for r in recordings():
        for side in replay.met(r):
            recorded.setdefault((r["family"]["id"], side), set()).add(r["investigator"]["name"])
    held = met & set(recorded)
    # The practice figures count these companies, and those that can be replayed are counted from the recordings.
    unseen = len(met) - len(board["rows"][0]["struck"]) - len(board["rows"][0]["quiet"])
    assert unseen >= 0 and sum(side == "twin" for _, side in met) == len(board["rows"][0]["quiet"])
    assert f"every model read the same {len(met)} companies, all open. {len(held)} of them can be replayed at the end of this page." in text
    assert len(held) < len(met) and "open and can be replayed" not in text and "the companies you can replay" not in text
    # The list of replays: how many it holds, how many of the practice figure's, and what the others are.
    more = set(recorded) - met
    assert index["replays"].replace("\N{NO-BREAK SPACE}", " ").startswith(f"{len(recorded)} practice companies are recorded here. {len(held)} of them are among the {len(met)} practice companies")
    assert len(recorded) == len(index["cases"]) and f"The other {len(more)} are the healthy copies of {len(more)} of those, built without their problem, and no model read them." in index["replays"].replace("\N{NO-BREAK SPACE}", " ")
    assert all(side == "twin" and (family, "planted") in held and not recorded[(family, side)] & models for family, side in more)


def test_a_company_with_a_problem_is_counted_in_its_own_run(tmp_path):
    text, _ = built(tmp_path)
    counts, met = json.loads(replay.FIRST.read_text())["counts"], json.loads(replay.SCORES.read_text())["companies"]
    struck = sum(side == "planted" for _, side in met)
    assert f"in {counts['struck']} of the {counts['companies_met_by_each_model']} closed companies, and in {struck} of the {len(met)} practice companies" in text
    # "Half" is what every reader is told, and is said of no run.
    told = " ".join((replay.ROOT / "prompts" / "watch.md").read_text(encoding="utf-8").split())
    assert "In about half of the companies you could be given, nothing of the kind ever happens." in told
    assert re.findall(r"[^.,]*\bhalf of the companies\b[^.,]*", text) == [" The fact The models The rival The rival told three more facts The trained program About half of the companies have a problem"]


def test_each_reader_and_each_program_is_said_to_do_what_it_does(tmp_path):
    text, _ = built(tmp_path)
    # A model chooses its days, a program reads all of them.
    for r in recordings():
        company, last = r["companies"][replay.met(r)[0]], r["release"]["horizon"]
        if company["daily"]:
            assert company["daily"]["days"] == list(range(company["reports"][0]["visit"], last + 1))
        else:
            assert len(company["reports"]) < last + 1 - company["reports"][0]["visit"]
    assert "An AI model looks on the days it chooses; a short program reads every day." in text and "day after day" not in text
    assert not re.search(r"on the days it chooses[^.;]*short program", text)
    # The rival is told less than the models of a change, and is handed the figures; the yardstick is told which problem and where.
    words = " ".join((replay.ROOT / "prompts" / "watch.md").read_text(encoding="utf-8").split())
    assert "it begins between day 120 and day 450" in words and "at least one and a half times worse, and it stays so for about half a year" in words
    assert (changes.ANY.starts[0], changes.ANY.starts[-1] > 450, changes.ANY.factors[0] < 1.5, changes.ANY.lasts) == (90, True, True, None)
    assert "told nothing" not in text and "what every reader is told" not in text and "The models know three facts that the rival does not: between which days a problem can start, how much worse it makes things at the least, and how long it lasts." in text
    assert "A small program that is told the answer: which problem to look for, and where." in text


def test_the_trial_of_forecasts_is_told_as_it_came_out(tmp_path):
    text, _ = built(tmp_path)
    tried = json.loads(replay.FORECASTS.read_text())
    plan = json.loads((replay.ROOT / "releases" / "anticipate.json").read_text())
    assert tried["companies"] == plan["per_cell"] * len(plan["study"]["recipes"]) * len(plan["study"]["decisions"]) and len(tried["models"]) == len(plan["forecasters"])
    assert "no AI has been asked" not in text and f"on {tried['companies']} companies open for practice, {' and '.join(m['name'] for m in tried['models'])} read the records" in text
    # "Better" only where the range leaves zero out.
    assert ("neither is shown to foresee" in text) == all(m["better_than_the_usual"]["low"] <= 0 for m in tried["models"])
    ahead = {**tried, "models": [{**tried["models"][0], "better_than_the_usual": {"value": 0.2, "low": 0.1, "high": 0.3}}, tried["models"][1]]}
    assert f"and {ahead['models'][0]['name']} foresaw the effect" in story.forecasts(ahead)


MARK = re.compile(r"blue|gold|gr[ea]y|black line|dashed|hairline|square|\bbar\b|named above", re.IGNORECASE)      # a word that points at a drawn mark


def test_no_legend_names_a_mark_that_is_not_drawn_and_no_replay_says_half():
    script = (replay.SITE / "site.js").read_text(encoding="utf-8")
    assert "legend.filter(([mark]) => plot.querySelector(`.${mark}`))" in script     # the script says a mark's sentence only while the mark is drawn
    healthy = 0
    for r in recordings():
        for side in replay.met(r):
            seen, found = replay.view(r, side), replay.truth(r, side)
            where = f"{r['family']['id']} {r['investigator']['name']} {side}"
            # A model's own words (its answers as it gave them, and its notes, which stand folded under a line that says whose they are) are not the page's.
            printed = {**seen, "visits": [visit["finding"] for visit in seen["visits"]], "trail": {**seen["trail"], "looks": [{**look, "note": None} for look in seen["trail"]["looks"]]}}
            assert not re.search(r"\bhalf\b", json.dumps([printed, found], ensure_ascii=False), re.IGNORECASE), where
            # Outside the legend no sentence of the figure points at a mark; inside it, each sentence is tied to a mark the script draws.
            for words in (*seen["shows"].values(), seen["caption"], seen["cue"], seen["note"]):
                assert not MARK.search(words), f"{where}: {words}"
            for mark, words in (*seen["legend"], *found["legend"]):
                assert MARK.search(words) and re.search(rf"class: [^}}\n]*\b{mark}\b", script), f"{where}: {mark}"
            # Before the truth nothing speaks of it; a healthy company has no true problem, so neither its line, its point nor its window is ever named.
            assert not {"gold", "window"} & {mark for mark, _ in seen["legend"]} and "true" not in json.dumps(seen["legend"]), where
            if not found["changed"]:
                healthy += 1
                assert not {"gold", "window"} & {mark for mark, _ in found["legend"]} and found["gold"] is None and found["window"] is None, where
                assert found["answer"] == NONE and (seen["belief"] is None or seen["belief"]["answers"][0] == NONE), where
    assert healthy
    # On the roads the square stands on the costliest road, unless the visitor chose it.
    roads = json.loads(replay.ROADS.read_text())["revealed"]
    assert "square" not in roads["shows"] and [mark for mark, _ in roads["legend"]] == ["you"]


# ── The marks of a replay ──


def test_the_bar_the_gold_point_and_the_programs_score_are_what_the_page_says(tmp_path):
    text, data = built(tmp_path)
    early = 0
    for r in recordings():
        for side in replay.met(r):
            seen, found = replay.view(r, side), replay.truth(r, side)
            said = dict(found["legend"])
            # The bar runs from the yardstick's day, and a reader that named the problem before it is in time too.
            assert ("window" in said) == (found["window"] is not None)
            if found["window"]:
                first, last = found["window"]["from"], found["window"]["to"]
                assert first == r["truth"]["times"]["readable"] and last == min(first + TIMELY_DAYS, r["release"]["horizon"])
                assert f"covers the {last - first} days from the day the yardstick first saw it. Naming the problem before the bar, once it has begun, is in time too." in said["window"]
                if found["gold"] is not None and found["gold"] < first:
                    early += 1
                    assert found["gold"] > r["truth"]["times"]["start"] and found["verdict"]["words"].startswith("In time")
            # The gold point is the first call's, never a right name that came after a wrong one.
            assert found["gold"] == ((r["truth"]["outcome"] or {}).get("identified") if side == "planted" else None)
            if side == "planted":
                assert said["gold"] == f"The gold point is {story.GOLD.format(whose='its')}."
            # A program that gives chances draws a score made from them, and says so where it is drawn.
            if seen["by"] == story.FROM_CHANCES:
                assert "a score made from the chances the program works out for each problem" in seen["shows"]["machine"] and "The score itself is not a probability" in seen["caption"]
    assert early
    scene = json.loads((data / "scene.json").read_text())["shows"]
    assert f"a gold point is {story.GOLD.format(whose='an adviser’s')}." in scene and "first named it" not in scene
    assert "works out the chance that each possible problem has started, by Bayes’ rule" in text


# ── The trail: what a model did before each answer ──


def times_said(line: str) -> int:
    """How many questions one line of a look stands for."""
    m = re.search(r" \((?:twice|(\d+) times)\)\.$", line)
    return 1 if not m else int(m[1] or 2)


def records_of(day: int):
    """A small company's records up to a day, with a row of every kind in every table that a problem shows in."""
    file = {f.table: f for f in observables.files().values() if f.permitted}
    columns = {t: [c.get("as", n) for n, c in f.columns.items() if c["permitted"]] for t, f in file.items()}
    rows = {t: [] for t in file}

    def add(table, **values):
        rows[table].append({"row": len(rows[table]), **{c: values.get(c, (len(rows[table]) * 7 + i) % 5 + 1) for i, c in enumerate(columns[table])}})
    for q in range(8):
        add("queues", day=0, queue=q, owner_family=1, owner=q, kind=q % 2)
        add("teams", team=q, kind=q % 2, status=1, lead=q, size=9)
        add("customers", customer=q, team=q)
        add("roster", person=q, team=q, function=q % 4)
    for d in range(day):
        for change in range(4):
            add("contracts", day=d, change=change, customer=(d + change) % 8)
        for arg in range(2):
            add("operations_events", day=d, kind=2, arg=arg, entity=d % 8)
        add("operations_events", day=d, kind=1)
        for kind in range(13):
            add("company_log", day=d, kind=kind, figure=0.9 if kind == 9 else None)
        for q in range(8):
            add("activity", day=d, what=1, owner=2, entity=q, n=9, done=90, failed=(d + q) % 3, returned=(d + q) % 3)
        for table in set(file) - {"contracts", "operations_events", "company_log", "activity", "queues", "teams", "customers", "roster", "projects"}:
            if "day" in columns[table]:
                add(table, day=d)
    return columns, rows


def answers_of(questions, columns, rows):
    """What each question brings back from these records: the statements as the model wrote them, run by SQLite."""
    base = sqlite3.connect(":memory:")

    class Gather:
        def __init__(self):
            self.values = []

        def step(self, value):
            if value is not None:
                self.values.append(value)

    base.create_aggregate("median", 1, type("Median", (Gather,), {"finalize": lambda s: statistics.median(s.values) if s.values else None}))
    base.create_aggregate("stdev", 1, type("Stdev", (Gather,), {"finalize": lambda s: statistics.stdev(s.values) if len(s.values) > 1 else None}))
    base.create_function("ln", 1, lambda x: None if x is None or x <= 0 else math.log(x))
    for table, names in columns.items():
        base.execute(f'create table {table} ("row" integer, {", ".join(chr(34) + n + chr(34) for n in names)})')
        base.executemany(f"insert into {table} values ({', '.join('?' * (len(names) + 1))})", [tuple(r[c] for c in ("row", *names)) for r in rows[table]])
    return [base.execute(sql).fetchall() for sql in questions]


def shows_the_problem(table, row, problem):
    """Whether a row is one of those in which the page says a problem shows."""
    if problem in story.KIND_OF_WORK:
        return table == "activity" and row["what"] == 1 and row["entity"] % 2 == story.KIND_OF_WORK[problem]
    return any(table == t and (code is None or row[trail.CODED[t]] == code) for t, code in story.SHOWS_IN[problem][1])


def test_every_kind_of_record_is_named_as_the_records_own_codes_name_it():
    files = {f.table: f for f in observables.files().values() if f.permitted}
    assert set(story.SUBJECTS) == set(files) == set(trail.tables())
    # One word of the code's own description that the page's name for it must hold: the names may be plainer, never another thing's.
    holds = {("company_log", 0): "hire", ("company_log", 1): "started", ("company_log", 2): "closed", ("company_log", 3): "failed", ("company_log", 4): "loan", ("company_log", 5): "plan",
             ("company_log", 6): "cut", ("company_log", 7): "split", ("company_log", 8): "project", ("company_log", 9): "market", ("company_log", 10): "pay survey", ("company_log", 11): "team",
             ("company_log", 12): "project", ("operations_events", 1): "escalation", ("operations_events", 2): "renewal", ("people", 0): "notice", ("people", 1): "depart", ("people", 2): "arriv",
             ("people", 3): "promot", ("people", 4): "lead"}
    for table, (_, _, kinds) in story.SUBJECTS.items():
        for code, name in kinds.items():
            said = files[table].codes[trail.CODED[table]][str(code)]
            if table == "contracts":
                assert name == said
            elif table == "activity":
                assert (said == "work") == ("tasks" in name)
            else:
                assert holds[table, code] in said and holds[table, code] in name, (table, code)
    # The rows in which a problem is said to show are those the benchmark's own programs read for it (`signals.Signals`).
    read = {"sales-stop-closing": signals._SIGNED, "market-turns-cold": signals._SIGNED, "customers-harder-to-keep": signals._LOST, "fewer-projects": signals._PROJECT_ARRIVED,
            "hiring-stalls": signals._HIRE_COMMITTED}
    for problem, code in read.items():
        assert story.SHOWS_IN[problem][1][0][1] == code, problem
    assert set(story.SHOWS_IN) == set(design.PROBLEMS) and {p: k.work for p, k in design.PROBLEMS.items() if p in story.KIND_OF_WORK} == story.KIND_OF_WORK


def test_every_look_of_a_trail_is_what_the_recording_holds_of_that_day_and_nothing_later():
    looks = questions = 0
    for r in recordings():
        side = replay.met(r)[0]
        company, seen = r["companies"][side], replay.view(r, side)
        told, where = seen["trail"], f"{r['family']['id']} {r['investigator']['name']}"
        if seen["belief"] is None:
            assert told["looks"] == [] and "runs the same calculation on every day" in told["none"] and "leaves no trail" in told["none"], where
            continue
        assert told["none"] is None and [look["day"] for look in told["looks"]] == [report["visit"] for report in company["reports"]], where
        for i, (look, report) in enumerate(zip(told["looks"], company["reports"], strict=True)):
            looks += 1
            day, at = look["day"], f"{where} day {look['day']}"
            events = [e for e in company["events"] if e["visit"] == day]
            sql = [e["action"]["sql"] for e in events if e["action"]["type"] == "query"]
            answered = next(k for k, e in enumerate(events) if e["action"]["type"] == "report")
            before = [e for e in events[:answered] if e["action"]["type"] == "query"]
            questions += len(sql)
            # The counts: the bar's, the sentence's and the list's.
            more = look["more"]["questions"] if look["more"] else []
            assert look["count"] == len(sql) and sum(map(times_said, [*look["questions"], *more])) == len(before), at
            # Beyond the first lines, the others are all there to open, under their own count.
            if more:
                left = sum(map(times_said, more))
                assert len(look["questions"]) == story.MANY and look["more"]["words"] == ("And one more question" if left == 1 else f"And {left} more questions"), at
            # A look that speaks of the market figure says what it is, and no other look does.
            speaks = any("market figure" in words.lower() for words in (*look["questions"], *more, look["cited"]))
            assert look["terms"] == (story.MARKET_WORDS if speaks else None), at
            said = re.search(r"it put (\w+) questions? to the records", look["asked"])
            assert (int(said[1]) if said and said[1].isdigit() else 1 if said and said[1] == "one" else 0) == len(before), at
            failed = sum(not e["observation"]["ok"] for e in before)
            assert ("failed" in look["asked"]) == bool(failed) and (failed < 2 or f"{failed} of which failed" in look["asked"]), at
            assert ("After that answer" in look["said"]) == (len(sql) > len(before)), at
            # Every line is one of that day's questions, and says of it only what it says: its tables, its kinds of row, its days, its teams.
            lines = {re.sub(r" \((?:twice|\d+ times)\)\.$|\.$", "", line) for line in (*look["questions"], *more)}
            assert lines <= {story.asked(e["action"]["sql"]) for e in before}, at
            for statement in sql:
                words, read, text = story.asked(statement), trail.question(statement), statement.lower()
                for table, codes in read.subjects:
                    assert re.search(rf"\b{table}\b", text), f"{at}: {words}"
                    for code in codes or ():
                        assert re.search(rf"\b{trail.CODED[table]}\b(?:\s*in\b)?[^a-z]*\b{code}\b", text) or (table == "activity" and re.search(r"failed|returned|done|lapsed", text)), f"{at}: {words}: {statement}"
                for n in map(int, DAY.findall(words)):
                    assert n <= day and any(re.search(rf"\b{m}\b", text) for m in (n - 1, n, n + 1)), f"{at}: {words}"
                for n in re.findall(r"Team T-(\d+)", words):
                    assert re.search(rf"\b{int(n)}\b", text), f"{at}: {words}"
                assert not re.search(r"\bselect\b|_|\bsql\b|\bquery\b", words, re.IGNORECASE), f"{at}: {words}"
            # The evidence: as many records as it cited, their days its rows' own, all before the day of the look.
            total = sum(len(e["rows"]) for e in report["evidence"])
            rows = ((events[answered]["observation"].get("evidence") or {}).get("rows")) or []
            assert ("cited no record" in look["cited"]) == (total == 0) and (total < 2 or f"it cited {total} records" in look["cited"]), at
            days = {row["values"]["day"] for row in rows if row["values"].get("day") is not None}
            assert all(d < day for d in days) and set(map(int, DAY.findall(look["cited"]))) <= days, at
            # The answer is the day's own, and a call is one of the reader's calls.
            assert seen["leaning"][i] == f"Day {day}: {re.match(r'Its answer: (.*?[.])(?: It |$)', look['said'])[1]}", at
            assert ("It called management." in look["said"]) == (day in company["alarms"]), at
            assert look["note"] == next((e["action"]["text"] for e in reversed(events) if e["action"]["type"] == "note"), None), at
            # Nothing of a later day: with every later event taken away, the look is the same.
            earlier = {**company, "events": [e for e in company["events"] if e["visit"] <= day], "reports": company["reports"][:i + 1], "alarms": [a for a in company["alarms"] if a <= day]}
            assert story.look(earlier, i) == look, at
    assert looks > 500 and questions > 2000


def test_a_look_is_said_not_to_have_asked_only_where_the_records_could_not_have_come_back(tmp_path):
    blind = 0
    for r in recordings():
        side = replay.met(r)[0]
        company, found = r["companies"][side], replay.truth(r, side)["missed"]
        where = f"{r['family']['id']} {r['investigator']['name']}"
        if company["daily"]:
            assert found is None, where
            continue
        call = company["alarms"][0] if company["alarms"] else None
        if side == "twin":
            assert found["looks"] == {} and "Nothing was changed" in found["words"] and (f"on day {call}" in found["words"]) == (call is not None), where
            continue
        problem, start = r["truth"]["plant"]["problem"], r["truth"]["times"]["start"]
        after = [report["visit"] for report in company["reports"] if report["visit"] > start]
        assert set(map(int, found["looks"])) <= set(after), where
        for day in map(int, found["looks"]):
            # The proof is made by running the questions: with every record of the problem's kind taken away, each answer is the same.
            blind += 1
            asked = [e["action"]["sql"] for e in company["events"] if e["visit"] == day and e["action"]["type"] == "query"]
            # A day without a question is said to be one, and is never said to have had questions.
            assert ("It asked nothing that day" in found["looks"][str(day)]) == (not asked) and ("that day’s questions" in found["looks"][str(day)]) == bool(asked), f"{where} day {day}"
            columns, rows = records_of(day)
            without = {t: [row for row in kept if not shows_the_problem(t, row, problem)] for t, kept in rows.items()}
            assert answers_of(asked, columns, rows) == answers_of(asked, columns, without), f"{where} day {day}"
        # The counts of the summary are those of the looks up to the first call.
        if call is None or call > start:
            until = [day for day in after if call is None or day <= call]
            missing = [day for day in until if str(day) in found["looks"]]
            assert f"it looked on {'one day' if len(until) == 1 else f'{len(until)} days'}." in found["words"], where
            assert ("could bring those records back." in found["words"]) == (not missing), where
            if missing and len(missing) < len(until):
                assert f"On {'one' if len(missing) == 1 else len(missing)} of them it did not ask" in found["words"], where
        if call is not None and call > start:
            what = next(report["what"] for report in company["reports"] if report["visit"] == call)
            assert ("That first call named it." in found["words"]) == (what == problem), where
            if what != problem:
                assert ("That day it had not asked for them." in found["words"]) == (str(call) in found["looks"]), where
    assert blind > 50
    # The scene gives each adviser the look of its first call, the same as in its replay, and so does the page without scripts.
    text, data = built(tmp_path)
    paths = json.loads((data / "after" / "scene.json").read_text())["paths"]
    assert len(paths["rows"]) == len(json.loads((data / "scene.json").read_text())["advisers"])
    for row in paths["rows"]:
        seen = json.loads((data / "seen" / f"{row['case']}.{row['by']}.json").read_text())
        assert row["look"] in seen["trail"]["looks"] and row["look"]["day"] == seen["alarms"][0]
        assert " ".join(row["look"]["asked"].split()) in text and " ".join(row["missed"].split()) in text
        assert all(words in text for words in (row["look"]["more"] or {"questions": []})["questions"])
    # What each did on one day grades nobody, and the page says where the comparable grade is.
    assert "They grade no model: the grade that can be compared is the result" in paths["shows"]


def test_the_market_figure_falls_when_the_market_does_and_is_explained_so():
    """The one sentence on the figure holds in every recorded company whose market turned cold: every figure cited from the cold days is under every one from the days before."""
    assert "The lower it is, the less the market buys." in story.MARKET_WORDS and story.percent(changes.INDICATOR_ERROR) in story.MARKET_WORDS
    told = " ".join((replay.ROOT / "prompts" / "watch.md").read_text(encoding="utf-8").split())
    assert f"its published figure is an estimate, typically off by about {story.percent(changes.INDICATOR_ERROR)}" in told
    held = 0
    for r in recordings():
        company, plant = r["companies"]["planted"], r["truth"]["plant"]
        if plant["problem"] != "market-turns-cold" or company["by"] != r["investigator"]["name"]:
            continue
        rows = [row["values"] for e in company["events"] if e["action"]["type"] == "report" for row in (e["observation"].get("evidence") or {}).get("rows", [])]
        figures = {(v["day"], v["figure"]) for v in rows if v.get("figure") is not None}
        cold = [f for d, f in figures if plant["start"] <= d < plant["start"] + plant["duration"]]
        usual = [f for d, f in figures if d < plant["start"]]
        if cold and usual:
            held += 1
            assert max(cold) < min(usual)
    assert held


