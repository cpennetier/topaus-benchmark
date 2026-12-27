"""The specified statistics of a record: company outcomes, and one reading per problem for every day at once.

A reading says how unusual a team's recent days are against its own past, by an exact test, in standard
errors of a normal. Teams and companies of every size read on one scale. A problem of the whole company reads
what that problem strikes, in the company as one group.

`Watch` answers for many days of one record. The answer for day *d* uses rows dated before *d* and nothing else, so it is
the answer somebody would give who had only the record of that day; a test cuts the record and asks again."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

import numpy as np
from scipy.special import gammaln
from scipy.stats import binom, norm, t as student

from topaus_bench.design import BUILDING, PROBLEMS
from topaus_bench.record import Record

WINDOWS = (15, 45, 90, 180)   # days a reading looks back
LIMIT = 38.0              # the largest reading, where a probability leaves double precision
BASELINE_DAYS = 90        # days a cumulative sum learns the usual rate from
OUTCOME_DAYS = 30         # days an outcome is added up over
# What is compared with the twin. `times.MATERIAL_OUTCOMES` says which of them decide when damage is material.
OUTCOMES = ("revenue", "people", "work_delivered", "unit_work_delivered", "failed_tasks", "unit_failed_tasks", "cash")
# The engine's codes; `data/observables.json` tells them to the investigators.
_WORK, _QUEUE = 1, 2
_HIRE_COMMITTED, _PLAN, _PROJECT_ARRIVED, _INDICATOR = 0, 5, 8, 9
_SIGNED, _RENEWED, _LOST = 0, 1, 3
_FUNCTION, _SELL, _WORKING = 1, 3, 7
_COST_OF_REVENUE = 51
_TEAM, _PROJECT = 1, 2
_DEPARTED = 1
_OPENING = 0
# Problems that show as fewer events than there were chances for. The others show as more.
FEWER = frozenset({"sales-stop-closing", "market-turns-cold", "fewer-projects", "hiring-stalls"})
SALES_CYCLE = 90          # days of selling behind a signature
SEATS_AT_ONCE = 1 / 7     # open seats a company can work on at a time, for each person it has; from the engine's recipes
DEARER = 1.001            # a day costs more when its share of revenue is above the usual one by more than rounding
NOTHING = -np.inf          # the reading of what does not exist yet


def daily(days: np.ndarray, values: np.ndarray, length: int) -> np.ndarray:
    """Sum values by day."""
    return np.bincount(days.astype(np.int64), weights=np.nan_to_num(values.astype(float)), minlength=length)[:length]


def trailing(values: np.ndarray, window: int) -> np.ndarray:
    """The sum of the last `window` values; NaN until there are that many."""
    out = np.full(len(values), np.nan)
    if len(values) >= window:
        total = np.concatenate([[0.0], np.cumsum(values)])
        out[window - 1:] = total[window:] - total[:-window]
    return out


def outcomes(record: Record, teams: Collection[int] | None) -> dict[str, np.ndarray]:
    """Each outcome at each close over the last 30 days: sums, and means for people and cash.

    `teams` are the struck unit's, for the work delivered and the tasks failed there; None is the whole company."""
    work = record.column("activity", "what") == _WORK
    days = record.column("activity", "day")[work]
    done, returned, failed = (np.nan_to_num(record.column("activity", c)[work].astype(float)) for c in ("done", "returned", "failed"))
    mine = np.full(len(days), True) if teams is None else np.isin(record.column("activity", "entity")[work], Owners.of(record).queues_of(teams))

    def close(table: str, column: str) -> np.ndarray:
        return daily(record.column(table, "day"), record.column(table, column), record.days)

    totals = {
        "revenue": close("finances", "revenue"),
        "people": close("headcount", "present") / OUTCOME_DAYS,
        "work_delivered": daily(days, done - returned, record.days),
        "unit_work_delivered": daily(days[mine], (done - returned)[mine], record.days),
        "failed_tasks": daily(days, failed, record.days),
        "unit_failed_tasks": daily(days[mine], failed[mine], record.days),
        "cash": close("finances", "cash") / OUTCOME_DAYS,
    }
    return {name: trailing(totals[name], OUTCOME_DAYS) for name in OUTCOMES}


# ── Tests ──


def standard(p: np.ndarray, tests: int | np.ndarray = 1) -> np.ndarray:
    """A probability as standard errors of a normal, after paying for the number of tests made."""
    return np.clip(norm.isf(np.minimum(np.asarray(p, dtype=float) * tests, 1.0)), -LIMIT, LIMIT)


def share_tail(x1: np.ndarray, x0: np.ndarray, n1: np.ndarray, n0: np.ndarray) -> np.ndarray:
    """How likely as many recent events are, if the events fall on the trials at random (Fisher's exact test).

    `x1` of `n1` recent trials and `x0` of `n0` earlier ones are events. The terms of the hypergeometric tail are added up
    from the observed count outwards, so a far tail keeps its precision."""
    x1, x0, n1, n0 = (np.asarray(a, dtype=float) for a in np.broadcast_arrays(x1, x0, n1, n0))
    out, events = np.ones(x1.shape), x1 + x0
    sure = (x1 <= 0) | (x1 <= events - n0)          # none is certain, and so is a count that cannot be lower
    k, e, a, b = (v[~sure] for v in (x1, events, n1, n0))
    if not len(k):
        return out
    above = k > e * a / (a + b)
    # From the observed count upwards, or, when that is most of the mass, everything below it, downwards.
    j = np.where(above, k, k - 1)
    log = lambda n, r: gammaln(n + 1) - gammaln(r + 1) - gammaln(n - r + 1)  # noqa: E731
    term = np.exp(log(a, j) + log(b, e - j) - log(a + b, e))
    total, live = term.copy(), np.arange(len(j))
    while len(live):
        i, up, e_, a_, b_ = j[live], above[live], e[live], a[live], b[live]
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(up, (a_ - i) * (e_ - i) / ((i + 1) * (b_ - e_ + i + 1)), i * (b_ - e_ + i) / ((a_ - i + 1) * (e_ - i + 1)))
        term[live] *= np.nan_to_num(np.maximum(ratio, 0.0), posinf=0.0)
        total[live] += term[live]
        j[live] += np.where(up, 1, -1)
        live = live[term[live] > total[live] * 1e-16]
    out[~sure] = np.clip(np.where(above, total, 1 - total), 0.0, 1.0)
    return out


def more_tail(x1: np.ndarray, x0: np.ndarray, n1: np.ndarray, n0: np.ndarray) -> np.ndarray:
    """How likely as many recent events are, if events fall on chances at random (exact binomial test)."""
    return np.where(x1 > 0, binom.sf(x1 - 1, x1 + x0, _part(n1, n0)), 1.0)


def fewer_tail(x1: np.ndarray, x0: np.ndarray, n1: np.ndarray, n0: np.ndarray) -> np.ndarray:
    """How likely as few recent events are, if events fall on chances at random (exact binomial test)."""
    return binom.cdf(x1, x1 + x0, _part(n1, n0))


def _part(n1: np.ndarray, n0: np.ndarray) -> np.ndarray:
    whole = np.asarray(n1 + n0, dtype=float)
    return np.divide(n1, whole, out=np.zeros(whole.shape), where=whole > 0)


def lower_tail(days: np.ndarray, values: np.ndarray, first: int) -> float:
    """How likely values as low since a day are, against those before it, if all come from one normal (Student's test)."""
    new, old = values[days >= first], values[days < first]
    if not len(new) or not len(old) or len(values) < 3:
        return 1.0
    spread = np.sqrt((((new - new.mean()) ** 2).sum() + ((old - old.mean()) ** 2).sum()) / (len(values) - 2) * (1 / len(new) + 1 / len(old)))
    gap = new.mean() - old.mean()
    return float(student.cdf(gap / spread, len(values) - 2)) if spread > 0 else float(gap >= 0)


def both(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Two independent probabilities as one (Fisher's method)."""
    product = np.maximum(p * q, np.finfo(float).tiny)
    return product * (1 - np.log(product))


# ── Who owns what ──


def opening_teams(record: Record, project: int, roster: Mapping[int, int]) -> int | None:
    """A project's team: the one most of its opening roster belongs to, the lower number on a tie."""
    staff = zip(*(record.column("project_staff", c).tolist() for c in ("project", "change", "person")), strict=True)
    votes = Counter(roster[int(person)] for p, change, person in staff if p == project and change == _OPENING and person == person and int(person) in roster)
    return min(votes, key=lambda team: (-votes[team], team)) if votes else None


class Owners:
    """Who owns which queues and projects, from what an investigator can see, and since when.

    A project belongs for good to the team most of its people were in on the day it opened. `homes` says so when somebody
    looked that day; without it, people are placed where they are at the record's last close."""

    @classmethod
    def of(cls, record: Record) -> Owners:
        """A record's one reading of it."""
        kept = vars(record)
        if "_owners" not in kept:
            kept["_owners"] = cls(record)
        return kept["_owners"]

    def __init__(self, record: Record, homes: Mapping[int, int] | None = None) -> None:
        self.record = record
        self.opened = {int(p): int(day) for day, p, change in self._rows("project_staff", "day", "project", "change") if change == _OPENING}
        if homes is None:
            roster = {person: team for change, person, team in self._rows("people", "change", "person", "team") if change == _DEPARTED}
            roster |= dict(self._rows("roster", "person", "team"))
            homes = {p: team for p in self.opened if (team := opening_teams(record, p, roster)) is not None}
        self.homes = {p: homes[p] for p in self.opened if homes.get(p) is not None}
        self.queues: dict[tuple[int, int], dict[int, int]] = defaultdict(dict)     # by team and kind of work: each queue's first day
        for project, queues in self._rows("projects", "project", "queues"):
            if project in self.homes:
                self.queues[self.homes[project], BUILDING] |= dict.fromkeys(queues or (), self.opened[project])
        for day, queue, family, owner, kind in self._rows("queues", "day", "queue", "owner_family", "owner", "kind"):
            if family not in (_TEAM, _PROJECT):
                raise ValueError(f"queue {queue} has an owner of an unknown kind, {family}")
            if family == _TEAM:
                self.queues[owner, kind][queue] = day
            elif owner in self.homes:
                self.queues[self.homes[owner], kind][queue] = max(day, self.opened[owner])

    def _rows(self, table: str, *columns: str) -> list[tuple]:
        if table not in self.record.tables:
            return []
        return list(zip(*(self.record.tables[table][c].to_pylist() for c in columns), strict=True))

    def queues_of(self, teams: Collection[int], work: int | None = None) -> list[int]:
        """The teams' queues, of one kind of work or of every kind."""
        return sorted(set().union(*(q.keys() for (team, kind), q in self.queues.items() if team in teams and work in (None, kind))))

    def doing(self, problem: str) -> dict[int, int]:
        """The teams that do the kind of work a problem strikes, and since which day. It can show in no other."""
        return {team: min(queues.values()) for (team, kind), queues in sorted(self.queues.items()) if kind == PROBLEMS[problem].work and queues}


# ── Every day at once ──


@dataclass(frozen=True)
class Best:
    """For each day, a reading, the day its window opened, and the teams it names (all False names the company)."""

    reading: np.ndarray
    since: np.ndarray
    teams: np.ndarray


class Watch:
    """The readings of one record on each of some days. A day *d* has seen days 0 to *d* - 1."""

    def __init__(self, record: Record, days: Sequence[int], homes: Mapping[int, int] | None = None) -> None:
        self.record, self.days = record, np.asarray(days, dtype=np.int64)
        self.owners = Owners(record, homes) if homes is not None else Owners.of(record)
        self.size = 1 + max((t for t, _ in self.owners.queues), default=-1)          # of a row that names teams
        self._kept: dict = {}

    def _once(self, name: tuple, make: object) -> object:
        if name not in self._kept:
            self._kept[name] = make()
        return self._kept[name]

    # What happened, day by day ─

    def _daily(self, table: str, kept: np.ndarray, column: str | None = None) -> np.ndarray:
        """A table's kept rows by day: how many, or the sum of a column."""
        days = self.record.column(table, "day")[kept]
        return daily(days, np.ones(len(days)) if column is None else self.record.column(table, column)[kept], self.record.days)

    @cached_property
    def _present(self) -> np.ndarray:
        return daily(self.record.column("headcount", "day"), self.record.column("headcount", "present"), self.record.days)

    @cached_property
    def _open_seats(self) -> tuple[np.ndarray, np.ndarray]:
        """The open seats a company can work on each day, and whether it had a plan that day.

        Seats planned, less the people present and those hired but not yet arrived; at most one for every seven people,
        and at least one, since a leaver's seat opens before the next plan counts it."""
        kind, days, until = (self.record.column("company_log", c) for c in ("kind", "day", "until"))
        plan, planned = np.zeros(self.record.days), np.zeros(self.record.days)
        for day, heads in zip(days[kind == _PLAN].astype(int), self.record.column("company_log", "subject")[kind == _PLAN], strict=True):
            plan[day:], planned[day:] = heads, 1
        waiting = np.zeros(self.record.days + 1)
        hired = kind == _HIRE_COMMITTED
        np.add.at(waiting, days[hired].astype(int), 1)
        np.add.at(waiting, np.minimum(until[hired].astype(int), self.record.days), -1)
        free = np.minimum(plan - self._present - np.cumsum(waiting)[:-1], self._present * SEATS_AT_ONCE)
        return np.maximum(free, 1) * planned, planned

    def _company(self, problem: str) -> tuple[np.ndarray, np.ndarray]:
        """What a problem of the whole company moves, day by day, and the chances it had to happen.

        Signings against the selling time of the 90 days before; customers lost among terms that ended; projects against
        people; hires against open seats; days that cost more than usual among days."""
        r = self.record
        if problem in ("sales-stop-closing", "market-turns-cold"):
            selling = (r.column("hours", "scope") == _FUNCTION) & (r.column("hours", "entity") == _SELL) & (r.column("hours", "used_for") == _WORKING)
            spent = self._daily("hours", selling, "minutes")
            return self._daily("contracts", r.column("contracts", "change") == _SIGNED), np.convolve(spent, np.ones(SALES_CYCLE))[: r.days]
        if problem == "customers-harder-to-keep":
            change = r.column("contracts", "change")
            return self._daily("contracts", change == _LOST), self._daily("contracts", np.isin(change, (_RENEWED, _LOST)))
        if problem == "fewer-projects":
            return self._daily("company_log", r.column("company_log", "kind") == _PROJECT_ARRIVED), self._present
        if problem == "hiring-stalls":
            open_, planned = self._open_seats
            return self._daily("company_log", r.column("company_log", "kind") == _HIRE_COMMITTED) * planned, open_
        paid = self._daily("ledger", r.column("ledger", "posting") == _COST_OF_REVENUE, "cents")
        revenue = daily(r.column("finances", "day"), r.column("finances", "revenue"), r.days)
        share = np.divide(np.abs(paid), revenue, out=np.zeros(r.days), where=revenue > 0)
        usual = np.median(share[:BASELINE_DAYS]) if r.days else 0.0
        return (share > usual * DEARER).astype(float), (revenue > 0).astype(float)

    @cached_property
    def _tasks(self) -> tuple[dict[int, int], np.ndarray, np.ndarray]:
        """Tasks failed and tasks done, queue by day, and each queue's row."""
        r = self.record
        done = (r.column("activity", "what") == _WORK) & (r.column("activity", "owner") == _QUEUE)
        queues, row = np.unique(r.column("activity", "entity")[done], return_inverse=True)
        at = row * r.days + r.column("activity", "day")[done]
        failed, tasks = (daily(at, r.column("activity", c)[done], max(len(queues), 1) * r.days).reshape(-1, r.days) for c in ("failed", "n"))
        return {int(q): i for i, q in enumerate(queues)}, failed, tasks

    def counts(self, problem: str) -> tuple[list[int], np.ndarray, np.ndarray, np.ndarray]:
        """The places a problem could be, the day each came to be, and what it moves there day by day: the events, and what
        they are counted among or against. A place is a team, or -1 for the whole company.

        Tasks failed among tasks done; projects opened against days."""
        return self._once(("counts", problem), lambda: self._counts(problem))

    def _counts(self, problem: str) -> tuple[list[int], np.ndarray, np.ndarray, np.ndarray]:
        if PROBLEMS[problem].work is None:
            events, chances = self._company(problem)
            return [-1], np.zeros(1, dtype=int), events[None], chances[None]
        doing = self.owners.doing(problem)
        teams = list(doing)
        events = np.zeros((len(teams), self.record.days))
        chances = np.zeros_like(events)
        if problem == "unit-under-load":
            for project, team in self.owners.homes.items():
                if team in doing and self.owners.opened[project] < self.record.days:
                    events[teams.index(team), self.owners.opened[project]] += 1
            chances[:] = 1
        else:
            place, failed, tasks = self._tasks
            for i, team in enumerate(teams):
                rows = [place[q] for q in self.owners.queues[team, PROBLEMS[problem].work] if q in place]
                events[i], chances[i] = failed[rows].sum(axis=0), tasks[rows].sum(axis=0)
        return teams, np.array([doing[t] for t in teams], dtype=int), events, chances

    # What it says ─

    def split(self, by_day: np.ndarray, window: int) -> tuple[np.ndarray, np.ndarray]:
        """For each row and each day asked, the sum over the last `window` days and over everything before them."""
        so_far = np.concatenate([np.zeros((len(by_day), 1)), np.cumsum(by_day, axis=1)], axis=1)
        before = so_far[:, np.maximum(self.days - window, 0)]
        return so_far[:, self.days] - before, before

    @cached_property
    def figures(self) -> tuple[np.ndarray, np.ndarray]:
        """The published market indicator: the days it came out, and its logarithms."""
        said = self.record.column("company_log", "kind") == _INDICATOR
        return self.record.column("company_log", "day")[said], np.log(self.record.column("company_log", "figure")[said].astype(float))

    @cached_property
    def _indicators(self) -> dict[int, np.ndarray]:
        """For each window and day, how likely market indicators as low as the window's are, against those before."""
        days, values = self.figures
        out = {}
        for w in WINDOWS:
            seen, new = np.searchsorted(days, self.days), np.searchsorted(days, self.days - w)
            known = {(s, n): lower_tail(np.arange(s), values[:s], n) for s, n in set(zip(seen.tolist(), new.tolist(), strict=True))}
            out[w] = np.array([known[k] for k in zip(seen.tolist(), new.tolist(), strict=True)])
        return out

    def tail(self, problem: str, x1: np.ndarray, x0: np.ndarray, n1: np.ndarray, n0: np.ndarray, window: int) -> np.ndarray:
        """How likely the recent days are if nothing changed."""
        if problem in FEWER:
            tail = fewer_tail(x1, x0, n1, n0)
            return both(tail, self._indicators[window]) if problem == "market-turns-cold" else tail
        return (more_tail if problem == "unit-under-load" else share_tail)(x1, x0, n1, n0)

    @cached_property
    def _looks(self) -> np.ndarray:
        """How many windows each day can look back over, with a day left before them."""
        return (np.array(WINDOWS)[:, None] < self.days).sum(axis=0)

    def readings(self, problem: str, events: np.ndarray, chances: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """For each row and day, the specified reading, and the window that gave it.

        A shock reads failed tasks among the tasks of the work it strikes, a load reads projects opened, a problem of the
        whole company what `_company` says; a cold market also reads the published indicator. The last 15, 45, 90 and 180
        days are each set against all the days before them, and the reading pays for the looks."""
        tails = np.stack([np.where(self.days > w, self.tail(problem, *self.split(events, w), *self.split(chances, w), w), 2.0) for w in WINDOWS])
        return np.where(self._looks > 0, standard(np.minimum(tails.min(axis=0), 1.0), np.maximum(self._looks, 1)), 0.0), np.array(WINDOWS)[tails.argmin(axis=0)]

    def alone(self, problem: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Each place's own reading and window by day, and whether the place exists that day."""
        def make() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            _, born, events, chances = self.counts(problem)
            there = born[:, None] < self.days
            z, w = self.readings(problem, events, chances) if len(born) else (np.zeros((0, len(self.days))),) * 2
            return np.where(there, z, NOTHING), w, there
        return self._once(("alone", problem), make)

    def named(self, problem: str, rows: np.ndarray) -> np.ndarray:
        """Places, one row each, as teams by day."""
        teams, *_ = self.counts(problem)
        out = np.zeros((len(self.days), self.size), dtype=bool)
        if teams != [-1]:
            out[:, teams] = rows.T
        return out

    def strongest(self, problem: str) -> Best:
        """The place that stands out most on its own. Its reading does not pay for the others."""
        z, w, there = self.alone(problem)
        if not len(z):
            return self._none
        top, at = z.argmax(axis=0), np.arange(len(self.days))
        return Best(z[top, at], self.days - w[top, at], self.named(problem, np.arange(len(z))[:, None] == top))

    @property
    def _none(self) -> Best:
        return Best(np.full(len(self.days), NOTHING), self.days.copy(), np.zeros((len(self.days), self.size), dtype=bool))

    def together(self, problem: str) -> Best:
        """Every place that could show the problem, taken as one."""
        def make() -> Best:
            _, _, events, chances = self.counts(problem)
            _, _, there = self.alone(problem)
            if not len(events):
                return self._none
            [z], [w] = self.readings(problem, events.sum(axis=0, keepdims=True), chances.sum(axis=0, keepdims=True))
            some = there.any(axis=0)
            return Best(np.where(some, z, NOTHING), self.days - w, self.named(problem, there))
        return self._once(("together", problem), make)

    def of(self, problem: str, teams_by_day: Sequence[Collection[int]]) -> Best:
        """The reading of a named group of teams, which may change from day to day. For a problem of the whole company the
        group is the company."""
        teams, born, events, chances = self.counts(problem)
        if teams == [-1]:
            return self.together(problem)
        there = born[:, None] < self.days
        rows = np.array([[t in group for group in teams_by_day] for t in teams], dtype=bool).reshape(len(teams), len(self.days)) & there
        z, since = np.full(len(self.days), 0.0), self.days - WINDOWS[0]
        for group in np.unique(rows.T, axis=0) if len(teams) else ():
            on = (rows.T == group).all(axis=1)
            if group.any():
                [reading], [w] = self.readings(problem, events[group].sum(axis=0, keepdims=True), chances[group].sum(axis=0, keepdims=True))
                z[on], since[on] = reading[on], (self.days - w)[on]
            else:
                z[on] = NOTHING
        return Best(z, since, self.named(problem, rows))

    def scan(self, problem: str) -> Best:
        """The group of teams whose recent days stand out most. Teams are ordered by how far each moved and every leading
        group is tried; a group of *k* among *n* pays for all the groups of *k* there are, and for the windows."""
        def make() -> Best:
            teams, _, events, chances = self.counts(problem)
            if teams == [-1]:
                return self.together(problem)
            if not len(events):
                return self._none
            _, _, there = self.alone(problem)
            size = np.arange(1, len(teams) + 1)[:, None]
            n = there.sum(axis=0)
            with np.errstate(invalid="ignore"):
                groups = np.where(size <= n, gammaln(n + 1) - gammaln(size + 1) - gammaln(np.maximum(n - size, 0) + 1), 0.0)
            best = self._none
            for w in WINDOWS:
                (x1, x0), (n1, n0) = self.split(events, w), self.split(chances, w)
                moved = np.where(there, (x1 + 0.5) / (n1 + 1) / ((x0 + 0.5) / (n0 + 1)), -1.0)
                order = np.argsort(-moved, axis=0, kind="stable")
                x1, x0, n1, n0 = (np.cumsum(np.take_along_axis(a, order, axis=0), axis=0) for a in (x1, x0, n1, n0))
                tails = np.where(size <= n, self.tail(problem, x1, x0, n1, n0, w), 1.0)
                z = np.where((size <= n) & (self.days > w), standard(tails, np.exp(groups) * np.maximum(self._looks, 1)), NOTHING)
                k = z.argmax(axis=0)
                top, better = z[k, np.arange(len(self.days))], z.max(axis=0) > best.reading
                rank = np.empty_like(order)
                np.put_along_axis(rank, order, np.arange(len(teams))[:, None], axis=0)
                best = Best(np.where(better, top, best.reading), np.where(better, self.days - w, best.since),
                            np.where(better[:, None], self.named(problem, (rank <= k) & there), best.teams))
            return best
        return self._once(("scan", problem), make)

    def cusum(self, problem: str) -> tuple[np.ndarray, np.ndarray]:
        """For each place and day, the most evidence so far that its events doubled on some day, or halved where the problem
        means fewer of them, and that day.

        Log-likelihood ratios are summed from the last day the sum was zero. The usual rate is the company's, over
        the first 90 days that had any chance of one. A load has no such sum, nor has a cold market: nothing in it would
        tell it from sales that stop closing."""
        teams, _, events, chances = self.counts(problem)
        if problem in ("unit-under-load", "market-turns-cold") or not len(events):
            return np.zeros((len(teams), len(self.days))), np.zeros((len(teams), len(self.days)), dtype=int)
        early = np.flatnonzero(chances.sum(axis=0) > 0)[:BASELINE_DAYS]
        learned = early[-1] + 1 if len(early) == BASELINE_DAYS else self.record.days
        usual = (events[:, early].sum() + 0.5) / (chances[:, early].sum() + 1)
        if problem in FEWER:
            step = usual * chances / 2 - events * np.log(2)
        else:
            usual = min(usual, 0.45)
            step = events * np.log(2) + (chances - events) * np.log((1 - 2 * usual) / (1 - usual))
        step[:, :learned] = 0          # nothing is summed until the usual rate is known
        so_far = np.concatenate([np.zeros((len(events), 1)), np.cumsum(step, axis=1)], axis=1)
        lowest, at = np.minimum.accumulate(so_far, axis=1), np.arange(so_far.shape[1])
        height = np.maximum.accumulate(so_far - lowest, axis=1)
        risen = np.concatenate([np.zeros((len(events), 1), bool), height[:, 1:] > height[:, :-1]], axis=1)
        top = np.maximum.accumulate(np.where(risen, at, 0), axis=1)                          # when the sum was highest
        since = np.maximum.accumulate(np.where(so_far == lowest, at, 0), axis=1)             # and from which day it had grown
        return height[:, self.days], np.take_along_axis(since, top, axis=1)[:, self.days]

    def indicator(self) -> np.ndarray:
        """The published market indicator alone, as a reading that pays for its windows."""
        return standard(np.min([self._indicators[w] for w in WINDOWS], axis=0), len(WINDOWS))
