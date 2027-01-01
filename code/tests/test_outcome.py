"""The result on the closed companies, as the page tells it: every number a total of a file, every word on a comparison the one its range allows, every term
explained before it is used. Held on the page as it is, and on pages made of made-up runs (`made_up_second_run.py`) that print every wording there is."""
import html
import json
import re
import shutil
import subprocess
from copy import deepcopy
from html.parser import HTMLParser
from itertools import product
from pathlib import Path

import pytest
from made_up_second_run import every_wording, made_up

from topaus_bench import changes, outcome, replay, story, third

of = lambda path: json.loads(path.read_text(encoding="utf-8"))  # noqa: E731
FIRST, SECOND, ASKED_AS, TOLD, TRAINED, CLOSED = (of(p) for p in (replay.FIRST, replay.SECOND, replay.ASKED_AS, replay.TOLD_TOO, replay.TRAINED, replay.TRAINED_CLOSED))
THIRD = of(replay.THIRD)            # the page as it is joins it to the two runs; what the two say alone, and the made-up ones, are read without it
PLAN = replay.planned()
WORDED = every_wording(FIRST)       # together these print every wording of a comparison: the tests below prove it from the code that writes them
RUNS = [SECOND, *WORDED]
CLAUDE, GPT = ({m: v["name"] for m, v in run["models"].items()} for run in (FIRST, SECOND))
NAMES = CLAUDE | GPT


def told(second=SECOND, trained=TRAINED, closed=CLOSED, third=None):
    return outcome.result(FIRST, second, ASKED_AS, replay.PROBLEMS, TOLD, trained, PLAN, closed, third=third)


def figures(parts) -> dict:
    return {name: rest[0] for kind, name, _, *rest in parts if kind == "figure"}


def part(parts, name):
    return next(said for _, at, said, *_ in parts if at == name)


def page(tmp_path, monkeypatch, run=None) -> str:
    if run is not None:
        monkeypatch.setattr(replay, "SECOND", tmp_path / "second-run.json")
        replay.SECOND.write_text(json.dumps(run))
        monkeypatch.setattr(replay, "THIRD", tmp_path / "no-third-run.json")
    replay.build(replay.RECORDINGS, tmp_path / "out")
    return (tmp_path / "out" / "index.html").read_text(encoding="utf-8")


def words(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r'<span class="(?:figure|whole)">([^<]*)</span>', r"\1", markup))))


# ── The numbers ──


def numbers(value) -> set[str]:
    """What the numbers of a file may look like once printed: as they are, as a share, as a difference in points, as tokens, as minutes."""
    if isinstance(value, dict | list):
        return set().union(set(), *map(numbers, value.values() if isinstance(value, dict) else value))
    if isinstance(value, str):
        return set(re.findall(r"\d+", value)) if len(value) < 200 else set()
    if isinstance(value, bool) or not isinstance(value, int | float):
        return set()
    share = {story.percent(value).rstrip("%"), story.points(story.POINTS * value).lstrip("+−"), story.points(story.POINTS * value, 1).lstrip("+−")} if -1 <= value <= 1 else set()
    return {f"{value:g}", f"{value:,}", story.points(value).lstrip("+−"), str(story.rounded(value / story.POINTS)), *share, *([story.amount(value).split()[0]] if value >= story.THOUSAND else [])}


@pytest.mark.parametrize("run", RUNS)
def test_every_number_of_the_result_is_a_total_of_its_files(run):
    allowed = numbers([FIRST, run, TOLD, TRAINED, CLOSED, PLAN, ASKED_AS]) | {str(PLAN["yardstick"]["middle"] + story.TIMELY_DAYS), story.percent(PLAN["yardstick"]["seen"] / PLAN["yardstick"]["cases"]).rstrip("%"), str(PLAN["sent"] - 113)} | {str(story.TIMELY_DAYS), str(story.SURE), str(outcome.PAIRS_ALL)}
    counts = FIRST["counts"]
    # Counts that are the difference, or the sum, of two totals: the faint problems, the companies left out, the lead of one model, the watches.
    allowed |= {str(c["struck"] - c["struck_and_readable"]) for c in (counts, *(m["met"] for m in run["models"].values()))}
    allowed |= {str(PLAN["listed"] - counts["companies_met_by_each_model"]), str(sum(k["model"] - k["program"] for k in FIRST["sooner"]["by_problem"])), str(sum(e["kept"] + e["lost"] for e in run["episodes"].values()))}
    allowed |= {str(sum(n)) for run_ in (FIRST, run) for k in [run_["sooner"]["by_problem"]] for n in ([x["of"] for x in k], [x["program"] for x in k], [x["model"] for x in k], *([x["other_models"][m] for x in k] for m in k[0]["other_models"]))}
    allowed |= {str(round(m["own_level"][outcome.INFORMED]["timely_as_said"]["value"] * m["own_level"][outcome.INFORMED]["timely_as_said"]["families"])) for m in TOLD["models"].values()}
    text = json.dumps(told(run), ensure_ascii=False)
    for name in sorted({*CLAUDE.values(), *(m["name"] for m in run["models"].values()), *(r["name"] for r in run["first_look"]["rows"].values()), *(a.get("model", "") for a in ASKED_AS.values())} - {""}, key=len, reverse=True):
        text = text.replace(name, "")
    printed = {n.rstrip(",.") for n in re.findall(r"\d[\d,.]*", text)}
    assert len(printed) > 100 and not printed - allowed


def test_each_row_is_its_model_s_own():
    found = figures(told())
    runs = {m: run for run in (FIRST, SECOND) for m in run["models"]}
    assert [row[0] for row in found["in-time"]["rows"]] == list(NAMES.values()) == [row[0] for row in found["before-end"]["rows"]] == [row[0] for row in found["told-more"]["rows"]]
    c = lambda x: f"{x['count']} of {x['of']}"  # noqa: E731
    for key, name in (("in-time", "primary"), ("before-end", "second")):
        for row, m in zip(found[key]["rows"], NAMES, strict=True):
            model = runs[m]["models"][m]
            versus = model[name]["against_the_program"]
            low, high = versus["interval_95_points"]
            assert row[1:5] == [c(versus["model"]), c(versus["program"]), c(model["false_alarms"]), c(versus["program_false_alarms_same_companies"])]
            assert row[5] == f"{story.points(versus['difference_points'])} point{'' if abs(round(versus['difference_points'])) == 1 else 's'}" and row[6] == f"{story.points(low)} to {story.points(high)}"
    for row, m in zip(found["told-more"]["rows"], NAMES, strict=True):
        read = TOLD["models"][m]["in_time"][outcome.INFORMED]
        assert row[1:3] == [f"{read['model']} of {read['families']}", f"{read['matched']} of {read['families']}"] and read["model"] == int(found["in-time"]["rows"][list(NAMES).index(m)][1].split()[0])
    # The table of all six: on the companies that every one of them met, and nothing but counts.
    rows, joined = found["same-companies"]["rows"], SECOND["both_runs"]["rows"]
    for row, m in zip(rows, [*NAMES, outcome.RIVAL], strict=True):
        assert row[1:4] == [str(joined[m][k]["count"]) for k in ("primary", "second", "false_alarms")]
    assert [row[4] for row in rows] == [*(f"{runs[m]['models'][m]['middle_company']['looks']:g}" for m in NAMES), "every day"]
    # Every pair of models, once.
    assert len(found["model-pairs"]["rows"]) == 15 == len({row[0] for row in found["model-pairs"]["rows"]})


# ── The words ──


def ways():
    """Every way a comparison can come out."""
    return [{"excludes_zero": alone, "excludes_zero_three_together": wide, "difference_points": ahead} for alone, wide, ahead in product((True, False), (True, False), (1, -1))]


def test_the_made_up_pages_print_every_wording_there_is():
    rival = {story._capital(outcome.word(way)) for way in ways()}
    pair = {outcome.pair_word("A", "B", {"together": {"excludes_zero": wide}, "primary": {"difference_points": ahead}}) + mark for wide, ahead, mark in product((True, False), (1, -1), ("", outcome.MARKED))}
    assert len(rival) == 5 and len(pair) == 6
    found = [figures(told(run)) for run in WORDED]
    for name in ("in-time", "before-end"):
        assert {row[-1] for one in found for row in one[name]["rows"]} == rival, name
    named = [(row[5], dict(zip(row[0].split(" against "), "AB", strict=True))) for one in found for row in one["model-pairs"]["rows"]]
    assert {re.sub("|".join(map(re.escape, who)), lambda m, who=who: who[m[0]], said) for said, who in named} == pair


@pytest.mark.parametrize("run", RUNS)
def test_the_words_follow_the_ranges(run):
    parts = told(run)
    found = figures(parts)
    sides = {}
    for key, name, other in (("in-time", "primary", "the rival"), ("before-end", "second", "the rival")):
        for row, m in zip(found[key]["rows"], [*FIRST["models"], *run["models"]], strict=True):
            versus = (FIRST if m in FIRST["models"] else run)["models"][m][name]["against_the_program"]
            (low, high), wide = versus["interval_95_points"], versus["interval_95_three_together_points"]
            start = "More than" if low > 0 else "Fewer than" if high < 0 else "Cannot be told apart from"
            assert row[-1].startswith(f"{start} {other}") and row[-1].endswith("; not on the wider range") == ((low > 0 or high < 0) and wide[0] <= 0 <= wide[1])
            if key == "in-time":
                sides[row[0]] = start.split()[0]
    # The title counts, the first lines and the list of what this shows name, exactly the models of each word.
    more, same, fewer = ([n for n, s in sides.items() if s == w] for w in ("More", "Cannot", "Fewer"))
    assert part(parts, "result-title").lower().startswith(f"{outcome.count(len(more))} of the six ai models named more problems in time than one short program")
    short, shows = part(parts, "result-short"), part(parts, "result-shows")
    for names, start, line in ((more, " did.", " named more problems in time than the rival"), (same, " from the short program.", " cannot be told apart from the rival. That does not make them equal"), (fewer, " named fewer", " named fewer")):
        said = story._listed(names) if names else None
        assert (said is None) or (said + start in short and any(s.startswith(said + line) for s in shows)), names
    for row in found["model-pairs"]["rows"]:
        low, high = (int(n.replace("−", "-")) for n in row[4].split(" to "))
        first, second = row[0].split(" against ")
        assert low == 0 or high == 0 or row[5].rstrip("*") == (f"{first} named more" if low > 0 else f"{second} named more" if high < 0 else "Cannot be told apart")


def test_how_often_a_model_rings_for_nothing_is_said_from_its_share():
    share = lambda *of: outcome.tenths([{"share": s} for s in of])  # noqa: E731
    assert [share(0.84, 0.87), share(0.8, 0.9), share(0.61), share(0.5, 0.9), share()] == ["in more than eight in ten healthy companies", "in at least eight in ten healthy companies", "in more than six in ten healthy companies", "", ""]
    shares = [run["models"][m]["false_alarms"]["share"] for run, m in ((FIRST, "haiku-graded"), (SECOND, "luna-graded"))]
    assert all(s > 0.8 for s in shares) and min(shares) < 0.9
    parts = told()
    assert any(s.startswith("Haiku 5.5 and GPT-6 Luna named fewer, and raised the alarm in more than eight in ten healthy companies, 98 of 116 and 101 of 116.") for s in part(parts, "result-shows"))
    assert "raised the alarm in more than eight in ten of the companies where nothing was wrong." in part(parts, "result-short") and "almost everywhere" not in json.dumps(parts)


def test_a_pair_whose_word_is_not_its_file_s_is_refused():
    run = deepcopy(SECOND)
    run["across_runs"]["pairs"][0]["say"] = "first named more"
    with pytest.raises(ValueError, match="its ranges do not"):
        told(run)


def test_the_result_is_laid_out_the_same_whatever_the_numbers_are():
    laid = [[(kind, name) for kind, name, said, *_ in told(run) if kind != "p" or name] for run in RUNS]
    assert all(one == laid[0] for one in laid) and [name for kind, name in laid[0] if kind == "figure"] == [
        "the-companies", "told-sides", "same-companies", "in-time", "before-end", "told-more", "with-trained", "model-pairs", "kinds-first", "kinds-second", "first-look"]
    assert all([f["head"] for f in figures(told(run)).values() if f["head"][0] == "Model"] for run in RUNS)


def test_why_a_difference_is_wide_is_told_where_the_rival_had_to_be_careful():
    found = [said for kind, _, said, *_ in told() if kind == "p" and said.startswith("Why is the difference")]
    # Only for a model that is ahead of a rival set to name fewer than it usually does.
    usual = {m: v["program_at_its_frozen_level_as_said"]["primary"]["count"] for m, v in SECOND["models"].items()} | dict.fromkeys(CLAUDE, FIRST["program"]["at_its_frozen_level"]["primary"]["count"])
    early = {m: (FIRST if m in CLAUDE else SECOND)["models"][m]["primary"]["against_the_program"] for m in NAMES}
    assert [m for m in NAMES if early[m]["excludes_zero"] and early[m]["difference_points"] > 0 and early[m]["program"]["count"] < usual[m]] == ["astra-graded"] and len(found) == 1
    assert "in only 2 of 57 healthy companies" in found[0] and "names 12 of 44. At its usual setting it names 20, with 3 false alarms. So a part of the 57 points comes from" in found[0]


# ── A newcomer can follow ──


TERMS = {"alarm": "Alarm", "false alarm": "False alarm", "yardstick": "The yardstick", "in time": "Named in time", "before the end": "Named before the end", "rival": "The rival"}


def test_every_term_is_explained_before_it_is_used(tmp_path, monkeypatch):
    markup = page(tmp_path, monkeypatch)
    result = markup[markup.index('id="result"'):markup.index('id="practice-title"')]
    listed = {html.unescape(t): html.unescape(d) for t, d in re.findall(r"<dt[^>]*>(.*?)</dt><dd[^>]*>(.*?)</dd>", result.replace("\N{NO-BREAK SPACE}", " "))}
    assert set(TERMS.values()) == set(listed) and "how many days" not in str(listed) and f"no later than {story.TIMELY_DAYS} days after the yardstick’s day" in listed["Named in time"]
    # Before the list of words, the page speaks without them: only the first lines, whose words are everyday ones.
    before = words(result[:result.index("<dl")])
    assert not re.search(r"\b(?:false alarms?|yardstick|rival|before the end|twin|setting)\b", before)
    # One vocabulary: the words that a newcomer had to guess are gone, on the whole result.
    text = words(markup[markup.index('id="result"'):markup.index('id="roads"')])
    assert not re.search(r"call(?:s|ed)? falsely|false calls?|own level|own rate|held to (?:its|about|the same)|matched to|as said|registered|untrained|level at which|quiet compan|struck|\btwins?\b|sealed|readable", text, re.IGNORECASE)
    # And no warning stands where an explanation should.
    assert not re.search(r"\b(?:do not|must not|is not to be|never) (?:read|set|compare|rank|subtract)", words(result), re.IGNORECASE)
    # The two runs of one company are told where the result is given, and before it.
    assert words(result).index("I build every company twice") < words(result).index("The results")


def test_what_each_side_is_told_is_what_it_is_told():
    row = {name: cells for name, *cells in outcome.TOLD}
    prompt = " ".join(" ".join((replay.ROOT / "prompts" / f).read_text(encoding="utf-8").split()) for f in ("watch.md", "graded.md"))
    three = ("Between which days a problem can start", "How much worse it makes things, at the least", "That it lasts about half a year")
    assert all(row[r] == ["yes", "no", "yes", "yes"] for r in three)
    assert "it begins between day 120 and day 450" in prompt and "at least one and a half times worse, and it stays so for about half a year" in prompt and "In about half of the companies you could be given, nothing of the kind ever happens." in prompt
    assert (changes.ANY.starts[0], changes.ANY.starts[-1] > 450, changes.ANY.factors[0] < 1.5, changes.ANY.lasts) == (90, True, True, None)      # the rival supposes none of the three
    assert row["What kind of company this is, and what is usual in that kind"] == ["no", "no", "no", "yes"] and row["Which records to count for each problem"][1:] == ["yes"] * 3
    assert all(len(cells) == len(outcome.SIDES) and all(cell.startswith(("yes", "no")) for cell in cells) for cells in row.values())


def test_the_rule_that_chose_the_rival_and_the_table_say_the_same():
    said = " ".join(s for kind, name, s, *_ in told() if kind == "p")
    # Every program takes one thing from other companies, how sure to be; those that took more were set aside. The table says the same of the rival.
    assert "Some of them had taken more from other companies than how sure to be before an alarm, and those were set aside." in said and "had studied other companies, and those" not in said
    row = {name: cells for name, *cells in outcome.TOLD}
    assert row["How sure to be before an alarm, set on other companies"][1] == "yes"


def test_who_met_which_companies_and_why():
    parts = told()
    rows = {row[0]: row[1:3] for row in figures(parts)["the-companies"]["rows"]}
    met, half = FIRST["counts"], SECOND["models"]["astra-graded"]["met"]
    assert rows == {"Healthy": ["116", "57"], "With a problem the yardstick can see": ["89", "44"], "With a problem too faint for the yardstick": ["23", "12"], "All": ["228", "113"]}
    assert met["quiet"] + met["struck"] == 228 == met["companies_met_by_each_model"] and half["quiet"] + half["struck"] == 113
    astra = part(parts, "result-astra")
    assert "GPT-6.3 Astra met 113 of the 228, not others: its 44 problems are 44 of the 89." in astra and "sent to the first 120" in astra and "It met 113 of them; in the other seven, as in the 12 above, there was nothing to test. The number was put in the written rules of the test on 24 December 2026, before any result was read." in astra
    assert {k: v for k, v in PLAN.items() if k not in ("yardstick", "kinds")} == {"decided": "24 December 2026", "listed": 240, "sent": 120, "taught": of(replay.ROOT / "releases" / "learned.json")["quiet"], "read_on": 250}
    # The five kinds of company are named once, in words, before a table speaks of kinds.
    recipes = of(replay.ROOT / "releases" / "panel.json")["recipes"]
    said = figures(parts)["the-companies"]["caption"]
    assert len(recipes) == 5 == len(PLAN["kinds"]) == len(set(PLAN["kinds"])) and f"of five kinds: {story._listed(PLAN['kinds'])}." in said and list(outcome.KINDS) == list(recipes)
    assert json.dumps(parts).index("of five kinds") < json.dumps(parts).index("What kind of company this is")
    # On the companies that both met, never on two different counts.
    pairs = {row[0]: row for row in figures(parts)["model-pairs"]["rows"]}
    assert pairs["GPT-6.3 Astra against Opus 5.6"][1:3] == ["37 of 44", "36 of 44"] and any("on the 44 problems that both met, GPT-6.3 Astra named 37 and Opus 5.6 36. The two cannot be told apart." in s for s in part(parts, "result-shows"))


def test_reading_more_is_said_not_to_be_seeing_more_only_where_it_is_so():
    said = [s for s in part(told(), "result-shows") if s.startswith("Reading more")]
    assert len(said) == 1 and "In the first run Haiku 5.5 read the most, 12.8 million tokens a company, and named the fewest, 10 of 44." in said[0]
    spent, joined = {m: v["middle_company"] for m, v in FIRST["models"].items()}, SECOND["both_runs"]["rows"]
    assert outcome._reading("the first run", list(CLAUDE), CLAUDE, spent | {"haiku-graded": spent["sonnet-graded"]}, joined) == ""


def test_what_ringing_easily_goes_with_is_said_as_the_table_has_it():
    caption = lambda run=SECOND: figures(told(run))["same-companies"]["caption"]  # noqa: E731
    rows = SECOND["both_runs"]["rows"]
    loud, few = (set(sorted(NAMES, key=lambda m: key(rows[m]))[:2]) for key in (lambda r: -r["false_alarms"]["count"], lambda r: r["primary"]["count"]))
    assert loud == few == {"haiku-graded", "luna-graded"} and "here the two that raise the most false alarms, Haiku 5.5 and GPT-6 Luna, name the fewest problems." in caption() and "also names more" not in caption()
    other = deepcopy(SECOND)
    other["both_runs"]["rows"]["haiku-graded"]["primary"]["count"] = 44
    assert "a model can raise many and still name few." in caption(other) and "name the fewest" not in caption(other)


def test_how_long_after_the_start_the_yardstick_s_day_falls():
    days = of(replay.DAYS)
    assert days["quarter"] <= days["middle"] <= days["three_quarters"] and days["seen"] < days["cases"]
    said = part(told(), "result-days")
    assert said.startswith("How long after the start does the yardstick see a problem?")
    assert f"sees {story.percent(days['seen'] / days['cases'])} of the problems. For the middle one of these its day falls {days['middle']} days after the start. For one in four it falls within {days['quarter']} days, and for another one in four only after {days['three_quarters']}." in said
    assert f"within {days['middle'] + story.TIMELY_DAYS} days of its start" in said


def test_no_piece_that_cannot_break_is_wider_than_its_column(tmp_path, monkeypatch):
    """The words held on one line, against the narrowest place where each can stand: the columns of the practice figure, and a phone's page."""
    markup = page(tmp_path, monkeypatch)
    style = re.sub(r"/\*.*?\*/", "", (replay.SITE / "site.css").read_text(encoding="utf-8"), flags=re.DOTALL)
    found = re.search(r"@media \(min-width: (\d+)rem\) \{\s*\.reader \{\s*grid-template-columns: (\d+)rem (\d+)rem (\d+)rem minmax\(0, 1fr\);", style)
    beside, *fixed = (int(n) * REM for n in found.groups())
    gutter, gap = min(max(1.25 * REM, 0.5 * REM + 0.035 * beside), 3 * REM), 2.5 * REM      # the tokens --gutter and --col-gap
    columns = [*fixed, beside - 2 * gutter - sum(fixed) - 3 * gap]
    assert columns[-1] > 12 * REM           # room for words, and not only for one of them
    piece = lambda text: max(map(len, re.split(r"[ \n]+", html.unescape(text).strip())))  # noqa: E731
    readers = [r for r in Document(markup).root.all() if r.has("reader")]
    assert len(readers) == 4
    for reader in readers:
        for column, cell in zip(columns, reader.children, strict=True):
            for p in [cell] if cell.tag == "p" else [n for n in cell.all() if n.tag == "p"]:
                assert piece(p.text()) * (1.1 if p.has("t-h4") else 0.9) * REM * 0.55 <= column, (p.text(), column)
    # On a phone nothing in the text is wider than the page: the longest piece at the size of a body text, in a window of 320 px.
    for text in re.findall(r"<(?:p|li|dd)\b[^>]*>([^<]+)<", markup):
        assert piece(text) * 1.125 * REM * 0.55 <= 280, text


def test_one_word_has_one_meaning(tmp_path, monkeypatch):
    markup = page(tmp_path, monkeypatch)
    result = words(markup[markup.index('id="result"'):markup.index('id="roads"')])
    # A run is one of the two sittings of the test, introduced before anything speaks of one; one company built twice has two versions.
    runs = re.findall(r"[^.]*\bruns?\b[^.]*", result)
    assert runs and "The test was held in two runs, on the same companies" in runs[0] and not [r for r in runs if not re.search(r"two runs|first run|second run|third run|each run|of (?:a|its) run", r)]
    twice = words(markup[markup.index('id="twice"'):markup.index('id="result"')])
    # Nowhere on the page is a company run twice, or again: it is built.
    whole = words(markup)
    assert not re.search(r"\brun(?:ning)? (?:again|twice|it\b|once more|a company)|\bruns? (?:with|without)", whole) and "A company cannot be built twice." in whole and "it can be built again" in whole
    assert "versions" in twice and not re.search(r"\bruns\b", twice)
    assert "the rules" not in result.replace("the written rules", "") and "whole-company test" not in result and "short program does as well" not in result
    # No price in the result: the page says that none is given, and gives none.
    assert "No cost in dollars is given" in result and "$" not in result


def test_a_lead_in_time_is_not_told_as_a_lead_in_what_is_found():
    said = [s for s in part(told(), "result-shows") if "gains is time" in s]
    first, second = (FIRST["models"]["opus-graded"][k]["against_the_program"]["difference_points"] for k in ("primary", "second"))
    assert first > 2 * second > 0 and said == [f"Much of what Opus 5.6 gains is time. It is ahead of the rival by {story.points(first).lstrip('+')} points when the problem must be named in time, and by {story.points(second).lstrip('+')} points when any day before its end will do."]


def test_the_kinds_add_up_and_the_lead_sits_where_the_page_says():
    parts = told()
    for name, run in (("kinds-first", FIRST), ("kinds-second", SECOND)):
        rows, kinds = figures(parts)[name]["rows"], run["sooner"]["by_problem"]
        assert len(rows) == len(kinds) + 1 and [row[0].lower() for row in rows[:-1]] == [story.SHORT[k] for k in story.SHORT if k in {x["problem"] for x in kinds}]
        for column in range(1, len(rows[0])):
            assert sum(int(row[column].split()[0]) for row in rows[:-1]) == int(rows[-1][column].split()[0])
        assert "no range" in figures(parts)[name]["caption"]
    lead = {k["name"]: k["model"] - k["program"] for k in FIRST["sooner"]["by_problem"]}
    said = part(parts, "kinds-lead")
    named = [n for n in lead if n in said]
    assert named and 2 * sum(lead[n] for n in named) > sum(lead.values()) and all(2 * (sum(lead[n] for n in named) - lead[m]) <= sum(lead.values()) for m in named)
    assert f"named {sum(lead.values())} more in time than the rival at its usual setting" in said


def test_the_limits_are_said_and_no_model_is_judged(tmp_path, monkeypatch):
    text = words(page(tmp_path, monkeypatch))
    for said in ("Nothing about real companies.", "Nothing about programs in general. The rival is one program, and a lead over it is a lead over that one.", "No maker sponsored, reviewed or endorsed this work.",
                 "I wrote and tried them with Claude models, and gave them to GPT-6.2 Sol, GPT-6.3 Astra and GPT-6 Luna without a change."):
        assert said in text, said
    assert {ASKED_AS[m]["effort"] for m in NAMES} == {"high"} and all(f"{NAMES[m]} is {ASKED_AS[m]['model']}" in text for m in NAMES)
    assert not re.search(r"\b(?:worst|bad|poor|weak|fails? badly|best) (?:model|reader)|(?:model|reader) is (?:bad|poor|weak|worse|the worst|the best)", text, re.IGNORECASE)
    # The top of the page, and what a shared link shows, claim nothing of any program.
    markup = page(tmp_path, monkeypatch)
    top = " ".join([re.search(r"<title>(.*?)</title>", markup)[1], re.search(r'name="description" content="(.*?)"', markup)[1], words(markup[markup.index('id="why"'):markup.index('id="how-title"')])])
    assert not re.search(r"statistic|program|\bbeats?\b|ahead|\bleads? (?:over|by|the)\b", top, re.IGNORECASE)
    assert not re.search(r"beats? (?:a |the )?statistic|(?:better|more) than statistic", text, re.IGNORECASE)


def test_no_company_of_a_closed_run_is_told(tmp_path, monkeypatch):
    raw = "".join(p.read_text(encoding="utf-8") for p in (replay.FIRST, replay.SECOND, replay.THIRD))
    assert not re.search(r"\b(?=\d*[a-f])[0-9a-f]{16}\b|\brecipe\b|\bfamily\b", re.sub(r'"(read_at_commit|results_sha256)": "[0-9a-f]+"', "", raw))
    markup = page(tmp_path, monkeypatch)
    closed = markup[markup.index('id="result-title"'):markup.index('id="practice-title"')]
    assert not re.search(r"\bday \d|Company \d|\b(?=\d*[a-f])[0-9a-f]{16}\b", words(closed)) and "they stay closed" in closed
    for name, path in (("first-run.json", replay.FIRST), ("second-run.json", replay.SECOND), ("third-run.json", replay.THIRD)):
        assert of(tmp_path / "out" / "data" / name) == of(path)


# ── The two later programs ──


def test_the_trained_program_is_told_from_its_file():
    said = " ".join(s for kind, name, s, *_ in told() if kind == "p")
    at = TRAINED["rates"]["equal"]
    every = at["problems"]["every problem"]
    assert "From the healthy versions of 244 other companies of this simulator it learned how often things go wrong in each kind of company" in said
    assert "and from those and their versions with a problem, how sure to be for each problem" in said
    assert "alarm levels also on their struck versions" in replay.PROTOCOL.read_text(encoding="utf-8") and "No model had any of this." in said and "It was tried on 250 practice companies" in said
    assert "That leaves 249 healthy companies and 1,041 with a problem, of which the yardstick can see 751." in said and "and so is one that changed as much by itself" in said
    assert "named 565 of the 751 in time, the rival 466 and the rival told three more facts 467. That is 13.2 points more than the rival (range +9.5 to +16.7) and 13.0 points more than" in said
    for less, program in (("registered", outcome.RIVAL), ("informed", outcome.INFORMED)):
        assert every["gain"][less]["value"] == pytest.approx((every["named"][outcome.TRAINED] - every["named"][program]) / every["of"])
    # Fewer cases than companies times problems, and the page says why.
    release = of(replay.ROOT / "releases" / "panel.json")
    assert sum(50 for p in release["problems"].values() for recipe in release["recipes"] if recipe in p.get("recipes", release["recipes"])) == 1100 > every["versions"]
    assert "What cannot be planted is reported and never drawn again" in replay.PROTOCOL.read_text(encoding="utf-8") and "What could not be planted, or changed nothing, is left out" in said
    assert "in 40 of the 1,041, the rival in 5 and the rival told three more facts in 11" in said


CASES = {"more": (0.13, 0.09, 0.17), "none": (0.01, -0.03, 0.05), "fewer": (-0.13, -0.17, -0.09)}
gain = lambda case: dict(zip(("value", "low", "high"), CASES[case], strict=True))  # noqa: E731


def test_every_wording_of_the_trained_program_follows_its_ranges():
    says = {"more": "13.0 points more than X (range +9.0 to +17.0)", "none": "no difference that can be told from luck beside X (+1.0 points, range −3.0 to +5.0)", "fewer": "13.0 points fewer than X (range −17.0 to −9.0)"}
    for one, two in product(CASES, repeat=2):
        found = deepcopy(TRAINED)
        problems = found["rates"]["equal"]["problems"]
        problems["every problem"]["gain"] = {"registered": gain(one), "informed": gain(two)}
        kinds = [k for k in story.SHORT if k in problems]
        for i, k in enumerate(kinds):
            problems[k]["gain"]["registered"] = gain((one, two)[i % 2])
        said = " ".join(s for kind, _, s, *_ in told(trained=found) if kind == "p")
        assert f"That is {says[one].replace('X', 'the rival')} and {says[two].replace('X', 'the rival told three more facts')}." in said
        assert ("So the rival can be beaten by a better program" in said) == (one == "more") != ("did not make a better program" in said)
        by = said.split("By kind of problem, ")[1].split(". It also makes")[0].split("; ")
        starts = {"more": "it named more than the rival on", "fewer": "fewer on", "none": "no difference is shown on"}
        assert {(case, k) for i, k in enumerate(kinds) for case in [(one, two)[i % 2]]} == {(case, k) for p in by for case, start in starts.items() if p.startswith(start) for k in kinds if story.SHORT[k] in p}
    found["rates"]["equal"]["quiet"][outcome.RIVAL] += 1
    with pytest.raises(ValueError, match="as many false alarms"):
        told(trained=found)


def reading(cases, other=None, joint=None, alarms=1) -> dict:
    """A made-up reading of the closed companies by the trained program: for each model, how its lead comes out."""
    shares = {"more": (0.2, 0.1, 0.3), "none": (0.0, -0.1, 0.1), "fewer": (-0.2, -0.3, -0.1)}

    def row(case, wide):
        spread = lambda c: dict(zip(("low", "high"), shares[c][1:], strict=True))  # noqa: E731
        return {"model": 5, "matched": 4, "families": 9, "value": shares[case][0], "interval": spread(case), "joint": spread(wide), "allowed": [8, 249], "false_alarms": {"count": alarms, "of": 57}}
    return {"models": {m: {score: {"deciding": row(case, joint or case), "secondary": row(other or case, other or case)} for score in ("in_time", "before_the_end")} for m, case in zip(NAMES, cases, strict=True)}}


def test_the_trained_program_on_the_closed_companies_is_told_from_its_file():
    parts = told()
    rows = figures(parts)["with-trained"]["rows"]
    for row, m in zip(rows, NAMES, strict=True):
        read = CLOSED["models"][m]["in_time"]["deciding"]
        low, high = (story.POINTS * read["interval"][k] for k in ("low", "high"))
        assert row[1:5] == [f"{read['model']} of {read['families']}", f"{read['matched']} of {read['families']}", f"{CLOSED['models'][m]['false_alarms']} of {CLOSED['models'][m]['quiet']}", f"{read['false_alarms']['count']} of {read['false_alarms']['of']}"]
        assert row[6] == f"{story.points(low)} to {story.points(high)}" and row[7].startswith("More" if low > 0 else "Fewer" if high < 0 else "Cannot")
        # The word that the protocol fixed for each outcome says the same thing.
        assert CLOSED["words"][m].startswith({"M": "also named more in time", "F": "a trained program named more", "C": "not shown to differ"}[row[7][0]])
    said = part(parts, "trained-words")
    assert said.startswith("Opus 5.6 and GPT-6.2 Sol cannot be told apart from the trained program; Sonnet 5.6, Haiku 5.5 and GPT-6 Luna named fewer. The program can be set in two ways: on 249 practice companies that it had not studied, which is the way that counts")
    assert " GPT-6.3 Astra named more, 37 against 27 on its 44 problems, but I do not claim that lead." in said and "on the 244 that trained it." in said
    # What the other setting changes is said of every model whose word it changes, and of no other.
    changed = [NAMES[m] for m in NAMES if outcome.side(outcome.compared(CLOSED["models"][m]["in_time"]["deciding"])) == 0 != outcome.side(outcome.compared(CLOSED["models"][m]["in_time"]["secondary"]))]
    assert changed == ["GPT-6.2 Sol"] and re.findall(r"(\S+ \S+) too depends on it", said) == changed and "the program names 75 to its 64, and GPT-6.2 Sol named fewer by its own range (−24 to −1); judged with the two others of its run, it cannot be told apart (−26 to +1)." in said
    assert "the range goes from −2 to +75" in said and "the program names 34: then the two cannot be told apart." in said 
    # Before the end: a word that only the model's own range bears comes with both ranges.
    end = part(parts, "trained-end")
    assert "no model named more; Opus 5.6 and GPT-6.3 Astra cannot be told apart from the trained program; Haiku 5.5, GPT-6.2 Sol and GPT-6 Luna named fewer; Sonnet 5.6 named fewer by its own range (−20 to −1); judged with the two others of its run, it cannot be told apart (−21 to +1)." in end
    assert "Opus 5.6 and GPT-6.3 Astra, are not firmly ahead of a program that was allowed to study this simulator first." in part(parts, "trained-meaning")
    assert "This was not planned beforehand. I decided it after I knew the results" in " ".join(s for kind, name, s, *_ in parts if name == "trained-closed")
    assert "The owner decided on 27 December 2026 to know the answer" in replay.PROTOCOL.read_text(encoding="utf-8")
    # The first lines, what this shows and what it does not show agree with it.
    assert "no model is firmly ahead" in part(parts, "result-short") and "no such lead holds firm" in part(parts, "result-shows")[0] and any("no model is firmly ahead of the stronger one" in s for s in part(parts, "result-limits"))


def test_every_wording_of_that_reading_follows_its_ranges(tmp_path, monkeypatch):
    names, listed = list(NAMES.values()), story._listed
    own = lambda cases, **how: {name: s for kind, name, s, *_ in told(closed=reading(cases, **how)) if name}  # noqa: E731
    said = own(["more", "none", "fewer"] * 2)
    assert said["trained-words"].startswith(f"{listed(names[1::3])} cannot be told apart from the trained program; {listed(names[2::3])} named fewer; {listed(names[0::3])} named more. The program can be set in two ways")
    assert said["trained-end"] == f"Before the end of the problem: {listed(names[0::3])} named more; {listed(names[1::3])} cannot be told apart from the trained program; {listed(names[2::3])} named fewer."
    fewer = own(["fewer"] * 6, joint="none")
    assert all(f"{n} named fewer by its own range (−30 to −10); judged with the two others of its run, it cannot be told apart (−10 to +10)" in fewer[at] for n in names for at in ("trained-words", "trained-end"))
    other = own(["none"] * 6, other="more")["trained-words"]
    assert all(f"{n} too depends on it: set the second way, the program names 4 to its 5, and {n} named more (range +10 to +30)." in other for n in names)
    # A lead that holds however it is read is claimed, everywhere that speaks of it.
    assert "Opus 5.6 also beat a program that was allowed to study this simulator first" in said["trained-meaning"] and "firmly ahead" not in json.dumps(said) and "holds firm" not in json.dumps(said)
    # One that falls on the wider range, or with the program set the other way, is not: by the three ways it can fall.
    for how, end in (({"joint": "none"}, "the program names 4: the lead is still there, and less sure."), ({"other": "none"}, "the program names 4: then the two cannot be told apart."), ({"other": "fewer"}, "the program names 4: then the program names more.")):
        said = own(["more", *["none"] * 5], **how)
        assert "Opus 5.6 named more, 5 against 4 on its 9 problems, but I do not claim that lead." in said["trained-words"] and end in said["trained-words"] and "no model is firmly ahead" in said["result-short"]
    # Few false alarms are given as a reason only where they are few.
    assert "very few false alarms" not in own(["more", *["none"] * 5], other="none")["trained-words"] and "very few false alarms, 2 for GPT-6.3 Astra" in part(told(), "trained-words")
    # Without its file the program has met no closed company, and nothing of the page says otherwise.
    monkeypatch.setattr(replay, "TRAINED_CLOSED", tmp_path / "none.json")
    text = words(page(tmp_path, monkeypatch))
    assert outcome.NOT_MET in text and "firmly" not in text and "with-trained" not in (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert outcome.NOT_MET not in " ".join(str(p) for p in told())


# ── The third run ──


def test_the_third_run_s_totals_agree_with_the_two_runs_before_it():
    astra, was = THIRD["models"]["astra-graded"], SECOND["models"]["astra-graded"]
    parts, pooled = THIRD["parts"]["measures"], {"in_time": astra["primary"]["own"], "before_the_end": astra["second"]["own"], "false_alarms": astra["false_alarms"]}
    for key, whole in pooled.items():
        assert all(parts[key]["first"][k] + parts[key]["second"][k] == whole[k] for k in ("count", "of")), key
    assert [parts[k]["first"]["count"] for k in pooled] == [was["primary"]["own"]["count"], was["second"]["own"]["count"], was["false_alarms"]["count"]] == [37, 47, 2]
    assert astra["met"]["companies"] == sum(THIRD["parts"]["companies"]) == astra["episodes"] == FIRST["counts"]["companies_met_by_each_model"]
    # The model told the three facts is the one of the two runs, on the companies that all six had met.
    rows = SECOND["both_runs"]["rows"]
    for m, row in THIRD["without"]["models"].items():
        assert [row["measures"][k]["with"]["count"] for k in pooled] == [rows[m][k]["count"] for k in ("primary", "second", "false_alarms")] and row["companies"] == 113
    for key in pooled:
        for side in ("with", "without"):
            assert sum(p["measures"][key][side]["count"] for p in THIRD["without"]["parts_of_astra-graded"]) == THIRD["without"]["models"]["astra-graded"]["measures"][key][side]["count"]
    # The rival at its usual setting is the first run's, and what stands beside the two later programs is the same watch.
    usual = astra["program_at_its_frozen_level_as_said"]
    assert all(usual[k]["count"] == FIRST["program"]["at_its_frozen_level"][k]["count"] for k in ("primary", "second", "false_alarms"))
    assert THIRD["informed"]["in_time"][outcome.INFORMED]["model"] == THIRD["trained"]["in_time"]["deciding"]["model"] == astra["primary"]["own"]["count"]


def test_every_model_stands_on_every_company_once_the_third_run_is_read():
    parts = told(third=THIRD)
    found = figures(parts)
    row = lambda name: next(r for r in found[name]["rows"] if r[0] == "GPT-6.3 Astra")  # noqa: E731
    assert row("in-time")[1:] == ["70 of 89", "40 of 89", "8 of 116", "5 of 116", "+34 points", "+17 to +52", "More than the rival"]
    assert row("before-end")[1:5] == ["93 of 112", "75 of 112", "8 of 116", "5 of 116"] and row("told-more")[1:3] == ["70 of 89", "46 of 89"]
    assert row("with-trained")[1:] == ["70 of 89", "67 of 89", "8 of 116", "11 of 116", "+3 points", "−8 to +24", "Cannot be told apart from this program"]
    assert not [r for r in found["with-trained"]["rows"] if r[-1].startswith("More")] and "do not claim that lead" not in part(parts, "trained-words")
    assert found["same-companies"]["title"] == "The six models on the same 228 companies."
    assert [r[1:4] for r in found["same-companies"]["rows"]] == [["69", "92", "15"], ["59", "84", "25"], ["25", "32", "98"], ["64", "84", "15"], ["70", "93", "8"], ["24", "29", "101"], ["48", "83", "9"]]
    assert found["the-companies"]["head"] == ["Companies met by", "Six models", "What they are for"]
    assert "on the 89 problems that both met, GPT-6.3 Astra named 70 and Opus 5.6 69. The two cannot be told apart." in " ".join(part(parts, "result-shows"))
    # The other five are as the two runs left them.
    before = figures(told())
    assert all([r for r in found[n]["rows"] if r[0] != "GPT-6.3 Astra"] == [r for r in before[n]["rows"] if r[0] != "GPT-6.3 Astra"] for n in ("in-time", "before-end", "told-more", "with-trained"))
    assert found["model-pairs"]["rows"] == before["model-pairs"]["rows"] and "on the 113 companies that it met first" in found["model-pairs"]["caption"]


def test_the_two_parts_are_told_beside_the_whole_and_no_lead_over_the_trained_program():
    parts = told(third=THIRD)
    assert [r[1:] for r in figures(parts)["two-parts"]["rows"]] == [["37 of 44", "12 of 44", "27 of 44", "47 of 56", "2 of 57"], ["33 of 45", "–", "–", "46 of 56", "6 of 59"], ["70 of 89", "40 of 89", "67 of 89", "93 of 112", "8 of 116"]]
    said = part(parts, "third-parts")
    assert "−11 points in time (range −27 to +5)" in said and "not shown to differ, which is no proof that they are alike" in said
    assert "On the first 113 companies alone it named 37 against 27, with a range from +2 to +70: a lead that I did not claim. On all 228 it is 70 against 67, with a range from −8 to +24: the two cannot be told apart." in said
    assert "after the results of the first two were known" in part(parts, "third-why")
    prompt = part(parts, "third-prompt")
    assert "Codex served two system prompts in turn during the third run, and which company had which is not known; the digest of the prompt used for the first 113 companies was not recorded." in prompt


def test_what_three_facts_are_worth_is_told_by_the_corrected_test():
    parts = told(third=THIRD)
    rows = figures(parts)["without-facts"]["rows"]
    assert rows == [["Opus 5.6", "36 of 44", "35 of 44", "−2 points", "−11 to +7", "No difference shown"], ["GPT-6.3 Astra", "37 of 44", "33 of 44", "−9 points", "−18 to −2", "No difference shown"]]
    said = part(parts, "without-words")
    assert "GPT-6.3 Astra’s range leaves zero out" in said and "0.25" in said and "no proof that the three facts are worth nothing" in said
    other = deepcopy(THIRD)
    other["without"]["models"]["astra-graded"]["measures"]["in_time"]["differs"] = True
    assert figures(told(third=other))["without-facts"]["rows"][1][-1] == "Differs"
    assert "2.1.355" in part(parts, "without-tools") and "2.1.358" in part(parts, "without-tools") and "3 of 24" in part(parts, "without-tools")


def test_every_number_of_the_joined_result_is_a_total_of_its_files():
    allowed = numbers([FIRST, SECOND, THIRD, TOLD, TRAINED, CLOSED, PLAN, ASKED_AS]) | {str(story.TIMELY_DAYS), str(story.SURE), str(outcome.PAIRS_ALL), str(PLAN["yardstick"]["middle"] + story.TIMELY_DAYS), story.percent(PLAN["yardstick"]["seen"] / PLAN["yardstick"]["cases"]).rstrip("%")}
    counts = FIRST["counts"]
    own = THIRD["informed"]["own_level"][outcome.INFORMED]["timely_as_said"]
    allowed |= {str(counts["struck"] - counts["struck_and_readable"]), str(PLAN["listed"] - counts["companies_met_by_each_model"]), str(sum(k["model"] - k["program"] for k in FIRST["sooner"]["by_problem"])), str(sum(e["kept"] + e["lost"] for e in SECOND["episodes"].values())), str(round(own["value"] * own["families"]))}
    allowed |= {str(sum(n)) for run_ in (FIRST, SECOND) for k in [run_["sooner"]["by_problem"]] for n in ([x["of"] for x in k], [x["program"] for x in k], [x["model"] for x in k], *([x["other_models"][m] for x in k] for m in k[0]["other_models"]))}
    allowed |= set(THIRD["again"]["tool_versions"]) | {f"{third.LEVEL:g}"} | {story.points(THIRD["parts"]["measures"]["in_time"]["second_less_first"]["value"] * 100).lstrip("−+")}
    text = json.dumps(told(third=THIRD), ensure_ascii=False)
    for name in sorted({*NAMES.values(), *(r["name"] for r in SECOND["first_look"]["rows"].values()), *(a.get("model", "") for a in ASKED_AS.values())} - {""}, key=len, reverse=True):
        text = text.replace(name, "")
    printed = {n.rstrip(",.") for n in re.findall(r"\d[\d,.]*", text)}
    assert len(printed) > 100 and printed - allowed == set()


# ── What the browser check holds, held here without a browser ──


class Node:
    """The least of a document: enough to read the fields that the browser check reads (`gathered` in page-rules.mjs)."""

    def __init__(self, tag, attributes, parent=None):
        self.tag, self.attributes, self.parent, self.children = tag, dict(attributes), parent, []

    def all(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.all()

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def seen(self) -> str:
        hidden = lambda n: n.tag in ("script", "style", "template", "noscript", "svg", "head") or "hidden" in n.attributes  # noqa: E731
        return "".join(c if isinstance(c, str) else "" if hidden(c) else c.seen() + " " for c in self.children)

    def has(self, name) -> bool:
        return name in (self.attributes.get("class") or "").split()

    def within(self, name):
        node = self
        while node and not node.has(name):
            node = node.parent
        return node


class Document(HTMLParser):
    VOID = ("meta", "link", "input", "br", "img", "hr")

    def __init__(self, markup):
        super().__init__()
        self.root = self.at = Node("", ())
        self.feed(markup)

    def handle_starttag(self, tag, attributes):
        node = Node(tag, attributes, self.at)
        self.at.children.append(node)
        if tag not in self.VOID:
            self.at = node

    def handle_startendtag(self, tag, attributes):
        self.at.children.append(Node(tag, attributes, self.at))

    def handle_endtag(self, tag):
        assert self.at.tag == tag, (self.at.tag, tag)
        self.at = self.at.parent

    def handle_data(self, data):
        self.at.children.append(data)

    def by_id(self, name):
        return next((n for n in self.root.all() if n.attributes.get("id") == name), None)


def gathered(markup: str) -> dict:
    """The fields of `gathered` in page-rules.mjs, read from the built page."""
    document = Document(markup)

    def rows(name):
        found = document.by_id(name)
        return [[cell.text() for cell in row.children] for row in found.all() if row.tag == "tr" and row.parent.tag == "tbody"] if found else []
    result = document.by_id("result")
    said = [n for n in result.all() if n.tag in ("p", "figcaption") and not any(c.tag == "p" for c in n.all())]
    between = Document(markup[markup.rindex("<", 0, markup.index('id="result-title"')):markup.rindex("<h3", 0, markup.index('id="practice-title"'))].rsplit('<div class="c-opener">', 1)[0])
    return {"inTime": rows("in-time"), "beforeEnd": rows("before-end"), "toldMore": rows("told-more"), "trained": rows("with-trained"), "pairs": rows("model-pairs"), "order": [n.attributes.get("id") for n in result.all() if n.has("c-figure")],
            "twoParts": rows("two-parts"), "closed": between.root.text(), "money": [[n.text(), (n.within("c-figure") or n).text()] for n in said], "result": result.text(), "body": document.root.seen()}


RULES = Path(__file__).parent / "browser" / "page-rules.mjs"


def ruled(fields: dict) -> list[str]:
    node = shutil.which("node")
    assert node, "the rules of the browser check are read with Node: install it, or these tests hold nothing"
    return json.loads(subprocess.run([node, str(RULES)], input=json.dumps(fields), capture_output=True, text=True, check=True).stdout)


def test_the_browser_checks_rules_hold_on_the_page_and_on_the_made_up_ones(tmp_path, monkeypatch):
    for n, run in enumerate(RUNS):
        (tmp_path / f"{n}").mkdir()
        fields = gathered(page(tmp_path / f"{n}", monkeypatch, run))
        assert set(fields) == set(re.findall(r"^    (\w+)(?::|,)", RULES.read_text(encoding="utf-8").split("return {")[1].split("};")[0], re.MULTILINE))
        assert fields["money"] and len(fields["inTime"]) == len(fields["beforeEnd"]) == len(fields["toldMore"]) == len(fields["trained"]) == 6 and ruled(fields) == []
    # The page as it is, whose third run adds two figures.
    (tmp_path / "now").mkdir()
    with monkeypatch.context() as as_it_is:
        as_it_is.setattr(replay, "SECOND", replay.SITE / "second-run.json")
        as_it_is.setattr(replay, "THIRD", replay.SITE / "third-run.json")
        now = gathered(page(tmp_path / "now", as_it_is))
    assert len(now["twoParts"]) == 3 and {"two-parts", "without-facts"} <= set(now["order"]) and ruled(now) == []
    assert any("do not stand in their order" in w for w in ruled(now | {"order": [name for name in now["order"] if name != "without-facts"]}))
    # The trained program's table is asked for only where there is one.
    assert ruled(fields | {"trained": [], "order": [name for name in fields["order"] if name != "with-trained"]}) == []
    # Each rule bites: a page that breaks it is refused, for that reason and no other.
    row = lambda ranged, said: [["Made-up Sol", "1 of 9", "2 of 9", "1 of 5", "1 of 5", "+1 point", ranged, said]]  # noqa: E731
    apart = "Cannot be told apart from the rival"
    for change, reason in [
        ({"money": [["It costs less.", "It costs less."]]}, "without a dollar figure"), ({"money": [["No cost in dollars is given.", "about $2.10 No cost in dollars is given."]]}, "beside one"),
        ({"inTime": row("+2 to +9", apart) * 6}, "beside the range"), ({"beforeEnd": row("−9 to −2", "More than the rival") * 6}, "beside the range"),
        ({"toldMore": [["Made-up Sol", "1 of 9", "2 of 9", "+1 point", "−1 to +2", "More than this program"]] * 6}, "beside the range"), ({"trained": row("+2 to +9", "Fewer than this program") * 6}, "beside the range"), ({"inTime": fields["inTime"][:4]}, "not on the page"),
        ({"order": fields["order"][::-1]}, "do not stand in their order"), ({"closed": fields["closed"] + "on day 9"}, "names a day"), ({"pairs": [[*r[:6], "9"] for r in fields["pairs"]]}, "their false alarms"),
        ({"body": fields["body"] + " sealed "}, 'the page says "sealed"'), ({"body": fields["body"].replace("half of them took more", "some took more")}, "never explained"), ({"result": ""}, "what the practice runs allowed"),
    ]:
        assert (found := set(ruled(fields | change))) and len(found) == 1 and reason in next(iter(found)), (reason, found)
    # An end that rounds to nothing settles nothing.
    assert ruled(fields | {"inTime": row("0 to +12", "More than the rival") * 6}) == ruled(fields | {"inTime": row("0 to +12", apart) * 6}) == []


# ── No table is wider than its box, at any width, and nothing that reads as one is cut ──

REM = 16
MONO = 0.6                      # the advance of IBM Plex Mono, in ems: every figure and every heading of a table
SANS = 0.62                     # a wide mean for the letters of a name or a kind of problem
SIZE = {"t-th": 0.75 * REM, "t-td": 0.9 * REM}
TRACKED = 0.16                  # what a heading adds between two letters
BETWEEN = REM                   # the space on the left of every column but the first, on the right of the first


def needed(table: Node, wraps: bool) -> float:
    """The least width at which the table can stand in columns: for each, its longest piece that does not break."""
    widest: dict[int, float] = {}
    for row in (n for n in table.all() if n.tag == "tr"):
        for i, cell in enumerate(row.children):
            kind = "t-th" if cell.has("t-th") else "t-td"
            letter = SIZE[kind] * (MONO + TRACKED if kind == "t-th" else MONO if cell.has("t-num") else SANS)
            kept = {c.text() for c in cell.children if isinstance(c, Node) and (c.has("figure") or c.has("whole"))}
            text = cell.text()
            for whole in kept:
                text = text.replace(whole, whole.replace(" ", "\N{NO-BREAK SPACE}"))
            pieces = text.split(" ") if wraps or kind == "t-th" else [text]
            widest[i] = max(widest.get(i, 0), max(map(len, pieces)) * letter + BETWEEN)
    return sum(widest.values())


def test_no_table_is_wider_than_its_box_at_any_width(tmp_path, monkeypatch):
    style = re.sub(r"/\*.*?\*/", "", (replay.SITE / "site.css").read_text(encoding="utf-8"), flags=re.DOTALL)
    assert re.search(r"\.c-table-wrap \{\s*container: c-table / inline-size;", style)
    blocks = float(re.search(r"@container c-table \(max-width: (\d+)rem\)", style)[1]) * REM
    wraps = bool(re.search(r"\.c-table\.days :is\(th, td\)\.c-table__num \{\s*white-space: normal;", style.split("@container c-table")[0]))
    looked = 0
    for n, run in enumerate(RUNS):
        (tmp_path / f"{n}").mkdir()
        document = Document(page(tmp_path / f"{n}", monkeypatch, run))
        for table in (t for t in document.root.all() if t.tag == "table" and t.children):
            label = table.parent.attributes.get("aria-label")
            # In columns only where its box is wider than this, and then it fits; as blocks, two cells stand side by side in the narrowest window.
            assert (least := needed(table, wraps)) < blocks, (label, least)
            for cell in (c for c in table.all() if c.tag == "td"):
                assert all(len(piece) * SIZE["t-td"] * MONO <= (280 - REM) / 2 for piece in [*(f.text() for f in cell.all()), *re.sub(r"\d+ (?:of|and|to) \d+", "", cell.text()).split()]), (label, cell.text())
            looked += 1
    assert looked >= 11 * len(RUNS)
    # The table that the script writes under a replay: a day, one column for each answer, and whether it called.
    for path in sorted((tmp_path / "0" / "out" / "data" / "seen").glob("*-graded.json")):
        v = json.loads(path.read_text(encoding="utf-8"))
        heads = [v["labels"]["day"], *(a["words"] for a in v["answers"]), v["labels"]["alarm"]]
        assert sum(max(map(len, head.split())) * SIZE["t-th"] * (MONO + TRACKED) + BETWEEN for head in heads) < blocks, path.name


def test_no_figure_of_a_running_text_can_be_cut_from_its_of(tmp_path, monkeypatch):
    markup = page(tmp_path, monkeypatch)
    text = [re.sub(r"<[^>]+>", "", m[2]) for m in re.finditer(r"<(p|li|h[1-6])\b[^>]*>(.*?)</\1>", markup, re.DOTALL)]
    assert any("\N{NO-BREAK SPACE}of\N{NO-BREAK SPACE}" in t for t in text) and any("\N{NO-BREAK SPACE}of\N{NO-BREAK SPACE}the\N{NO-BREAK SPACE}" in t for t in text)
    cut = re.compile(rf"\d[\d.,]*%?\s(?:of\sthe|of|and|to)\s[+−]?\$?\d|(?<![\w.\N{{NO-BREAK SPACE}}])\d(?:[\d.,]*\d)?%?\s(?:{replay.COUNTS})\b|\b(?i:{replay.WORDED})\s(?:{replay.COUNTS})\b|\bof(?:\sthe)?\s\d")
    # A number holds the word it counts, and no other: not a "this" that follows a day, and never two words, which a narrow column could not hold.
    for said, kept in (("30 days", "30_days"), ("3 minutes", "3_minutes"), ("113 companies", "113_companies"), ("1.0 million tokens", "1.0_million tokens"), ("116 healthy companies", "116_healthy companies"),
                       ("By day 581 this company", "By day 581 this company"), ("14 where", "14 where"), ("of the 44 problems", "of_the_44_problems"), ("on day 90 to day 720", "on day 90 to day 720"),
                       ("nine kinds of company", "nine_kinds of company"), ("Nine kinds", "Nine_kinds"), ("five of them", "five of them"), ("ten points are ten more", "ten_points are ten more"), ("often two", "often two")):
        assert replay._kept(said) == kept.replace("_", "\N{NO-BREAK SPACE}"), said
    # The browser check looks for the same words, from the same list.
    script = (Path(__file__).parent / "browser" / "site-check.mjs").read_text(encoding="utf-8")
    assert script.count(f"(?:{replay.COUNTS})") == 2 and "|".join(f"[{w[0].upper()}{w[0]}]{w[1:]}" for w in replay.WORDED.split("|")) in script
    assert any("\N{NO-BREAK SPACE}points" in t for t in text)
    # In a table the same is one piece: a difference with its unit; a range has no room for it on a phone, and gives it in its heading.
    cells = re.findall(r"<td[^>]*>(.*?)</td>", markup)
    assert any("points" in c for c in cells) and not [c for c in cells if re.search(r"\d (?:points?|million)\b", re.sub(r'<span class="figure">[^<]*</span>', "", c))]
    whole = lambda t: [m[0] for m in cut.finditer(t) if " " in m[0]]  # noqa: E731
    assert not [c for t in text for c in whole(t)]

    # The same in every sentence that the script writes: the scene, the roads, the replays. Only a model's own SQL is left as it was written.
    def said(value, key=""):
        if isinstance(value, dict | list):
            for k, v in value.items() if isinstance(value, dict) else ((key, v) for v in value):
                yield from said(v, k)
        elif isinstance(value, str):
            yield key, value
    files = sorted(p for p in (tmp_path / "out" / "data").rglob("*.json") if p.name not in replay.TOTALS)      # those are totals, given as they are
    told = [pair for path in files for pair in said(json.loads(path.read_text(encoding="utf-8")))]
    assert sum("\N{NO-BREAK SPACE}" in t for _, t in told) > 100
    assert not [c for key, t in told if key != "sql" for c in whole(t)] and not [t for key, t in told if key == "sql" and "\N{NO-BREAK SPACE}" in t]


def test_no_model_s_name_can_part_from_its_version(tmp_path, monkeypatch):
    # Every name with a version that a file of the page gives, whatever its maker's way of writing it.
    files = [FIRST, SECOND]
    names = {m["name"] for run in files for m in (*run["models"].values(), *run.get("first_look", {}).get("rows", {}).values()) if re.search(r"\d", m["name"])}
    names |= {row["words"] for row in json.loads(replay.SCORES.read_text(encoding="utf-8"))["rows"] if row["model"]}
    assert {"Opus 5.6", "GPT-6.2 Sol"} <= names and len(names) == 9
    markup = page(tmp_path, monkeypatch)
    # A line breaks after a hyphen whatever the space beside it is: each name that has one stands in a span that never breaks, wherever it is seen.
    style = (replay.SITE / "site.css").read_text(encoding="utf-8")
    assert re.search(r"\.figure,\n\.whole \{\n  white-space: nowrap;", style)
    hyphened = {n for n in (*names, *(m["name"] for m in files[1]["first_look"]["rows"].values())) if "-" in n and n != "Whole-company test"} | {SECOND["first_look"]["rows"][SECOND["first_look"]["model"]]["name"]}
    assert {"GPT-6.2 Sol", "GPT-6.3 Astra", "GPT-6 Luna", "Gemini Helium"} == hyphened
    body = markup[markup.index("<body"):]
    for name in hyphened:
        whole = f'<span class="whole">{replay._names(name)}</span>'
        assert body.count(whole) >= 3 and not re.search(rf">[^<]*{re.escape(name).replace(chr(92) + ' ', '.')}", body.replace(whole, "")), name
        # Its label in a cell of a narrow screen begins the line, and has room there; and the script, which has no such span, never writes the name.
        assert (len(name) + 1) * SIZE["t-td"] * MONO <= (280 - REM) / 2 and all(h.startswith(name) for h in re.findall(r'data-label="([^"]*)"', markup.replace(chr(160), " ")) if name in h)
        assert not [p for p in (tmp_path / "out" / "data").rglob("*.json") if p.name not in ("second-run.json", "third-run.json") and name.split()[0] in p.read_text(encoding="utf-8")]
    # What is copied, or searched, is the model's own name: the span adds no letter.
    assert "GPT-6.2 Sol" in words(markup) and not re.search("[\N{NON-BREAKING HYPHEN}\N{WORD JOINER}\N{SOFT HYPHEN}]", markup)
    assert replay._held("<title>A-1</title><body><p title=\"A-1\">A-1, B 2</p>", ["A-1", "B 2"]) == '<title>A-1</title><body><p title="A-1"><span class="whole">A-1</span>, B 2</p>'
    shown = re.sub(r"<(script|style)\b.*?</\1>", "", markup, flags=re.DOTALL)
    # The visible text, and the label that a cell carries on a narrow screen; the names of regions, read aloud only, may keep a plain space.
    pieces = [html.unescape(t) for t in (*re.findall(r">([^<]+)<", shown), *re.findall(r'data-label="([^"]*)"', shown))]
    data = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "out" / "data").rglob("*.json") if p.name not in replay.TOTALS)      # totals, as they are
    for name in names:
        whole = name.replace(" ", "\N{NO-BREAK SPACE}")
        assert any(whole in t for t in pieces) and not [t for t in pieces if name in t], name
        assert name not in re.sub(r'"name": ?"[^"]*"', "", data), name


def test_the_practice_figure_names_its_own_models_whatever_stands_above_it(tmp_path, monkeypatch):
    rows = json.loads(replay.SCORES.read_text(encoding="utf-8"))["rows"]
    names = [row["words"] for row in rows if row["model"]]
    for n, run in enumerate((None, made_up(FIRST))):
        (tmp_path / f"{n}").mkdir()
        text = words(page(tmp_path / f"{n}", monkeypatch, run))
        opening = text[text.index("The same question on open practice companies."):].split("A reader does well")[0]
        assert f"Before they met the closed companies, {', '.join(names[:-1])} and {names[-1]} met" in opening and "Made-up" not in opening
        assert not re.search(r"the run above|the same models|just heard", opening)
    # The names are the figure's own rows, not typed.
    assert "Another model met" in story.practised([{"words": "Another model", "model": True}, {"words": "A program", "model": False}])
