"""What followed a decision, as questions with a few answers each. The answers are read from the two companies' records.

Nobody writes an answer: every one is a rule over the company that took the decision and the same company without it. Whoever
forecasts is not shown the questions."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from topaus_bench.record import Record
from topaus_bench.signals import OUTCOME_DAYS, daily, trailing

SPAN = 360                # days the questions are about, from the day of the decision
FELL = 0.05               # an amount of work this far below counts as fallen
REVENUE_FELL = 0.01
SIZE = 0.02               # a head count this near is the same size
# The engine's codes; `data/observables.json` tells them to the investigators.
FUNCTIONS = {0: "build", 1: "serve", 3: "sell"}
_DEPARTED, _RESIGNED, _CUT = 1, 1, 3
_SIGNED, _LOST = 0, 3
_COMPANY_FUNCTION, _WORKING = 1, 7
_WORK, _QUEUE = 1, 2
NONE = "none"


@dataclass(frozen=True)
class After:
    """The company with the decision and without it, over the span that began with it."""

    mine: Record
    other: Record
    day: int
    department: str | None         # the one the decision struck, when it struck one

    @property
    def end(self) -> int:
        return self.day + SPAN

    def count(self, table: str, **where: int) -> tuple[int, int]:
        """The rows of a table dated in the span whose columns have these values, with the decision and without."""
        def of(record: Record) -> int:
            days = record.column(table, "day")
            kept = (days >= self.day) & (days < self.end)
            for column, value in where.items():
                kept &= record.column(table, column) == value
            return int(kept.sum())
        return of(self.mine), of(self.other)

    def below(self, values: Callable[[Record], np.ndarray], by: float) -> int | None:
        """The first day of the span whose last 30 days, all after the decision, are below the other's by so much."""
        mine, other = (trailing(values(r), OUTCOME_DAYS)[self.day + OUTCOME_DAYS - 1:self.end] for r in (self.mine, self.other))
        days = np.flatnonzero((other > 0) & (mine <= (1 - by) * other))
        return int(days[0]) + OUTCOME_DAYS if len(days) else None


def _more(pair: tuple[int, int]) -> str:
    mine, other = pair
    return "more" if mine > other else "fewer" if mine < other else "as many"


def _close(record: Record, table: str, column: str) -> np.ndarray:
    return daily(record.column(table, "day"), record.column(table, column), record.days)


def _worked(function: int) -> Callable[[Record], np.ndarray]:
    def of(record: Record) -> np.ndarray:
        kept = (record.column("hours", "scope") == _COMPANY_FUNCTION) & (record.column("hours", "entity") == function) & (record.column("hours", "used_for") == _WORKING)
        return daily(record.column("hours", "day")[kept], record.column("hours", "minutes")[kept], record.days)
    return of


def _first_elsewhere(a: After) -> str:
    fell = {name: a.below(_worked(code), FELL) for code, name in FUNCTIONS.items() if name != a.department}
    found = {name: day for name, day in fell.items() if day is not None}
    return min(found, key=found.__getitem__) if found else NONE


def _size(a: After) -> str:
    mine, other = (_close(r, "headcount", "present")[a.end - 1] for r in (a.mine, a.other))
    return "smaller" if mine < (1 - SIZE) * other else "larger" if mine > (1 + SIZE) * other else "the same size"


def _revenue(a: After) -> str:
    day = a.below(lambda r: _close(r, "finances", "revenue"), REVENUE_FELL)
    return "never" if day is None else "by day 90" if day <= 90 else "from day 91 to 180" if day <= 180 else "after day 180"


def _failed(a: After) -> str:
    def share(record: Record) -> float:
        days = record.column("activity", "day")
        kept = (record.column("activity", "what") == _WORK) & (record.column("activity", "owner") == _QUEUE) & (days >= a.day) & (days < a.end)
        tasks = np.nansum(record.column("activity", "n")[kept].astype(float))
        return float(np.nansum(record.column("activity", "failed")[kept].astype(float)) / tasks) if tasks else 0.0
    mine, other = share(a.mine), share(a.other)
    return "larger" if mine > (1 + FELL) * other else "smaller" if mine < (1 - FELL) * other else "about the same"


def _cash(a: After) -> str:
    mine, other = (_close(r, "finances", "cash")[a.end - 1] for r in (a.mine, a.other))
    return "more" if mine > other else "not more"


@dataclass(frozen=True)
class Question:
    asked: str
    answers: tuple[str, ...]
    true: Callable[[After], str]

    def offered(self, department: str | None) -> tuple[str, ...]:
        """The answers there can be; the department the decision struck is no answer to where else work fell."""
        return tuple(a for a in self.answers if a != department)


_COUNTS = ("fewer", "as many", "more")
QUESTIONS = {
    "customers_lost": Question("Did the company lose more customers than without the decision, fewer, or as many?", _COUNTS,
                               lambda a: _more(a.count("contracts", change=_LOST))),
    "customers_signed": Question("Did it sign more new customers than without the decision, fewer, or as many?", _COUNTS,
                                 lambda a: _more(a.count("contracts", change=_SIGNED))),
    "work_fell_first": Question("In which department, other than one the decision itself took people from as a department, did the time worked first fall 5% below what "
                                "it was without the decision (over 30 days)? `none`: in no such department.", (*FUNCTIONS.values(), NONE), _first_elsewhere),
    "cut_again": Question("Did the company carry out a staff cut of its own after the decision?", ("yes", "no"),
                          lambda a: "yes" if a.count("people", change=_DEPARTED, cause=_CUT)[0] else "no"),
    "resignations": Question("Did more people resign than without the decision, fewer, or as many?", _COUNTS,
                             lambda a: _more(a.count("people", change=_DEPARTED, cause=_RESIGNED))),
    "size_at_end": Question("On the last day, was the company smaller than without the decision (by more than 2% of its people), larger, or the same size?",
                            ("smaller", "the same size", "larger"), _size),
    "revenue_fell": Question("When was revenue over 30 days first 1% or more below what it was without the decision? Days are counted from the decision.",
                             ("by day 90", "from day 91 to 180", "after day 180", "never"), _revenue),
    "failed_work": Question("Was the share of tasks that failed larger than without the decision (by more than a twentieth of it), smaller, or about the same?",
                            ("smaller", "about the same", "larger"), _failed),
    "cash_at_end": Question("On the last day, did the company hold more cash than without the decision?", ("more", "not more"), _cash),
}


def answers(mine: Record, other: Record, day: int, department: str | None) -> dict[str, str]:
    """What is true, question by question."""
    after = After(mine, other, day, department)
    if after.end > min(mine.days, other.days):
        raise ValueError("the questions need the whole span after the decision")
    return {name: q.true(after) for name, q in QUESTIONS.items()}
