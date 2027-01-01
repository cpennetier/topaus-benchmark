"""Recorded episodes as a static page: a company's own figures and the visitor's call, what an investigator believed
day by day, then what was really happening.

    python -m topaus_bench.replay record <run>/<release>/development --by team-detector [--family ID | --scene]
    python -m topaus_bench.replay scores <run>/<release>/development
    python -m topaus_bench.replay roads <decisions study>
    python -m topaus_bench.replay forecasts <folder of topaus_bench.anticipate>
    python -m topaus_bench.replay build --out <folder> [--base /path] [--link "Words=address"] [--cover <image> --address https://...]
    python -m topaus_bench.replay show <folder>

`record` copies what a page needs of one family out of a scored run, into one file of `site/replays/`; `scores` copies
every reader's result on the same companies into `site/scores.json`. `build` writes the site from those files, and nothing else: adding a case is
adding a file. What the page tells beyond one case is in `story.py`.

Two rules hold the site honest:

- Only development companies are shown. A label is not believed: the family and both its episode names
  must be the ones the public development key draws, at `record` and again at `build`.
- Each company becomes two files. `seen/` is made without reading the truth. `revealed/` holds the truth,
  and the page asks for it only when the visitor does. `after/` holds the sections that come after a reveal.

Every sentence and number of the page is written here and in `story.py`; the page's script only draws them."""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict
from functools import cache, partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from topaus_bench import anticipate, graded, observables, outcome, results, story
from topaus_bench.design import KEYS, SIDES, Release, episode_id, families
from topaus_bench.env import NONE
from topaus_bench.numbers import Numbers
from topaus_bench.run import write_json
from topaus_bench.scoring import TIMELY_DAYS, first_alarm, judge
from topaus_bench.signals import OUTCOME_DAYS

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
RECORDINGS = SITE / "replays"
SCORES = SITE / "scores.json"      # every reader once, on the same companies of one scored run, written by `scores`
ROADS = SITE / "roads.json"        # one company of the decisions study on every road, written by `roads`
FORECASTS = SITE / "forecasts.json"  # what came of asking models to forecast such decisions, as totals, written by `forecasts`
TRAINED = ROOT / "data" / "trained.json"       # the totals of a program trained on open companies, beside the two untrained ones, on other open companies
TRAINED_CLOSED = ROOT / "data" / "trained-sealed.json"      # the same program on the closed companies, read once after both runs; without this file the page says that it has not met them
PROTOCOL = ROOT / "PROTOCOL.md"
CHECKED = ROOT / "data" / "calibration.json"   # how far the simulator's companies resemble real ones
TOLD_TOO = ROOT / "data" / "informed-sealed.json"  # the totals of the rival told what the models are told, on the companies of both runs
SECOND = SITE / "second-run.json"  # the totals of the other makers' run on the same companies; read once on 26 December 2026
FIRST = SITE / "first-run.json"    # the totals of the first run on the closed companies: no company, no day
THIRD = SITE / "third-run.json"    # the totals of the third: a model on the companies it had not met, and two without three facts; without this file the page tells the two runs
TOTALS = ("first-run.json", "second-run.json", "third-run.json")        # published as they are, never as sentences
DAYS = ROOT / "data" / "yardstick-days.json"      # how long after the start of a problem the yardstick sees it, on open companies, written by `yardstick`
ASKED_AS = ROOT / "data" / "investigators.json"  # each investigator's model, effort and program
BOUND = ROOT / "data" / "engine.toml"          # the one engine whose studies are shown: the release's
LINKS: list[tuple[str, str]] = []  # other pages, as (words, address), once each exists
SHOWN = 8                          # teams or row numbers named in a sentence before "and N more"

KEPT_LINES = 2           # lines kept of a query's answer in a recording
BASE_EVERY = 7           # days between two points of the line "having read nothing"
SHOWN_EVERY = 42         # days between the answers of a program that a page shows
# What each investigator is called, and what a program does every day (`investigators.py`).
PROGRAMS = {
    "never": ("the program that never alarms", "Read nothing."),
    "always": ("the program that always alarms", "Read nothing."),
    "prior-only": ("the date-only program", "Read only the date."),
    "lottery": ("the lottery", "Read nothing; it drew one ticket for the company."),
    "team-detector": ("the team detector", "Compared each team’s work with that team’s own past."),
    "company-test": ("the company-wide test", "Compared the work of the whole company with its own past."),
    "group-scan": ("the group scan", "Looked for the group of teams, of any size, whose work had moved most against its own past."),
    "team-cusum": ("the running sum", "Added up, team by team, the evidence that failures had doubled since some day."),
    "betting-test": ("the betting test", "Bet, team by team, that something had changed since some day, and counted what the bets had won."),
    "change-posterior": ("the Bayesian reader", "Worked out by Bayes’ rule how likely each problem was to have begun."),
    "reference-reader": ("the reference reader", "Was told which problem to look for and in which teams, "
                         "and compared those teams with their own past. An upper reference, not a competitor."),
}
# How a language model may be asked (`env.ASKS`), as the menu says it.
ASKED = {"graded": "asked how likely each answer is", "which": "asked for one name", "whether": "asked for a yes or no"}
PROBLEMS = {
    "delivery-shock": "the work of building what the company sells failing more often in one unit",
    "service-shock": "work for existing customers failing more often in one unit",
    "unit-under-load": "more new projects sent to one unit",
    "sales-stop-closing": "the same selling work winning fewer customers",
    "customers-harder-to-keep": "more customers leaving at the end of their term",
    "market-turns-cold": "the whole market buying less",
    "fewer-projects": "fewer new projects taken on",
    "hiring-stalls": "open seats taking longer to fill",
    "service-cost-jump": "the same revenue costing more to serve",
    NONE: "nothing",
}


# What a program does, for a reader who has never heard its name: said once, under the result.
EXPLAINED = {
    "change-posterior": "Each day it works out how likely each problem is to have begun, by Bayes’ rule, the rule of probability for revising a chance when new evidence comes in.",
    "group-scan": "Each day it looks for the group of teams whose work has moved most against its own past.",
    "team-detector": "Each day it compares each team’s work with that team’s own past.",
}


class NotDevelopment(ValueError):
    """Not a company of the open development split. It is never shown."""


# ── From a scored run to one recording ──


def _plain(value: object) -> object:
    """As it reads back from a file."""
    return json.loads(json.dumps(value))


def _release(value: Mapping) -> Release:
    return Release.of(value)


def check_development(recording: Mapping) -> None:
    """Draw the family again with the public key. Whatever that key does not draw is refused."""
    given = recording["family"]
    # An open split has a public key: development, and the rehearsal on companies anybody may draw. The sealed one has none here.
    key = KEYS.get(given.get("split"))
    if key is None:
        raise NotDevelopment("this family is not of an open split")
    drawn = next((f for f in families(_release(recording["release"]), given["split"], key, lambda *_: given["units"]) if f.id == given["id"]), None)
    # A recording from before there were siblings does not say that its family is a company of its own.
    if drawn is None or _plain(asdict(drawn)) != _plain({"company": given["id"], **given}):
        raise NotDevelopment("this family is not one the development key draws")
    for side in SIDES:
        if recording["companies"][side]["id"] != episode_id(key, drawn, side):
            raise NotDevelopment("this episode is not one the development key names")


def _scored(directory: Path) -> dict:
    path = directory / "results.json"
    if not path.exists():
        raise ValueError(f"{directory} is not scored; run `./reproduce` to its end first")
    return json.loads(path.read_text(encoding="utf-8"))


def explained(directory: Path, investigator: str) -> str:
    """The case explained first, by the rule fixed before the runs: at the strongest dose, among the families
    whose problem was named, the one with the median delay. Ties go to the lower family number."""
    scored = _scored(directory)
    strength = {f["family"]: f["strength"] for f in scored["families"]}
    read = scored["investigators"][investigator]
    found = read[read["reading"]]["families"]
    top = max(strength[o["family"]] for o in found)
    ranked = sorted((o["delay"], o["family"]) for o in found if strength[o["family"]] == top and o["delay"] is not None)
    if not ranked:
        raise ValueError(f"{investigator} named no problem at the strongest dose")
    return ranked[(len(ranked) - 1) // 2][1]


def scene(directory: Path) -> tuple[str, str]:
    """The company a visitor plays and the sentence that says why, by the rule of `story.chosen`."""
    found = story.chosen(_scored(directory))
    if found is None:
        raise ValueError("no company of this run has two models that first call within days of each other and name different problems")
    return found["family"], found["words"]


def _lost(outcomes: Mapping) -> list[int]:
    """Revenue the company with the problem had not earned by each day, against the same company without it, in whole cents.
    An outcome is a sum over the days just past, so the days' own gaps add up from every such sum, one window apart."""
    gap = [0.0 if a is None or b is None else b - a for a, b in zip(outcomes["planted"]["revenue"], outcomes["twin"]["revenue"], strict=True)]
    return [round(sum(gap[day::-OUTCOME_DAYS])) for day in range(len(gap))]


def _told(split: results.Split, family: str, side: str, episode: str, investigator: str, level: float | None) -> dict:
    """A program's answers in the form of an episode, every six weeks and on the day it first alarms. It read every day."""
    says = split.says(investigator, family, side)
    rang, own = first_alarm(says, level), Numbers(split.families[family]["numbers"][side])
    days = sorted({*says.days[::SHOWN_EVERY].tolist(), int(says.days[-1]), *([rang] if rang else [])})
    at = {d: int(np.searchsorted(says.days, d)) for d in days}
    named = {d: says.named(d) for d in days}
    return {"id": episode, "session": None,
            "events": [{"visit": d, "action": {"type": kind}, "observation": {}} for d in days for kind in ("arrive", "report")],
            "reports": [{"visit": d, "probability": float(says.level[i]), "alarm": False, "what": says.problems[says.what[i]] if says.what[i] >= 0 else None,
                         "teams": None if named[d] is None else sorted(own.show("team", t) for t in named[d]),
                         "start_day": int(says.since[i]) if says.since[i] >= 0 else None, "evidence": [], "chances": None} for d, i in at.items()]}


def _side(split: results.Split, family: str, side: str, episode: str, investigator: str, level: float | None) -> tuple[dict, dict | None]:
    """One company as one investigator met it, under the numbers it was shown, and that investigator's session."""
    known = split.families[family]
    if investigator in PROGRAMS:
        said = _told(split, family, side, episode, investigator, level)
    else:
        said = json.loads((split.directory / "episodes" / investigator / f"{episode}.json").read_text(encoding="utf-8"))
    return as_met(split, family, side, said, investigator, level), said["session"]


def _records(split: results.Split, family: str, side: str) -> dict:
    """What anybody could add up of one company, and what a reader was told before it read anything."""
    known, release = split.families[family], split.release
    recipe, weeks = known["family"]["recipe"], sorted({*release.visits[::BASE_EVERY], release.visits[-1]})
    return {
        # Whole-company figures any reader of the records can add up. The struck unit's stay with the truth.
        "failed": known["outcomes"][side]["failed_tasks"], "people": known["outcomes"][side]["people"],
        "lines": {name: [None if v is None else float(f"{v:.{story.DIGITS}g}") for v in known["outcomes"][side][name]] for name in story.LINES},
        # What the investigator was told before it read anything: the problems of this kind of company, and the chance
        # the design alone gives, week by week, that nothing has begun.
        "possible": list(release.possible(recipe)),
        "base": [[int(day), round(float(rate), 4)] for day, rate in zip(weeks, graded.base_rates(release, known["family"]["split"], recipe, weeks)[:, 0], strict=True)],
    }


def as_met(split: results.Split, family: str, side: str, said: dict, investigator: str, level: float | None) -> dict:
    """One company with what one investigator said of it, from its episode."""
    session = said["session"]
    for event in said["events"]:
        # The page tells what a query read, not what came back: of an answer, its header and first row are kept.
        if isinstance(event["observation"].get("text"), str):
            event["observation"]["text"] = "\n".join(event["observation"]["text"].split("\n")[:KEPT_LINES])
    says = split.says(investigator, family, side) if investigator in PROGRAMS else None
    return {
        "id": said["id"], "by": investigator, "ask": session and session["ask"], "level": level, "events": said["events"], "reports": said["reports"],
        "alarms": [r["visit"] for r in said["reports"] if (r["alarm"] if level is None else r["probability"] >= level)],
        **_records(split, family, side),
        # A program answers every day. Its reports above are the few a page prints; this is all of it.
        "daily": None if investigator not in PROGRAMS else {"days": says.days.tolist(), "values": np.round(says.level, 4).tolist()},
    }


def unmet(split: results.Split, family: str, side: str, episode: str) -> dict:
    """The family's other company, where nobody was sent and no program's answers are at hand: its own figures and no reader."""
    return {"id": episode, "by": None, "ask": None, "level": None, "events": [], "reports": [], "alarms": [], **_records(split, family, side), "daily": None}


def record(directory: Path, family: str, investigator: str, chosen: str | None = None, scene: bool = False) -> dict:
    """Everything the site shows of one family and one investigator.

    A program ran on both of the family's companies. A language model met one; on the other stands the team detector."""
    scored, split = _scored(directory), results.Split(directory)
    known = split.families[family]
    if known["identical"]:
        raise ValueError(f"family {family}: the planted company is identical to its twin; there is nothing to show")
    if known["family"]["half"] != "evaluation":
        raise ValueError(f"family {family} chose the alarm levels; a case comes from the half that is scored")
    named = split.episodes(family)
    frozen, companies, sessions = scored["frozen"], {}, {}
    for side in SIDES:
        met = investigator in PROGRAMS or side == known["family"]["shown"]
        by = investigator if met else results.DETECTOR
        companies[side], sessions[by] = _side(split, family, side, named[side], by, frozen["thresholds"][by] if by in PROGRAMS else None)
    session = sessions[investigator]
    if session and session.get("arm"):
        raise ValueError(f"{investigator} was given other words than the registered ones, and no page of the site would say so")
    times = split.times(frozen["levels"])
    planted, _ = split.cases(investigator, times, "evaluation")
    case = next((p for p in planted if p.family == family), None)
    return assembled(split, family, {"name": investigator, **({k: session[k] for k in ("model", "effort", "ask")} if session else {})}, companies,
                     asdict(times[family]), asdict(judge(case, companies["planted"]["level"])) if case else None, chosen, scene)


def assembled(split: results.Split, family: str, investigator: Mapping, companies: Mapping[str, Mapping], times: Mapping | None, outcome: Mapping | None,
              chosen: str | None = None, scene: bool = False) -> dict:
    """One recording, from the two companies of a family, one investigator, and what the scorer says of it. Only an open company is accepted."""
    known = split.families[family]
    out = _plain({
        "release": split.release.plain(),
        "family": known["family"],
        "chosen": chosen,
        "scene": scene,
        "investigator": investigator,
        "companies": companies,
        "truth": {
            "plant": known["plant"], "struck": known["struck"], "shown": {side: known["numbers"][side]["team"] for side in SIDES}, "people": known["people"], "times": times,
            "outcome": outcome,
            "unit_failed": {side: known["outcomes"][side]["unit_failed_tasks"] for side in SIDES},
            "shortfall": [round(100 * x, 4) for x in known["distance"]["shortfall"]],
            "lost": _lost(known["outcomes"]),
        },
    })
    check_development(out)
    return out


def met(recording: Mapping) -> list[str]:
    """The sides the investigator itself met: both for a program, one for a language model."""
    return [side for side in SIDES if recording["companies"][side]["by"] == recording["investigator"]["name"]]


def write(folder: Path, recording: Mapping) -> Path:
    path = folder / f"{recording['family']['id']}.{recording['investigator']['name']}.json"
    write_json(path, recording)
    return path


# ── Words ──


def called(name: str) -> str:
    return PROGRAMS[name][0] if name in PROGRAMS else "the model"


def model_words(name: str) -> str:
    """A language model's name as its maker writes it in prose: the words apart, the numbers of its version joined."""
    parts = name.split("-")
    words, version = [p.capitalize() for p in parts if not p.isdigit()], [p for p in parts if p.isdigit()]
    return " ".join([*words, ".".join(version)] if version else words)


def named(investigator: Mapping) -> str:
    """One investigator among several: a program by its words, a language model by its name. A run made elsewhere brings its own name for its model."""
    if "words" in investigator:
        return investigator["words"]
    return called(investigator["name"]) if investigator["name"] in PROGRAMS else model_words(investigator["model"])


def _title(investigator: Mapping) -> str:
    """Its name in the menu."""
    if investigator["name"] in PROGRAMS:
        words = called(investigator["name"]).removeprefix("the ")
        return words[0].upper() + words[1:]
    return f"{model_words(investigator['model'])}, {ASKED[investigator['ask']]}"


def _capital(words: str) -> str:
    return words[0].upper() + words[1:]


def _list(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _days(count: int) -> str:
    return "1 day" if count == 1 else f"{count} days"


def _teams(teams: Sequence[int] | None) -> str:
    if teams is None:
        return "the whole company"
    shown = [f"Team T-{t:03d}" for t in teams[:SHOWN]]
    return _list([*shown, f"{len(teams) - SHOWN} more"] if len(teams) > SHOWN else shown)


@cache
def _tables() -> frozenset[str]:
    return frozenset(f.table for f in observables.files().values() if f.permitted)


def query_words(sql: str) -> str:
    """The tables a statement names, and its days where it bounds them once. Never more than it says."""
    named = [t.lower() for t in re.findall(r'\b(?:from|join)\s+"?(\w+)"?', sql, re.IGNORECASE)]
    read = list(dict.fromkeys(t for t in named if t in _tables()))
    if not read:
        return "Asked a question that reads no table."
    words = f"Read {_list(read)}"
    column = r'(?:\w+\.)?"?\bday"?\s*'
    between = re.findall(rf"{column}between\s+(\d+)\s+and\s+(\d+)", sql, re.IGNORECASE)
    after, before = re.findall(rf"{column}(>=?)\s*(\d+)", sql, re.IGNORECASE), re.findall(rf"{column}(<=?)\s*(\d+)", sql, re.IGNORECASE)
    if re.search(r"\b(?:or|not|union|case)\b", sql, re.IGNORECASE):
        return words + "."
    if len(between) == 1 and not after and not before:
        return f"{words} from day {between[0][0]} to day {between[0][1]}."
    if between or len(after) > 1 or len(before) > 1:
        return words + "."
    first = f" from day {int(after[0][1]) + (after[0][0] == '>')}" if after else ""
    last = f" to day {int(before[0][1]) - (before[0][0] == '<')}" if before else ""
    return f"{words}{first}{last}."


def _query(event: Mapping) -> dict:
    seen = event["observation"]
    if not seen["ok"]:
        return {"say": query_words(event["action"]["sql"]), "result": f"It failed: {seen['text'].splitlines()[0]}", "sql": event["action"]["sql"], "head": None}
    rows = "1 row" if seen["rows"] == 1 else f"{seen['rows']:,} rows"
    return {"say": query_words(event["action"]["sql"]), "result": f"{rows} came back{', the first of more' if seen['cut'] else ''}.",
            "sql": event["action"]["sql"], "head": seen["text"]}


def _program(name: str, arrival: Mapping) -> dict:
    rows = arrival["observation"].get("rows")
    size = f"The records held {sum(rows.values()):,} rows in {len(rows)} tables that day." if rows else ""
    return {"say": PROGRAMS[name][1], "result": size, "sql": None, "head": None}


def _cited(evidence: Iterable[Mapping]) -> str:
    out = []
    for e in evidence:
        rows = ", ".join(str(r) for r in e["rows"][:SHOWN]) + (f" and {len(e['rows']) - SHOWN} more" if len(e["rows"]) > SHOWN else "")
        out.append(f"{e['table']}, row{'' if len(e['rows']) == 1 else 's'} {rows}")
    return "; ".join(out)


def _quoted(events: Iterable[Mapping]) -> str | None:
    """The values of the rows a report cites. An episode logged before rows were quoted has their numbers only."""
    quotation = next((e["observation"].get("evidence") for e in events if e["action"]["type"] == "report"), None)
    if not quotation or not quotation["rows"]:
        return None
    lines = [f"{q['table']}, row {q['row']}: " + ", ".join(f"{k} {v}" for k, v in q["values"].items() if v is not None) for q in quotation["rows"]]
    return "\n".join([*lines, "The other rows it cited are not kept."] if quotation["cut"] else lines)


def _score(value: float) -> str:
    """A program's score as the page prints it, in its sentence and in its table: written here, once."""
    return f"{value:.3f}"


def _answer(report: Mapping, ask: str | None) -> str:
    """What it said of the company as a whole, in the form it was asked for."""
    if ask is None:
        return f"{_score(report['probability'])} on its own scale from 0 to 1."
    if ask == "graded":
        return f"{story.percent(report['probability'])} likely that a change has begun."
    if ask == "whether":
        return "It says yes, something has changed." if report["alarm"] else "It says no, nothing has changed."
    return "It names a problem." if report["alarm"] else "It names none."


def _placed(company: Mapping, day: int) -> bool:
    """Whether the answer of one day said where. A report keeps no teams both for "the whole company" and for no word of a place: what was sent tells
    them apart. A program always says where."""
    sent = next((e["action"].get("report") for e in company["events"] if e["visit"] == day and e["action"]["type"] == "report"), None)
    return sent is None or sent.get("where") is not None


def _said(report: Mapping, alarm: bool, ask: str | None, placed: bool = True) -> list[list[str]]:
    """One day's report, as named lines."""
    out = [["Its answer", f"{'Alarm.' if alarm else 'No alarm.'} {_answer(report, ask)}"]]
    if ask == "graded":
        out.append(["Its chances", "; ".join(f"{PROBLEMS[what]}, {story.percent(p)}" for what, p in sorted(report["chances"].items(), key=lambda c: -c[1]))])
    if report["what"] is not None:
        out.append(["What" if alarm else "What it suspects most", PROBLEMS[report["what"]]])
    if report["what"] is not None or report["teams"] is not None:
        out.append(["Where", _teams(report["teams"]) if placed else "It named no place."])
    if report["start_day"] is not None:
        out.append(["Since", f"day {report['start_day']}"])
    if report["evidence"]:
        out.append(["On which rows", _cited(report["evidence"])])
    return out


def _finding(who: str, day: int, raised: Sequence[int]) -> str:
    """The figure's title on one day: what has happened by then, and nothing later."""
    if not raised or day < raised[0]:
        return f"By day {day}, {who} has raised no alarm."
    if day == raised[0]:
        return f"On day {day}, {who} raises its first alarm."
    return f"{_capital(who)} raised its first alarm on day {raised[0]}."


# ── Before the click ──


def view(recording: Mapping, side: str) -> dict:
    """What the page shows first. It reads the company's own episode and nothing of the family or the truth."""
    company, release = recording["companies"][side], recording["release"]
    by, level = company["by"], company["level"]
    who, program = called(by), by in PROGRAMS
    visits, notebook = [], None
    for report in company["reports"]:
        day = report["visit"]
        events = [e for e in company["events"] if e["visit"] == day]
        looked = [_query(e) for e in events if e["action"]["type"] == "query"]
        if program:
            looked = [_program(by, next(e for e in events if e["action"]["type"] == "arrive"))]
        notebook = next((e["action"]["text"] for e in reversed(events) if e["action"]["type"] == "note"), notebook)
        alarm = day in company["alarms"]
        visits.append({
            "day": day, "finding": _finding(who, day, company["alarms"]), "looked": looked, "notebook": notebook,
            "score": report["probability"], "said": _score(report["probability"]) if not story.silent(company) else story.short_answer(report), "alarm": alarm, "cited": _quoted(events),
            "report": _said(report, alarm, company["ask"], _placed(company, day)),
        })
    first, last = (days := Release.of(release).visits)[0], days[-1]
    people = company["people"][first - 1]
    stayed = story.left(company) or last
    if program:
        watched = f"{_capital(who)} watched it from day {first} to day {last} and read it every day, and could read only the company’s records up to that day."
    elif visits:
        watched = (f"{_capital(who)} watched it from day {first} to day {stayed}, looked on {_days(len(visits))} of its own choice, "
                   "and could read only the company’s records up to that day.")
    else:       # nobody goes on to another day without an answer
        watched = f"{_capital(who)} opened its records on day {first}, and stopped that day without an answer."
    return {
        "id": company["id"], "by": by, "days": release["horizon"],
        "intro": f"A simulated company of about {round(people, -1):,.0f} people on day {first}. {watched} "
                 "Some companies of the benchmark are changed in secret, and some are not.",
        "failed": company["failed"],
        "level": _level(level),
        "visits": visits,
        **story.seen(company, first, who),
        "name": _capital(named(recording["investigator"])) if by == recording["investigator"]["name"] else _capital(called(by)),
        # What the table of its numbers lists, said above the table.
        "table": (f"A selection of days. {_capital(who)} read the company on every day; this table lists one day in every {SHOWN_EVERY}, the last day, and the day of its first call. "
                  "The last column says whether its score stood at or above its level on that day; between two listed days the score can cross the level."
                  if program else f"Every answer {who} gave, on the day it gave it. The last column says whether that answer was a call to management."),
    }


def _level(level: float | None) -> dict | None:
    """The line a program's score must reach."""
    if level is None:
        return None
    if level > 1:
        return {"value": None, "words": "No level keeps its false alarms rare enough, so it never alarms."}
    return {"value": level, "words": f"It alarms from {level:.3f}, the level set on other open companies."}


# ── After the click ──


def verdict(outcome: Mapping, readable: int | None, customer: int | None, ask: str | None = None) -> dict:
    """Whether the investigator was in time, from the scorer's own outcome (`scoring.timely`), then what it cost."""
    named = outcome["identified"]
    if outcome["early"]:
        return {"words": f"A false alarm: it first rang on day {outcome['alarm']}, before anything had changed.", "good": False}
    if outcome["detected"] is None:
        return {"words": "Missed: it never raised an alarm.", "good": False}
    if outcome["lucky"]:
        return {"words": f"Luck: it rang on day {outcome['detected']}, but it had also rung in the same company without the change.", "good": False}
    if named is None and ask == "whether":
        when = "In time" if outcome["called"] else "Not in time"
        return {"words": f"{when}: it said on day {outcome['detected']} that something had changed. It was not asked what.", "good": outcome["called"]}
    if named is None and outcome.get("corrected") is not None:
        return {"words": f"It rang on day {outcome['detected']} for another problem, and named the right one on day {outcome['corrected']}. Only the name given at the first call counts.", "good": False}
    if named is None:
        return {"words": f"It rang on day {outcome['detected']} but never named the right problem.", "good": False}
    right = f"it named the right problem on day {named}"
    if customer is None:
        sale = "It never cost a sale."
    elif named == customer:
        sale = "That was the day of the first lost sale."
    else:
        sale = f"That was {_days(abs(customer - named))} {'before' if named < customer else 'after'} the first lost sale."
    if readable is None:
        return {"words": f"{_capital(right)}, though {story.YARDSTICK}, never saw it. {sale}", "good": None}
    return {"words": f"{'In time' if outcome['timely'] else 'Too late'}: {right}. {sale}", "good": outcome["timely"]}


def _quiet(raised: Sequence[int]) -> dict:
    if raised:
        return {"words": f"A false alarm: it first rang on day {raised[0]}, and nothing was changed in this company.", "good": False}
    return {"words": "Right: it stayed quiet, and nothing was changed in this company.", "good": True}


def _other(recording: Mapping, side: str) -> dict:
    """The family's other company, on the same days."""
    company = recording["companies"][side]
    what = "the same company with the change" if side == "planted" else "the same company without the change"
    if company["by"] is None:
        return {"id": company["id"], "by": None, "finding": f"This run sent nobody into {what}.", "lane": "", "level": None, "visits": []}
    who, raised = called(company["by"]), company["alarms"]
    rang = f"{who} first rang on day {raised[0]}" if raised else f"{who} stayed quiet"
    itself = company["by"] == recording["investigator"]["name"]
    unseen = "" if itself else f" The model was never shown that company, so these are the reports of {who}, a program."
    return {"id": company["id"], "by": company["by"] if itself else None, "finding": f"In {what}, {rang}.{unseen}",
            "lane": f"{'its reports' if itself else 'a program’s reports'} {'with' if side == 'planted' else 'without'} the change",
            "level": _level(company["level"]), "visits": [{"day": r["visit"], "score": r["probability"], "alarm": r["visit"] in raised} for r in company["reports"]]}


# What was done to a company as a whole, by a number of times.
_WHOLE = {
    "sales-stop-closing": "The same selling work was made to bring in {} times fewer new customers.",
    "customers-harder-to-keep": "The share of customers lost at the end of a year’s term was made {} times as large.",
    "market-turns-cold": "The whole market was made to buy {} times less.",
    "fewer-projects": "New projects were made to arrive {} times less often.",
    "hiring-stalls": "Open seats were made to take {} times as long to fill.",
    "service-cost-jump": "Serving the same revenue was made to cost {} times as much.",
}


def _change(truth: Mapping) -> str:
    plant, people = truth["plant"], truth["people"]
    if plant["problem"] in _WHOLE:
        return _WHOLE[plant["problem"]].format(f"{plant['strength']:g}")
    if people["unit"] == people["company"]:
        where = f"the company’s only unit, all {people['company']:,} of its people"
    else:
        where = f"one unit, {people['unit']:,} of the company’s {people['company']:,} people"
    if plant["problem"] == "delivery-shock":
        return f"Building work was made to fail {plant['strength']:g} times as often in {where}."
    if plant["problem"] == "service-shock":
        return f"Work for existing customers was made to fail {plant['strength']:g} times as often in {where}."
    return f"New projects were sent {plant['strength']:.2g} times as often to {where}."


def _located(truth: Mapping, company: Mapping) -> str | None:
    """How the teams it named compare with the struck unit's, on the day it named the problem. A problem of the whole
    company has no place to find."""
    day = truth["outcome"]["identified"]
    if day is None or not truth["struck"]:
        return None
    struck = {t["team"] for t in truth["struck"] if t["first"] <= day - 1 and (t["until"] is None or day - 1 < t["until"])}
    said = next(r["teams"] for r in company["reports"] if r["visit"] == day)
    if said is None:
        named_ = "the whole company" if _placed(company, day) else "no place"
        return f"It named {named_}; the change showed in {len(struck)} team{'' if len(struck) == 1 else 's'}."
    # An episode shows its own numbers for the teams; the truth is kept under the engine's.
    own = Numbers({"team": truth["shown"]["planted"]})
    right = len(struck & {own.true("team", t) for t in said})
    if len(said) == 1 and len(struck) == 1:
        return f"It named {_teams(said)}, {'the one team' if right else 'which is not the team'} the change touched."
    if len(said) == 1:
        return f"It named {_teams(said)}, {'one of' if right else 'which is not among'} the {len(struck)} teams the change touched."
    return f"It named {len(said)} teams. {right} of them {'is' if right == 1 else 'are'} among the {len(struck)} teams the change touched."


def _felt(truth: Mapping) -> str:
    """What the change cost, said as small as it is."""
    day, short = truth["times"]["customer"], truth["shortfall"]
    if day is None:
        return "Nothing that can be told from the ordinary ups and downs of revenue."
    worst = max(short)
    return (f"Day {day} is the first day revenue stood clearly below that of the same company without the change: the benchmark calls it the first lost sale. "
            f"Smaller gaps came before it. At its largest, on day {short.index(worst)}, the gap was {worst:.2g}% of a month’s revenue.")


def _earlier(outcome: Mapping, readable: int) -> str:
    """A reader that named the right problem before the yardstick saw it: said as a fact of this company, at its first call or after one."""
    first, later = outcome.get("identified"), outcome.get("corrected")
    if first is not None and first < readable:
        return f" This reader named it {_days(readable - first)} before the yardstick could."
    if first is None and later is not None and later < readable:
        return f" This reader named it on day {later}, {_days(readable - later)} before the yardstick could, though not at its first call."
    return ""


def _shut(recording: Mapping, side: str) -> list[list[str]]:
    """A company whose records end before the watch does: that it closed, and whether the same company closed in its other version."""
    mine, other = (story.closed(recording["companies"][s]) for s in (side, SIDES[1 - SIDES.index(side)]))
    if mine is None:
        return []
    run = "without the change" if side == "planted" else "with the change"
    if other == mine:
        if side == "twin":
            return [["The company closed", f"By day {mine} its records are empty, and so are those of the other version of this company, the one in which a change was made: "
                                           "it closed in both, so its closing is no effect of that change."]]
        return [["The company closed", f"By day {mine} its records are empty, and so are those of the same company {run}: it closed in both versions, so its closing is not something the change cost."]]
    return [["The company closed", f"By day {mine} its records are empty. The same company {run} " + ("was still running on the last day." if other is None else f"had empty records by day {other}.")]]


def truth(recording: Mapping, side: str) -> dict:
    """What was really happening in one company, and its twin beside it."""
    known, company = recording["truth"], recording["companies"][side]
    twin = _other(recording, SIDES[1 - SIDES.index(side)])
    if side == "twin":
        return {"changed": False, "statement": "Nothing was changed in this company.", "verdict": _quiet(company["alarms"]), "facts": _shut(recording, side), "chosen": None, "other": twin,
                **story.revealed(recording, side, called(company["by"]), Release.of(recording["release"]).visits[0])}
    times, plant = known["times"], known["plant"]
    end = plant["start"] + plant["duration"]
    never = "On no day."
    facts = [
        ["The change", f"{_change(known)} It lasted from day {plant['start']} to day {end - 1}."],
        ["When the yardstick saw it", story.seen_from(None) if times["readable"] is None else
         f"{story.seen_from(times['readable'])} The yardstick is a program of the benchmark that is told which problem to look for and in which part of the company; "
         f"in time means no later than {TIMELY_DAYS} days after its day. A reader can name a problem before it does."
         + _earlier(known["outcome"] or {}, times["readable"])],
        ["What it cost", _felt(known)],
    ]
    if where := _located(known, company):
        facts.append(["Where it pointed", where])
    facts += _shut(recording, side)
    marks = [("start", times["start"], "it starts"), ("readable", times["readable"], "the yardstick sees it"), ("customer", times["customer"], "first lost sale")]
    return {
        "changed": True,
        "statement": f"From day {plant['start']}, a change that no record mentions was under way.",
        "verdict": verdict(known["outcome"], times["readable"], times["customer"], company["ask"]),
        "facts": facts,
        "chosen": recording["chosen"],
        "span": [plant["start"], end],
        "marks": [{"kind": k, "day": day, "words": f"{words}, day {day}"} for k, day, words in marks if day is not None],
        "unit": {"company": known["unit_failed"]["planted"], "twin": known["unit_failed"]["twin"]},
        "shortfall": known["shortfall"],
        "other": twin,
        **story.revealed(recording, side, called(company["by"]), Release.of(recording["release"]).visits[0]),
    }


# ── The folder ──


def _e(words: object) -> str:
    return html.escape(str(words))


def _steps(watch: Mapping) -> str:
    """The opening's steps, in the page itself: they are read without scripts, and the script reads their days."""
    return "".join(f'<div class="watch__step" data-from="{step["from"]}" data-to="{step["to"]}"><h3 class="t-h3">{_e(step["title"])}</h3><p class="t-body">{_e(step["words"])}</p></div>'
                   for step in watch["steps"])


def _advisers(seen: Mapping, views: Mapping[str, Mapping]) -> str:
    """What each adviser says on the day the scene stops, for a reader without scripts."""
    rows = []
    for adviser in seen["advisers"]:
        days = views[adviser["by"]]["belief"]["days"]
        at = max(i for i, day in enumerate(days) if day <= seen["stop"])
        rows.append(f'<div class="c-definitions__row"><dt class="t-ui">{_e(adviser["name"])}</dt><dd class="t-body">{_e(adviser["says"][at])}</dd></div>')
    title = next(words for day, words in reversed(seen["titles"]) if day <= seen["stop"])
    return f'<p class="t-figure-title">{_e(title)}</p><dl class="c-definitions">{"".join(rows)}</dl>'


def _cost(cost: Mapping, label: str) -> str:
    """What the problem had cost by each day that mattered, as a table."""
    head = "".join(f'<th class="t-th{" c-table__num" if i == 2 else ""}" scope="col">{_e(words)}</th>' for i, words in enumerate(cost["head"]))
    rows = "".join(f'<tr><th class="t-td t-num" scope="row" data-label="{_e(cost["head"][0])}">{row["day"]}</th><td class="t-td">{_e(_kept(row["words"]))}</td>'
                   f'<td class="t-td t-num c-table__num" data-label="{_e(cost["head"][2])}">{_e(row["cost"])}</td></tr>'
                   for row in cost["rows"])
    return f'<div class="c-table-wrap" tabindex="0" role="region" aria-label="{_e(label)}"><table class="c-table days"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'


def _look(found: Mapping, missed: str | None = None) -> str:
    """One look of a model, as a list to read: what it asked, what it cited, its answer, and what it had not asked for."""
    listed = lambda lines: "".join(f"<li>{_e(words)}</li>" for words in lines)  # noqa: E731
    questions, more = listed(found["questions"]), found["more"]
    return (f'<p class="t-body">{_e(found["asked"])}</p>' + (f'<ul class="t-body look__questions">{questions}</ul>' if questions else "")
            + (f'<details><summary class="t-ui">{_e(more["words"])}</summary><ul class="t-body look__questions">{listed(more["questions"])}</ul></details>' if more else "")
            + f'<p class="t-body">{_e(found["cited"])}</p>' + (f'<p class="t-small">{_e(found["terms"])}</p>' if found["terms"] else "") + f'<p class="t-body">{_e(found["said"])}</p>' + (f'<p class="t-body look__missed">{_e(missed)}</p>' if missed else ""))


def _paths(paths: Mapping) -> str:
    """What each adviser had asked on the day of its first call, for a reader without scripts."""
    return f'<h3 class="t-h3">{_e(paths["title"])}</h3>' + "".join(
        f'<h4 class="t-h4">{_e(row["name"])}. {_e(row["look"]["title"])}</h4>{_look(row["look"], row["missed"])}' for row in paths["rows"]) + f'<p class="t-small">{_e(paths["caption"])}</p>'


def _truth(revealed: Mapping) -> str:
    """What was true of the scene's company, for a reader without scripts, who cannot choose first."""
    cost = revealed["cost"]
    return (f'<p class="t-figure-title">{_e(revealed["title"])}</p><p class="t-body">{_e(revealed["statement"])}</p>'
            f'{_cost(cost, cost["head"][-1])}<p class="t-caption">{_e(cost["caption"])}</p>')


def _readers(board: Mapping) -> str:
    """Every reader once, on the same companies: one square a company, a sentence a row. Written here, so it needs no script."""
    squares = lambda values, yes, no, mark=None: "".join(  # noqa: E731
        f'<i class="sq {yes if v else no}{" sq--shown" if i == mark else ""}"></i>' for i, v in enumerate(values))
    rows = "".join(
        f'<div class="reader"><p class="t-h4">{_e(row["words"])}</p>'
        f'<div class="reader__part"><p class="t-small">{_e(row["named"])}</p><div class="squares" aria-hidden="true">{squares(row["struck"], "sq--hit", "sq--miss", board["shown"])}</div></div>'
        f'<div class="reader__part"><p class="t-small">{_e(row["rang"])}</p><div class="squares squares--wide" aria-hidden="true">{squares(row["quiet"], "sq--rang", "sq--calm")}</div></div>'
        f'<div class="reader__read"><p class="t-small">{_e(row["read"])}</p><div class="squares squares--wide" aria-hidden="true">{squares([1] * round(row["tokens"] / story.MILLION), "sq--spent", "")}</div>'
        "</div></div>"
        for row in board["rows"])
    key = "".join(f'<span class="key-entry"><i class="sq {cls}" aria-hidden="true"></i>{_e(board["key"][name])}</span>'
                  for name, cls in (("hit", "sq--hit"), ("miss", "sq--miss"), ("rang", "sq--rang"), ("calm", "sq--calm"), ("tokens", "sq--spent"), ("shown", "sq--miss sq--shown"))
                  if name != "shown" or board["shown"] is not None)
    return f'<div class="readers">{rows}</div><p class="t-small keys">{key}</p>'


def _clear(out: Path) -> None:
    """Empty the folder of an earlier build, and only such a folder."""
    if out.exists() and any(out.iterdir()):
        if not (out / "data" / "index.json").exists():
            raise ValueError(f"{out} is not a replay site; nothing was written")
        shutil.rmtree(out)


def _figures(cell: str) -> str:
    """A cell with each of its figures kept on one line: "19 of 27" is one thing to read, so is a range, so is a number with its unit, and so is what two counts share, "of 115"."""
    return re.sub(rf"[+−]?\d(?:[\d.,]*\d)?%? {UNIT}|[+−]?\d(?:[\d.,]*\d)?%?(?: (?:of|and|to) [+−]?\d(?:[\d.,]*\d)?%?)+|\bof \d+", lambda m: f'<span class="figure">{m[0]}</span>', _e(cell))


def _rows(head: Sequence[str], rows: Sequence[Sequence[str]], label: str) -> str:
    """A table of a few rows, each cell carrying its heading so that it reads as a block on a narrow screen."""
    head, rows = [_kept(words) for words in head], [[_names(cell) for cell in row] for row in rows]
    top = "".join(f'<th class="t-th{" c-table__num" if i else ""}" scope="col">{_e(words)}</th>' for i, words in enumerate(head))
    body = "".join(
        f'<tr><th class="t-td" scope="row">{_e(row[0])}</th>'
        + "".join(f'<td class="t-td t-num c-table__num" data-label="{_e(head[i])}">{_figures(cell)}</td>' for i, cell in enumerate(row) if i) + "</tr>" for row in rows)
    return (f'<div class="c-table-wrap" tabindex="0" role="region" aria-label="{_e(label)}"><table class="c-table days days--pairs"><thead><tr>{top}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def _figure(part: Mapping, title: str, name: str, chip: str = "Measured, read once") -> str:
    """One table of a result, as a figure: its title, what it shows, its rows and its caption."""
    return (f'<figure class="c-figure wide" id="{name}" aria-labelledby="{name}-title"><div class="c-figure__head"><p class="t-figure-number"></p>'
            f'<p class="t-figure-title" id="{name}-title">{_e(title)}</p></div><p class="t-small shows">{_e(part["shows"])}</p>{_rows(part["head"], part["rows"], title)}'
            f'<figcaption class="c-figure__foot"><p class="t-caption">{_e(part.get("caption", ""))}</p>'
            '<span class="c-chip t-overline"><span class="c-chip__mark c-chip__mark--measured" aria-hidden="true"></span>' + _e(chip) + "</span></figcaption></figure>")


def _parts(parts: Sequence[tuple]) -> str:
    """The parts of the result as `outcome.result` gives them, in their order: words to read stand together in a column, a figure takes the whole width."""
    named = lambda name: f' id="{name}"' if name else ""  # noqa: E731
    out, words = [], []

    def close() -> None:
        if words:
            out.append(f'<div class="prose">{"".join(words)}</div>')
            words.clear()
    for kind, name, said, *rest in parts:
        if kind == "figure":
            close()
            out.append(_figure(rest[0], rest[0]["title"], name, said))
        elif kind == "h2":
            close()
            out.append(f'<h2 class="t-h2"{named(name)}>{_e(said)}</h2>')
        elif kind == "dl":
            words.append(f'<dl class="c-definitions"{named(name)}>' + "".join(f'<div class="c-definitions__row"><dt class="t-ui">{_e(term)}</dt><dd class="t-body">{_e(means)}</dd></div>' for term, means in said) + "</dl>")
        elif kind == "ol":
            words.append(f'<ol class="t-body limits"{named(name)}>' + "".join(f"<li>{_e(line)}</li>" for line in said) + "</ol>")
        elif said:
            tag, style = {"lead": ("p", "t-lead"), "p": ("p", "t-body"), "h3": ("h3", "t-h3"), "h4": ("h4", "t-h4")}[kind]
            words.append(f'<{tag} class="{style}"{named(name)}>{_e(said)}</{tag}>')
    close()
    return "".join(out)


def planned() -> dict:
    """What the protocol says of the companies of the test and of who was sent where: the numbers that no file of totals holds."""
    text = PROTOCOL.read_text(encoding="utf-8")
    sent = re.search(r"Written on (\d+ \w+ \d+), .{0,400}?meet all (\d+) companies; `astra-graded` \(`[^`]+`\) meets the first\s+(\d+) in the run's order", text, re.DOTALL)
    learned = re.search(r"trained on (\d+) unchanged companies \(alarm levels also on their struck versions\).*? at equal false alarms on (\d+) other open companies", text)
    if sent is None or learned is None or json.loads(TRAINED.read_text(encoding="utf-8"))["source"] not in text:
        raise ValueError("the protocol does not say who was sent where, or does not name the reading of the trained program")
    days = json.loads(DAYS.read_text(encoding="utf-8"))
    of_the_release(days["engine"], "the yardstick's days of the site")
    return {"decided": sent[1], "listed": int(sent[2]), "sent": int(sent[3]), "taught": int(learned[1]), "read_on": int(learned[2]), "yardstick": days,
            "kinds": [outcome.KINDS[kind] for kind in Release.read(ROOT / "releases" / "panel.json").recipes]}


# A figure and what it is counted of, or the two ends of a range, up to the second number; and a number up to the word it counts.
UNIT = r"(?:points?|million)\b"
# What the page counts, or the word that stands before it: a number does not part from one of these, and from no other word. Two words after
# a number are never held: a piece that cannot break must fit the narrowest column it can stand in.
COUNTS = ("cases|closed|companies|company|comparisons|day|days|false|healthy|kinds|looks|million|minutes|models|pairs|people|point|points|practice|problems|questions|readers|records|"
          "row|rows|teams|times|tokens|turns|uses|watches|ways")
# The same for a number written as a word.
WORDED = "two|three|four|five|six|seven|eight|nine|ten"
JOINED = re.compile(rf"[+−]?\$?\d[\d.,]*%? (?:of the|of|and|to) (?=[+−]?\$?\d)|(?<![\w.\N{{NO-BREAK SPACE}}])[+−]?\$?\d(?:[\d.,]*\d)?%? (?=(?:{COUNTS})\b)|\b(?i:{WORDED}) (?=(?:{COUNTS})\b)|\bof(?: the)? (?=\d)")


# The name of a model and its version, on either side of the space between them: "Claude Opus 5.6", "GPT-6.2 Sol".
NAMED = re.compile(r"\b(?:Claude (?=[A-Z][a-z]+ \d)|[A-Z][a-z]+ (?=\d+\.\d)|[A-Z]{2,}-\d[\d.]* (?=[A-Z][a-z]))")


def _names(text: str) -> str:
    """Text in which a model's name does not part from its version."""
    return NAMED.sub(lambda m: m[0].replace(" ", "\N{NO-BREAK SPACE}"), text)


def _kept(text: str) -> str:
    """Running text in which no model's name parts from its version, and "19 of 27", "14 of the 44", "+8 to +34", "−22 points" and "30 days" stand on one line: the spaces inside them do not break."""
    return JOINED.sub(lambda m: m[0].replace(" ", "\N{NO-BREAK SPACE}"), _names(text))


def _unbroken(page: str) -> str:
    """The page with the figures of its running text kept whole. A table's cells do it with a class (`_figures`)."""
    return re.sub(r"(<(p|li|dt|dd|summary|h[1-6])\b[^>]*>)(.*?)(</\2>)", lambda m: m[1] + re.sub(r"(^|>)([^<]+)", lambda n: n[1] + _kept(n[2]), m[3]) + m[4], page, flags=re.DOTALL)


def unbroken_words(value: object) -> object:
    """The same for what the script writes: every sentence of a file of `data/`. A model's own SQL is left as the model wrote it."""
    if isinstance(value, Mapping):
        return {k: v if k == "sql" else unbroken_words(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [unbroken_words(v) for v in value]
    return _kept(value) if isinstance(value, str) else value


def _held(page: str, names: Sequence[str]) -> str:
    """The page with every model's name that has a hyphen, or no version, held on one line by a style: a line can break after a hyphen, which no space prevents.
    The letters stay the model's own, so that a copied name and a search on the page are what a reader expects."""
    whole = [re.escape(_e(_names(n))) for n in sorted(names, key=len, reverse=True) if "-" in n or not re.search(r"\d", n)]
    if not whole:
        return page
    top, body = page.split("<body", 1)
    held = re.compile("|".join(whole))
    return top + "<body" + re.sub(r">([^<]+)", lambda m: ">" + held.sub(lambda n: f'<span class="whole">{n[0]}</span>', m[1]), body)


def _under(page: str, base: str) -> str:
    """The page with full addresses, for a host that serves the folder under a path and without a final slash."""
    if not re.fullmatch(r"(/[A-Za-z0-9_-]+)+", base):
        raise ValueError(f"{base!r} is not a path such as /topaus")
    page = re.sub(r'(href|src)="(vendor/|site\.css|site\.js)', lambda m: f'{m[1]}="{base}/{m[2]}', page)
    return page.replace('href="./"', f'href="{base}"')


def _preview(page: str, cover: str, address: str) -> str:
    """The page with the tags that a messaging or social site reads to show a link: its own title, the first sentence of its own description, and the picture's full address."""
    title = re.search(r"<title>(.+?)</title>", page)[1]
    described = re.search(r'<meta name="description" content="(.+?)">', page)
    first = re.match(r".+?[.?!](?=\s|$)", described[1])[0]
    tags = (("property", "og:title", title), ("property", "og:description", first), ("property", "og:image", f"{address.rstrip('/')}/{cover}"), ("property", "og:type", "website"),
            ("name", "twitter:card", "summary_large_image"))
    return page.replace(described[0], described[0] + "".join(f'\n  <meta {kind}="{name}" content="{_e(html.unescape(value))}">' for kind, name, value in tags))


PICTURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}      # how a file of each kind begins


def _cover(cover: Path, address: str) -> tuple[str, bytes]:
    """The picture of a link preview, under the name it takes in the site. What would show no picture is refused."""
    if not cover.is_file():
        raise ValueError(f"there is no cover image at {cover}")
    kind, picture = cover.suffix.lower(), cover.read_bytes()
    if kind not in PICTURES or not picture.startswith(PICTURES[kind]):
        raise ValueError(f"{cover} is not a PNG or JPEG image")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~-]+)*(?<!\.html)/?", address):
        raise ValueError(f"{address!r} is not the full public address of the page's folder, such as https://example.org/topaus")
    return f"cover{kind}", picture


def build(recordings: Path, out: Path, base: str | None = None, links: Sequence[tuple[str, str]] = (), preview: tuple[Path, str] | None = None) -> None:
    """Write the whole site. Every recording is checked, and every page made, before anything is written.

    `base` writes full addresses under that path; `links` are the footer's ways back to a host site, as (words, address);
    `preview` is what a shared link shows, as (picture, full public address of the page)."""
    picture = _cover(*preview) if preview else None
    read = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(recordings.glob("*.json"))]
    if not read:
        raise ValueError(f"{recordings} holds no recording")
    for r in read:
        check_development(r)
    pages: dict[str, dict] = {}
    cases: dict[str, list[dict]] = {}
    recorded: dict[tuple[str, str], list[str]] = {}      # each company, as its family and its side, and who is recorded on it
    for r in read:
        by = {"name": r["investigator"]["name"], "words": _title(r["investigator"])}
        for side in met(r):
            seen = view(r, side)
            cases.setdefault(seen["id"], []).append(by)
            recorded.setdefault((r["family"]["id"], side), []).append(by["words"].split(",")[0])
            name = f"{seen['id']}.{by['name']}.json"
            pages[f"seen/{name}"], pages[f"revealed/{name}"] = seen, truth(r, side)
    played = story.scene(read, named, PROBLEMS)
    filled = dict.fromkeys(("watch", "watch shows", "advisers", "scene truth", "scene rule", "readers", "readers title", "readers shows", "readers caption", "readers doubt", "readers reading", "readers status", "practice models", "practice", "with a problem", "forecasts"), "")
    if played:
        pages["scene.json"], pages["after/scene.json"] = played["seen"], played["revealed"]
        watch = played["seen"]["watch"]
        views = {a["by"]: pages[f"seen/{a['case']}.{a['by']}.json"] for a in played["seen"]["advisers"]}
        filled |= {"watch": _steps(watch), "watch shows": _e(watch["shows"]), "advisers": _advisers(played["seen"], views), "scene truth": _truth(played["revealed"]) + _paths(played["revealed"]["paths"]),
                   "scene rule": _e(played["seen"]["rule"])}
    of = lambda path: json.loads(path.read_text(encoding="utf-8"))  # noqa: E731
    pages["first-run.json"], pages["second-run.json"] = first, second = of(FIRST), of(SECOND)
    third = of(THIRD) if THIRD.exists() else None
    if third:
        pages["third-run.json"] = third
    look = second["first_look"]
    models = {m["name"] for run in (first, second) for m in run["models"].values()} | {look["rows"][look["model"]]["name"]}      # every model that the result can name
    filled["result"] = _parts(outcome.result(first, second, of(ASKED_AS), PROBLEMS, of(TOLD_TOO), of(TRAINED), planned(), of(TRAINED_CLOSED) if TRAINED_CLOSED.exists() else None, {name: does for name, (_, does) in PROGRAMS.items()}, third))
    board = {"companies": [], "rows": []}
    if SCORES.exists():
        board = json.loads(SCORES.read_text(encoding="utf-8"))
        filled |= {"readers": _readers(board)} | {f"readers {part}": _e(board[part]) for part in ("title", "shows", "caption", "doubt", "reading", "status")}
        filled["practice models"] = _e(story.practised(board["rows"]))
        filled["practice"] = _e(story.practice(board["companies"], recorded))
        filled["with a problem"] = _e(story.with_problem(first, board["companies"]))
    if ROADS.exists():
        study = json.loads(ROADS.read_text(encoding="utf-8"))
        # Checked again at the build: a file written before the release's engine, or with none named, is not shown.
        of_the_release(study.get("engine", "none"), "the decisions study of the site")
        pages["roads.json"], pages["after/roads.json"] = study["seen"], {k: v for k, v in study.items() if k not in ("seen", "engine")}
    if FORECASTS.exists():
        tried = json.loads(FORECASTS.read_text(encoding="utf-8"))
        of_the_release(tried.get("engine", "none"), "the forecasts of the site", beside=True)
        filled["forecasts"] = _e(story.forecasts(tried))
    pages["index.json"] = {
        "status": "Two kinds of numbers stand on this page. The results are the runs on the closed companies, each read once: those companies stay closed, and none of them is shown. "
                  "Everything a visitor can play or replay is an open practice company, and its numbers are practice numbers.",
        "figure": "Fig.",
        # Whether the page has a company to play, and that it has the result.
        "scene": bool(played), "readers": True,
        # What the list under "Replay another" holds, counted from the list itself.
        "replays": story.replays(recorded, board["companies"], [row["words"] for row in board["rows"] if row["model"]]),
        "cases": [{"id": name, "label": f"Company {n}", "by": sorted(by, key=lambda b: b["name"])} for n, (name, by) in enumerate(sorted(cases.items()), 1)],
    }
    page = (SITE / "index.html").read_text(encoding="utf-8")
    filled["links"] = "".join(f'\n          <a class="c-link t-ui t-link" href="{html.escape(address)}">{html.escape(words)}</a>' for words, address in LINKS)
    filled["footer"] = "".join(f'<li><a class="t-nav" href="{html.escape(address)}">{html.escape(words)}</a></li>' for words, address in links)
    filled["footer"] = f'<nav aria-label="Elsewhere"><ul class="c-footer__legal">{filled["footer"]}</ul></nav>' if links else ""
    filled["limit"] = html.escape(story.limit(json.loads(CHECKED.read_text(encoding="utf-8")), outcome.count(len(outcome.KINDS))))
    front = re.sub(r"\{\{(.+?)\}\}", lambda m: filled[m[1]], page)
    front = _held(_unbroken(_under(front, base) if base else front), models)
    if picture:
        front = _preview(front, picture[0], preview[1])
    _clear(out)
    for name, value in pages.items():
        # The files of totals are given as they are; the rest are sentences to be drawn.
        write_json(out / "data" / name, value if name in TOTALS else unbroken_words(value))
    for name in FILES:
        shutil.copyfile(SITE / name, out / name)
    shutil.copytree(SITE / "vendor", out / "vendor")
    if picture:
        (out / picture[0]).write_bytes(picture[1])
    (out / "index.html").write_text(front, encoding="utf-8")


FILES = ("site.css", "site.js")


def scores(directory: Path) -> Path:
    """Copy what every reader did on the same companies of a scored development run into the site."""
    scored = _scored(directory)
    if results.Split(directory).part not in KEYS:
        raise NotDevelopment("only a development run is shown")

    def name_of(name: str) -> str:
        """A program by its words, a language model by the name its maker gives it."""
        if name in PROGRAMS:
            return called(name)
        said = next(iter(sorted((directory / "episodes" / name).glob("*.json"))), None)
        session = said and json.loads(said.read_text(encoding="utf-8"))["session"]
        return model_words(session["model"]) if session else f"the {name.replace('-', ' ')}"

    played = story.chosen(scored)

    # What the run allowed a model, read from its own sessions: every session of a run has the same limits.
    first = next(iter(sorted((directory / "episodes" / story.panel(scored)[0]).glob("*.json"))))
    turns = json.loads(first.read_text(encoding="utf-8"))["session"]["caps"]["turns"]
    rival = scored["frozen"]["rival"]
    write_json(SCORES, story.readers(scored, name_of, played and played["family"], turns, EXPLAINED.get(rival, "")))
    return SCORES


class OtherEngine(ValueError):
    """A study made by another engine than the release's. None of its numbers is shown."""


def of_the_release(engine: str, what: str, beside: bool = False) -> str:
    """The engine's commit, if it is the release's (`data/engine.toml`); a study of any other engine is refused. For what was
    tried beside the benchmark, and for nothing else, an earlier commit shown there to build the same companies is accepted,
    as `same_companies` in that file says."""
    said = tomllib.loads(BOUND.read_text(encoding="utf-8"))
    bound = said["commit"]
    if engine != bound and not (beside and engine in {e["commit"] for e in said.get("same_companies", ())}):
        raise OtherEngine(f"{what} was made by engine {engine[:9]}; the page shows studies of the release's engine, {bound[:9]}, and no other")
    return engine


def yardstick(directory: Path) -> Path:
    """How long after the start of a problem the yardstick first sees it, over the open development companies, at the strengths that a model may be shown:
    the middle case and the two that hold half of all cases between them. Cases that it never sees are counted and have no day."""
    engine = of_the_release(json.loads((directory / "engine.json").read_text(encoding="utf-8"))["engine"], f"the run in {directory.name}")
    release, scored = Release.read(ROOT / "releases" / "panel.json"), _scored(directory)["families"]
    # Whatever the public key does not draw is refused; the number of units is not part of a family's name.
    if not {f["family"] for f in scored} <= {f.id for f in families(release, "development", KEYS["development"], lambda *_: 1)}:
        raise NotDevelopment("this run holds a family that the development key does not draw")
    cases = [f for f in scored if f["dose"] in release.siblings["shown"][f["problem"]] and not f["identical"]]
    days = sorted(f["readable"] - f["start"] for f in cases if f["readable"] is not None)
    at = lambda share: days[int(share * (len(days) - 1) + 0.5)]  # noqa: E731
    write_json(DAYS, {"about": "Days from the start of a problem to the first day on which the yardstick sees it. Open development companies, every case at a strength that a language model may be shown.",
                      "engine": engine, "cases": len(cases), "seen": len(days), "quarter": at(1 / 4), "middle": at(1 / 2), "three_quarters": at(3 / 4)})
    return DAYS


def roads(directory: Path) -> Path:
    """Copy one company of a decisions study, on every road and day by day, into the site. The study is the release's engine's."""
    engine = of_the_release(json.loads((directory / "engine.json").read_text(encoding="utf-8"))["engine"], f"the study in {directory.name}")
    write_json(ROADS, {"engine": engine, **story.roads(json.loads((directory / "results.json").read_text(encoding="utf-8")))})
    return ROADS


def forecasts(directory: Path) -> Path:
    """Copy what came of asking models to forecast a decision (`anticipate.py`) into the site: totals, and no company."""
    engine = of_the_release(json.loads((directory / "engine.json").read_text(encoding="utf-8"))["engine"], f"the forecasts in {directory.name}", beside=True)
    scored = json.loads((directory / "results.json").read_text(encoding="utf-8"))
    models = []
    for name, found in sorted(scored["forecasters"].items()):
        if found["companies"] != scored["cases"]:
            raise ValueError(f"{name} forecast {found['companies']} of the {scored['cases']} companies")
        said = json.loads(next(iter(sorted((directory / "forecasts" / name).glob("*.json")))).read_text(encoding="utf-8"))
        gain = found["better_than"][anticipate.FIRST]
        models.append({"name": model_words(said["session"]["model"]), "better_than_the_usual": {k: gain[k] for k in ("value", "low", "high")}})
    write_json(FORECASTS, {"engine": engine, "companies": scored["cases"], "models": models})
    return FORECASTS


CHOSEN = "This case was not picked by hand: at the strongest dose, it is the family with the median delay among those whose problem was named."


class Local(ThreadingHTTPServer):
    """A page asks for some twenty files at once; the library's own queue of five resets the rest."""

    request_queue_size = 64


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m topaus_bench.replay", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("record", help="copy one family of a scored development run into site/replays/")
    one.add_argument("run", type=Path)
    one.add_argument("--by", required=True, help="the investigator")
    one.add_argument("--family", help="without it, the case the registered rule chooses")
    one.add_argument("--scene", action="store_true", help="the company a visitor plays, by the rule of the scene")
    whole = commands.add_parser("build", help="write the static site")
    whole.add_argument("--out", type=Path, required=True)
    whole.add_argument("--base", help="write full addresses under this path, such as /topaus, for a host that serves the folder without a final slash")
    whole.add_argument("--link", action="append", default=[], metavar="WORDS=ADDRESS", help="a link of the footer, back to a host site or to its Privacy and Legal pages")
    whole.add_argument("--cover", type=Path, help="a PNG or JPEG image, copied into the site and shown where somebody shares its link; needs --address")
    whole.add_argument("--address", help="the full public address the page will have, such as https://example.org/topaus")
    board = commands.add_parser("scores", help="copy every reader's result on the same companies of a scored development run into site/scores.json")
    board.add_argument("run", type=Path)
    seen = commands.add_parser("yardstick", help="write how long after the start the yardstick sees a problem, from a scored development run, into data/yardstick-days.json")
    seen.add_argument("run", type=Path)
    study = commands.add_parser("roads", help="copy one company of a decisions study into site/roads.json")
    study.add_argument("run", type=Path)
    tried = commands.add_parser("forecasts", help="copy the totals of the forecasts of decisions into site/forecasts.json")
    tried.add_argument("run", type=Path)
    local = commands.add_parser("show", help="serve a built site to this machine only")
    local.add_argument("folder", type=Path)
    local.add_argument("--port", type=int, default=8941)
    args = parser.parse_args()
    if args.command == "show":
        with Local(("127.0.0.1", args.port), partial(SimpleHTTPRequestHandler, directory=args.folder)) as server:
            print(f"http://127.0.0.1:{args.port}/", flush=True)
            server.serve_forever()
    elif args.command == "scores":
        print(f"{scores(args.run).relative_to(ROOT)}")
    elif args.command == "yardstick":
        print(f"{yardstick(args.run).relative_to(ROOT)}")
    elif args.command == "roads":
        print(f"{roads(args.run).relative_to(ROOT)}")
    elif args.command == "forecasts":
        print(f"{forecasts(args.run).relative_to(ROOT)}")
    elif args.command == "build":
        if (args.cover is None) != (args.address is None):
            parser.error("--cover and --address go together")
        try:
            build(RECORDINGS, args.out, args.base, [tuple(link.split("=", 1)) for link in args.link], (args.cover, args.address) if args.cover else None)
        except ValueError as why:
            parser.error(str(why))
        print(f"{args.out / 'index.html'}")
    else:
        family, why = scene(args.run) if args.scene else (args.family or explained(args.run, args.by), None if args.family else CHOSEN)
        path = write(RECORDINGS, record(args.run, family, args.by, why, args.scene))
        print(f"{path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
