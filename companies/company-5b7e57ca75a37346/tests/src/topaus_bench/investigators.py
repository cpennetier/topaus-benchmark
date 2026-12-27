"""Investigators that are programs: the floors, a detector and the reference reader.

Each answers every day from the record of that day (`signals.Watch`). A program's level is a rank between 0 and 1; the
alarm level is chosen on development families."""
from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

from topaus_bench import changes
from topaus_bench.answers import Answers, rank, simple
from topaus_bench.scoring import Stay
from topaus_bench.signals import NOTHING, Best, Watch, standard


@dataclass(frozen=True)
class Planted:
    """What was planted and where, for the reference reader alone."""

    problem: str
    teams: tuple[Stay, ...]

    def on(self, day: int) -> list[int]:
        return [s.team for s in self.teams if s.on(day)]


def _most_unusual(watch: Watch, found: Mapping[str, Best]) -> Answers:
    """Each day's largest reading, over the problems; the later name on a tie."""
    names = tuple(sorted(found))
    z = np.array([found[n].reading for n in names])
    what, at = len(names) - 1 - z[::-1].argmax(axis=0), np.arange(len(watch.days))
    top = z[what, at]
    pick = lambda field: np.array([getattr(found[n], field) for n in names])[what, at]  # noqa: E731
    return Answers(watch.days, np.where(top > NOTHING, rank(top), 0.0), np.zeros(len(at), bool), np.where(top > NOTHING, what, -1), names,
                   pick("teams"), np.maximum(pick("since"), 0), np.ones(len(at), bool))


def _paying(best: Best, looks: np.ndarray | int) -> Best:
    """A reading that pays for so many places looked at."""
    return Best(np.where(best.reading > NOTHING, standard(norm.sf(best.reading), looks), NOTHING), best.since, best.teams)


def detector(watch: Watch, problems: Sequence[str]) -> Answers:
    """Reads each team's work against its own past, for each problem it could show, and names the most unusual.
    A problem of the whole company is one more thing to look at.

    Its reading pays for every team and problem it looked at, so a large company is not alarmed for its size."""
    looks = np.maximum(sum(watch.alone(p)[2].sum(axis=0) for p in problems), 1)
    return _most_unusual(watch, {p: _paying(watch.strongest(p), looks) for p in problems})


def company(watch: Watch, problems: Sequence[str]) -> Answers:
    """The same reading over every team that could show the problem, taken together."""
    return _most_unusual(watch, {p: _paying(watch.together(p), len(problems)) for p in problems})


def scan(watch: Watch, problems: Sequence[str]) -> Answers:
    """The same reading over the group of teams that stands out most, of any size."""
    return _most_unusual(watch, {p: _paying(watch.scan(p), len(problems)) for p in problems})


def cusum(watch: Watch, problems: Sequence[str]) -> Answers:
    """A cumulative sum per team: the evidence that its failures doubled on some day, against its first 90 days. For a
    problem of the whole company, the same sum over what that problem moves."""
    found = {}
    for p in problems:
        height, since = watch.cusum(p)
        if not len(height):
            found[p] = watch.strongest(p)
            continue
        there = watch.alone(p)[2]
        z = np.where(there, height - np.log(np.maximum(there.sum(axis=0), 1) * len(problems)), NOTHING)
        top, at = z.argmax(axis=0), np.arange(len(watch.days))
        found[p] = Best(z[top, at], since[top, at], watch.named(p, np.arange(len(z))[:, None] == top))
    return _most_unusual(watch, found)


def reference(watch: Watch, planted: Planted) -> Answers:
    """Knows the problem and the unit, and reads the one specified statistic.

    It reads the unit's teams that do the struck kind of work. The unit is the planted company's: its twin may
    lack a team that a later split gave it."""
    return _most_unusual(watch, {planted.problem: watch.of(planted.problem, [planted.on(int(d) - 1) for d in watch.days])})


READING: dict[str, Callable[[Watch, Sequence[str]], Answers]] = {
    "team-detector": detector, "company-test": company, "group-scan": scan, "team-cusum": cusum,
    "betting-test": changes.betting, "change-posterior": changes.posterior}
DECLARES = ("betting-test", "change-posterior")        # the programs that also raise alarms by a rule of their own, with no level chosen


# ── Those that read no record ──


def floor(name: str, episode: str, days: Sequence[int], problems: Sequence[str]) -> Answers:
    """`never` and `always`; `prior-only`, to which a change grows likelier as time passes; and `lottery`, a fresh ticket every
    day, so that at the budget it rings in a tenth of the companies, on a random day."""
    if name == "never":
        return simple(days, problems, 0.0, -1)
    if name == "always":
        return simple(days, problems, 1.0, 0, alarm=True)
    if name == "prior-only":
        return simple(days, problems, np.minimum(np.asarray(days) / 1440, 1.0), 0)
    drawn = [hashlib.sha256(f"{episode}/{day}".encode()).digest() for day in days]
    return simple(days, problems, np.array([int.from_bytes(d[:8], "big") / 2**64 for d in drawn]), np.array([d[8] % len(problems) for d in drawn]))


FLOORS = ("never", "always", "prior-only", "lottery")
REFERENCE = "reference-reader"
PROGRAMS = (*FLOORS, *READING, REFERENCE)
