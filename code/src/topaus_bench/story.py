"""What the public page tells beyond one replay: what an investigator believed day by day, the visitor's own call and
how the scorer would judge it, the cases the page's sections show and the rule that chose each, and the scored results.

Every sentence and number of those sections is written here, from a recording (`replay.record`) or from the scored run.
The page's script only draws. Nothing in this file is a number typed for the page: a figure in a sentence comes from a
recording or from the scorer's own constants, and `tests/test_site.py` refuses a digit in the words below.

`belief` and `score` are the only two functions that know how an episode keeps what was said. When answers are kept by
the day, they change and nothing else does."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal

from topaus_bench.changes import INDICATOR_ERROR
from topaus_bench.env import NONE, Budget
from topaus_bench.scoring import TIMELY_DAYS
from topaus_bench.signals import OUTCOME_DAYS
from topaus_bench.trail import Question, question

# The company's own figures a visitor reads before any investigator is shown: what anybody could add up from the records.
LINES = {
    "revenue": "Revenue",
    "work_delivered": "Work delivered",
    "failed_tasks": "Work that failed",
    "people": "People",
}
PAIR = ("failed_tasks", "revenue")  # what section "twice" draws for a company and its twin
MOVED = 0.1                         # a chance that moves by more than this between two answers is a beat: the clock slows
POINTS = 100                        # percentage points in a whole
DIGITS = 4                          # significant digits kept of a line's values

# Each answer, short enough for a button and for the end of a line.
SHORT = {
    NONE: "nothing has changed",
    "delivery-shock": "building work failing",
    "service-shock": "customer work failing",
    "unit-under-load": "one unit overloaded",
    "sales-stop-closing": "sales not closing",
    "customers-harder-to-keep": "customers leaving",
    "market-turns-cold": "a cold market",
    "fewer-projects": "fewer projects",
    "hiring-stalls": "hiring stalled",
    "service-cost-jump": "service costing more",
}


# The words the page's script writes on a figure. It has none of its own.
LABELS = {
    "base": "having read nothing",
    "you": "you",
    "level": "alarms from here",
    "day": "day",
    "today": "Day",
    "alarm": "Alarm",
    "yes": "yes",
    "records": "The company’s own figures",
    "company": "with the problem",
    "other": "the same company, nothing changed",
    "window": "in time",
    "score": "its score",
}


def rounded(share: float, digits: int = 0) -> Decimal:
    """A share as a percentage, rounded once, a half going up, from the number as it was written down. Every percentage the
    page prints is rounded here and nowhere else: the script prints what it is given."""
    return (Decimal(repr(float(share))) * POINTS).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def percent(share: float) -> str:
    return f"{rounded(share)}%"


# The day the truth is dated from, and the one way to speak of it. It is not the day the records "can show" the problem: it is
# the first day one particular program sees it, the benchmark's yardstick, which is told in advance which problem to look for
# and in which part of the company. A reader may name the problem before that day.
YARDSTICK = "the yardstick program, told in advance what to look for"


def seen_from(day: int | None) -> str:
    """When the yardstick saw the problem, as a sentence."""
    return f"{_capital(YARDSTICK)}, never saw it." if day is None else f"{_capital(YARDSTICK)}, saw it only from day {day}."


def _capital(words: str) -> str:
    return words[0].upper() + words[1:]


def _days(count: int) -> str:
    return "one day" if count == 1 else f"{count} days"


def _listed(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _companies(count: int) -> str:
    return "one company" if count == 1 else f"{count} companies"


def _times(count: int) -> str:
    return "once" if count == 1 else f"{count} times"


# ── What was said, day by day ──


def belief(company: Mapping) -> dict | None:
    """The chance given to each answer on each day an answer was given; None for an investigator that gives no chances.

    An answer stands until the next one. A day without a new answer is not repeated. A model asked for one name, or for a yes or
    no, gave no chance: its answer is kept as certainties, which nobody said."""
    if company.get("ask") in NO_CHANCES:
        return None
    said = [(r["visit"], r["chances"]) for r in company["reports"] if r["chances"] is not None]
    if not said:
        return None
    answers = [NONE, *sorted({a for _, chances in said for a in chances} - {NONE})]
    given = [[chances.get(a, 0.0) for a in answers] for _, chances in said]
    return {"answers": answers, "days": [day for day, _ in said], "chances": given, "percent": [[percent(c) for c in row] for row in given]}


def left(company: Mapping) -> int | None:
    """The day on which a reader stopped before the watch was over; None for one that stayed to the end."""
    return next((e["visit"] for e in company["events"] if e["action"]["type"] == "abandon"), None)


def program(company: Mapping) -> bool:
    """Whether the reader is a program, which reads every day. A model that gave no chances is not one."""
    return company.get("daily") is not None


def score(company: Mapping) -> dict:
    """A program's one number a day, on its own scale, and the level from which it alarms."""
    level, daily = company["level"], company["daily"]
    return {"days": daily["days"], "values": daily["values"], "level": None if level is None or level > 1 else level}


def _doubt(company: Mapping) -> list[tuple[int, float]]:
    """How far from "nothing has changed" it stood, day by day, on its own scale."""
    told = belief(company)
    if told is None:
        found = score(company)
        return list(zip(found["days"], found["values"], strict=True))
    return [(day, 1 - chances[0]) for day, chances in zip(told["days"], told["chances"], strict=True)]


def pause(company: Mapping) -> int:
    """The day the page stops to ask the visitor: the last answer before the first alarm, and for an investigator that
    never alarmed, the day it doubted most. It reads what was said and nothing of the truth."""
    if belief(company) is None and not program(company):       # only calls, or nothing: no doubt to read
        days = [r["visit"] for r in company["reports"]] or [len(company["lines"]["revenue"])]
        doubt = [(days[-1], 0)]
    else:
        doubt = _doubt(company)
        days = [day for day, _ in doubt]
    if company["alarms"]:
        before = [day for day in days if day < company["alarms"][0]]
        return before[-1] if before else days[0]
    return max(doubt, key=lambda d: (d[1], -d[0]))[0]


def leaning(told: Mapping, index: int) -> str:
    """One day's belief as a sentence: what it gives to nothing, and its likeliest problem."""
    return f"Day {told['days'][index]}: {_chances(told, index)}"


def _chances(told: Mapping, index: int) -> str:
    chances = told["chances"][index]
    best = max(range(1, len(chances)), key=lambda i: (chances[i], -i)) if len(chances) > 1 else None
    words = f"{percent(chances[0])} that nothing has changed"
    # A suspect whose chance rounds to nothing is not named.
    return f"{words}." if best is None or f"{percent(chances[best])}" == f"{percent(0)}" else f"{words}, {percent(chances[best])} on {SHORT[told['answers'][best]]}."


def _line(name: str, values: Sequence[float | None], first: int) -> dict:
    """One of the company's figures from the first day anybody may answer, and how far it moved by each day since."""
    return {"key": name, "name": LINES[name], "values": [None if v is None else float(f"{v:.{DIGITS}g}") for v in values[first - 1:]]}


def closed(company: Mapping) -> int | None:
    """The first day from which every figure of the company is nothing, to its last day: its records are empty, it has closed."""
    lines = [company["lines"][name] for name in LINES]
    empty = [all(line[day] == 0 for line in lines) for day in range(len(lines[0]))]
    last = next((day for day in range(len(empty) - 1, -1, -1) if not empty[day]), -1)
    return last + 2 if empty and empty[-1] and last >= 0 else None


# The gold point, said in one way wherever it is drawn: a right name after a first call for another problem has none.
GOLD = "the day {whose} first call named the true problem"
# The program whose one number a day is made from chances (`changes.posterior`): its odds that something has begun, put between nothing and one.
FROM_CHANCES = "change-posterior"


# What stands where a model gave no chances: what is drawn, and what is not.
NO_CHANCES = ("which", "whether")       # the ways of asking that ask for none
CALLS_ONLY = "This reader gave no chances, so no line of them is drawn: only the days on which it called management."
SILENT = "This reader never gave an answer. So no line of chances, no call and no look is drawn: only the company’s own figures."
SILENT_NAME = "This reader never gave an answer."


def silent(company: Mapping) -> str | None:
    """What is not drawn of a reader that gave no chances, and why; None for one whose chances, or whose score, are drawn."""
    if belief(company) is not None or program(company):
        return None
    return CALLS_ONLY if company["reports"] else SILENT


def short_answer(report: Mapping) -> str:
    """The answer of a model that was not asked for chances."""
    return SHORT[report["what"]] if report["what"] is not None else "something has changed" if report["alarm"] else SHORT[NONE]


def legend(told: bool, changed: bool | None = None, window: Mapping[str, int] | None = None, bare: bool = False) -> list[list[str]]:
    """What each mark of a reader's figure is, as (the mark's class in the drawing, a sentence). The script prints a sentence only
    while its mark is drawn, so that no legend names what is not on the screen. No other sentence of a replay names a mark.
    `changed` is None before the truth is shown. `bare` is a model that gave no chances: only its calls are drawn."""
    if bare:
        lines = []
    elif told:
        lines = [["line--nothing", "The heavy black line is “nothing has changed”."],
                 ["line--subject", "The blue line is the problem it suspects most." if changed is None else "The blue line is the true problem."],
                 ["line--other", "The pale grey lines are the problems it could name." if changed is False else "The pale grey lines are the other problems."],
                 ["line--base", "The dashed line is what somebody would say having read nothing."]]
    else:
        lines = [["line--nothing", "The black line is its score."], ["line--base", "The dashed line is the level from which it calls management."]]
    lines.append(["alarm", "A blue square is a day on which it calls management."])
    if changed:
        lines += [["gold", f"The gold point is {GOLD.format(whose='its')}."],
                  *([["window", f"The bar under the days covers the {_days(window['to'] - window['from'])} from the day the yardstick first saw it. Naming the problem before the bar, "
                                "once it has begun, is in time too."]] if window else [])]
    return lines


def seen(company: Mapping, first: int, who: str) -> dict:
    """What the page adds to a view before the reveal. It reads one company's episode and what anybody could add up."""
    told, bare = belief(company), silent(company)
    options = [{"key": key, "words": _capital(SHORT[key]) + "."} for key in [NONE, *company["possible"]]]
    return {
        "who": who,
        "first": first,
        "belief": told,
        "leaning": None if told is None else [leaning(told, i) for i in range(len(told["days"]))],
        # The same, for a clock that stands on a later day: it says that this was the last look.
        "standing": None if told is None else [f"At its last look, {leaning(told, i)[0].lower()}{leaning(told, i)[1:]}" for i in range(len(told["days"]))],
        "answers": None if told is None else [{"key": key, "words": SHORT[key]} for key in told["answers"]],
        "base": company["base"],
        "score": score(company) if program(company) else None,
        "alarms": company["alarms"],
        # The days on which what it believed moved in view: the page's clock holds there.
        "beats": [] if told is None else [day for day, now, before in zip(told["days"][1:], told["chances"][1:], told["chances"], strict=False)
                                          if max(abs(a - b) for a, b in zip(now, before, strict=True)) > MOVED],
        "lines": [_line(name, company["lines"][name], first) for name in LINES],
        "note": f"Each line adds up the last {OUTCOME_DAYS} days. The percentage is its change since day {first}.",
        "pause": (stop := pause(company)),
        "ask": {"question": "Would you call management?", "options": options, "picked": "Your call, on day {day}: {pick} Now {who}.".format(day=stop, pick="{pick}", who=who)},
        "caption": bare if bare else "One line for each answer it could give. An answer stands until the next one." if told else "One number a day, a score on the program’s own scale. The score itself is not a probability.",
        "called": f"calls management, day {company['alarms'][0]}" if company["alarms"] else None,
        "shows": {
            "records": "What this shows: the company’s own figures, day by day, one line each on its own scale. Nothing here says yet what any reader thought.",
            "machine": "What this shows: the company’s own figures. The strip above them is empty: this reader said nothing." if bare == SILENT else
                       "What this shows: on top, the days on which this reader called management; under it, the company’s own figures on the same days." if bare else
                       ("What this shows: on top, the chance this reader gave to each answer on each day it looked; under it, the company’s own figures on the same days."
                        if told else f"What this shows: on top, one number a day, {'a score made from the chances the program works out for each problem' if company['by'] == FROM_CHANCES else 'the score this program gives'}; under it, the company’s own figures on the same days."),
        },
        "legend": legend(bool(told), bare=bool(bare)),
        "trail": trail(company, who),
        "titles": {
            "records": f"The company from day {first}, as anybody could add it up.",
            "paused": f"Day {stop}. Would you call management?",
            "before": f"{_capital(who)} has not answered yet." if company["reports"] else SILENT_NAME,
        },
        # What the cue beside Play says once the reader's own lines are drawn: of the same kind as the caption, never another reader's.
        "cue": "The same days again. This reader said nothing on any of them." if bare == SILENT else
               "The same days, as the reader saw them. It gave no chances: watch the days on which it calls management." if bare else
               ("The same days, as the reader saw them. Watch its chance that nothing has changed: when a chance moves in view, the clock holds."
                if told else "The same days, as the program scored them. Watch its score, which is not a probability: from its level up, the program calls management."),
        "closed": None if (shut := closed(company)) is None else {
            "day": shut, "label": "closed",
            "words": f"By day {shut} this company’s records are empty: it had closed. Each line adds up the last {OUTCOME_DAYS} days, so its last activity came within the "
                     f"{OUTCOME_DAYS} days before. The lines stop there."},
        "labels": {**LABELS, "said": f"What {who} said", "alarm": "At or above its level" if program(company) else "Calls management",
                   **({"score": "its answer"} if bare else {})},
    }


# ── The trail: what a model did before each answer ──

# What a question to the records was about, by the table and the kinds of row it named (`trail.py`): the whole table first, then each kind.
SUBJECTS: dict[str, tuple[str, str, dict[int, str]]] = {
    "contracts": ("customers’ contracts", "contracts ", {0: "signed", 1: "renewed", 2: "expanded", 3: "lost", 4: "ended with the company"}),
    "operations_events": ("escalations and renewal decisions", "", {1: "escalations to a manager", 2: "renewal decisions"}),
    "company_log": ("the company’s log of plans, funding, cuts and projects", "", {
        0: "hires decided", 1: "funding rounds started", 2: "funding rounds closed", 3: "funding rounds failed", 4: "loans", 5: "hiring plans", 6: "staff cuts", 7: "teams split",
        8: "new projects", 9: "the published market figure", 10: "pay surveys", 11: "teams closed", 12: "projects refused"}),
    "activity": ("work and conversations", "", {0: "conversations between people", 1: "tasks done and failed"}),
    "people": ("arrivals, departures and promotions", "", {0: "notices given", 1: "departures", 2: "arrivals", 3: "promotions", 4: "new team leads"}),
    "hours": ("how working time was spent", "", {}), "headcount": ("the number of people, teams and customers", "", {}), "finances": ("revenue, pay and cash", "", {}),
    "ledger": ("the cash book", "", {}), "runway": ("how long the cash lasts", "", {}), "decisions": ("management’s decisions", "", {}), "reporting_lines": ("who reports to whom", "", {}),
    "weekly_contacts": ("who was in contact with whom", "", {}), "projects": ("the list of projects", "", {}), "project_staff": ("who staffs each project", "", {}),
    "customer_teams": ("which team serves each customer", "", {}), "founder_skills": ("the skills of the first employees", "", {}), "queues": ("which team owns which work", "", {}),
    "roster": ("the list of people", "", {}), "teams": ("the list of teams", "", {}), "customers": ("the list of customers", "", {}),
}
NAMED = 3           # kinds of row named one by one in a sentence; a question about more is about the table
MANY = 8            # questions, or days, listed one by one before the rest is counted
WORK = {0: "building tasks done and failed", 1: "customer tasks done and failed"}      # a question on the work of one kind of team
# Where each problem shows most directly: the kinds of row, any of which holds it, and their name. It is what the benchmark's own
# programs read for that problem (`signals.Signals`).
SHOWS_IN: dict[str, tuple[str, tuple[tuple[str, int | None], ...]]] = {
    "delivery-shock": (WORK[0], (("activity", 1),)), "service-shock": (WORK[1], (("activity", 1),)),
    "sales-stop-closing": ("contracts signed", (("contracts", 0),)), "market-turns-cold": ("contracts signed or the published market figure", (("contracts", 0), ("company_log", 9))),
    "customers-harder-to-keep": ("contracts lost or renewal decisions", (("contracts", 3), ("operations_events", 2))),
    "fewer-projects": ("new projects", (("company_log", 8), ("projects", None))), "unit-under-load": ("new projects", (("company_log", 8), ("projects", None), ("queues", None))),
    "hiring-stalls": ("hires decided", (("company_log", 0), ("people", 2))), "service-cost-jump": ("the cash book", (("ledger", None),)),
}
KIND_OF_WORK = {"delivery-shock": 0, "service-shock": 1}


# The market figure, wherever a trail first shows it: whose it is, what it measures and which way is bad.
MARKET = "the published market figure"
MARKET_WORDS = (f"{MARKET[0].upper()}{MARKET[1:]} is an estimate of how much the whole market is buying, published from time to time and typically off by about "
                f"{percent(INDICATOR_ERROR)}. The lower it is, the less the market buys.")


def _subject(table: str, codes: Sequence[int] | None) -> str:
    whole, before, kinds = SUBJECTS[table]
    known = [kinds[c] for c in codes or () if c in kinds]
    # The three moves of a contract and its expansion are one short list; a longer list of other kinds is the table.
    return whole if not known or len(known) != len(codes or ()) or (len(known) > NAMED and not before) else f"{before}{_listed(known)}"


def asked(sql: str) -> str:
    """One question a model put to the records, in plain words: what it was about, which days, which teams, where the question says so."""
    q = question(sql)
    about = [WORK[q.work()] if table == "activity" and codes == (1,) and q.work() in WORK else _subject(table, codes) for table, codes in q.subjects]
    if not about:
        return "How the records are laid out"
    days = (f", from day {q.first} to day {q.last}" if q.first is not None and q.last is not None else f", from day {q.first}" if q.first is not None else
            f", up to day {q.last}" if q.last is not None else "")
    teams = f", for {_listed([f'Team T-{t:03d}' for t in q.teams])}" if q.teams and len(q.teams) <= NAMED else f", for {len(q.teams)} teams" if q.teams else ""
    return f"{_capital('; '.join(about))}{teams}{days}"


def _counted(words: Sequence[str]) -> tuple[list[str], dict | None]:
    """Sentences in the order they came, one that came again said once with its count. After `MANY`, the others stand apart, under how many questions they are."""
    times = {w: words.count(w) for w in dict.fromkeys(words)}
    lines = [f"{w}{'' if n == 1 else ' (twice)' if n == 2 else f' ({n} times)'}." for w, n in times.items()]
    left = sum(list(times.values())[MANY:])
    return lines[:MANY], {"words": f"And {'one more question' if left == 1 else f'{left} more questions'}", "questions": lines[MANY:]} if left else None


def _on(days: Sequence[int]) -> str:
    """The days of some rows: each, or the first and the last of many."""
    days = sorted(set(days))
    return f"on day {days[0]}" if len(days) == 1 else f"on days {_listed([str(d) for d in days])}" if len(days) <= MANY else f"on {len(days)} days between day {days[0]} and day {days[-1]}"


def cited(report: Mapping, quoted: Mapping | None) -> str:
    """The records an answer rests on, as the model gave them: how many, of what kind, of which days."""
    total = sum(len(e["rows"]) for e in report["evidence"])
    if not total:
        return "It cited no record as evidence."
    rows = (quoted or {}).get("rows", [])
    groups: dict[str, list[Mapping]] = {}
    for row in rows:
        column = {"contracts": "change", "operations_events": "kind", "company_log": "kind", "activity": "what", "people": "change"}.get(row["table"])
        code = row["values"].get(column) if column else None
        groups.setdefault(_subject(row["table"], None if code is None else (code,)), []).append(row["values"])
    parts = []
    for name, values in groups.items():
        figures = [(v["day"], v["figure"]) for v in values if v.get("figure") is not None and v.get("day") is not None]
        days = [v["day"] for v in values if v.get("day") is not None]
        parts.append(f"{name} ({_listed([f'{figure:.2f} on day {day}' for day, figure in sorted(set(figures))])})" if len(figures) == len(values) and figures and len(figures) <= MANY else
                     f"{name} ({_on(days)})" if days else name)
    kept = "" if len(rows) == total else f" The recording keeps {len(rows)} of them." if rows else " The recording does not keep them."
    return f"As evidence it cited {'one record' if total == 1 else f'{total} records'}{': ' + _listed(parts) if parts else ''}.{kept}"


def look(company: Mapping, index: int) -> dict:
    """What a model did on one of the days it looked, before it answered, and the answer. It reads that day's events and nothing later."""
    report, told = company["reports"][index], belief(company)
    day = report["visit"]
    events = [e for e in company["events"] if e["visit"] == day]
    answered = next((i for i, e in enumerate(events) if e["action"]["type"] == "report"), len(events))
    questions = [e for e in events[:answered] if e["action"]["type"] == "query"]
    after = sum(e["action"]["type"] == "query" for e in events[answered:])
    failed = sum(not e["observation"]["ok"] for e in questions)
    count = len(questions)
    notes = [e["action"]["text"] for e in events if e["action"]["type"] == "note"]
    quoted = next((e["observation"].get("evidence") for e in events if e["action"]["type"] == "report"), None)
    first, more = _counted([asked(e["action"]["sql"]) for e in questions])
    rests = cited(report, quoted)
    return {
        "day": day, "count": count + after, "title": f"Look {index + 1}, day {day}.",
        "asked": ("It put no question to the records that day, and answered from what it already had." if not count else
                  f"Before it answered, it put {'one question' if count == 1 else f'{count} questions'} to the records"
                  + ("" if not failed else f", {'one of which' if failed == 1 else f'{failed} of which'} failed and returned nothing" if count > 1 else ", which failed and returned nothing") + ":"),
        "questions": first, "more": more, "cited": rests,
        # Said once in a look, and in every look that speaks of the figure: a visitor may enter the trail at any of them.
        "terms": MARKET_WORDS if any(MARKET in words.lower() for words in (*first, *(more or {"questions": []})["questions"], rests)) else None,
        "said": f"Its answer: {_chances(told, index) if told else short_answer(report) + '.'}" + (" It called management." if day in company["alarms"] else " It did not call management.")
                + ("" if not after else f" After that answer it put {'one more question' if after == 1 else f'{after} more questions'} to the records, before it went on to another day."),
        "note": notes[-1] if notes else None,
    }


def trail(company: Mapping, who: str) -> dict:
    """Every look of a model, for a visitor to step through; for a program, that it leaves no such trail."""
    if program(company):
        return {"looks": [], "none": f"{_capital(who)} is a program: it runs the same calculation on every day, over the same records. It puts no questions of its own, so it leaves no trail to follow."}
    if not company["reports"]:
        asked_ = sum(e["action"]["type"] == "query" for e in company["events"])
        return {"looks": [], "none": f"{SILENT_NAME} It put {'no question' if not asked_ else 'one question' if asked_ == 1 else f'{asked_} questions'} to the records before it stopped, and there is no look to follow."}
    return {
        "looks": [look(company, i) for i in range(len(company["reports"]))], "none": None,
        "title": f"How {who} got there, look by look.",
        "shows": "What this shows: one bar for each day on which it looked, as tall as the number of questions it put to the records that day. Below, one look at a time: what it asked, "
                 "what it cited, and its answer.",
        "legend": [["look--told", "The blue bar is the look told below."], ["alarm", "A blue square is a day on which it calls management."]],
        "caption": "The model wrote its questions in the language of databases; they are said here in plain words, and never as more than they ask. The recording keeps every question, every "
                   "note and every answer. It does not keep all that came back from the records, nor what the model thought in between.",
        "earlier": "Earlier look", "later": "Later look", "note": "The note it left itself that day, as the AI wrote it",
        "call": f"Its first call, day {company['alarms'][0]}" if company["alarms"] else None,
    }


def _asked_for(company: Mapping, day: int, problem: str) -> bool:
    """Whether a question of that day could have brought back the records in which a problem shows. Where a question does not settle it, it could."""
    questions: list[Question] = [question(e["action"]["sql"]) for e in company["events"] if e["visit"] == day and e["action"]["type"] == "query"]
    return any(q.reaches(table, code) and (problem not in KIND_OF_WORK or q.work() in (None, KIND_OF_WORK[problem])) for q in questions for table, code in SHOWS_IN[problem][1])


def missed(company: Mapping, problem: str | None, start: int | None) -> dict | None:
    """Once the truth is known: on which looks no question asked for the records in which the problem shows."""
    if program(company) or not company["reports"]:
        return None
    call = company["alarms"][0] if company["alarms"] else None
    if problem is None:
        return {"looks": {}, "words": "Nothing was changed in this company, so there was nothing to find. " + (
            f"It called on day {call} all the same: go back to that look to read what it had asked and what it cited." if call is not None else "It never called.")}
    records = SHOWS_IN[problem][0]
    days = [r["visit"] for r in company["reports"] if r["visit"] > start]
    blind = [day for day in days if not _asked_for(company, day, problem)]
    silent = {day for day in blind if not any(e["visit"] == day and e["action"]["type"] == "query" for e in company["events"])}
    looks = {str(day): f"It asked nothing that day, so it did not ask for {records}, where this problem shows most directly." if day in silent else
             f"None of that day’s questions asked for {records}, where this problem shows most directly." for day in blind}
    opened = f"The problem was {SHORT[problem]}, from day {start}. It shows most directly in {records}."
    if call is not None and call <= start:
        return {"looks": looks, "words": f"{opened} The first call, on day {call}, came before any record could show it."}
    until = [day for day in days if call is None or day <= call]
    if not until:
        return {"looks": looks, "words": f"{opened} It gave no answer after that day."}
    missing = [day for day in until if day in blind]
    ends = f"to its first call, on day {call}" if call is not None else "to the last day, without a call"
    alone = len(until) == 1
    words = f"{opened} From then {ends}, it looked on {_days(len(until))}. " + (
        f"{'That day' if alone else 'On every one of them'}, at least one question could bring those records back." if not missing else
        f"{'That day it did not' if alone else 'On none of them did it'} ask for those records." if len(missing) == len(until) else
        f"On {'one' if len(missing) == 1 else len(missing)} of them it did not ask for those records.")
    if call is not None:
        what = next(r["what"] for r in company["reports"] if r["visit"] == call)
        words += (" That first call named it." if what == problem else " That first call named no problem." if what is None else f" That first call named another problem: {SHORT[what]}."
                  + (" That day it had not asked for them." if call in blind else " That day it had asked a question that could bring them back."))
    return {"looks": looks, "words": words}


# ── The visitor's own call, judged as the scorer judges an investigator's ──


def yours(pick: str, day: int, problem: str | None, start: int | None, readable: int | None, named: int | None, who: str,
          later: int | None = None, called: bool = False) -> str:
    """What a call made on one day is worth. `problem` is None for a company where nothing was changed.

    `named` is the day the reader named the right problem at its first call, the only name the benchmark counts; `later`, the
    day it named it after a first call for another problem; `called`, whether it ever called. A day has seen only the days
    before it, so a change that starts on day s can first be seen on day s + 1: that is the scorer's rule, and this one's."""
    if problem is None:
        if pick == NONE:
            return "You were right: nothing was changed in this company."
        return "A false alarm: nothing was changed in this company. One such call counts against the whole company."
    begun = day > start
    if pick == NONE:
        if not begun:
            return (f"You were right, that day: nothing had begun. It began {_days(start - day)} later." if start > day else
                    "You were right, that day: the change starts on that very day, and the records of a day hold only the days before it.")
        begun = f"The problem had begun {_days(day - start)} before."
        if readable is None or day < readable:
            return f"{begun} {seen_from(readable)} Saying nothing before the yardstick sees a problem is not counted against you."
        if day == readable:
            return f"{begun} Day {day} was the first day {YARDSTICK}, saw it. Not calling yet was fair: the benchmark gives {_days(TIMELY_DAYS)} from that day."
        if day <= readable + TIMELY_DAYS:
            return f"{begun} {_capital(YARDSTICK)}, had seen it for {_days(day - readable)}: the benchmark’s {_days(TIMELY_DAYS)} were still running, and not calling was not yet a miss."
        return f"You missed it: {YARDSTICK}, had seen it for {_days(day - readable)}, more than the {_days(TIMELY_DAYS)} the benchmark gives."
    if day == start:
        return (f"A false alarm by the benchmark’s rule: the change starts on day {start}, and the records of a day hold only the days before it, so nothing of it could "
                "be seen yet. The benchmark calls that luck, and does not pay for it.")
    if not begun:
        return "A false alarm: you called before anything had changed. The benchmark calls that luck, and does not pay for it."
    if pick != problem:
        return f"A change had begun, but not that one. It was {SHORT[problem]}."
    if named is None and later is not None:
        return f"You named it on day {day}. The first call of {who} named another problem; it named the right one on day {later}, which the benchmark does not count."
    if named is None:
        return f"You named it on day {day}. {_capital(who)} {'called management and never named it' if called else 'never called management'}."
    if day < named:
        return f"You named it on day {day}, {_days(named - day)} before {who}."
    return f"You named it on day {day}, the day {who} did." if day == named else f"You named it on day {day}, {_days(day - named)} after {who}."


def revealed(recording: Mapping, side: str, who: str, first: int) -> dict:
    """What the page adds to the truth of one company: the true answer, the visitor's verdicts, and the pair of lines."""
    company, known = recording["companies"][side], recording["truth"]
    day, options = pause(company), [NONE, *company["possible"]]
    if side == "twin":
        return {"answer": NONE, "missed": missed(company, None, None), "legend": legend(belief(company) is not None, False, bare=silent(company) is not None), "gold": None, "pair": None, "window": None, "yours": {pick: yours(pick, day, None, None, None, None, who) for pick in options}}
    times, problem, named = known["times"], known["plant"]["problem"], known["outcome"] and known["outcome"]["identified"]
    other = recording["companies"]["twin"]
    pair = [{"name": LINES[name], "company": _line(name, company["lines"][name], first)["values"], "twin": _line(name, other["lines"][name], first)["values"]}
            for name in PAIR if name in other.get("lines", {})]
    readable = times["readable"]
    window = None if readable is None else {"from": readable, "to": min(readable + TIMELY_DAYS, recording["release"]["horizon"])}
    return {
        "answer": problem, "missed": missed(company, problem, times["start"]), "legend": legend(belief(company) is not None, True, window, silent(company) is not None), "gold": named,
        "window": window,
        "pair": {"first": first, "start": times["start"], "lines": pair,
                 "words": f"Until day {times['start']} the two versions are one company, exactly. Then one of them has {SHORT[problem]}.",
                 "shows": "What this shows: the same company built twice, on the same days. The blue line is the version with the problem; the grey line, the one without it.",
                 "caption": f"Each line adds up the last {OUTCOME_DAYS} days. The percentage is how far the version with the problem stands from the one without it."},
        "yours": {pick: yours(pick, day, problem, times["start"], times["readable"], named, who, (known["outcome"] or {}).get("corrected"), bool(company["alarms"]))
                  for pick in options},
    }


# ── The cases the sections show, each by a rule ──


def _planted(recording: Mapping) -> Mapping | None:
    """The changed company, if the investigator met it and gave chances."""
    company = recording["companies"]["planted"]
    return company if company["by"] == recording["investigator"]["name"] and belief(company) else None


# ── The scene: one company, the models that read it, and the day two of them disagree ──

SCENE_DAYS = 7      # two first calls no further apart than this are one morning's disagreement
WAIT = "wait"       # the choice of a visitor who believes nobody yet
CENTS = 100         # the simulator counts money in whole cents of a US dollar
MILLION = 1_000_000 # tokens are told by the million, and one square of the result is a million of them


def money(cents: float) -> str:
    """An amount in US dollars, to the dollar."""
    return f"${cents / CENTS:,.0f}"


def panel(scored: Mapping) -> list[str]:
    """The language models asked alone: those that met every company any of them met. A second run of a model is not another model."""
    met = {name: len(read["cost"]["companies"]) for name, read in scored["investigators"].items() if read["kind"] == "model" and "~" not in name}
    return sorted(name for name, count in met.items() if count == max(met.values()))


def _reading(scored: Mapping, name: str) -> Mapping:
    read = scored["investigators"][name]
    return read[read["reading"]]


def chosen(scored: Mapping) -> dict | None:
    """The company a visitor plays, by rule: among the companies with a problem that every model of the panel read, in the
    alphabetical order of their names, the first on which two models first call management no more than `SCENE_DAYS` days
    apart and name different problems."""
    models = panel(scored)
    said = {m: {f["family"]: f for f in _reading(scored, m)["families"]} for m in models}
    common = sorted(set.intersection(*(set(s) for s in said.values()))) if models else []

    def apart(family: str) -> bool:
        calls = [(said[m][family]["alarm"], said[m][family]["first"]) for m in models if said[m][family]["alarm"] is not None]
        return any(abs(a[0] - b[0]) <= SCENE_DAYS and a[1] != b[1] for i, a in enumerate(calls) for b in calls[i + 1:])

    found = [family for family in common if apart(family)]
    if not found:
        return None
    return {"family": found[0],
            "words": f"The company you play was not picked by hand. Among the {_companies(len(common))} with a problem that all {len(models)} models read, taken in the "
                     f"alphabetical order of their random names, it is the first on which two models first call management within {_days(SCENE_DAYS)} of each other "
                     f"and name different problems. {len(found)} of the {len(common)} qualify."}


def _rings(company: Mapping, day: int) -> Mapping | None:
    """The call that stands on one day: the last answer given by then, if it is a call."""
    said = [r for r in company["reports"] if r["visit"] <= day]
    return said[-1] if said and said[-1]["visit"] in company["alarms"] else None


def _back(company: Mapping) -> int | None:
    """The day it took its first call back."""
    return next((r["visit"] for r in company["reports"] if company["alarms"] and r["visit"] > company["alarms"][0] and r["visit"] not in company["alarms"]), None)


def _stop(companies: Sequence[Mapping]) -> int | None:
    """The day the scene stops: the later of the two first calls that disagree, for the earliest such pair."""
    calls = [(c["alarms"][0], _rings(c, c["alarms"][0])["what"]) for c in companies if c["alarms"]]
    found = [max(a[0], b[0]) for i, a in enumerate(calls) for b in calls[i + 1:] if abs(a[0] - b[0]) <= SCENE_DAYS and a[1] != b[1]]
    return min(found) if found else None


def _says(company: Mapping) -> list[str]:
    """Each answer of one adviser as a manager would hear it."""
    out, rang = [], False
    for report in company["reports"]:
        chances = report["chances"]
        if report["visit"] in company["alarms"]:
            rang = True
            out.append(f"Calls management: {SHORT[report['what']]}, {percent(chances[report['what']])}.")
            continue
        best = min((c for c in chances if c != NONE), key=lambda c: (-chances[c], c), default=None)
        suspect = f" Its first suspect: {SHORT[best]}, {percent(chances[best])}." if best is not None and chances[best] >= MOVED else ""
        out.append(f"{'Has taken its call back. ' if rang else ''}Nothing has changed, {percent(chances[NONE])}.{suspect}")
    return out


def _heard(companies: Sequence[Mapping], names: Sequence[str], first: int) -> list[list]:
    """The scene's title, each time the advisers who call change: it names those whose call stands that day, and nobody else."""
    out = [[first, f"From day {first}, {_listed(names)} read the same company’s records. Nobody has called management."]]
    before: tuple = ()
    rang: set[str] = set()
    for day in sorted({r["visit"] for c in companies for r in c["reports"]}):
        calls = [(name, call["what"]) for name, c in zip(names, companies, strict=True) if (call := _rings(c, day))]
        now = tuple(calls)
        if now == before:
            continue
        before = now
        callers = [name for name, _ in calls]
        gone = [name for name in names if name in rang and name not in callers]
        rang |= set(callers)
        if not callers:
            words = "Nobody calls management any more."
        else:
            same = len({what for _, what in calls}) == 1
            words = f"{_listed(callers)} {'calls' if len(callers) == 1 else 'call'} management"
            words += "." if len(callers) == 1 else (", for the same problem." if same else ", and they do not name the same problem.")
            words += f" {_listed(gone)} {'has' if len(gone) == 1 else 'have'} taken {'its call' if len(gone) == 1 else 'their calls'} back." if gone else ""
        out.append([day, f"Day {day}. {words}"])
    return out


def _doubts(told: Mapping, stop: int) -> list[int]:
    """The answers, before the scene stops, on which it doubted and then came back: nothing has changed fell in view and rose again."""
    nothing = [c[0] for c in told["chances"]]
    return [i for i in range(1, len(nothing) - 1) if told["days"][i + 1] <= stop and nothing[i - 1] - nothing[i] > MOVED and nothing[i + 1] >= nothing[i]]


def _watch(company: Mapping, name: str, others: Sequence[str], callers: Sequence[str], first: int, stop: int) -> list[dict]:
    """The opening's steps: one adviser's belief from the first day to the day the scene stops, as stretches of days and
    what it said in each. It reads what that adviser said, and nothing of the truth."""
    told = belief(company)
    days, nothing = told["days"], [c[0] for c in told["chances"]]
    doubts = _doubts(told, stop)
    calm = days[doubts[0] - 1] if doubts else stop
    low = min(n for day, n in zip(days, nothing, strict=True) if day <= calm)
    steps = [{"from": first, "to": calm, "title": f"For {_days(calm - first)}, nothing.",
              "words": f"{name} is an AI model. It reads the company’s records on the days it chooses: who works there, what was sold, what was delivered, what failed. "
                       f"Each time it answers one question: has something changed here, and what? Until day {calm} its answer is no, at {percent(low)} or more."}]
    for n, i in enumerate(doubts):
        until = doubts[n + 1] - 1 if n + 1 < len(doubts) else max(k for k in range(len(days)) if days[k] <= stop)
        best = max(range(i + 1, until + 1), key=lambda k: (nothing[k], -k))
        steps.append({"from": steps[-1]["to"], "to": days[best], "title": "A doubt, taken back." if n == 0 else "It doubts again.",
                      "words": f"{leaning(told, i)} By day {days[best]} it is back at {percent(nothing[best])}."})
    steps.append({"from": steps[-1]["to"], "to": stop, "title": f"Day {stop}. The others call.",
                  "words": f"{name} was not reading alone. {_listed(others)} read the same records over the same days, each on the days it chose. "
                           f"On day {stop}, {_listed(callers)} call management, and they do not name the same problem. You run this company. It is your decision."})
    return steps


def scene(recordings: Sequence[Mapping], named: Callable[[Mapping], str], problems: Mapping[str, str]) -> dict | None:
    """The company a visitor plays: what each model said of it day by day, the day two of them disagree, the choices that
    day offers, and, apart, what each choice was worth and what the problem had cost by each day.

    `seen` reads what the models said and nothing else. `revealed` is asked for after the visitor has chosen."""
    read = sorted((r for r in recordings if r.get("scene") and _planted(r)), key=lambda r: (r["companies"]["planted"]["alarms"][:1] or [r["release"]["horizon"] + 1], r["investigator"]["name"]))
    companies = [r["companies"]["planted"] for r in read]
    stop = _stop(companies)
    if stop is None:
        return None
    names = [_capital(named(r["investigator"])) for r in read]
    first, last = companies[0]["reports"][0]["visit"], read[0]["release"]["horizon"]
    calls = {name: _rings(c, stop) for name, c in zip(names, companies, strict=True)}
    asked: dict[str, list[str]] = {}
    for name, call in calls.items():
        if call:
            asked.setdefault(call["what"], []).append(name)
    waiting = [name for name, call in calls.items() if not call]
    choices = [{"key": what, "words": f"Believe {_listed(who)}: {SHORT[what]}."} for what, who in asked.items()]
    choices.append({"key": WAIT, "words": f"Wait, as {_listed(waiting)} {'does' if len(waiting) == 1 else 'do'}." if waiting else "Wait."})
    watcher = max(range(len(read)), key=lambda i: (calls[names[i]] is None, companies[i]["alarms"][:1] or [last + 1], names[i]))
    seen_ = {
        "stop": stop, "first": first, "last": last,
        "advisers": [{"case": c["id"], "by": r["investigator"]["name"], "name": name, "says": _says(c)} for r, c, name in zip(read, companies, names, strict=True)],
        "titles": _heard(companies, names, first),
        "question": f"Day {stop}. Whom do you believe?",
        "choices": choices,
        "chosen": "You chose: {pick} The year goes on.",
        "rule": read[0]["chosen"],
        "watch": {"case": companies[watcher]["id"], "by": read[watcher]["investigator"]["name"], "name": names[watcher],
                  "steps": _watch(companies[watcher], names[watcher], [n for i, n in enumerate(names) if i != watcher], [n for n in names if calls[n]], first, stop),
                  "shows": f"What this shows: the chance {names[watcher]} gives, on each day it looked, to “nothing has changed” (the heavy black line) and to the problem "
                           f"it suspects most (the blue line). The pale grey lines are the other problems it could name. The dashed line is what anybody could say without reading "
                           f"anything: as the months pass, a problem becomes more likely."},
        "shows": "What this shows: one strip for each adviser, on the same days. The heavy black line is the chance it gives to “nothing has changed”; the blue line, "
                 "the problem it suspects most; the pale grey lines, the other problems it could name. A blue square is a call to management. Once you have chosen, the hairline "
                 "is the day the problem started, the blue line becomes the true problem, and a gold point is "
                 f"{GOLD.format(whose='an adviser’s')}.",
    }
    known = read[0]["truth"]
    problem, times, plant = known["plant"]["problem"], known["times"], known["plant"]
    start, readable, end = times["start"], times["readable"], plant["start"] + plant["duration"]
    cost = lambda day: money(known["lost"][min(day, last) - 1])  # noqa: E731
    facts = []
    for r, c, name in zip(read, companies, names, strict=True):
        outcome, rang = r["truth"]["outcome"], c["alarms"][:1]
        call = _rings(c, rang[0]) if rang else None
        facts.append({"name": name, "first": rang[0] if rang else None, "said": call and call["what"], "chance": call and call["chances"][call["what"]],
                      "right": outcome["identified"], "later": outcome["identified"] or outcome["corrected"], "back": _back(c)})
    verdicts = {}
    for what, who in asked.items():
        believed = [f for f in facts if f["name"] in who]
        if what == problem:
            words = [f"From day {start} the company had a problem nobody announced: {problems[problem]}."]
            if readable is not None:
                words.append(f"Day {stop} was the first day {YARDSTICK}, saw it." if stop == readable else
                             f"{seen_from(readable)} You were {_days(abs(readable - stop))} {'ahead of' if stop < readable else 'behind'} it.")
            for f in facts:
                if f in believed:
                    continue
                if f["first"] is None:
                    words.append(f"{f['name']} never called.")
                elif f["right"] is not None:
                    words.append(f"{f['name']} said the same on day {f['right']}." if f["right"] <= stop else f"{f['name']} needed {_days(f['right'] - stop)} more to say the same.")
                else:
                    words.append(f"{f['name']} called for another problem{f', took its call back on day {f["back"]}' if f['back'] else ''} and "
                                 + (f"named the right one on day {f['later']}." if f["later"] else "never named the right one."))
            words.append(f"By day {stop} the problem had cost {cost(stop)} of revenue; left alone to day {last}, {cost(last)}.")
            verdicts[what] = {"title": f"You moved on day {stop}, on the right problem.", "words": " ".join(words)}
            continue
        words = [f"{_capital(SHORT[what])} was not what had changed. From day {start} it was this: {problems[problem]}."]
        for f in believed:
            words.append((f"{f['name']} took its call back on day {f['back']}" if f["back"] else f"{f['name']} never took its call back")
                         + (f" and named the right problem on day {f['later']}." if f["later"] else " and never named the right problem."))
        until = min((f["later"] for f in believed if f["later"]), default=last)
        words.append(f"By day {until} the company had earned {cost(until)} less than the same company without the problem.")
        verdicts[what] = {"title": "You went after the wrong problem.", "words": " ".join(words)}
    later = sorted((f for f in facts if f["first"] is not None and f["first"] > stop), key=lambda f: (f["first"], f["name"]))
    if later:
        f = later[0]
        right = f["said"] == problem
        wrong = [g["name"] for g in facts if g["first"] is not None and g["first"] <= stop and g["said"] != problem]
        spared = f" Waiting also spared you the call {_listed(wrong)} made for another problem." if wrong and right else ""
        verdicts[WAIT] = {
            "title": f"You waited {_days(f['first'] - stop)}, and then you knew." if right else f"You waited {_days(f['first'] - stop)}, for a wrong name.",
            "words": f"{f['name']} called management on day {f['first']}{' with the right name' if right else f' for {SHORT[f["said"]]}, which was not what had changed'}, "
                     f"at {percent(f['chance'])}. From day {start} the problem was this: {problems[problem]}. While you waited, the revenue it had cost went from "
                     f"{cost(stop)} to {cost(f['first'])}.{spared}"}
    else:
        verdicts[WAIT] = {"title": "You waited, and no other call came.",
                          "words": f"From day {start} the company had a problem nobody announced: {problems[problem]}. By day {last} it had cost {cost(last)} of revenue."}
    events = [(start, f"The problem starts: {problems[problem]}. Nobody is told.")]
    if readable is not None:
        events.append((readable, f"{_capital(YARDSTICK)}, first sees it."))
    for f in facts:
        if f["first"] is not None:
            events.append((f["first"], f"{f['name']} calls management and names it." if f["said"] == problem else f"{f['name']} calls management for another problem: {SHORT[f['said']]}."))
        if f["back"] is not None and f["said"] != problem:
            events.append((f["back"], f"{f['name']} takes its call back."))
        if f["later"] is not None and f["later"] != f["right"]:
            events.append((f["later"], f"{f['name']} names it."))
    events += [(end, "The problem ends.")] if end < last else []
    events.append((last, "Last day of the watch."))
    days = sorted({day for day, _ in events})
    rows = [{"day": day, "words": " ".join(words for at, words in events if at == day), "cost": cost(day) if day > start else money(0)} for day in days]
    hit = sorted((f["right"], f["name"]) for f in facts if f["right"] is not None)
    other = [f["name"] for f in facts if f["right"] is None and f["first"] is not None]
    never = [f["name"] for f in facts if f["first"] is None]
    title = f"The problem was named at the first call by {_listed([f'{name} on day {day}' for day, name in hit])}." if hit else "Nobody named the problem at the first call."
    title += f" {_listed(other)} first called for another problem." if other else ""
    title += f" {_listed(never)} never called." if never else ""
    return {
        "seen": seen_,
        "revealed": {
            # Each adviser on the day of its first call: what it had asked, what it cited, and what it had not asked for.
            "paths": {
                "title": "What each of them had asked, on the day of its first call.",
                "shows": "What this shows: for each adviser, the questions it put to the records on the day it first called management, the records it cited, its answer, and whether it had asked "
                         "for the records in which the true problem shows. These are the facts of one day in one company. They grade no model: the grade that can be compared is the result, "
                         "further down, where every model met the same companies.",
                "caption": trail(companies[0], names[0])["caption"],
                "step": "Step through every look",
                "rows": [{"name": name, "case": c["id"], "by": r["investigator"]["name"],
                          "look": look(c, next((i for i, said in enumerate(c["reports"]) if said["visit"] in c["alarms"]), len(c["reports"]) - 1)),
                          "missed": missed(c, problem, start)["words"]} for r, c, name in zip(read, companies, names, strict=True)],
            },
            "verdicts": verdicts, "title": title, "named": len(hit),
            "statement": f"From day {start}: {problems[problem]}.",
            "cost": {"title": f"By the last day the problem had cost {cost(last)} of revenue; on the day you were asked, {cost(stop)}.",
                     "head": ["Day", "What happened", "Revenue not earned so far"], "rows": rows,
                     "shows": "What this shows: the days that mattered in this company, in order, and beside each the revenue the company had not earned by then, in US dollars.",
                     "caption": "The company is simulated and was built twice, once with the problem and once without. The amount beside each day is the gap between the two versions, "
                                "added up day by day. The recording does not react to your choice: the figures say what the problem had cost by each day, not what acting would have saved."},
        },
    }


# ── The result: every reader once, on the same companies ──


def _middle(values: Sequence[float]) -> float:
    """The middle value: half of the companies cost less."""
    ordered = sorted(values)
    return (ordered[(len(ordered) - 1) // 2] + ordered[len(ordered) // 2]) / 2


def readers(scored: Mapping, called: Callable[[str], str], shown: str | None = None, turns: int | None = None, does: str = "") -> dict:
    """Every model of the panel and the program it is held against, each once, at its own settings, on the same companies:
    those with a problem the records could show, and those where nothing was wrong, that every model met.

    A quiet company carries one name where a program read it and another where a model did: the two are joined by `company`.

    Beside both: how much each read of one company, in looks, minutes and tokens."""
    models, rival = panel(scored), scored["frozen"]["rival"]
    met = set.intersection(*({(c["family"], c["side"]) for c in scored["investigators"][m]["cost"]["companies"]} for m in models))
    struck = sorted(f for f, side in met if side == "planted" and scored["times"][f]["readable"] is not None)
    quiet = sorted(f for f, side in met if side == "twin")
    unseen = sum(side == "planted" for _, side in met) - len(struck)
    company = {f["family"]: f["company"] for f in scored["families"]}
    rows = []
    daily = next(p["looks"] for p in scored["price_of_time"] if p["investigator"] == rival)
    for name in [*models, rival]:
        found = {f["family"]: f for f in _reading(scored, name)["families"]}
        rang = {company[a["family"]] for a in scored["investigators"][name]["wrong_alarms"]["alarms"] if a["side"] == "twin"}
        hits, calls = [int(found[f]["timely"]) for f in struck], [int(company[f] in rang) for f in quiet]
        counted = _reading(scored, name)["false_alarms"]
        if name in models and (sum(calls), len(quiet)) != (counted["count"], counted["of"]):
            raise ValueError(f"{name}: {sum(calls)} of {len(quiet)} quiet companies joined, and the run counts {counted['count']} of {counted['of']}")
        # How much it read of one company, at the middle of these same companies. The program reads every day and calls no model.
        paid = [c for c in (scored["investigators"][name]["cost"] or {}).get("companies", []) if (c["family"], c["side"]) in met and (c["side"] == "twin" or c["family"] in struck)]
        tokens, looks = (_middle([c["tokens_in"] + c["tokens_out"] for c in paid]), _middle([c["looks"] for c in paid])) if paid else (0, daily)
        read = (f"For the middle company: {looks:g} looks, {_middle([c['minutes'] for c in paid]):.0f} minutes and {tokens / MILLION:.1f} million tokens." if paid else
                f"Reads a company on each of its {looks:g} days. It is a program: it calls no AI model.")
        rows.append({"name": name, "words": _capital(called(name)), "model": name in models, "struck": hits, "quiet": calls, "tokens": tokens, "looks": looks, "read": read,
                     "named": f"Named the problem in time in {sum(hits)} of the {_companies(len(struck))} that had one.",
                     "rang": f"Raised a false alarm in {sum(calls)} of the {_companies(len(quiet))} where nothing was wrong."})
    rows.sort(key=lambda row: (not row["model"], -sum(row["struck"]), row["name"]))
    hits, calls = [sum(row["struck"]) for row in rows], [sum(row["quiet"]) for row in rows]
    paid = [row for row in rows if row["tokens"]]
    # What the practice runs allowed, and whom it stopped: said once, where the numbers are called development numbers.
    early = [(sum(count for how, count in ended.items() if how != "finished"), cost["episodes"], _capital(called(m))) for m in models
             if (cost := scored["investigators"][m]["cost"]) and (ended := cost.get("ended"))]
    stopped = "" if turns is None else (
        f"In practice a model was stopped after {turns} turns, a turn being one message from the model. "
        + (_listed([f"{count} of the {watched} companies that {name} met" for count, watched, name in early if count]) + " were cut there, and are counted as they ended. " if any(e[0] for e in early) else "No model was stopped there. ")
        + f"On the closed companies the limit was another: {Budget().actions} uses of a tool (a question put to the records, a note, an answer). One turn can hold several, "
          "so the two limits are not the same measure. ")
    most = max(paid, key=lambda row: (row["tokens"], row["name"]))
    best = max(rows, key=lambda row: (sum(row["struck"]), row["name"]))
    reading = (f"{most['words']} went through the most tokens for one company, and {best['words']} named the most problems in time. {_capital(_companies(len(struck)))} cannot separate the models. "
               "The closed companies above are more: there each model is compared with the rival, and the models with each other.")
    return {
        "reading": reading,
        "rows": rows, "shown": struck.index(shown) if shown in struck else None,
        "title": f"{len(rows)} readers, the same {_companies(len(struck) + len(quiet))}. They named the problem in time in {min(hits)} to {max(hits)} of the {len(struck)} "
                 f"that had one, and raised a false alarm in {min(calls)} to {max(calls)} of the {len(quiet)} that had none.",
        "shows": f"What this shows: one row for each reader, one square for each company. Every reader read the same {_companies(len(struck))} with a problem and the same "
                 f"{len(quiet)} without, and a company keeps its place on every row, so a column is one company read {_times(len(rows))}. "
                 + (f"{_capital(_companies(unseen))} more had a problem that every model read and the yardstick program never saw: nobody can be timed on "
                    f"{'it' if unseen == 1 else 'them'}, so {'it is' if unseen == 1 else 'they are'} left out of this figure. " if unseen else "") +
                 "The third group of squares is how much the reader went through to watch one company: one square for each million tokens, "
                 "the unit of text an AI model reads and writes. Looks, minutes and tokens are those of the middle company: "
                 "put the companies in order of that measure, and half of them took more, half took less.",
        "caption": f"In time: the right problem named at the first call, no later than {_days(TIMELY_DAYS)} after the first day {YARDSTICK}, saw it; a reader can name it earlier. "
                   f"{_capital(called(rival))} is a short program with no AI model in it, the rival of the result above, at its usual setting.{' ' + does if does else ''} "
                   "Each model was shown a company once, with its problem or without, never both.",
        "doubt": f"Read it with care. {_capital(_companies(len(struck)))} is few: one company more or fewer moves a row by {round(POINTS / len(struck))} points. "
                 "So the figure can say that a reader named about half of the problems in time, or about three in four. It cannot rank two readers that stand one or two companies apart.",
        # The companies every model read, as (family, side): the page counts from this list how many had a problem and how many it can replay.
        "companies": sorted([family, side] for family, side in met),
        "status": stopped
                  + f"The result on the closed companies, higher on this page, is from other companies, which stay closed.",
        "key": {"hit": "problem named in time", "miss": "named late, wrongly or never", "rang": "false alarm: nothing was wrong", "calm": "stayed silent, rightly",
                "shown": "the company you played", "tokens": "a million tokens read or written for one company"},
    }


# ── What a decision does: one company on every road it could have taken ──

MINUS = "\N{MINUS SIGN}"    # the one minus sign of the page, in a sentence and on a figure
STILL = "no change"         # a change that rounds to nothing
# Who a decision about one person lets go, as the study chooses them.
WHO = {"leads": "A key person is the lead of a team.", "connected": "The most connected person is the one who had the most contacts with colleagues in the weeks before.",
       "ordinary": "An ordinary person is neither."}
DEPARTMENTS = {"build": "building", "sell": "selling", "serve": "service"}
MEASURED = {"work_delivered": "Work delivered", "revenue": "Revenue"}    # drawn in this order: the work moves first


def _road(name: str, department: str | None) -> str:
    """A decision as the study names it, with the department it fell on."""
    return _capital(name if department is None else name.replace("a department", f"the {DEPARTMENTS[department]} department"))


def _moved(share: float) -> str:
    """A change as a signed percentage to one decimal, and as words when it rounds to nothing."""
    value = rounded(share, 1)
    return STILL if value == 0 else f"{'+' if value > 0 else MINUS}{abs(value)}%"


def _kind(recipe: str) -> str:
    return recipe.split("@")[0].replace("-", " ")


def _gaps(road: Sequence[float], without: Sequence[float], last: int) -> list[float]:
    """How far one road stands from the road where nothing is done, day by day from the decision: each day compares the
    two companies over the days just past, as every outcome of the benchmark is added up."""
    out = []
    for day in range(last + 1):
        window = slice(max(0, day - OUTCOME_DAYS + 1), day + 1)
        base = sum(without[window])
        out.append(round(sum(road[window]) / base - 1, DIGITS) if base else 0.0)
    return out


def roads(scored: Mapping) -> dict:
    """One company of the study on each of its roads, day by day, and what the roads cost over all companies of its kind.

    The company is not picked by hand: among those whose every day the study kept, it is the one whose costliest road
    cost the middle amount of revenue at the study's last horizon."""
    horizons = scored["study"]["horizons"]
    last, names = horizons[-1], sorted(scored["study"]["decisions"])
    drawn = {c["company"]: {n: {o: _gaps(c["decisions"][n][o], c["without"][o], last) for o in MEASURED} for n in names} for c in scored["followed"]}
    worst_of = lambda company: min(drawn[company][n]["revenue"][last] for n in names)  # noqa: E731
    ranked = sorted(scored["followed"], key=lambda c: (worst_of(c["company"]), c["company"]))
    shown = ranked[(len(ranked) - 1) // 2]
    mine = drawn[shown["company"]]
    among = lambda n: scored["study"]["decisions"][n]["among"]  # noqa: E731
    said = {n: _road(n, shown["decisions"][n]["department"] if among(n) == "department" else None) for n in names}
    cost = {n: mine[n]["revenue"][last] for n in names}
    worst = min(names, key=lambda n: (cost[n], n))
    people = round(shown["decisions"][names[0]]["let_go"] / shown["decisions"][names[0]]["share"])
    yours = {n: (f"Right: {said[n]} cost the most, {_moved(cost[n])} of revenue {last} days later." if n == worst else
                 f"Not that one: {_moved(cost[n])} of revenue. {said[worst]}: {_moved(cost[worst])}.") for n in names}
    cells = [c for c in scored["cells"] if c["recipe"] == shown["recipe"] and c["horizon"] == last and c["outcome"] == "revenue"
             and (c["department"] is None) == (among(c["decision"]) != "department")]
    rows = sorted(({"words": _road(c["decision"], c["department"]), "value": c["relative"]["mean"]["value"],
                    "said": f"{_capital(_moved(c['relative']['mean']['value']))} of revenue, on average over {_companies(c['relative']['mean']['families'])}."} for c in cells),
                  key=lambda row: (row["value"], row["words"]))
    alone = [c for c in cells if among(c["decision"]) not in ("department", "company")]
    # Departments are compared within one size of cut, never across sizes: a larger cut costs more wherever it falls.
    parts: dict[str, list[Mapping]] = {}
    for c in cells:
        if c["department"] is not None:
            parts.setdefault(c["decision"], []).append(c["relative"]["mean"])
    differ = [n for n in sorted(parts) if max(m["low"] for m in parts[n]) > min(m["high"] for m in parts[n])]
    spread = [f"for {n}, from {_moved(min(m['value'] for m in parts[n]))} to {_moved(max(m['value'] for m in parts[n]))}" for n in differ]
    cut = f"Which department is cut does: {'; '.join(spread)}." if spread else ""
    apart = max(c["relative"]["mean"]["low"] for c in alone) > min(c["relative"]["mean"]["high"] for c in alone) if alone else False
    return {
        "seen": {
            "intro": f"A simulated company of {people:,} people, on day {shown['day']}. It can let people go in {len(names)} ways, or do nothing. "
                     "Every road starts from the same company on the same morning." + "".join(f" {words}" for who, words in WHO.items() if any(among(n) == who for n in names)),
            "question": f"Which road costs the most revenue {last} days later?",
            "options": [{"key": n, "words": said[n] + "."} for n in names],
        },
        "revealed": {
            "days": list(range(last + 1)), "ticks": [0, *horizons], "lanes": [{"key": o, "name": words} for o, words in MEASURED.items()],
            # What the figure prints of each road on each day, and at the two ends of each strip's scale: rounded here, printed as given.
            "roads": [{"key": n, "words": said[n], "gaps": mine[n], "said": {o: [_moved(g) for g in mine[n][o]] for o in MEASURED}} for n in names], "worst": worst, "yours": yours,
            "scale": {o: {"low": _moved(min(0, *(g for n in names for g in mine[n][o]))), "high": _moved(max(0, *(g for n in names for g in mine[n][o]))), "zero": percent(0)}
                      for o in MEASURED},
            "nothing": "doing nothing", "still": STILL,
            "title": f"{said[worst]}: {_moved(cost[worst])} of revenue, {last} days later.",
            "shows": "What this shows: one line for each road the company could take, as its distance from the same company doing nothing: on top the work it delivered, "
                     "under it its revenue. The black line is doing nothing; the blue line, the road you chose.",
            # Drawn, and said, only when it is not the road the visitor chose.
            "legend": [["you", "The square is the road that cost the most."]],
            "caption": f"Each line is one road, as its distance from the road where nothing is done, day by day; each day compares the last {OUTCOME_DAYS} days "
                       f"of the two. The company was chosen by rule, not by hand. The study kept every day of {_companies(len(ranked))}; for each, take the road that cost it most; "
                       "the company shown is the one in the middle of that list.",
        },
        "costs": {
            "title": f"{rows[0]['words']} cost the most: {_moved(rows[0]['value'])} of revenue {last} days later. {rows[-1]['words']}: {_moved(rows[-1]['value'])}.",
            "caption": f"Revenue {last} days after the decision, against the same company doing nothing, on average over the companies of the same kind as the one above "
                       f"(the study calls that kind “{_kind(shown['recipe'])}”). "
                       "The hairline is no change.",
            "shows": "What this shows: one row for each road, and on it a dot for what that road cost in revenue, on average over every company of this kind in the study.",
            "rows": rows,
            "later": later(scored),
            "people": ((f"Which one person leaves changes little: from {_moved(min(c['relative']['mean']['value'] for c in alone))} to "
                        f"{_moved(max(c['relative']['mean']['value'] for c in alone))} of revenue. {cut}" if apart else
                        f"Which one person leaves does not clearly matter: the differences between the single departures are too small to tell from chance. {cut}")
                       if alone else None),
        },
    }


def later(scored: Mapping) -> str | None:
    """Whether an early cut replaces a cut the company would have decided itself within the year: counted on the cut of
    one department that spared the most such later cuts."""
    total: dict[tuple, dict[str, int]] = {}
    for row in scored.get("later_cuts") or []:
        if row["department"] is not None:
            kept = total.setdefault((row["decision"], row["department"]), dict.fromkeys(("companies", "cut_without_it", "cut_with_it", "spared", "brought"), 0))
            for name in kept:
                kept[name] += row[name]
    if not total:
        return None
    (decision, department), t = max(total.items(), key=lambda item: (item[1]["spared"], item[0]))
    brought = "the early cut pushed no company into a later cut it would not have made anyway" if not t["brought"] else f"the early cut pushed {t['brought']} into a later cut they would not have made otherwise"
    return (f"An early cut can stand in for a later one. Of {_companies(t['companies'])}, {t['cut_without_it']} decided a cut of their own within the year "
            f"when nothing was done first; {t['cut_with_it']} did after {_road(decision, department)[0].lower()}{_road(decision, department)[1:]} was cut early; {brought}.")


def forecasts(tried: Mapping) -> str:
    """What came of asking models to forecast such decisions: one sentence, from the totals of that trial."""
    names = _listed([m["name"] for m in tried["models"]])
    better = [m["name"] for m in tried["models"] if m["better_than_the_usual"]["low"] > 0]
    if better:
        found = f"{_listed(better)} foresaw"
    else:
        found = f"{'neither' if len(tried['models']) == 2 else 'none of them'} is shown to foresee"
    return (f"Forecasting such a decision has been tried once: on {_companies(tried['companies'])} open for practice, {names} read the records up to the day people were let go, and "
            f"{found} the effect on revenue, work delivered and customers better than a rule that reads no records and gives the usual effect of such a decision.")


def with_problem(run: Mapping, companies: Sequence[Sequence[str]]) -> str:
    """How many companies had a problem, in the closed run and in practice, each counted from its own list."""
    struck = sum(side == "planted" for _, side in companies)
    return (f"A problem was made to begin in {run['counts']['struck']} of the {run['counts']['companies_met_by_each_model']} closed companies, "
            f"and in {struck} of the {len(companies)} practice companies that every model read.")


def practised(rows: Sequence[Mapping]) -> str:
    """Who stands in the practice figure, by name from its own rows: other makers' models may stand just above it on the page, and are not in it."""
    return (f"Before they met the closed companies, {_listed([row['words'] for row in rows if row['model']])} met a small set of open practice companies: the one you played is among them. "
            "Below, every reader is shown once on those: these models, and the rival at its usual setting.")


def practice(companies: Sequence[Sequence[str]], recorded: Mapping[tuple[str, str], Sequence[str]]) -> str:
    """The practice companies every model read, and how many of them this page can replay."""
    held = sum((family, side) in recorded for family, side in companies)
    return f"These are practice numbers: every model read the same {_companies(len(companies))}, all open. {held} of them can be replayed at the end of this page."


def replays(cases: Mapping[tuple[str, str], Sequence[str]], companies: Sequence[Sequence[str]] = (), models: Sequence[str] = ()) -> str:
    """What the list of recorded companies holds: how many companies, how many of them every model read in practice
    (`companies`), and on how many each reader is recorded. A company is its family and its side."""
    met = {(family, side) for family, side in companies}
    held, more = [c for c in cases if c in met], [c for c in cases if c not in met]
    healthy = all(side == "twin" and (family, "planted") in held and not set(cases[(family, side)]) & set(models) for family, side in more)
    among = "A company with a problem and the same company without it count as two."
    if held:
        among = f"{len(held)} of them are among the {len(met)} practice companies that every model read."
        if more:
            among += f" The other {len(more)} are " + (f"the healthy copies of {len(more)} of those, built without their problem, and no model read them." if healthy else "not.")
    readers = sorted({name for by in cases.values() for name in by})
    counts = [f"{name} on {sum(name in by for by in cases.values())}" for name in readers]
    return (f"{len(cases)} practice companies are recorded here. {among} "
            f"Not every reader is recorded on each: {_listed(counts)}. The practice figure above counts every reader on the same companies, recorded here or not.")


# ── Words for the figures of a file of totals; the result itself is written in `outcome.py` ──

# The maker's own command-line tool through which a model was reached, by the name `data/investigators.json` gives the program that runs it.
TOOLS = {None: "Claude Code", "codex": "Codex", "antigravity": "Antigravity"}
SURE = 95           # the registered ranges hold the truth this many times in a hundred
RANGE = f"interval_{SURE}_points"                     # the registered range of one comparison, as the file of totals names it
TOGETHER = f"interval_{SURE}_three_together_points"      # the wider range that holds for the three models together
THOUSAND = 1000


def points(value: float, digits: int = 0) -> str:
    """A difference in percentage points, signed, rounded once."""
    whole = Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return f"{'+' if whole > 0 else MINUS if whole < 0 else ''}{abs(whole)}"


def amount(tokens: float) -> str:
    """A count of tokens as a manager reads it: by the million with one decimal, below that to the thousand."""
    if tokens >= MILLION:
        return f"{(Decimal(int(tokens)) / MILLION).quantize(Decimal(1).scaleb(-1), rounding=ROUND_HALF_UP)} million"
    return f"{int((Decimal(int(tokens)) / THOUSAND).quantize(Decimal(1), rounding=ROUND_HALF_UP)) * THOUSAND:,}"


def _gap(difference: float) -> str:
    said = points(difference)
    return f"{said} point{'' if said.lstrip('+' + MINUS) == str(1) else 's'}"


NUMBERS = dict(enumerate(("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")))


def limit(checked: Mapping, used: str) -> str:
    """How far the simulator's companies resemble real ones, from the record of that check: what was done, and what it shows, without its counts, which the
    protocol gives. `used` is how many of the kinds of company the test uses, in words. No sentence says or implies that the check is passed while it is not."""
    found = {verdict: any(k["verdict"] == verdict for k in checked["kept_out"]) for verdict in ("passed", "missed", "inconclusive")}
    open_ = found["missed"] or found["inconclusive"]
    short = " and ".join(s for s in ("others do not yet" if found["missed"] else "", "others cannot be settled yet" if found["inconclusive"] and not found["missed"] else "a few cannot be settled" if found["inconclusive"] else "") if s)
    aside = ("all agree today" if not open_ else f"some agree today, {short}" if found["passed"] else f"none agrees today: {short}")
    return (f"The simulator makes {NUMBERS[checked['kinds']]} kinds of company, from start-ups of a few people to mature firms, and this test uses {used} of them. Within a kind each company is drawn at random, "
            "inside limits set with the help of figures published about real companies. So a question can be put to hundreds of companies, and answered with a margin of error. "
            "The method is the usual one: tune on some published figures, then compare with others that were kept aside. That the first agree shows only that the tuning worked. "
            f"Of those kept aside, {aside}. "
            + ("That is where the work is, and I look for more figures to compare with. " if open_ else "I look for more figures to compare with. ")
            + "The companies are plausible. They are not real, and no amount of agreement would make them so. "
            + "The exact counts are in the written rules of the test (PROTOCOL.md).")
