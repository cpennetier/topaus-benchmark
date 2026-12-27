"""The five recorded times of a planted family, each from a rule fixed before the runs.

Days count from 0. Whoever looks on day t has seen days 0 to t - 1."""
from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from topaus_bench.record import Record, differing_rows
from topaus_bench.signals import OUTCOMES, outcomes

MATERIAL_OUTCOMES = ("revenue", "people", "work_delivered")
MATERIAL_GAP = 0.05
MATERIAL_DAYS = 30
DRIFT_LEVEL = 0.95


@dataclass(frozen=True)
class Times:
    """`None` is a value: it never happened in the record. The alarm is the investigator's.

    `customer` is the first lost sale: the first day revenue is below the twin's by more than a barely changed
    company's ever is. It bounds the window in which naming the problem could still help; it is not a score."""

    start: int
    first_difference: int | None
    readable: int | None
    material: int | None
    material_outcome: str | None
    customer: int | None


@dataclass(frozen=True)
class Distance:
    """How far a company is from its twin on each day. What the times need, without the records."""

    start: int
    rows: tuple[int, ...]                      # differing permitted rows
    gaps: Mapping[str, tuple[float, ...]]      # each outcome's distance, as a share of the twin
    shortfall: tuple[float, ...]               # how much less revenue than the twin's, as a share of it

    @classmethod
    def between(cls, company: Record, twin: Record, start: int, teams: Collection[int] | None) -> Distance:
        rows = differing_rows(company, twin)
        if rows[:start].any():
            raise ValueError("the company differs from its twin before the start")
        mine, other = outcomes(company, teams), outcomes(twin, teams)
        less = np.nan_to_num(np.divide(other["revenue"] - mine["revenue"], other["revenue"],
                                       out=np.zeros(company.days), where=other["revenue"] > 0))
        return cls(start, tuple(rows.tolist()), {k: tuple(v.tolist()) for k, v in gaps(mine, other).items()}, tuple(less.tolist()))

    def so_far(self) -> np.ndarray:
        """Differing rows since the start, added up."""
        return np.cumsum(self.rows[self.start:])


@dataclass(frozen=True)
class Drift:
    """How far a barely changed company moves from its twin: 95th percentiles over the faint companies."""

    rows: tuple[float, ...]          # differing rows so far, by days since the start
    gaps: Mapping[str, float]        # the widest gap an outcome holds for 30 days
    shortfall: float                 # the largest revenue shortfall on any day

    @classmethod
    def measure(cls, faint: Sequence[Distance]) -> Drift:
        if not faint:
            raise ValueError("a drift needs faint companies")
        curves = [d.so_far() for d in faint]
        length = max(map(len, curves))
        full = np.array([np.pad(c, (0, length - len(c)), mode="edge") for c in curves])
        level = {"q": DRIFT_LEVEL, "method": "higher"}
        return cls(
            tuple(np.quantile(full, axis=0, **level).tolist()),
            {name: float(np.quantile([widest(d.gaps[name]) for d in faint], **level)) for name in OUTCOMES},
            float(np.quantile([max(d.shortfall) for d in faint], **level)),
        )


def gaps(mine: Mapping[str, np.ndarray], other: Mapping[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Each outcome's distance from the twin at each close, as a share of the twin."""
    out = {}
    for name in OUTCOMES:
        distance, base = np.abs(mine[name] - other[name]), np.abs(other[name])
        gap = np.divide(distance, base, out=np.where(distance > 0, np.inf, 0.0), where=base > 0)
        out[name] = np.where(np.isnan(distance), 0.0, gap)
    return out


def _held(gap: Sequence[float], days: int) -> np.ndarray:
    """For each day, the smallest gap over the `days` days that begin there."""
    values = np.asarray(gap, dtype=float)
    return np.lib.stride_tricks.sliding_window_view(values, days).min(axis=1) if len(values) >= days else np.array([])


def widest(gap: Sequence[float], days: int = MATERIAL_DAYS) -> float:
    """The widest gap that lasted `days` days in a row."""
    held = _held(gap, days)
    return float(held.max()) if len(held) else 0.0


def first_difference(distance: Distance, drift: Drift) -> int | None:
    """The first day the permitted rows differ from the twin's by more than a faint change makes them."""
    so_far, limit = distance.so_far(), np.array(drift.rows)
    limit = np.pad(limit, (0, max(0, len(so_far) - len(limit))), mode="edge")[: len(so_far)]
    days = np.flatnonzero(so_far > limit)
    return distance.start + int(days[0]) if len(days) else None


def material(distance: Distance, drift: Drift) -> tuple[int | None, str | None]:
    """The first day from which an outcome stays 5% or more away for 30 days, beyond a faint change."""
    found = []
    for name in MATERIAL_OUTCOMES:
        held = _held(distance.gaps[name], MATERIAL_DAYS)
        days = np.flatnonzero((held >= MATERIAL_GAP) & (held > drift.gaps[name]))
        days = days[days >= distance.start]
        if len(days):
            found.append((int(days[0]), name))
    return min(found) if found else (None, None)


def customer_consequence(distance: Distance, drift: Drift) -> int | None:
    """The first day revenue is below the twin's by more than a faint change ever takes away."""
    days = np.flatnonzero(np.array(distance.shortfall[distance.start:]) > drift.shortfall)
    return distance.start + int(days[0]) if len(days) else None


def readable(days: np.ndarray, planted: np.ndarray, twin: np.ndarray, start: int, threshold: float) -> int | None:
    """The first day after the start on which the reference reading passes its threshold, and has not on the twin.

    A twin that already passed shows that this company would have been called without the change."""
    mine, other = days[(days > start) & (planted > threshold)], days[twin > threshold]
    return None if not len(mine) or (len(other) and other[0] <= mine[0]) else int(mine[0])


def quiet_threshold(widest_readings: Sequence[float], budget: float) -> float:
    """The lowest level that at most `budget` of the no-plant companies ever pass."""
    if not widest_readings:
        raise ValueError("a threshold needs no-plant companies")
    return sorted(widest_readings, reverse=True)[int(budget * len(widest_readings) + 1e-9)]
