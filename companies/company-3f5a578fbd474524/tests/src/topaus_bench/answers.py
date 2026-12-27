"""What an investigator says of one company, day by day.

An answer stands until the next one. A program answers every day; a language model on the days it chooses. Both become one
line a day here, so one score reads both."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from topaus_bench.env import CHANGE, NONE, Report


@dataclass(frozen=True)
class Answers:
    """One row for each day of the watch. A day *d* has seen days 0 to *d* - 1."""

    days: np.ndarray
    level: np.ndarray                    # how likely a change is, or a program's own scale; higher is likelier
    alarm: np.ndarray                    # whether an alarm stands
    what: np.ndarray                     # the problem named, as its place in `problems`; -1 for none
    problems: tuple[str, ...]            # those that can occur in this kind of company
    teams: np.ndarray                    # day by team, the teams named, under their true numbers; none is the whole company
    since: np.ndarray                    # the first day of the change as it is given; -1 when it is not
    looked: np.ndarray                   # whether the investigator looked that day
    chances: np.ndarray | None = None    # day by answer: nothing, then each problem or any change. A row of NaN gave none
    columns: tuple[str, ...] = ()        # the answers that have a chance
    packed: int | None = None            # how many teams there are, when `teams` holds one bit for each as it was read from a file

    def at(self, threshold: float | None) -> np.ndarray:
        """The days on which it alarms: as it declares, or from a level up."""
        return self.alarm if threshold is None else self.level >= threshold

    def named(self, day: int) -> tuple[int, ...] | None:
        """The teams named on a day; None for the whole company."""
        row = self.teams[np.searchsorted(self.days, day)]
        found = np.flatnonzero(row if self.packed is None else np.unpackbits(row, count=self.packed))
        return tuple(int(t) for t in found) or None

    def keep(self, path: Path) -> None:
        """Write whole or not at all."""
        path.parent.mkdir(parents=True, exist_ok=True)
        bits, size = (np.packbits(self.teams, axis=1), self.teams.shape[1]) if self.packed is None else (self.teams, self.packed)
        part = path.with_suffix(".partial.npz")
        np.savez_compressed(part, days=self.days.astype(np.int16), level=self.level.astype(np.float32), what=self.what.astype(np.int8),
                            problems=np.array(self.problems), teams=bits, size=size, since=self.since.astype(np.int16), alarm=self.alarm,
                            **({} if self.chances is None else {"chances": self.chances.astype(np.float32), "columns": np.array(self.columns)}))
        part.replace(path)

    @classmethod
    def read(cls, path: Path) -> Answers:
        """A program's, which looked every day. Most leave the alarm to a level; some declare one, and some give chances."""
        with np.load(path) as kept:
            days = kept["days"].astype(int)
            gives = "chances" in kept
            return cls(days, kept["level"].astype(float), kept["alarm"] if "alarm" in kept else np.zeros(len(days), bool), kept["what"].astype(int), tuple(kept["problems"].tolist()),
                       kept["teams"], kept["since"].astype(int), np.ones(len(days), bool),
                       kept["chances"].astype(float) if gives else None, tuple(kept["columns"].tolist()) if gives else (), packed=int(kept["size"]))


def rank(reading: np.ndarray) -> np.ndarray:
    """A reading on any scale (standard errors, or a logarithm of evidence) as a number between 0 and 1, keeping the order."""
    held = np.clip(reading, -1e9, 1e9)
    return 0.5 + 0.5 * held / (1 + np.abs(held))


def simple(days: Sequence[int], problems: Sequence[str], level: np.ndarray | float, what: np.ndarray | int, alarm: bool = False) -> Answers:
    """The answers of somebody who names no team and gives no first day."""
    n = len(days)
    return Answers(np.asarray(days, dtype=int), np.broadcast_to(np.asarray(level, dtype=float), (n,)).copy(), np.full(n, alarm),
                   np.broadcast_to(np.asarray(what, dtype=int), (n,)).copy(), tuple(problems), np.zeros((n, 0), bool), np.full(n, -1), np.ones(n, bool))


def standing(reports: Sequence[Report], days: Sequence[int], problems: Sequence[str]) -> Answers:
    """The answers of somebody who chose when to look: each stands until the next, and before the first there is none."""
    size = 1 + max((t for r in reports for t in r.teams or ()), default=-1)
    given = next((r.chances for r in reports if r.chances is not None), None)
    names = None if given is None else (NONE, *(problems if CHANGE not in given else (CHANGE,)))     # in one order, whatever order they came in
    n = len(days)
    out = replace(simple(days, problems, 0.0, -1), teams=np.zeros((n, size), bool), looked=np.zeros(n, bool),
                  chances=None if names is None else np.full((n, len(names)), np.nan), columns=names or ())
    for r in reports:
        i = int(np.searchsorted(out.days, r.visit))
        out.looked[i] = True
        out.level[i:], out.alarm[i:] = r.probability, r.alarm
        out.what[i:] = -1 if r.what is None else problems.index(r.what)
        out.since[i:] = -1 if r.start_day is None else r.start_day
        out.teams[i:] = False
        out.teams[i:, list(r.teams or ())] = True
        if names is not None and r.chances is not None:
            out.chances[i:] = [r.chances[a] for a in names]
    return out
