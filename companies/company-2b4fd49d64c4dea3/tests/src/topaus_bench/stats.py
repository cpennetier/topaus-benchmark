"""Uncertainty by family. Reworked from the analysis module of the December Gemini prototype."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from scipy.special import expit
from scipy.stats import beta, norm


def share_interval(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """The exact (Clopper-Pearson) interval of a share."""
    if n < 1 or not 0 <= k <= n:
        raise ValueError(f"invalid count {k} of {n}")
    tail = (1 - level) / 2
    low = 0.0 if k == 0 else float(beta.ppf(tail, k, n - k + 1))
    high = 1.0 if k == n else float(beta.ppf(1 - tail, k + 1, n - k))
    return low, high


def family_interval(values: Mapping[str, Sequence[float]], resamples: int, seed: int = 0,
                    level: float = 0.95) -> dict[str, float]:
    """The mean over all values, with an interval that resamples whole families."""
    if not values or any(len(v) == 0 for v in values.values()):
        raise ValueError("every family needs a value")
    order = sorted(values)
    sums = np.array([float(np.sum(values[f])) for f in order])
    counts = np.array([len(values[f]) for f in order], dtype=float)
    picks = np.random.default_rng(seed).integers(0, len(order), (resamples, len(order)))
    means = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    low, high = np.quantile(means, [(1 - level) / 2, (1 + level) / 2])
    return {"value": float(sums.sum() / counts.sum()), "low": float(low), "high": float(high), "families": len(order)}


def family_quantile(values: Mapping[str, Sequence[float]], q: float, resamples: int, seed: int = 0,
                    level: float = 0.95) -> dict[str, float]:
    """A quantile of all values (the smallest value with at least a share `q` at or below it), with an
    interval that resamples whole families."""
    if not values or any(len(v) == 0 for v in values.values()):
        raise ValueError("every family needs a value")
    order = sorted(values)
    pooled = np.concatenate([np.asarray(values[f], dtype=float) for f in order])
    owner = np.repeat(np.arange(len(order)), [len(values[f]) for f in order])
    rank = np.argsort(pooled, kind="stable")
    pooled, owner = pooled[rank], owner[rank]

    def at(times: np.ndarray) -> np.ndarray:
        """The quantile when each family counts as many times as it was picked, one row a resample."""
        so_far = np.cumsum(times[:, owner], axis=1)
        return pooled[(so_far >= q * so_far[:, -1:] - 1e-9).argmax(axis=1)]

    picks = np.random.default_rng(seed).multinomial(len(order), np.full(len(order), 1 / len(order)), resamples)
    low, high = np.quantile(at(picks), [(1 - level) / 2, (1 + level) / 2])
    return {"value": float(at(np.ones((1, len(order)), dtype=np.int64))[0]), "low": float(low), "high": float(high), "families": len(order)}


def paired_interval(a: Mapping[str, float], b: Mapping[str, float], resamples: int, seed: int = 0) -> dict[str, float]:
    """The mean difference a - b between two investigators on the same families."""
    if a.keys() != b.keys():
        raise ValueError("a paired comparison needs the same families on both sides")
    return family_interval({f: [a[f] - b[f]] for f in a}, resamples, seed)


def logistic(outcomes: np.ndarray, columns: Mapping[str, np.ndarray], clusters: Sequence[str], level: float = 0.95) -> dict | None:
    """A logistic regression with an intercept and errors that treat a cluster as one observation.

    Columns are centred and divided by their spread, so a coefficient is per standard deviation. None
    when the data decide nothing: one outcome only, too few rows, or an outcome a column separates."""
    y = np.asarray(outcomes, dtype=float)
    used = {n: np.asarray(c, dtype=float) for n, c in columns.items() if np.ptp(c) > 0}
    x = np.column_stack([np.ones(len(y)), *((c - c.mean()) / c.std() for c in used.values())])
    if len(set(y)) < 2 or len(y) <= 2 * x.shape[1] or np.linalg.matrix_rank(x) < x.shape[1]:
        return None
    b = np.zeros(x.shape[1])
    for _ in range(50):
        p = expit(x @ b)
        bread = (x * (p * (1 - p))[:, None]).T @ x
        if np.linalg.cond(bread) > 1e10:
            return None
        step = np.linalg.solve(bread, x.T @ (y - p))
        b += step
        if np.abs(step).max() < 1e-10:
            break
    else:
        return None
    names = np.unique(np.asarray(clusters), return_inverse=True)[1]
    scores = np.zeros((names.max() + 1, x.shape[1]))
    np.add.at(scores, names, x * (y - expit(x @ b))[:, None])
    inverse, groups = np.linalg.inv(bread), len(scores)
    if groups < 2:
        return None
    error = np.sqrt(np.diag(inverse @ (scores.T @ scores) @ inverse) * groups / (groups - 1))
    wide = norm.ppf((1 + level) / 2)
    return {n: {"value": float(v), "low": float(v - wide * e), "high": float(v + wide * e)}
            for n, v, e in zip(("intercept", *used), b, error, strict=True)}


def rises(strengths: Sequence[float], hits: Sequence[bool]) -> float | None:
    """How likely a rise with strength as steep as this one is if strength changes nothing: the Cochran-Armitage test, on
    the logarithm of strength, one-sided. None when every strength or every outcome is the same."""
    x, y = np.log(np.asarray(strengths, dtype=float)), np.asarray(hits, dtype=float)
    if not len(x) or np.ptp(x) == 0 or np.ptp(y) == 0:
        return None
    share = y.mean()
    return float(norm.sf(((x - x.mean()) * y).sum() / np.sqrt(share * (1 - share) * ((x - x.mean()) ** 2).sum())))


def told_apart(a: Sequence[tuple[str, float]], b: Sequence[tuple[str, float]], resamples: int, seed: int = 0, level: float = 0.95) -> dict[str, float]:
    """How often a value of `a` is above one of `b`, a tie counting one half: 1 is always, 0.5 is chance.

    Each value comes with its company. The interval resamples whole companies, and siblings go together."""
    x, y = (np.array([v for _, v in side], dtype=float) for side in (a, b))
    above = (x[:, None] > y[None, :]) + (x[:, None] == y[None, :]) / 2
    names, place = np.unique([c for c, _ in (*a, *b)], return_inverse=True)
    times = np.random.default_rng(seed).multinomial(len(names), np.full(len(names), 1 / len(names)), resamples)[:, place].astype(float)
    mine, other = times[:, :len(x)], times[:, len(x):]
    pairs = mine.sum(axis=1) * other.sum(axis=1)
    found = ((mine @ above) * other).sum(axis=1)[pairs > 0] / pairs[pairs > 0]
    low, high = np.quantile(found, [(1 - level) / 2, (1 + level) / 2])
    return {"value": float(above.mean()), "low": float(low), "high": float(high)}


def half_strength(strengths: Sequence[float], hits: Sequence[bool], resamples: int, clusters: Sequence[str] | None = None, seed: int = 0) -> dict | None:
    """The strength at which an investigator succeeds half the time: a logistic curve in the logarithm of strength, with
    an interval that resamples whole clusters.

    None when the data show no rising curve, or when it crosses one half outside the strengths tried. An end of the
    interval at the weakest or strongest strength tried means there or beyond."""
    x, y = np.log(np.asarray(strengths, dtype=float)), np.asarray(hits, dtype=float)

    def crossing(rows: np.ndarray) -> float | None:
        fit = logistic(y[rows], {"strength": x[rows]}, rows)
        if fit is None or fit.get("strength", {"value": 0})["value"] <= 0:
            return None
        return float(x[rows].mean() - x[rows].std() * fit["intercept"]["value"] / fit["strength"]["value"])

    everyone = np.arange(len(x))
    if not len(x) or (found := crossing(everyone)) is None or not x.min() <= found <= x.max():
        return None
    names = np.unique(np.asarray(clusters if clusters is not None else everyone), return_inverse=True)[1]
    of = [np.flatnonzero(names == i) for i in range(names.max() + 1)]
    picks = np.random.default_rng(seed).integers(0, len(of), (resamples, len(of)))
    again = [c for some in picks if (c := crossing(np.concatenate([of[i] for i in some]))) is not None]
    low, high = np.quantile(np.clip(again, x.min(), x.max()), [0.025, 0.975]) if again else (x.min(), x.max())
    return {"value": float(np.exp(found)), "low": float(np.exp(low)), "high": float(np.exp(high)), "families": len(x)}
