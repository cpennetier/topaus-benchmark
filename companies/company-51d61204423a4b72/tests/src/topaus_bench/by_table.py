"""The table that the longer prompt gives a language model, followed by a program with no model. Exploratory: PROTOCOL.md, section 10, specified it
before it met a company of the rehearsal.

    python3 -m topaus_bench.by_table --run RUN --frozen FROZEN --out FOLDER USUAL OTHER [--checkout ENGINE] [--workers N]

RUN is the folder in which two versions of the words met the same open companies (`versions.py`). The program reads the side of each company that the model
was shown, and stands beside both versions by the scorer's verdicts. It does steps A, C, D and E of `prompts/method.md` and, of step F, that a market figure
below half the usual one is an alarm by itself. It leaves out what needs judgment: no waiting for a market figure, no cuts or plans, no adding up of teams."""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np

from topaus_bench import investigators, versions
from topaus_bench.answers import Answers, simple
from topaus_bench.arms import PROMPTS
from topaus_bench.design import Family, Plant, episode_id, KEYS
from topaus_bench.informed import untouched
from topaus_bench.populations import companies as drawn_from
from topaus_bench.results import Split
from topaus_bench.run import Built, write_json
from topaus_bench.signals import FEWER, Watch
from topaus_bench.source import CompanySource, Engine, binary

NAME = "table-program"
WINDOWS = (30, 60, 90, 180)              # the recent stretches it tries, each at least 30 days
FIRST, EVERY = 135, 15                   # the first day it looks, and the days between looks
BEGINS = 120                             # before this day nothing can have begun, and no figure is an alarm
BEFORE = 90                              # the fewest days before a stretch
SEEN = 3                                 # the fewest earlier events that make a usual rate
WORSE = 1.5                              # how many times worse than usual a count must be
HALF = 0.5                               # a market figure below this part of the usual one is an alarm by itself
# In this order: of two counts that pass on one look, the first is named.
COUNTED = ("customers-harder-to-keep", "sales-stop-closing", "fewer-projects", "delivery-shock", "service-shock")
MARKET = "market-turns-cold"
CHECK = "company-test"                   # a program whose stored answers show that this is the company the run met


def printed() -> tuple[np.ndarray, ...]:
    """The table as `prompts/method.md` prints it: expected events, then what is asked of the company, of one team among up to 10, of one among
    more, and the most that is left when a count should fall (-1 where it cannot be told)."""
    lines = (PROMPTS / "method.md").read_text(encoding="utf-8").split("whole company, at most")[1].splitlines()
    rows = [line.replace("cannot be told", "-1").split() for line in lines if line.strip()[:1].isdigit()]
    return tuple(np.array(rows, dtype=float).T)


@dataclass(frozen=True)
class Alarm:
    day: int
    problem: str
    since: int
    rows: tuple[int, ...]                # the places that pass, as rows of the counts


def passes(problem: str, events: np.ndarray, chances: np.ndarray, day: int) -> tuple[int, tuple[int, ...]] | None:
    """The shortest recent stretch in which a count passes the table on a day, by its first day, and the places that pass."""
    expected, *up, down = printed()
    most = up[0 if len(events) == 1 else 1 if len(events) <= 10 else 2]
    for window in WINDOWS:
        if day - window < BEFORE:
            continue
        (x1, n1), (x0, n0) = ((events[:, a:b].sum(axis=1), chances[:, a:b].sum(axis=1)) for a, b in ((day - window, day), (0, day - window)))
        usable = (n1 > 0) & (n0 >= 2 * n1) & (x0 >= SEEN)
        e = np.divide(x0 * n1, n0, out=np.zeros(len(n0)), where=usable)
        usable &= e >= 1
        hit = usable & ((x1 <= np.interp(e, expected, down)) & (x1 * WORSE <= e) if problem in FEWER else (x1 >= np.interp(e, expected, most)) & (x1 >= WORSE * e))
        if hit.any():
            return day - window, tuple(np.flatnonzero(hit).tolist())
    return None


def first(counts: Mapping[str, tuple[np.ndarray, np.ndarray]], figures: Sequence[tuple[int, float]], market: bool, last: int) -> Alarm | None:
    """The one alarm it raises. A cold market is told by its figure alone, and comes first on a day when a count passes too."""
    cold = next((day for i, (day, value) in enumerate(figures) if market and i and day >= BEGINS and value < HALF * np.median([v for _, v in figures[:i]])), None)
    for day in range(FIRST, last + 1, EVERY):
        if cold is not None and cold < day:            # a day has seen the days before it
            return Alarm(day, MARKET, cold, ())
        for problem in COUNTED:
            if problem in counts and len(counts[problem][0]) and (found := passes(problem, *counts[problem], day)):
                return Alarm(day, problem, *found)
    return None


def by_table(watch: Watch, problems: Sequence[str]) -> Answers:
    """Its answers on every day: silent until its alarm, which then stands."""
    counts = {p: watch.counts(p) for p in COUNTED if p in problems}
    published = list(zip(watch.figures[0].tolist(), np.exp(watch.figures[1]).tolist(), strict=True))
    said = simple(watch.days, problems, 0.0, -1)
    found = first({p: (e, n) for p, (_, _, e, n) in counts.items()}, published, MARKET in problems, int(watch.days[-1]))
    if found is None:
        return said
    on = said.days >= found.day
    said.level[on], said.alarm[on], said.what[on], said.since[on] = 1.0, True, said.problems.index(found.problem), found.since
    teams = np.zeros((len(on), watch.size), bool)
    if found.rows and (where := [counts[found.problem][0][i] for i in found.rows]) != [-1]:
        teams[np.ix_(on, where)] = True
    return Answers(said.days, said.level, said.alarm, said.what, said.problems, teams, said.since, said.looked)


class Beside(Split):
    """A run, with the answers of this program kept in a folder of their own."""

    def __init__(self, directory: Path, answers: Path) -> None:
        super().__init__(directory)
        self._answers = answers

    def says(self, investigator: str, family: str, side: str) -> Answers | None:
        if investigator != NAME:
            return super().says(investigator, family, side)
        path = self._answers / f"{self.episodes(family)[side]}.npz"
        return Answers.read(path) if path.exists() else None


def _read(source: CompanySource, split: Split, out: Path, need: tuple[Family, str]) -> None:
    family, side = need
    path = out / f"{episode_id(KEYS[family.split], family, side)}.npz"
    if path.exists():
        return
    built = untouched(source, family, split.release) if side == "twin" else Built.open(source, family, split.release)
    problems = split.release.possible(family.recipe)
    ours, stored = investigators.READING[CHECK](built.watch(side), problems), split.says(CHECK, family.id, side)
    if not all(np.array_equal(getattr(ours, k), getattr(stored, k)) for k in ("what", "since")):
        raise ValueError(f"{path.stem} is not the company the run met")
    by_table(built.watch(side), problems).keep(path)


def answer(source: CompanySource, split: Split, name: str, out: Path, workers: int) -> None:
    """Its answers on every company that one version of the words met, on the side that was shown."""
    needs = []
    for path in sorted((split.directory / "episodes" / name).glob("*.json")):
        where = split.key[path.stem]
        told = split.families[where["family"]]["family"]
        needs.append((Family(**{**told, "plant": Plant(**told["plant"])}), where["side"]))
    with ThreadPool(workers) as pool:
        pool.map(partial(_read, source, split, out), needs, chunksize=1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs=2, metavar="VERSION")
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--frozen", type=Path, required=True, help="the levels frozen on development companies")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    a = parser.parse_args()
    split = Beside(a.run, a.out / NAME)
    if split.part not in KEYS:
        parser.error("this program reads open companies only")
    with Engine(binary(), builds=a.workers, stores=a.stores, checkout=a.checkout) as engine, drawn_from(engine, split.release.populations, a.checkout) as source:
        answer(source, split, a.names[0], a.out / NAME, a.workers)
    levels = json.loads(a.frozen.read_text(encoding="utf-8"))["levels"]
    found = {n: versions.watched(split, n, levels) for n in (*a.names, NAME)}
    result = {"status": "exploratory, after the first sealed reading; open companies",
              "against": {n: versions.compare(found[n], found[NAME], split.release.resamples) for n in a.names}, "watches": found}
    write_json(a.out / "by-table.json", result)
    for n in a.names:
        print(versions.table({"names": [n, NAME], **result["against"][n]}), "\n")


if __name__ == "__main__":
    main()
