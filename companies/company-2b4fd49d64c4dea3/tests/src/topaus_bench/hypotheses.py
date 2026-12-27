"""The two hypotheses, from the same families as the main table.

H1, weak signals and size (exploratory): at equal strength of the same problem, an investigator is timely less often
as the company grows and as the struck unit is a smaller part of it.
H2, resilience: how deep work delivered falls away from the twin, and when it comes back."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from topaus_bench import stats
from topaus_bench.times import Distance

RECOVERED_GAP = 0.02
RECOVERED_DAYS = 30


@dataclass(frozen=True)
class Resilience:
    """One planted family. `recovered` is None when the gap never closed before the record ended."""

    depth: float
    recovered: int | None
    days_to_recover: int | None
    cut_only_when_planted: bool


def resilience(distance: Distance, end: int, events: Mapping[str, Sequence[Mapping]]) -> Resilience:
    """Depth and recovery of work delivered; `end` is the first day without the change."""
    gap = np.array(distance.gaps["work_delivered"])
    after = np.lib.stride_tricks.sliding_window_view(gap[end:], RECOVERED_DAYS).max(axis=1) if len(gap) - end >= RECOVERED_DAYS else np.array([])
    quiet = np.flatnonzero(after < RECOVERED_GAP)
    back = int(quiet[0]) if len(quiet) else None
    cuts = {side: any(e["kind"] == "cut-decided" and e["day"] >= distance.start for e in events[side]) for side in ("planted", "twin")}
    return Resilience(float(gap[distance.start:].max()), None if back is None else end + back, back, cuts["planted"] and not cuts["twin"])


def size(cases: Sequence[Mapping]) -> dict | None:
    """H1 for one investigator: a logistic regression of being timely, errors by company. One case a family of the headline.

    Every column was fixed before the start day. What a program reads after it is a result of size and strength, and
    holding it equal would take away the very effect that is asked about."""
    problems = sorted({c["problem"] for c in cases})
    columns = {
        "log people": [np.log(c["people"]) for c in cases],
        "unit share": [c["unit_people"] / c["people"] for c in cases],
        "log strength": [np.log(c["strength"]) for c in cases],
        **{p.replace("-", " "): [float(c["problem"] == p) for c in cases] for p in problems[1:]},
    }
    return stats.logistic(np.array([c["timely"] for c in cases]), {k: np.array(v) for k, v in columns.items()}, [c["company"] for c in cases])
