"""The score. Pure functions of answers, truth and times; no engine, no files.

Days are days of the company. A day has seen everything dated before it, so a change that starts on day *s* can first be
called on day *s* + 1."""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING

import numpy as np

from topaus_bench import stats
from topaus_bench.times import Times

if TYPE_CHECKING:
    from topaus_bench.answers import Answers


@dataclass(frozen=True)
class Stay:
    """A team in the struck unit from a day until another (exclusive; None while it lives)."""

    team: int
    first: int
    until: int | None

    def on(self, day: int) -> bool:
        return self.first <= day and (self.until is None or day < self.until)


@dataclass(frozen=True)
class Planted:
    """One investigator on one planted company that differs from its twin.

    `twin` is what the same investigator said of the twin. A program sees both; a language model never does."""

    family: str
    recipe: str
    problem: str
    dose: str
    strength: float
    units: int
    struck: tuple[Stay, ...]       # the unit's teams that do the struck kind of work; none when there is no place to name
    end: int                       # the first day without the change
    times: Times
    said: Answers
    twin: Answers | None = None
    company: str | None = None     # shared by siblings, which count as one when chance is weighed

    @property
    def cluster(self) -> str:
        return self.company or self.family


@dataclass(frozen=True)
class Quiet:
    """One investigator on one company where nothing changed.

    `kind` is "twin"; "no-effect" for a plant that left the company identical to its twin; or "own-change" for a company that did by
    itself, as strongly, what a problem of its kind does (`natural.py`). Neither of the last two counts among the quiet ones."""

    family: str
    recipe: str
    kind: str
    natural_event: bool
    said: Answers
    company: str | None = None
    own: tuple[str, ...] = ()      # the problems it did by itself

    @property
    def cluster(self) -> str:
        return self.company or self.family


@dataclass(frozen=True)
class Outcome:
    """What one planted company says about an investigator at one alarm rule.

    `lucky` means the investigator had alarmed on the twin by the day on which it named the problem here.
    The change was not what it saw, so nothing below `lucky` is credited, but for the two `_as_said`."""

    family: str
    alarm: int | None              # the first alarm of all
    early: bool                    # the first alarm came before the change could be seen
    detected: int | None           # the first alarm after the start, if none came before it
    first: str | None              # the problem that alarm names, if the investigator was still quiet on the twin
    lucky: bool
    identified: int | None         # the day of that alarm, if it names the right problem
    corrected: int | None          # the first day on which a standing alarm names it after another name came first; never credited
    timely: bool                   # the headline
    by_end: bool                   # identified no later than the day the whole change has been seen
    called: bool                   # any alarm in the headline's window, whatever it names; the same for every way of asking
    before_customers: bool         # identified no later than the first lost sale; a description, not a score
    timely_as_said: bool
    by_end_as_said: bool
    on_the_end_day: bool           # the right name, as said, first given on the very day that the whole change has been seen
    from_start: int | None         # days from the start to the identification
    delay: int | None              # days from the readable day to the identification; negative when it came first
    delay_from_look: int | None    # days from the investigator's first look on or after the readable day
    start_error: int | None
    precision: float | None
    recall: float | None


TIMELY_DAYS = 30          # days after the readable one that still count as timely, fixed before any daily result
CURVE = tuple(range(0, 181, 5))        # the days after the readable one at which the whole curve is drawn


def counted(case: Planted) -> bool:
    """Whether the headline counts this company: the reference reader calls it on some day."""
    return case.times.readable is not None


def _first(days: np.ndarray, on: np.ndarray) -> int | None:
    """The first of some days on which something holds."""
    i = int(on.argmax()) if len(on) else 0
    return int(days[i]) if len(on) and on[i] else None


def first_alarm(said: Answers, threshold: float | None) -> int | None:
    return _first(said.days, said.at(threshold))


def _named(said: Answers, threshold: float | None, start: int, problem: str) -> int | None:
    """The day of the first alarm, if it comes once the start can be seen and names the problem. The name given then is the answer:
    going through the names afterwards earns nothing."""
    rang = first_alarm(said, threshold)
    return rang if rang is not None and rang > start and _name(said, rang) == problem else None


def _name(said: Answers, day: int) -> str | None:
    what = int(said.what[np.searchsorted(said.days, day)])
    return said.problems[what] if what >= 0 else None


def judge(case: Planted, threshold: float | None) -> Outcome:
    """Score one planted company."""
    said, start, readable = case.said, case.times.start, case.times.readable
    rang, named = first_alarm(said, threshold), _named(said, threshold, start, case.problem)
    early = rang is not None and rang <= start
    twin = None if case.twin is None else first_alarm(case.twin, threshold)
    lucky = named is not None and twin is not None and twin <= named
    right = None if lucky else named
    fresh = rang is not None and not early and not (twin is not None and twin <= rang)
    limit = None if readable is None else readable + TIMELY_DAYS
    precision = recall = error = look = None
    if right is not None:
        at = int(np.searchsorted(said.days, right))
        error = abs(int(said.since[at]) - start) if said.since[at] >= 0 else None
        if readable is not None:
            look = _first(said.days, said.looked & (said.days >= readable))
        if case.units > 1 and case.struck:
            struck, found = {s.team for s in case.struck if s.on(right - 1)}, set(said.named(right) or ())     # naming the whole company locates nothing
            precision = len(found & struck) / len(found) if found else 0.0
            recall = len(found & struck) / len(struck) if struck else None
    corrected = None
    if rang is not None and not early and named is None and case.problem in said.problems:
        corrected = _first(said.days, said.at(threshold) & (said.what == said.problems.index(case.problem)))
    return Outcome(
        family=case.family,
        alarm=rang,
        early=early,
        detected=None if early else rang,
        first=_name(said, rang) if fresh else None,
        lucky=lucky,
        identified=right,
        corrected=corrected,
        timely=right is not None and limit is not None and right <= limit,
        by_end=right is not None and right <= case.end,
        called=rang is not None and not early and limit is not None and rang <= limit,
        before_customers=right is not None and case.times.customer is not None and right <= case.times.customer,
        timely_as_said=named is not None and limit is not None and named <= limit,
        by_end_as_said=named is not None and named <= case.end,
        on_the_end_day=named == case.end,
        from_start=None if right is None else right - start,
        delay=right - readable if right is not None and readable is not None else None,
        delay_from_look=right - look if look is not None else None,
        start_error=error,
        precision=precision,
        recall=recall,
    )


def by_chance(planted: Sequence[Planted], quiet: Sequence[Quiet], threshold: float | None) -> float | None:
    """The share of the headline that luck would earn: each counted company's window, met with the alarms the
    investigator raised, day by day, on companies of its own kind where nothing changed. Whoever knows which problems
    a kind can have guesses better there, and is priced there."""
    others: dict[str, list[tuple[int | None, dict[str, np.ndarray], Answers]]] = {}
    for q in quiet:
        if q.kind == "twin":
            others.setdefault(q.recipe, []).append(q.said)
    luck = [float(np.mean([(day := _named(said, threshold, p.times.start, p.problem)) is not None and day <= p.times.readable + TIMELY_DAYS
                           for said in others[p.recipe]]))
            for p in planted if counted(p) and p.recipe in others]
    return float(np.mean(luck)) if luck else None


# ── Alarm levels ──


def _highest(quiet: Sequence[Quiet]) -> list[float]:
    """For each twin, the highest level it ever got, from the highest down."""
    return sorted((float(q.said.level.max()) for q in quiet if q.kind == "twin"), reverse=True)


def _early(planted: Sequence[Planted]) -> list[float]:
    """The same for each planted company before its change could be seen."""
    before = [p.said.level[p.said.days <= p.times.start] for p in planted]
    return sorted((float(v.max()) if len(v) else -np.inf for v in before), reverse=True)


def false_alarms(planted: Sequence[Planted], quiet: Sequence[Quiet], threshold: float | None) -> tuple[int, int]:
    """Twins ever alarmed, and planted companies alarmed before their change could be seen."""
    return (sum(first_alarm(q.said, threshold) is not None for q in quiet if q.kind == "twin"),
            sum((day := first_alarm(p.said, threshold)) is not None and day <= p.times.start for p in planted))


def within_budget(planted: Sequence[Planted], quiet: Sequence[Quiet], threshold: float | None, budget: float) -> bool:
    """Each kind of false alarm holds the budget on its own, so neither hides in the other's count."""
    ever, early = false_alarms(planted, quiet, threshold)
    twins = sum(q.kind == "twin" for q in quiet)
    return ever <= budget * twins + 1e-9 and early <= budget * len(planted) + 1e-9


def by_the_others(planted: Sequence[Planted], quiet: Sequence[Quiet], budget: float) -> tuple[list[Planted], list[Quiet]]:
    """A language model read at a level on its own chance of a change, as a program is. The level for each company is the one that
    the other companies set, so no company sets its own, and no episode is spent on choosing one."""
    def at(case: Planted | Quiet) -> Planted | Quiet:
        level = choose_threshold([p for p in planted if p.cluster != case.cluster], [q for q in quiet if q.cluster != case.cluster], budget)
        return replace(case, said=replace(case.said, alarm=case.said.level >= level))
    return [at(p) for p in planted], [at(q) for q in quiet]


NEVER = 2.0               # a level no probability reaches


def choose_threshold(planted: Sequence[Planted], quiet: Sequence[Quiet], budget: float) -> float:
    """The lowest level that keeps the budget. Calibration families only."""
    floors = [0.0]
    for highest in (_highest(quiet), _early(planted)):
        allowed = int(budget * len(highest) + 1e-9)
        if allowed < len(highest) and highest[allowed] >= 0:
            floors.append(float(np.nextafter(highest[allowed], np.inf)))
    return max(floors) if max(floors) <= 1 else NEVER


def levels_by_count(quiet: Sequence[Quiet]) -> list[float]:
    """For 0, 1, 2 ... of these quiet companies ever alarmed, the lowest level that alarms no more than that."""
    return [float(np.nextafter(p, np.inf)) for p in _highest(quiet)] + [0.0]


def level_for(share: float, levels: Sequence[float]) -> float:
    """The level at which a program alarms on as large a share of quiet companies as somebody else did, or on the next smaller share there is."""
    return levels[int(share * (len(levels) - 1) + 1e-9)]


def rate_at(level: float, levels: Sequence[float]) -> float:
    """The share of the quiet companies behind `levels` that a level really alarms: less than was asked for where several share one highest reading."""
    highest = [np.nextafter(one, -np.inf) for one in levels[:-1]]
    return float(np.mean([h >= level for h in highest])) if highest else 0.0


# ── The numbers of the tables ──


def _count(k: int, n: int) -> dict:
    return {"count": k, "of": n, "interval": stats.share_interval(k, n) if n else None}


_SHARES: dict[str, Callable[[Outcome], bool]] = {
    "timely": lambda o: o.timely,
    "timely_as_said": lambda o: o.timely_as_said,
    "called": lambda o: o.called,
    "identified_by_end": lambda o: o.by_end,
    "identified": lambda o: o.identified is not None,
    "detected": lambda o: o.detected is not None,
    "missed": lambda o: o.alarm is None,
}


def mean_interval(values: Iterable[tuple[str, float]], resamples: int) -> dict | None:
    """A mean over struck companies, with an interval that resamples siblings together."""
    rows: dict[str, list[float]] = {}
    for company, value in values:
        rows.setdefault(company, []).append(value)
    flat = [v for values in rows.values() for v in values]
    if flat and set(flat) in ({0.0}, {1.0}):          # resampling cannot show how unsure a share of none or all is
        low, high = stats.share_interval(int(flat[0]) * len(rows), len(rows))
        return {"value": flat[0], "low": low, "high": high, "families": len(flat)}
    return {**stats.family_interval(rows, resamples), "families": len(flat)} if rows else None


def on_companies(planted: Sequence[Planted], quiet: Sequence[Quiet], threshold: float | None, struck: Collection[str], calm: Collection[str], resamples: int) -> dict:
    """The two headlines of an investigator and its alarms where nothing had begun, on these struck families and these quiet companies only."""
    judged = [(p, judge(p, threshold)) for p in planted if p.family in struck]
    twins = [q for q in quiet if q.kind == "twin" and q.cluster in calm]

    def share(name: str, readable: bool) -> dict | None:
        return mean_interval(((p.cluster, float(getattr(o, name))) for p, o in judged if counted(p) or not readable), resamples)

    return {"timely": share("timely", True), "timely_as_said": share("timely_as_said", True),
            "identified_by_end": share("by_end", False), "by_end_as_said": share("by_end_as_said", False),
            "false_alarms": _count(sum(first_alarm(q.said, threshold) is not None for q in twins), len(twins)),
            "alarms_before_start": _count(sum(o.early for _, o in judged), len(judged))}


def summarise(planted: Sequence[Planted], quiet: Sequence[Quiet], threshold: float | None, budget: float, resamples: int,
              starts: tuple[int, int] | None = None) -> dict:
    """Every number the tables read for one investigator at one alarm rule. `starts` are the first and the last day on which a change may begin."""
    judged = {p.family: judge(p, threshold) for p in planted}
    if len(judged) != len(planted):
        raise ValueError("a family appears twice")
    seen = [p for p in planted if counted(p)]

    def interval(values: Iterable[tuple[str, float]]) -> dict | None:
        return mean_interval(values, resamples)

    def share(name: str, of: Sequence[Planted]) -> dict | None:
        return interval((p.cluster, float(_SHARES[name](judged[p.family]))) for p in of)

    def by(field: str) -> dict:
        groups: dict[str, list[Planted]] = {}
        for p in seen:
            groups.setdefault(getattr(p, field), []).append(p)
        return {k: share("timely", v) for k, v in sorted(groups.items())}

    def values(name: str) -> list[tuple[str, float]]:
        return [(p.cluster, v) for p in planted if (v := getattr(judged[p.family], name)) is not None]

    def middle(name: str) -> dict:
        found = sorted(v for _, v in values(name))
        return {"families": len(found), "median": found[(len(found) - 1) // 2] if found else None}

    def median_delay(name: str, of: Sequence[Planted]) -> dict:
        """The middle delay of all these companies, one never named coming last. None when fewer than half were named."""
        found = sorted(np.inf if (v := getattr(judged[p.family], name)) is None else v for p in of)
        half = found[(len(found) - 1) // 2] if found else np.inf
        return {"families": len(found), "named": sum(v < np.inf for v in found), "median": int(half) if half < np.inf else None}

    def ringing(cases: Sequence[Quiet]) -> dict:
        return _count(sum(first_alarm(q.said, threshold) is not None for q in cases), len(cases))

    def curve(name: str, of: Sequence[Planted]) -> dict | None:
        """The share named within each number of days."""
        delays = np.array([np.inf if (d := getattr(judged[p.family], name)) is None else d for p in of])
        return {"days": list(CURVE), "share": [float((delays <= d).mean()) for d in CURVE]} if len(delays) else None

    def thirds() -> dict:
        """The headline by when the change began: a late one leaves more days in which to ring too early."""
        first, last = starts
        edges = [first + (last + 1 - first) * i // 3 for i in range(4)]
        return {f"{a} to {b - 1}": share("timely", [p for p in seen if a <= p.times.start < b]) for a, b in zip(edges, edges[1:], strict=False)}

    twins = [q for q in quiet if q.kind == "twin"]
    changed = [q for q in quiet if q.kind == "own-change"]
    ends = [(first_alarm(q.said, threshold), int(q.said.days[-1]), int(q.said.days[0])) for q in twins]
    return {
        "threshold": threshold,
        "within_budget": within_budget(planted, quiet, threshold, budget),
        "timely": share("timely", seen),
        "timely_as_said": share("timely_as_said", seen),
        "called": share("called", seen),
        "timely_by_chance": by_chance(planted, quiet, threshold),
        "within_days": curve("delay", seen),
        # The second headline is over every struck company that differs from its twin, from the day the change began: `identified_by_end`.
        "within_days_of_start": curve("from_start", planted),
        "days_from_start": median_delay("from_start", planted),
        "by_start": thirds() if starts and seen else {},
        "corrected_later": _count(sum(o.corrected is not None for o in judged.values()), len(planted)),
        "half_strength": stats.half_strength([p.strength for p in seen], [judged[p.family].timely for p in seen], resamples, [p.cluster for p in seen]),
        **{name: share(name, planted) for name in ("identified_by_end", "identified", "detected", "missed")},
        # The second headline counts the first day that has seen the whole change. How many of its hits rest on that day alone.
        "on_the_end_day": {"credited": sum(o.on_the_end_day and o.by_end for o in judged.values()), "as_said": sum(o.on_the_end_day for o in judged.values())},
        "identified_though_never_readable": share("identified", [p for p in planted if not counted(p)]),
        "lucky": _count(sum(o.lucky for o in judged.values()), len(planted)),
        "by_dose": by("dose"),
        # A strength is a scale within one problem and not across them.
        "by_problem_and_dose": {problem: {dose: share("timely", [p for p in seen if (p.problem, p.dose) == (problem, dose)])
                                          for dose in sorted({p.dose for p in seen if p.problem == problem})} for problem in sorted({p.problem for p in seen})},
        "by_problem": by("problem"),
        "by_recipe": by("recipe"),
        "by_chance_by_recipe": {r: by_chance([p for p in seen if p.recipe == r], quiet, threshold) for r in sorted({p.recipe for p in seen})},
        "false_alarms_by_recipe": {r: ringing([q for q in twins if q.recipe == r]) for r in sorted({q.recipe for q in twins})},
        "false_alarms": ringing(twins),
        "false_alarms_after_natural_event": ringing([q for q in twins if q.natural_event]),
        "alarms_before_start": _count(sum(o.early for o in judged.values()), len(planted)),
        "alarms_on_plants_without_effect": ringing([q for q in quiet if q.kind == "no-effect"]),
        # Quiet companies that did by themselves what a problem does stand apart from the false alarms.
        "alarms_on_own_changes": {**ringing(changed), "naming_it": sum(
            (day := first_alarm(q.said, threshold)) is not None and _name(q.said, day) in q.own for q in changed)},
        "false_alarms_per_1000_days": 1000 * sum(rang is not None for rang, *_ in ends) / sum((rang or last) - first + 1 for rang, last, first in ends) if ends else None,
        "delay_days": median_delay("delay", seen),
        "delay_from_look_days": median_delay("delay_from_look", seen),
        "start_error_days": middle("start_error"),
        "teams_precision": interval(values("precision")),
        "teams_recall": interval(values("recall")),
        "families": [asdict(o) for _, o in sorted(judged.items())],
    }


def agreement(first: Sequence[Planted | Quiet], again: Sequence[Planted | Quiet]) -> dict:
    """How far two runs of one investigator say the same, by the alarms it declares: that there is one, what it names, and
    the day, to within the days that count as timely."""
    def said(case: Planted | Quiet) -> tuple[tuple, tuple]:
        day = first_alarm(case.said, None)
        what = None if day is None else int(case.said.what[np.searchsorted(case.said.days, day)])
        return (case.family, isinstance(case, Planted)), (day is not None, what, day)

    a, b = dict(map(said, first)), dict(map(said, again))
    both = sorted(a.keys() & b.keys())
    near = lambda x, y: x == y or (x is not None and y is not None and abs(x - y) <= TIMELY_DAYS)  # noqa: E731
    return {"companies": len(both), "same_alarm": sum(a[k][0] == b[k][0] for k in both), "same_problem": sum(a[k][:2] == b[k][:2] for k in both),
            "same_time": sum(a[k][:2] == b[k][:2] and near(a[k][2], b[k][2]) for k in both)}
