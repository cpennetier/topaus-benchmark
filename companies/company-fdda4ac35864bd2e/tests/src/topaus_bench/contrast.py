"""A language model against a program at the model's rate of false alarms, company by company: the scorer's `primary` with the counts behind it
and the interval wide enough for the three models of a run."""
from __future__ import annotations

from collections.abc import Sequence
from functools import cache

import numpy as np

from topaus_bench import scoring


def contrast(mine: tuple, other: tuple, levels: Sequence[float], own: float, second: bool, draws: int) -> dict | None:
    """A language model by the alarms it declares, against a program: at the level that fits the model's rate, and at the program's own.

    Hits are counted as said, and once more under the rule that a program is charged for ringing on the twin. The interval is the scorer's
    calculation, with as many resamples as are asked for: struck companies and quiet ones are drawn again, and the level matched anew. `joint` is the
    one that holds for the three models of a run at once. None where there is nothing to compare."""
    planted, quiet = mine[0], [q for q in mine[1] if q.kind == "twin"]
    theirs, calm = {p.family: p for p in other[0]}, {q.cluster: q for q in other[1] if q.kind == "twin"}
    both = [p for p in planted if (second or scoring.counted(p)) and p.family in theirs]
    if not both or not quiet or not levels:
        return None
    said, charged = ("by_end_as_said", "by_end") if second else ("timely_as_said", "timely")
    rang = np.array([scoring.first_alarm(q.said, None) is not None for q in quiet])
    level = scoring.level_for(float(rang.mean()), levels)

    @cache
    def judged(at: float) -> list[scoring.Outcome]:
        return [scoring.judge(theirs[p.family], at) for p in both]

    @cache
    def hits(at: float) -> np.ndarray:
        return np.array([float(getattr(o, said)) for o in judged(at)])
    own_hits = np.array([float(getattr(scoring.judge(p, None), said)) for p in both])
    rng, clusters, again = np.random.default_rng(0), np.unique([p.cluster for p in both], return_inverse=True)[1], []
    size = clusters.max() + 1
    for _ in range(draws):
        weight = rng.multinomial(size, np.full(size, 1 / size))[clusters]
        again.append(float(np.average(own_hits - hits(scoring.level_for(rang[rng.integers(0, len(rang), len(rang))].mean(), levels)), weights=weight)))
    interval = lambda miss: dict(zip(("low", "high"), map(float, np.quantile(again, [miss / 2, 1 - miss / 2])), strict=True))  # noqa: E731
    early = lambda cases, at: sum((day := scoring.first_alarm(c.said, at)) is not None and day <= c.times.start for c in cases)  # noqa: E731
    pairs_ = [(bool(r), scoring.first_alarm(calm[q.cluster].said, level) is not None) for q, r in zip(quiet, rang, strict=True) if q.cluster in calm]
    count_ = lambda at, field: sum(getattr(o, field) for o in judged(at))  # noqa: E731
    return {"families": len(both), "value": float((own_hits - hits(level)).mean()), "draws": draws, "interval": interval(0.05), "joint": interval(0.05 / 3), "level": level,
            "model": int(own_hits.sum()), "own": count_(own, said), "own_charged": count_(own, charged), "matched": count_(level, said), "matched_charged": count_(level, charged),
            "model_only": int(((own_hits == 1) & (hits(level) == 0)).sum()), "program_only": int(((own_hits == 0) & (hits(level) == 1)).sum()),
            "early": {"model": early(planted, None), "matched": early([theirs[p.family] for p in planted if p.family in theirs], level), "of": len(planted)},
            "quiet": {"model_only": sum(a and not b for a, b in pairs_), "program_only": sum(b and not a for a, b in pairs_), "of": len(pairs_)}}
