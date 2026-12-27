"""How good the chances are that an investigator gives: a proper score, a calibration curve, a table of confusions.

On each day the truth is one thing: nothing has begun, or one problem has. An investigator that gives chances
is scored on the ones that stand that day by the Brier score, the sum over the possible answers of the squared distance to
what is true, and by the log score. Both are best, on average, for whoever says what they believe. Giving the base rates is
how one says "I cannot tell"; it earns the base rates' score and no worse."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np

from topaus_bench import stats
from topaus_bench.design import Release
from topaus_bench.env import CHANGE, NONE
from topaus_bench.scoring import Planted, Quiet

STRUCK = 0.5             # the share of the companies shown in which something is planted
FLOOR = 0.001            # the smallest chance the log score reads, so that one wrong certainty is not infinite
BINS = 10


def base_rates(release: Release, split: str, recipe: str, days: Sequence[int]) -> np.ndarray:
    """What somebody who knows the design, and has read nothing, would say of this kind of company: one row a day, nothing
    first and then each problem."""
    span = release.last_start - release.first_start + 1
    begun = STRUCK * np.clip((np.asarray(days) - release.first_start) / span, 0.0, 1.0)
    return np.column_stack([1 - begun, *(begun * share for share in release.shares(split, recipe).values())])


def truth(case: Planted | Quiet) -> np.ndarray:
    """What has begun, as each day can know it, as a place among the answers: the day of the start has not seen it."""
    if isinstance(case, Quiet):
        return np.zeros(len(case.said.days), dtype=int)
    return np.where(case.times.start < case.said.days, 1 + case.said.problems.index(case.problem), 0)


def brier(chances: np.ndarray, true: np.ndarray) -> np.ndarray:
    return ((chances - np.eye(chances.shape[1])[true]) ** 2).sum(axis=1)


def log_loss(chances: np.ndarray, true: np.ndarray) -> np.ndarray:
    return -np.log(np.maximum(chances[np.arange(len(true)), true], FLOOR))


def narrowed(chances: np.ndarray) -> np.ndarray:
    """Chances over two answers: any problem is a change when only a change is asked for."""
    return np.column_stack([chances[:, 0], 1 - chances[:, 0]])


def _against_the_base(cases: Sequence[Planted | Quiet], release: Release, split: str, named: bool) -> dict | None:
    """Both scores over the days, a company counting as one, and how much better they are than the base rates'.

    `named` scores the chance of each problem that can occur in the company, and otherwise that of any change."""
    rows: dict[str, dict[str, list[float]]] = {}
    for case in cases:
        base, true = base_rates(release, split, case.recipe, case.said.days), truth(case)
        # A day before the first answer, or a company nobody answered on, says nothing: that is what the base rates say.
        told = case.said.chances
        if not named:
            base, true = narrowed(base), np.minimum(true, 1)
            told = None if told is None else narrowed(told)
        told = base if told is None else np.where(np.isnan(told), base, told)
        for name, loss in (("brier", brier), ("log", log_loss)):
            for key, chances in ((name, told), (f"{name}_base", base)):
                rows.setdefault(key, {}).setdefault(case.cluster, []).append(float(loss(chances, true).mean()))
    if not rows:
        return None
    out = {name: stats.family_interval(found, release.resamples) for name, found in rows.items()}
    better = {n: stats.family_interval({k: [b - m for b, m in zip(rows[f"{n}_base"][k], v, strict=True)] for k, v in rows[n].items()}, release.resamples)
              for n in ("brier", "log")}
    return {**out, **{f"{n}_better_than_base": b for n, b in better.items()}}


def calibration(cases: Sequence[Planted | Quiet]) -> list[dict]:
    """Of the days on which a change was given a chance of so much, how often one had begun. A company weighs one."""
    said, begun, weight = [], [], []
    for case in cases:
        if case.said.chances is None:
            continue
        given = ~np.isnan(case.said.chances[:, 0])
        said.append(1 - case.said.chances[given, 0])
        begun.append(truth(case)[given] > 0)
        weight.append(np.full(given.sum(), 1 / max(given.sum(), 1)))
    if not said:
        return []
    said, begun, weight = map(np.concatenate, (said, begun, weight))
    bin_ = np.minimum((said * BINS).astype(int), BINS - 1)
    return [{"from": i / BINS, "to": (i + 1) / BINS, "companies": float(w.sum()), "said": float(np.average(said[bin_ == i], weights=w)),
             "happened": float(np.average(begun[bin_ == i], weights=w))} for i in range(BINS) if len(w := weight[bin_ == i])]


def confusion(cases: Sequence[Planted | Quiet]) -> dict[str, dict[str, int]]:
    """What was true against the likeliest answer, on the first day that has seen the whole change; for a company
    where nothing changed, on the last day."""
    table: dict[str, Counter] = {}
    for case in cases:
        i = min(int(np.searchsorted(case.said.days, case.end)), len(case.said.days) - 1) if isinstance(case, Planted) else -1
        row = None if case.said.chances is None else case.said.chances[i]
        answer = "no answer" if row is None or np.isnan(row[0]) else case.said.columns[int(row.argmax())]
        table.setdefault(case.problem if isinstance(case, Planted) else NONE, Counter())[answer] += 1
    return {true: dict(sorted(found.items())) for true, found in sorted(table.items())}


def read(cases: Sequence[Planted | Quiet], release: Release, split: str) -> dict | None:
    """Every number about chances, for one investigator, over the companies shown to a language model, half of which are
    quiet, as the base rates say; None if it gives none."""
    columns = next((c.said.columns for c in cases if c.said.columns), None)
    if columns is None:
        return None
    return {
        "change": _against_the_base(cases, release, split, named=False),
        "problem": _against_the_base(cases, release, split, named=True) if CHANGE not in columns else None,
        "calibration": calibration(cases),
        "confusion": confusion(cases),
    }
