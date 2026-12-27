"""Two programs from the theory of sequential change detection, which look every day and pay for it once.

Both weigh one family of stories against "nothing changed": from some day on, in some of the places, events come so many times
as often as before (or as rarely, where a problem means fewer). The usual rate of each place is unknown to both. Every day a change may
start, every size in `FACTORS` and every group of places is weighed at once, and none is picked, so nothing is paid for picking.

- `posterior` is Bayes' rule (Shiryaev 1963; Adams and MacKay 2007, for one change): the chance that nothing has begun and that each problem has.
- `betting` is a test by betting (an e-process; Shafer 2021, Ramdas and others 2023). Its capital is the average over the stories of their likelihood,
  over the likelihood of the *best fitting* unchanged rate (universal inference: Wasserman, Ramdas and Balakrishnan 2020). If a
  company's counts are Poisson or binomial at a steady rate per chance, independent given the past, then whatever that rate
  is, the capital reaches 1/a on *any* day with a chance of at most *a* (Ville's inequality). No calibration is needed for that.

The groups of places are weighed as Xie and Siegmund (2013) do: each place is struck with a chance *q* of its own, which makes
the sum over every group a product over places. Nothing here is learned from any company."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

import numpy as np
from scipy.special import gammaln, logsumexp

from topaus_bench.answers import Answers, rank
from topaus_bench.env import NONE
from topaus_bench.graded import STRUCK
from topaus_bench.signals import BASELINE_DAYS, FEWER, NOTHING, Watch

STEP = 5                                        # days between two starts that are weighed
WATCHED = 720 - BASELINE_DAYS                   # days on which a change may start, each as likely
FACTORS = (1.3, 1.8, 2.5, 3.5, 5.0, 8.0)        # how many times as many events, or as few, each as likely
SHARES = (0.1, 0.4, 1.0)                        # the chance that a place is struck, given a change, each as likely; 1 is every place
UNSEEN = 0.5                                    # events put in the place of none, in a place that had none in its first 90 days
INDICATOR_ERROR = 0.15                          # the published market figure's error, in logarithms, as the design states it
BUDGET = 0.1                                    # the false alarms a program that declares its own alarms allows itself


@dataclass(frozen=True)
class Stories:
    """The changes that are weighed: the days on which one may start, how many times as many events it brings, and for how many days."""

    starts: tuple[int, ...]
    among: int                                  # days that the starts stand for, `STEP` each, each as likely
    factors: tuple[float, ...] = FACTORS
    lasts: int | None = None                    # None: once begun it stays


ANY = Stories(tuple(range(BASELINE_DAYS, BASELINE_DAYS + WATCHED, STEP)), WATCHED)
# What the language models are told and the registered programs do not use: a change begins between day 120 and day 450, is at least one and
# a half times worse, and lasts about half a year. Specified in PROTOCOL.md, section 10, before it was run.
TOLD = Stories(tuple(range(120, 451, STEP)), STEP * len(range(120, 451, STEP)), (1.5, *FACTORS[1:]), 180)


@dataclass(frozen=True)
class Weighed:
    """For each day, the logarithm of the evidence for a problem against nothing, and its likeliest story."""

    evidence: np.ndarray
    since: np.ndarray
    teams: np.ndarray


class _Counts:
    """What a problem moves, summed up to each day, with each place's own first guess of its usual rate.

    A place's first days, up to its first event or for 90 days at most, are not evidence. They give the guess: a Gamma law with as many
    events over as many chances. That moment depends on nothing later, so what follows is a fair bet. With a `guess` made elsewhere, the events
    and the chances of such a law, every day of a place is evidence."""

    def __init__(self, watch: Watch, problem: str, guess: tuple[float, float] | None = None) -> None:
        self.teams, self.born, events, chances = watch.counts(problem)
        n, length = events.shape
        so_far = lambda v: np.concatenate([np.zeros((n, 1)), np.cumsum(v, axis=1)], axis=1)  # noqa: E731
        self.events, self.chances = so_far(events), so_far(chances)
        if guess is not None:
            self.guessed, self.usable = np.zeros(n, dtype=int), np.ones(n, dtype=bool)
            self.events, self.chances = self.events + guess[0], self.chances + guess[1]
            self.prior = self.events[:, 0], self.chances[:, 0]
            return
        happened = events > 0
        first = np.where(happened.any(axis=1), happened.argmax(axis=1), length)
        self.guessed = np.minimum(np.minimum(first, self.born + BASELINE_DAYS - 1) + 1, length)     # days read before the first bet
        at = np.arange(n), self.guessed
        self.events += np.where(self.events[at] > 0, 0.0, UNSEEN)[:, None]
        self.prior = self.events[at], self.chances[at]
        self.usable = self.prior[1] > 0

    def against_best(self, days: np.ndarray) -> np.ndarray:
        """For each place and day, the logarithm of the unchanged story's likelihood over that of the best unchanged rate: at most 0."""
        (a, b), x, c = (v[:, None] for v in self.prior), self.events[:, days], self.chances[:, days]
        new, more = x - a, c - b
        with np.errstate(divide="ignore", invalid="ignore"):
            mean = a * np.log(b) - gammaln(a) + gammaln(x) - x * np.log(c)
            best = np.where(new > 0, new * np.log(new / more) - new, 0.0)
            out = np.where(new >= 0, mean - best, 0.0)
        return np.where(self.usable[:, None] & (days > self.guessed[:, None]), np.minimum(out, 0.0), 0.0)

    def changed(self, start: int, days: np.ndarray, times: np.ndarray, lasts: int | None = None) -> np.ndarray:
        """For each place, factor and day, the logarithm of how much likelier the events are if their rate was multiplied from a day on, for so
        many days or for good."""
        x0, x, c0, c = self.events[:, [start]], self.events[:, days], self.chances[:, [start]], self.chances[:, days]
        with np.errstate(divide="ignore", invalid="ignore"):
            if lasts is None:
                out = (x - x0)[:, None] * np.log(times)[:, None] - x[:, None] * np.log((c0[:, None] + times[:, None] * (c - c0)[:, None]) / c[:, None])
            else:
                until = np.minimum(days, start + lasts)
                new, more = self.events[:, until] - x0, self.chances[:, until] - c0
                out = new[:, None] * np.log(times)[:, None] - x[:, None] * np.log((c[:, None] + (times[:, None] - 1) * more[:, None]) / c[:, None])
        out[~(self.usable & (self.guessed <= start))] = 0.0
        return out


def _indicator(watch: Watch, start: int, days: np.ndarray, times: np.ndarray, lasts: int | None = None) -> np.ndarray:
    """For each factor and day, how much likelier the published market figures are if the market shrank by it from a day on, for so many days or for good. The usual
    level is unknown and drops out: only differences between figures count."""
    said, values = watch.figures
    figures = lambda upto: np.searchsorted(said, upto)  # noqa: E731
    total = np.concatenate([[0.0], np.cumsum(values)])
    n, old = figures(days), int(figures(start))
    until = n if lasts is None else np.minimum(n, int(figures(start + lasts)))
    new = np.maximum(until - old, 0)
    rise = total[np.maximum(until, old)] - total[old] - new * np.divide(total[n], n, out=np.zeros(len(days)), where=n > 0)
    weight = np.divide((n - new) * new, n, out=np.zeros(len(days)), where=n > 0)
    drop = np.log(times)[:, None]
    return (drop * rise - drop**2 / 2 * weight) / INDICATOR_ERROR**2


def weigh(watch: Watch, problem: str, betting: bool, stories: Stories = ANY, counted: Callable[[Watch, str], _Counts] = _Counts) -> Weighed | None:
    """The evidence for a problem on each day: against the average unchanged rate, or for a bet against the best one. None when it has no place to show."""
    counts, days = counted(watch, problem), watch.days
    if not len(counts.teams):
        return None
    times = np.array([1 / f if problem in FEWER else f for f in stories.factors])
    offset = counts.against_best(days) if betting else np.zeros((len(counts.teams), len(days)))
    alive = counts.born[:, None] < days
    places = alive.sum(axis=0)
    total, top = np.full(len(days), NOTHING), np.full(len(days), NOTHING)
    since, struck = days.copy(), np.zeros((len(counts.teams), len(days)), dtype=bool)
    each = np.log(STEP / stories.among / len(times) / len(SHARES))
    needed = np.array([np.log((1 - q) / q) if q < 1 else NOTHING for q in SHARES])         # the evidence that makes a place likelier struck than not
    for start in (s for s in stories.starts if s < days.max(initial=0)):
        i = int(np.searchsorted(days, start, side="right"))
        seen = days[i:]
        place = counts.changed(start, seen, times, stories.lasts) + offset[:, None, i:]
        if problem == "market-turns-cold":
            place = place + _indicator(watch, start, seen, times, stories.lasts)
        found = np.stack([_groups(place, q, None if betting else places[i:]) for q in SHARES])
        total[i:] = np.logaddexp(total[i:], logsumexp(found, axis=(0, 1)) + each)
        flat = found.reshape(-1, len(seen))
        best = flat.argmax(axis=0)
        at = np.arange(len(seen))
        better = flat[best, at] > top[i:]
        q, k = np.divmod(best, len(times))
        inside = place[:, k, at] >= needed[q]
        inside |= place[:, k, at] == place[:, k, at].max(axis=0)
        top[i:], since[i:] = np.where(better, flat[best, at], top[i:]), np.where(better, start, since[i:])
        struck[:, i:] = np.where(better, inside, struck[:, i:])
    return Weighed(np.where(places > 0, total, NOTHING), since, watch.named(problem, struck & alive))


def _groups(place: np.ndarray, q: float, places: np.ndarray | None) -> np.ndarray:
    """The average over every group of places, each in it with chance `q`, of the product of its places' evidence.

    With `places`, how many there are each day, the group of nobody is left out: a change strikes somewhere. A bet keeps it,
    since places are born while it runs and its stakes must be set before they are."""
    if q == 1:
        return place.sum(axis=0)
    out = np.logaddexp(np.log(1 - q), np.log(q) + place).sum(axis=0)
    if places is None:
        return out
    nobody = np.maximum(places, 1) * np.log(1 - q)
    return out + np.log(np.maximum(-np.expm1(np.minimum(nobody - out, 0.0)), 1e-300)) - np.log(-np.expm1(nobody))


def _said(watch: Watch, names: tuple[str, ...], found: Sequence[Weighed | None], level: np.ndarray, alarm: np.ndarray) -> Answers:
    """The story of the likeliest problem each day, at a level."""
    n, some = len(watch.days), np.array([np.full(len(watch.days), NOTHING) if w is None else w.evidence for w in found])
    what, at = some.argmax(axis=0), np.arange(n)
    told = some[what, at] > NOTHING
    since = np.array([watch.days if w is None else w.since for w in found])[what, at]
    teams = np.array([np.zeros((n, watch.size), bool) if w is None else w.teams for w in found])[what, at]
    return Answers(watch.days, np.where(told, rank(level), 0.0), alarm & told, np.where(told, what, -1), names, teams & told[:, None], since, np.ones(n, bool))


def betting(watch: Watch, problems: Sequence[str]) -> Answers:
    """Bets against "nothing changed", a like stake on each problem, and declares an alarm when the capital has grown tenfold."""
    names = tuple(sorted(problems))
    found = [weigh(watch, p, betting=True) for p in names]
    capital = logsumexp([np.full(len(watch.days), NOTHING) if w is None else w.evidence for w in found], axis=0) - np.log(len(names))
    return _said(watch, names, found, capital, capital >= -np.log(BUDGET))


def posterior(watch: Watch, problems: Sequence[str], stories: Stories = ANY, counted: Callable[[Watch, str], _Counts] = _Counts) -> Answers:
    """The chance of each answer by Bayes' rule. Before any record: that about half the companies change, by any of these problems, as every
    investigator is told; and on any day of the watch, for good, which is this program's own guess. The language models are told more (`TOLD`). It declares an alarm when nothing has a chance of a tenth or less."""
    names = tuple(sorted(problems))
    found = [weigh(watch, p, betting=False, stories=stories, counted=counted) for p in names]
    begun = np.array([sum(s < d for s in stories.starts) for d in watch.days]) * STEP / stories.among
    with np.errstate(divide="ignore"):
        weights = np.array([np.log1p(-STRUCK * begun), *(np.log(STRUCK / len(names)) + (np.log(begun) if w is None else np.where(w.evidence > NOTHING, w.evidence, np.log(begun))) for w in found)])
    log = weights - logsumexp(weights, axis=0)
    chances = np.exp(log).T
    chances /= chances.sum(axis=1, keepdims=True)
    said = _said(watch, names, found, logsumexp(log[1:], axis=0) - log[0], chances[:, 0] <= BUDGET)
    return replace(said, chances=chances, columns=(NONE, *names))


def informed(watch: Watch, problems: Sequence[str]) -> Answers:
    """`posterior` with what the language models are told of a change: its window, its least strength and its length.
    Exploratory: built after the first sealed run was read, and in no registered comparison."""
    return posterior(watch, problems, TOLD)
