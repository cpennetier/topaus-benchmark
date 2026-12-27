"""A trained reader: a linear model over what the programs read, taught on the calibration families.

On each day it sees, for every problem of one unit, the strongest reading of one team, of the whole company and of the
group that stands out most, and the highest cumulative sum; for every problem of the whole company its reading and its
cumulative sum, or for a cold market the published indicator alone; and the day. It gives a chance to nothing and to each problem."""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.optimize import minimize
from scipy.special import log_softmax, softmax
from scipy.stats import norm

from topaus_bench.design import PROBLEMS
from topaus_bench.signals import NOTHING, Watch, standard

PENALTY = 1.0            # on the squared weights, for features of unit spread; fixed, not tuned


def features(watch: Watch, problems: Sequence[str]) -> np.ndarray:
    """What the reader sees of each day, one row a day."""
    out = []
    for problem in problems:
        height = watch.cusum(problem)[0]
        if PROBLEMS[problem].work is None:
            out += [watch.together(problem).reading, watch.indicator() if problem == "market-turns-cold" else height.max(axis=0)]
            continue
        z, _, there = watch.alone(problem)
        if not len(z):
            out += [np.full(len(watch.days), NOTHING)] * 3 + [np.zeros(len(watch.days))]
            continue
        out += [standard(norm.sf(z.max(axis=0)), np.maximum(there.sum(axis=0), 1)), watch.together(problem).reading,
                watch.scan(problem).reading, height.max(axis=0)]
    return np.column_stack([*(np.clip(v, -3.0, 10.0) for v in out), watch.days / 720])


class Linear:
    """Multinomial logistic regression with a penalty on the weights."""

    def __init__(self, x: np.ndarray, answers: Sequence[str], classes: Sequence[str], weight: np.ndarray) -> None:
        self.classes = tuple(classes)
        self._middle, spread = x.mean(axis=0), x.std(axis=0)
        self._spread = np.where(spread > 0, spread, 1.0)
        z, k = self._ready(x), len(self.classes)
        hot = np.array([[a == c for c in self.classes] for a in answers], dtype=float)

        def loss(flat: np.ndarray) -> tuple[float, np.ndarray]:
            w = flat.reshape(z.shape[1], k)
            fit = z @ w
            slope = z.T @ (weight[:, None] * (softmax(fit, axis=1) - hot))
            slope[1:] += PENALTY * w[1:]
            return -(weight[:, None] * hot * log_softmax(fit, axis=1)).sum() + PENALTY / 2 * (w[1:] ** 2).sum(), slope.ravel()

        self._weights = minimize(loss, np.zeros(z.shape[1] * k), jac=True, method="L-BFGS-B", options={"maxiter": 500}).x.reshape(z.shape[1], k)

    def _ready(self, x: np.ndarray) -> np.ndarray:
        return np.column_stack([np.ones(len(x)), (x - self._middle) / self._spread])

    def chances(self, x: np.ndarray, answers: Sequence[str]) -> np.ndarray:
        """The chance of each of some answers, one row a day: those that can occur in a kind of company, adding up to 1."""
        fit = self._ready(np.asarray(x, dtype=float)) @ self._weights
        return softmax(fit[:, [self.classes.index(a) for a in answers]], axis=1)

    def kept(self) -> dict:
        """Everything needed to read other companies the same way."""
        return {"classes": list(self.classes), "middle": self._middle.tolist(), "spread": self._spread.tolist(), "weights": self._weights.tolist()}

    @classmethod
    def of(cls, kept: dict) -> Linear:
        made = cls.__new__(cls)
        made.classes = tuple(kept["classes"])
        made._middle, made._spread, made._weights = (np.array(kept[k]) for k in ("middle", "spread", "weights"))
        return made
