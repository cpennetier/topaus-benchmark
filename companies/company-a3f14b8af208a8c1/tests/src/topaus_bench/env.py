"""One episode: an investigator looks at a company on days it chooses, and answers each time it looks.

An answer stands until the next one. 
`reset` and `step` have Gymnasium's return shape. The episode never holds the truth: the reward is
0 here, and a training harness that owns the truth adds its own."""
from __future__ import annotations

import json
import math
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from topaus_bench.record import Record
from topaus_bench.sql import Database, Limits, describe

NONE, CHANGE = "none", "change"      # the answers that name no problem
ROUNDING = 0.02                      # how far from 1 the chances may add up
_EVIDENCE = 20
QUOTE_ROWS = 20
QUOTE_CHARACTERS = 4_000
FARTHEST = 90                        # days an investigator may let pass at a time
TOOLS = ("query", "note", "report", "advance")


class Refused(ValueError):
    """An action the episode does not accept; nothing changed."""


@dataclass(frozen=True)
class Budget:
    """What an investigator may use: queries on one day, characters in its notebook, actions in all. `None` means unlimited."""

    queries: int | None = 40
    actions: int | None = 600          # calls of a tool in the whole watch, right or wrong; every maker's model is told
    note_characters: int = 8_000


@dataclass(frozen=True)
class Pace:
    """How many days may pass between two looks. The benchmark leaves it to the investigator, from 1 to `FARTHEST`; any other pace is another
    task, with results named apart. To impose a look is not to impose a reading: an investigator may repeat its answer without a query."""

    least: int = 1
    most: int = FARTHEST

    def __post_init__(self) -> None:
        if not 1 <= self.least <= self.most <= FARTHEST:
            raise ValueError(f"a pace goes from a least to a most number of days, between 1 and {FARTHEST}")

    @property
    def free(self) -> bool:
        return self == Pace()

    def looks(self, visits: Sequence[int]) -> int:
        """The looks an imposed pace asks for at least; none when the pace is free."""
        return 0 if self.free else 1 + -(-(visits[-1] - visits[0]) // self.most)

    def budget(self, visits: Sequence[int]) -> Budget:
        """The usual budget, and a report and an advance for every look it imposes, so that the pace alone does not end an episode."""
        return replace(Budget(), actions=Budget().actions + 2 * self.looks(visits))


@dataclass(frozen=True)
class Report:
    """What an investigator says on one day it looks. `teams` is None for the whole company."""

    visit: int
    probability: float
    alarm: bool
    what: str | None
    teams: tuple[int, ...] | None
    start_day: int | None
    evidence: tuple[dict, ...] = ()
    chances: dict[str, float] | None = None      # of nothing and of each problem, when it was asked for them

    @classmethod
    def read(cls, visit: int, value: Any, rows_of: Callable[[str], int | None], problems: Sequence[str], ask: str) -> Report:
        """Check a report as it was sent, for one way of asking."""
        needed = {"level": {"probability", "alarm"}, "graded": {"chances", "alarm"}}.get(ask, {"answer"})
        known = needed | {"where", "start_day", "evidence"} | ({"what"} if ask == "level" else set())
        if not isinstance(value, dict) or set(value) - known or not needed <= set(value):
            raise Refused(f"A report has {' and '.join(sorted(needed))}, and may have {', '.join(sorted(known - needed))}.")
        probability, alarm, what, chances = _READ[ask](value, tuple(problems))
        start = value.get("start_day")
        if start is not None and (isinstance(start, bool) or not isinstance(start, int) or not 0 <= start < visit):
            raise Refused(f"start_day is a day from 0 to {visit - 1}, or null.")
        return cls(visit, probability, alarm, what, _teams(value.get("where"), rows_of("teams")), start, _evidence(value.get("evidence"), rows_of), chances)


def _is_chance(p: Any) -> bool:
    return isinstance(p, int | float) and not isinstance(p, bool) and math.isfinite(p) and 0 <= p <= 1


def _alarm(value: dict) -> bool:
    if not isinstance(value["alarm"], bool):
        raise Refused("alarm is true or false.")
    return value["alarm"]


_Read = tuple[float, bool, str | None, dict[str, float] | None]


def _level(value: dict, problems: tuple[str, ...]) -> _Read:
    """A program's: one number to set an alarm level on, and the problem it would name."""
    if not _is_chance(value["probability"]):
        raise Refused("probability is a number from 0 to 1.")
    alarm, what = _alarm(value), value.get("what")
    if what is not None and what not in problems:
        raise Refused(f"what is one of {', '.join(problems)}.")
    if alarm and what is None:
        raise Refused("An alarm says what.")
    return float(value["probability"]), alarm, what, None


def _graded(value: dict, problems: tuple[str, ...]) -> _Read:
    """A chance for nothing and for each problem. The alarm is about the likeliest problem."""
    given, answers = value["chances"], (NONE, *problems)
    if not isinstance(given, dict) or set(given) != set(answers) or not all(map(_is_chance, given.values())):
        raise Refused(f"chances holds a number from 0 to 1 for each of {', '.join(answers)}.")
    if abs(sum(given.values()) - 1) > ROUNDING:
        raise Refused(f"The chances add up to 1, not {sum(given.values()):.3g}.")
    if value["alarm"] is True and not any(given[p] for p in problems):
        raise Refused("An alarm is about the likeliest problem, and none has a chance here.")
    chances = {answer: given[answer] / sum(given.values()) for answer in answers}
    return 1 - chances[NONE], _alarm(value), max(problems, key=chances.__getitem__), chances


def _which(value: dict, problems: tuple[str, ...]) -> _Read:
    """One name, or none. A name is an alarm."""
    if (answer := value["answer"]) not in (NONE, *problems):
        raise Refused(f"answer is one of {', '.join((NONE, *problems))}.")
    alarm = answer != NONE
    return float(alarm), alarm, answer if alarm else None, {a: float(a == answer) for a in (NONE, *problems)}


def _whether(value: dict, _: tuple[str, ...]) -> _Read:
    """Yes or no. A yes is an alarm that names nothing."""
    if (answer := value["answer"]) not in ("yes", "no"):
        raise Refused("answer is yes or no.")
    alarm = answer == "yes"
    return float(alarm), alarm, None, {NONE: float(not alarm), CHANGE: float(alarm)}


_READ: dict[str, Callable[[dict, tuple[str, ...]], _Read]] = {"level": _level, "graded": _graded, "which": _which, "whether": _whether}
ASKS = ("graded", "which", "whether")      # the ways a language model is asked


def _teams(where: Any, teams: int | None) -> tuple[int, ...] | None:
    if where is None or where == "company":
        return None
    if not isinstance(where, list) or not where or any(isinstance(t, bool) or not isinstance(t, int) for t in where):
        raise Refused('where is "company" or a list of team numbers.')
    if teams is not None and any(not 0 <= t < teams for t in where):
        raise Refused(f"This company has teams 0 to {teams - 1}.")
    return tuple(sorted(set(where)))


def _evidence(value: Any, rows_of: Callable[[str], int | None]) -> tuple[dict, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or len(value) > _EVIDENCE:
        raise Refused(f"evidence is a list of at most {_EVIDENCE} citations.")
    out = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"table", "rows"} or not isinstance(item["rows"], list):
            raise Refused('A citation is {"table": name, "rows": [row numbers]}.')
        size = rows_of(item["table"]) if isinstance(item["table"], str) else None
        if size is None:
            raise Refused(f"There is no table {item['table']}.")
        if any(isinstance(r, bool) or not isinstance(r, int) or not 0 <= r < size for r in item["rows"]):
            raise Refused(f"{item['table']} has rows 0 to {size - 1}.")
        out.append({"table": item["table"], "rows": item["rows"]})
    return tuple(out)


def quote(record: Record, evidence: Sequence[dict]) -> dict:
    """The rows a report cites, as the investigator could see them, for whoever reads the episode later.

    At most `QUOTE_ROWS` rows and `QUOTE_CHARACTERS` characters a report; `cut` says when there were more."""
    rows, size = [], 0
    cited = [(item["table"], row) for item in evidence for row in item["rows"]]
    for table, row in cited[:QUOTE_ROWS]:
        value = {"table": table, "row": row, "values": record.tables[table].slice(row, 1).to_pylist()[0]}
        size += len(json.dumps(value, ensure_ascii=False))
        if size > QUOTE_CHARACTERS:
            break
        rows.append(value)
    return {"rows": rows, "cut": len(rows) < len(cited)}


def head(text: str) -> str:
    """The first lines of a query's answer, under the same limits as a quotation, its header included."""
    kept, size = [], 0
    for line in text.split("\n")[: QUOTE_ROWS + 1]:
        size += len(line) + 1
        if size > QUOTE_CHARACTERS:
            break
        kept.append(line)
    return "\n".join(kept)


@dataclass
class Episode:
    """`record_at(days)` gives the record as it stood after that many days, already permitted."""

    id: str
    visits: Sequence[int]                      # the days on which it may look, the first of which it looks on
    record_at: Callable[[int], Record]
    problems: Sequence[str]                    # those the release plants, which an alarm may name
    ask: str = "level"                         # the form of a report; a program gives a level
    budget: Budget = Budget()
    limits: Limits = Limits()
    listen: Callable[[dict], None] = lambda event: None
    tools: tuple[str, ...] = TOOLS             # the actions it offers
    pace: Pace = Pace()                        # how many days may pass at a time
    reports: list[Report] = field(default_factory=list)
    notebook: str = ""
    _at: int = -1
    _queries: int = 0
    _record: Record | None = None
    _db: Database | None = None

    @property
    def record(self) -> Record:
        """The whole permitted record of today, for investigators that are programs."""
        if self._record is None:
            raise Refused("The episode is not open.")
        return self._record

    def reset(self) -> tuple[dict, dict]:
        """Open the company on the first day."""
        self.close()
        self.reports, self.notebook, self._at = [], "", -1
        return self._visit(), {}

    def step(self, action: dict) -> tuple[dict, float, bool, bool, dict]:
        """Do one action: `query`, `note`, `report`, `advance` or `act`."""
        if self._record is None:
            raise Refused("The episode is over.")
        kind = action.get("type") if isinstance(action, dict) else None
        handler = {"query": self._query, "note": self._note, "report": self._report,
                   "advance": self._advance, "act": self._act}.get(kind)
        if handler is None:
            raise Refused("An action's type is query, note, report, advance or act.")
        if kind in TOOLS and kind not in self.tools:
            raise Refused(f"There is no {kind} here.")
        observation = handler(action)
        if kind != "advance":           # the arrival it leads to says what was seen
            self.listen({"visit": self.visits[self._at], "action": action, "observation": self._logged(kind, observation)})
        over = self._record is None
        return observation, 0.0, False, over, {}

    def abandon(self, reason: str) -> int:
        """Close an episode its investigator did not finish. Its last answer stands to the end. The days left unwatched."""
        left = self.visits[-1] - (self.reports[-1].visit if self.reports else self.visits[0])
        self.listen({"visit": self.today, "action": {"type": "abandon"}, "observation": {"reason": reason, "days_left": left}})
        self.close()
        return left

    def _logged(self, kind: str, observation: dict) -> dict:
        """What the log keeps: the start and size of an answer, and the rows a report rests on."""
        if kind == "query":
            return {**observation, "text": head(observation["text"]), "characters": len(observation["text"])}
        if kind == "report":
            return {**observation, "evidence": quote(self.record, self.reports[-1].evidence)}
        return observation

    @property
    def today(self) -> int:
        """The day it looks on, or last looked on."""
        return self.visits[min(self._at, len(self.visits) - 1)]

    @property
    def over(self) -> bool:
        """Whether the company is closed: its last day has passed, or it was abandoned."""
        return self._record is None

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
        self._db = self._record = None

    def _visit(self, at: int = 0) -> dict:
        days = self.visits[at]
        record = self.record_at(days)
        if record.days != days:
            raise ValueError("the source answered another day")
        self._at, self._record, self._queries = at, record, 0
        observation = {"day": days, "last_closed_day": days - 1, "tables": describe(record),
                       "notebook": self.notebook if "note" in self.tools else None}
        self.listen({"visit": days, "action": {"type": "arrive"}, "observation": {
            "day": days, "record": record.digest, "rows": {name: table.num_rows for name, table in record.tables.items()}}})
        return observation

    def _database(self) -> Database:
        if self._db is None:
            self._db = Database(self.record, self.limits)
        return self._db

    def _query(self, action: dict) -> dict:
        if not isinstance(action.get("sql"), str):
            raise Refused("A query has sql, one SELECT statement.")
        if self.budget.queries is not None and self._queries >= self.budget.queries:
            raise Refused("No query is left today. Report, then advance.")
        self._queries += 1
        answer = self._database().query(action["sql"])
        left = None if self.budget.queries is None else self.budget.queries - self._queries
        return {"ok": answer.ok, "text": answer.text, "rows": answer.rows, "cut": answer.cut, "queries_left": left}

    def _note(self, action: dict) -> dict:
        text = action.get("text")
        if not isinstance(text, str) or len(text) > self.budget.note_characters:
            raise Refused(f"A note is at most {self.budget.note_characters} characters. It replaces the notebook.")
        self.notebook = text
        return {"characters": len(text)}

    @property
    def reported(self) -> bool:
        """Whether today has its report."""
        return bool(self.reports) and self.reports[-1].visit == self.today

    def _report(self, action: dict) -> dict:
        if self.reported:
            raise Refused("Today already has its report.")
        self.reports.append(self.read(action.get("report")))
        return {"accepted": True}

    def read(self, report: Any) -> Report:
        """A report as today's records allow it, without giving it."""
        tables = self.record.tables
        return Report.read(self.today, report, lambda name: tables[name].num_rows if name in tables else None, self.problems, self.ask)

    def _advance(self, action: dict) -> dict:
        days = action.get("days")
        if isinstance(days, bool) or not isinstance(days, int) or not self.pace.least <= days <= self.pace.most:
            raise Refused(f"advance has days, from {self.pace.least} to {self.pace.most}." if self.pace.least < self.pace.most else f"Here {self.pace.least} day{'s' * (self.pace.least > 1)} pass{'es' * (self.pace.least == 1)} at a time.")
        if not self.reported:
            raise Refused("Report before you advance.")
        if self._at + 1 == len(self.visits):
            self.close()
            return {"over": True}
        # The first day it may look on, that long from now; the last day of the watch when there is none.
        seen = self._visit(min(bisect_left(self.visits, self.today + days), len(self.visits) - 1))
        if self._db is not None:
            self._db.close()
        self._db = None
        return seen

    def _act(self, _: dict) -> dict:
        # The slot the training environment fills; its commands are spelled as the engine spells them.
        raise Refused("This benchmark does not act on the company.")
