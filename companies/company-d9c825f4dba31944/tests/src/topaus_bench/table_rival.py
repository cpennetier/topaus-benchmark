"""Is the table of the longer prompt a stronger rival than the registered program? On open development companies. Exploratory: PROTOCOL.md, section 10,
asked this and fixed the reading before the run.

    python3 -m topaus_bench.table_rival --scored RESULTS --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]

It reads the evaluation half of the development companies, in all their versions, as `informed.py` did for the informed program and with its
functions. Two forms of the table stand beside the registered program:

`table-program` is the table as it is printed (`by_table.py`), by its own alarms.
`table-graded` is the same table made stricter and looser by the arithmetic that made it, so that it can be set to somebody else's rate of false alarms."""
from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from functools import cache, partial
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
from scipy.stats import binom

from topaus_bench import by_table, changes, informed
from topaus_bench.answers import Answers, simple
from topaus_bench.by_table import BEFORE, BEGINS, COUNTED, EVERY, FIRST, HALF, MARKET, SEEN, WINDOWS, WORSE
from topaus_bench.design import KEYS, Release, companies, families
from topaus_bench.informed import RATES, REGISTERED, ROOT
from topaus_bench.populations import companies as drawn_from
from topaus_bench.run import write_json
from topaus_bench.scoring import first_alarm, level_for, levels_by_count
from topaus_bench.signals import FEWER, Watch
from topaus_bench.source import CompanySource, Engine, binary

TABLE, GRADED = by_table.NAME, "table-graded"
LUCK = (1e-3, 1e-4, 1e-5)                # how rarely luck reaches the three columns of the printed table; the last column falls short as rarely as the first
EARLIER = 3                              # how many times longer than the recent stretch its arithmetic takes the earlier one to be
STEPS = np.arange(25, -31, -1) / 10      # powers of ten by which luck is multiplied, from the loosest table to the strictest; 0 is the printed one


def reached(expected: float, luck: float) -> int:
    """The fewest events that luck reaches no more often than this, when so many are expected."""
    past = round(EARLIER * expected)
    return next(y for y in range(1, 5000) if binom.sf(y - 1, past + y, 1 / (1 + EARLIER)) <= luck)


def left(expected: float, luck: float) -> int:
    """The most events that luck leaves no more often than this, or -1."""
    past = round(EARLIER * expected)
    return max((x for x in range(0, 400) if binom.cdf(x, x + past, 1 / (1 + EARLIER)) <= luck), default=-1)


@cache
def tables() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The expected counts, and for each step the three columns that ask for more and the one that asks for less."""
    expected = by_table.printed()[0]
    up = np.array([[[reached(e, luck * 10.0**s) for e in expected] for luck in LUCK] for s in STEPS])
    down = np.array([[left(e, LUCK[0] * 10.0**s) for e in expected] for s in STEPS])
    return expected, up, down


def strictest(problem: str, events: np.ndarray, chances: np.ndarray, day: int) -> tuple[int, int, tuple[int, ...]] | None:
    """The strictest step that a count passes on a day, the first day of the shortest stretch that does, and the places that pass there."""
    expected, up, down = tables()
    column = 0 if len(events) == 1 else 1 if len(events) <= 10 else 2
    best = None
    for window in (w for w in WINDOWS if day - w >= BEFORE):
        (x1, n1), (x0, n0) = ((events[:, a:b].sum(axis=1), chances[:, a:b].sum(axis=1)) for a, b in ((day - window, day), (0, day - window)))
        e = np.divide(x0 * n1, n0, out=np.zeros(len(n0)), where=n0 > 0)
        usable = (n1 > 0) & (n0 >= 2 * n1) & (x0 >= SEEN) & (e >= 1) & ((x1 * WORSE <= e) if problem in FEWER else (x1 >= WORSE * e))
        for step in range(len(STEPS) - 1, -1 if best is None else best[0], -1):
            hit = usable & ((x1 <= np.interp(e, expected, down[step])) if problem in FEWER else (x1 >= np.interp(e, expected, up[step, column])))
            if hit.any():
                best = step, day - window, tuple(np.flatnonzero(hit).tolist())
                break
    return best


def graded(watch: Watch, problems: Sequence[str]) -> Answers:
    """On each look, the strictest table that any count passes, and that count's problem; it stands until the next look. A market figure below half the usual
    one passes every table, from the first look after it."""
    counts = {p: watch.counts(p) for p in COUNTED if p in problems}
    days, figures = watch.figures[0], np.exp(watch.figures[1])
    cold = next((int(d) for i, d in enumerate(days) if MARKET in problems and i and d >= BEGINS and figures[i] < HALF * np.median(figures[:i])), None)
    said = simple(watch.days, problems, 0.0, -1)
    for day in range(FIRST, int(watch.days[-1]) + 1, EVERY):
        now = (said.days >= day) & (said.days < day + EVERY)
        if cold is not None and cold < day:
            said.level[said.days >= day], said.what[said.days >= day], said.since[said.days >= day] = 1.0, said.problems.index(MARKET), cold
            break
        found = [(p, *f) for p, (places, _, events, chances) in counts.items() if places and (f := strictest(p, events, chances, day))]
        if found:
            problem, step, since, _ = max(found, key=lambda f: f[1])           # the first in the order of the table's program on a tie
            said.level[now], said.what[now], said.since[now] = (step + 1) / (len(STEPS) + 1), said.problems.index(problem), since
    return said


PROGRAMS = {REGISTERED: changes.posterior, TABLE: by_table.by_table, GRADED: graded}


def verdict(difference: dict) -> str:
    return "stronger" if difference["low"] > 0 else "weaker" if difference["high"] < 0 else "no difference shown"


def compare(source: CompanySource, release: Release, scored: dict, frozen: dict, out: Path, workers: int) -> dict:
    """The comparison that the protocol specified."""
    learned, built = set(frozen["families"]), {f["family"] for f in scored["families"]}
    everyone = list(families(release, "development", KEYS["development"], source.drawn and source.drawn.units))
    first = {f.company: f for f in reversed(everyone) if f.id in learned}
    with ThreadPool(workers) as pool:            # the companies without a change on which every program's levels rest
        pool.map(partial(informed._calm, source, release, out / "calibration", programs={GRADED: graded}), first.values(), chunksize=1)
    levels = levels_by_count(informed.calibration(scored["families"], learned, release, out / "calibration", GRADED)[1])
    if len(levels) != len(frozen["rival_levels"]):
        raise ValueError("these are not the companies on which the registered program's levels rest")
    drawn = [f for f in everyone if f.id in built - learned]
    with ThreadPool(workers) as pool:
        pool.map(partial(informed._versions, source, release, out / "development", programs=PROGRAMS), companies(drawn), chunksize=1)
    cases = {n: informed.evaluation(scored, learned, release, out / "development", n) for n in PROGRAMS}
    own = frozen["thresholds"][REGISTERED]
    informed.as_stored(*cases[REGISTERED], scored, own)
    side = {f.id: f.shown for f in drawn}
    all_ = {p.family: p for p in cases[TABLE][0]}, {q.cluster for q in cases[TABLE][1] if q.kind == "twin"}
    shown = {f: p for f, p in all_[0].items() if side[f] == "planted"}, {f.company for f in drawn if f.shown == "twin"} & all_[1]
    rang = sum(first_alarm(q.said, None) is not None for q in cases[TABLE][1] if q.kind == "twin")
    rate = rang / len(all_[1])
    of = lambda name: {n: cases[n] for n in (REGISTERED, name)}  # noqa: E731
    result: dict = {"status": "exploratory, after the first sealed reading; open development companies, the evaluation half", "table_rate": [rang, len(all_[1])], "steps": STEPS.tolist(), "graded_levels": levels}
    for what, (struck, calm) in (("all versions", all_), ("as a model is shown them", shown)):
        printed = partial(informed.side_by_side, of(TABLE), calm=calm, draws=release.resamples, name=TABLE)
        loose = partial(informed.side_by_side, of(GRADED), calm=calm, draws=release.resamples, name=GRADED)
        at_table = {REGISTERED: level_for(rate, frozen["rival_levels"]), TABLE: None}
        problems = {p: {f for f, c in struck.items() if c.problem == p} for p in sorted({c.problem for c in struck.values()})}
        result[what] = {
            "each_its_own": printed({REGISTERED: own, TABLE: None}, set(struck)), "at_the_tables_rate": printed(at_table, set(struck)),
            "by_problem": {p: printed({REGISTERED: own, TABLE: None}, names) for p, names in problems.items()},
            "by_problem_at_the_tables_rate": {p: printed(at_table, names) for p, names in problems.items()},
            "at_a_models_rate": {where: {m: {"rate": k / n, **loose({REGISTERED: level_for(k / n, frozen["rival_levels"]), GRADED: level_for(k / n, levels)}, set(struck))}
                                         for m, (k, n) in rates.items()} for where, rates in RATES.items()}}
    one, two = result["all versions"]["at_the_tables_rate"], result["all versions"]["at_a_models_rate"]["first run"]["opus-graded"]
    result["answer"] = {"the table as printed, at its own rate": {k: verdict(v) for k, v in one[f"{TABLE}_less_registered"].items()},
                        "the table set to the rate of Opus": {k: verdict(v) for k, v in two[f"{GRADED}_less_registered"].items()}}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scored", type=Path, required=True, help="results.json of the development companies")
    parser.add_argument("--frozen", type=Path, required=True, help="the levels frozen from them")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    a = parser.parse_args()
    release = Release.read(ROOT / "releases" / "panel.json")
    scored, frozen = (json.loads(p.read_text(encoding="utf-8")) for p in (a.scored, a.frozen))
    if not {r["family"] for r in scored["families"]} <= {f.id for f in families(release, "development", KEYS["development"], lambda recipe, number: 1)}:
        parser.error("this program reads the development companies and no other")
    with Engine(binary(), builds=a.workers, stores=a.stores, checkout=a.checkout) as engine, drawn_from(engine, release.populations, a.checkout) as source:
        found = compare(source, release, scored, frozen, a.out, a.workers)
    write_json(a.out / "table-rival.json", found)
    print(json.dumps(found["answer"], indent=1))


if __name__ == "__main__":
    main()
