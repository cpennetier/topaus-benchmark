"""An exploratory rival with learned usual rates and one level per problem, on open development companies. PROTOCOL.md, section 10, specified it on
27 December 2026 before this file existed: what it changes in the informed program, the companies that set it, and the one reading. It is a trained program: it is
handed the kind of company as well as the count each problem moves, and learned from 244 unchanged companies of the same simulator. No language model had either.

    python3 -m topaus_bench.learned set  --scored RESULTS --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]
    python3 -m topaus_bench.learned read --scored RESULTS --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]
    python3 -m topaus_bench.learned rates --scored RESULTS --frozen FROZEN --out FOLDER
    python3 -m topaus_bench.learned sealed --run FIRST --second SECOND --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]

`set` reads the calibration half and writes `releases/learned.json`: the laws of the usual rates, the steps and the levels. `read` reads the other half once,
and only when the protocol holds the digest of that file. The registered program and the informed one are computed again beside it each time. `rates` writes `releases/learned-rates.json` from the answers
of `read`: the levels by which it is matched to a model, from quiet companies that set nothing else. `sealed` reads the sealed companies once, after an entry of its
own in the protocol, and writes totals; it only reads the runs' folders, and refuses runs that are not the ones read."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from fractions import Fraction
from functools import partial
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import betaln, gammaln, logsumexp

from topaus_bench import changes, informed
from topaus_bench.answers import Answers, rank
from topaus_bench.contrast import contrast
from topaus_bench.design import KEYS, Family, Release, companies, families
from topaus_bench.informed import RATES, REGISTERED, ROOT
from topaus_bench.natural import stands_apart
from topaus_bench.populations import companies as drawn_from
from topaus_bench.results import Split, primary
from topaus_bench.run import write_json
from topaus_bench.scoring import TIMELY_DAYS, Planted, Quiet, choose_threshold, counted, first_alarm, level_for, levels_by_count, rate_at
from topaus_bench.signals import Watch
from topaus_bench.source import CompanySource, Engine, binary

NAME, INFORMED = "change-posterior-learned", informed.NAME
LEVEL = ROOT / "releases" / "learned.json"
MATCHED = ROOT / "releases" / "learned-rates.json"        # the levels by which it is matched to a model's rate, from quiet companies that set neither laws nor ladder
INFORMED_KEPT = ROOT / "data" / "informed-sealed.json"
TERMS = "customers-harder-to-keep"                # read as losses among terms that ended, by the binomial law
USUAL = np.arange(1, 100) / 100                   # the usual chances of a loss that are weighed
MOST = 0.99                                       # the largest chance of a loss that a change can bring
SHAPE, PARAMETERS = (0.5, 1e4), (0.05, 1e4)       # the bounds of the Gamma law's shape, and of the Beta law's two parameters
# The informed program on the evaluation half, as it was read on 25 December: in time, before the end, false alarms, alarms before the start.
INFORMED_READ = (443, 665, 26, 5)
Laws = Mapping[str, tuple[float, float]]          # by problem, the two numbers of the law of its usual rate


# ── The usual rates ──


def gamma_law(events: np.ndarray, chances: np.ndarray) -> tuple[float, float]:
    """The Gamma law of a rate that makes these places' counts likeliest, as events and chances. Counts are Poisson, given a place's rate."""
    x, n = events[chances > 0], chances[chances > 0]
    middle = np.log(max(x.sum(), 0.5) / n.sum())

    def loss(at: np.ndarray) -> float:
        a, b = np.exp(at[0]), np.exp(at[0] - at[1])
        return -float((gammaln(a + x) - gammaln(a) + a * np.log(b) - (a + x) * np.log(b + n)).sum())
    a, mean = np.exp(minimize(loss, [np.log(2.0), middle], method="L-BFGS-B", bounds=[tuple(np.log(SHAPE)), (middle - 5, middle + 5)]).x)
    return float(a), float(a / mean)


def beta_law(events: np.ndarray, chances: np.ndarray) -> tuple[float, float]:
    """The Beta law of a chance that makes these companies' counts likeliest, given that each is binomial."""
    x, n = events[chances > 0], chances[chances > 0]

    def loss(at: np.ndarray) -> float:
        a, b = np.exp(at)
        return -float((betaln(a + x, b + n - x) - betaln(a, b)).sum())
    a, b = np.exp(minimize(loss, [0.0, 1.0], method="L-BFGS-B", bounds=[tuple(np.log(PARAMETERS))] * 2).x)
    return float(a), float(b)


def totals(watch: Watch, problems: Sequence[str]) -> dict[str, list[list[float]]]:
    """What each place of an untouched company counted over its whole record, problem by problem: the events, then the chances."""
    return {p: [v.sum(axis=1).tolist() for v in watch.counts(p)[2:]] for p in problems}


def laws(others: Sequence[Mapping]) -> dict[str, tuple[float, float]]:
    """The law of each count's usual rate, from what other companies of one kind counted."""
    return {p: (beta_law if p == TERMS else gamma_law)(*(np.concatenate([np.asarray(o[p][i], dtype=float) for o in others]) for i in (0, 1))) for p in sorted(others[0])}


class _Terms(changes._Counts):
    """Losses among terms that ended, each term a toss with the company's usual chance, which is weighed over `USUAL` by its learned law."""

    def __init__(self, watch: Watch, problem: str, law: tuple[float, float]) -> None:
        super().__init__(watch, problem, (0.0, 0.0))
        weight = (law[0] - 1) * np.log(USUAL) + (law[1] - 1) * np.log1p(-USUAL)
        self.weight = weight - logsumexp(weight)

    def changed(self, start: int, days: np.ndarray, times: np.ndarray, lasts: int | None = None) -> np.ndarray:
        until = days if lasts is None else np.minimum(days, start + lasts)
        x, n = self.events[0, days], self.chances[0, days]
        new, more = self.events[0, until] - self.events[0, start], self.chances[0, until] - self.chances[0, start]
        toss = lambda chance, lost, ended: lost * np.log(chance) + (ended - lost) * np.log1p(-chance)  # noqa: E731
        usual, struck = USUAL[:, None], np.minimum(times[:, None] * USUAL, MOST)[..., None]
        same = logsumexp(self.weight[:, None] + toss(usual, x, n), axis=0)
        other = logsumexp(self.weight[:, None] + toss(usual, x - new, n - more) + toss(struck, new, more), axis=1)
        return (other - same)[None]


def _counted(known: Laws, watch: Watch, problem: str) -> changes._Counts:
    return (_Terms if problem == TERMS else changes._Counts)(watch, problem, known[problem])


def learned(watch: Watch, problems: Sequence[str], known: Laws) -> Answers:
    """The informed program with learned usual rates. Its level is the likeliest problem's own score, the logarithm of its chance over the chance of nothing."""
    said = changes.posterior(watch, problems, changes.TOLD, partial(_counted, known))
    r = 2 * said.level - 1
    named, at = said.what >= 0, np.arange(len(r))
    with np.errstate(divide="ignore", invalid="ignore"):
        score = r / (1 - np.abs(r)) + np.log(said.chances[at, said.what + 1]) - np.log(said.chances[:, 1:].sum(axis=1))
    return replace(said, level=np.where(named, rank(np.where(named, score, 0.0)), 0.0))


# ── One level for each problem ──


def _led(said: Answers, problem: str) -> np.ndarray:
    """A problem's score on the days on which it was the likeliest, and 0 on the others."""
    return np.where(said.what == said.problems.index(problem), said.level, 0.0) if problem in said.problems else np.zeros(len(said.days))


def steps_of(problem: str, planted: Sequence[Planted], quiet: Sequence[Quiet]) -> tuple[list[float], list[int]]:
    """The levels that let none, one, two ... of the quiet companies ring by a problem, and how many readable versions with it each level names in time, by its
    alarms alone."""
    peaks = sorted((top for q in quiet if (top := float(_led(q.said, problem).max())) > 0), reverse=True)
    levels = np.array([*(np.nextafter(p, np.inf) for p in peaks), 0.0])
    hits = np.zeros(len(levels), dtype=int)
    for case in (p for p in planted if p.problem == problem and counted(p)):
        days, level = case.said.days, _led(case.said, problem)
        before, within = days <= case.times.start, (days > case.times.start) & (days <= case.times.readable + TIMELY_DAYS)
        hits += (levels > level[before].max(initial=0.0)) & (levels <= level[within].max(initial=0.0))
    return levels.tolist(), hits.tolist()


def bought(hits: Sequence[int]) -> list[Fraction]:
    """What each further quiet company buys: the slopes of the least concave curve above these counts."""
    corners: list[int] = []
    slope = lambda i, j: Fraction(hits[j] - hits[i], j - i)  # noqa: E731
    for k in range(len(hits)):
        while len(corners) > 1 and slope(corners[-1], k) >= slope(corners[-2], corners[-1]):
            corners.pop()
        corners.append(k)
    return [slope(i, j) for i, j in zip(corners, corners[1:], strict=False) for _ in range(i, j)]


def rungs(planted: Sequence[Planted], quiet: Sequence[Quiet]) -> dict[str, dict[str, list]]:
    """For each problem, its levels and the rung at which each is reached, all problems' steps being put in one order, the most bought first."""
    calm = [q for q in quiet if q.kind == "twin"]
    found = {p: steps_of(p, planted, calm) for p in sorted({p.problem for p in planted})}
    order = sorted((-gain, k, p) for p, (_, hits) in found.items() for k, gain in enumerate(bought(hits)))
    out = {p: {"levels": levels, "rungs": [0], "named": hits} for p, (levels, hits) in found.items()}
    for i, (_, _, problem) in enumerate(order, 1):
        out[problem]["rungs"].append(i)
    return out


def _odds(level: np.ndarray | float) -> np.ndarray:
    """A level back as the score it stands for (`answers.rank`): the logarithm of the leading problem's chance over the chance of nothing."""
    r = 2 * np.clip(level, 1e-9, 1 - 1e-12) - 1
    return r / (1 - np.abs(r))


def on_one_scale(said: Answers, ladder: Mapping[str, Mapping[str, list]]) -> Answers:
    """The program's answers with one level for all problems: less than 1 on each further rung, 0 where no problem leads, and from 1 up to 2 above the strictest
    level of a problem, by how far the score stands above it in natural logarithms of the odds. That last part was added on 27 December 2026, after the open reading
    and before any sealed one (PROTOCOL.md, section 10): until then all of it counted as 1, and nothing could be told apart there."""
    last = max(r for one in ladder.values() for r in one["rungs"])
    level = np.zeros(len(said.days))
    for problem, one in ladder.items():
        mine = _led(said, problem)
        step = (np.asarray(one["levels"])[:, None] > mine).sum(axis=0)
        level = np.where(mine > 0, 1 - np.asarray(one["rungs"])[np.minimum(step, len(one["rungs"]) - 1)] / (last + 1), level)
        strictest = float(one["levels"][0])
        above = (mine > 0) & (mine >= strictest)
        far = _odds(mine[above]) - _odds(strictest)
        level[above] = 1 + far / (1 + far)
    return replace(said, level=level)


def scaled(cases: tuple, ladder: Mapping) -> tuple[list[Planted], list[Quiet]]:
    planted, quiet = cases
    return ([replace(p, said=on_one_scale(p.said, ladder), twin=None if p.twin is None else on_one_scale(p.twin, ladder)) for p in planted],
            [replace(q, said=on_one_scale(q.said, ladder)) for q in quiet])


# ── The two halves ──


def _count(source: CompanySource, release: Release, out: Path, family: Family) -> None:
    path = out / "totals" / f"{family.company}.json"
    if not path.exists():
        write_json(path, totals(informed.untouched(source, family, release).watch("twin"), release.possible(family.recipe)))


def _drawn(source: CompanySource, release: Release, names: set[str]) -> list[Family]:
    return [f for f in families(release, "development", KEYS["development"], source.drawn and source.drawn.units) if f.id in names]


def set_all(source: CompanySource, release: Release, scored: dict, frozen: dict, informed_level: dict, out: Path, workers: int) -> dict:
    """The laws, the steps and the levels, from the calibration half alone."""
    kept = json.loads(json.dumps(informed.set_level(source, release, scored, frozen, out, workers)))         # stops unless the registered program is as frozen
    if kept != informed_level:
        raise ValueError("the informed program does not come out at its level: these are not the companies that set it")
    mine = [r for r in scored["families"] if r["family"] in set(frozen["families"])]
    groups = list(companies(_drawn(source, release, {r["family"] for r in mine})))
    with ThreadPool(workers) as pool:
        pool.map(partial(_count, source, release, out), [g[0] for g in groups], chunksize=1)
    recipe = {g[0].company: g[0].recipe for g in groups}
    read = lambda what, company: json.loads((out / what / f"{company}.json").read_text(encoding="utf-8"))  # noqa: E731
    calm = [c for c in sorted(recipe) if not stands_apart(read("natural", c), release, recipe[c])]
    seen = {c: read("totals", c) for c in calm}

    def without(company: str | None, kind: str) -> dict:
        return laws([seen[c] for c in calm if recipe[c] == kind and c != company])

    def one(siblings: list[Family]) -> None:
        first = siblings[0]
        informed._versions(source, release, out / NAME, siblings, {NAME: partial(learned, known=without(first.company, first.recipe))})
    with ThreadPool(workers) as pool:
        pool.map(one, groups, chunksize=1)
    planted, quiet = _cases(mine, scored, release, out / NAME, NAME)
    ladder = rungs(planted, quiet)
    planted, quiet = scaled((planted, quiet), ladder)
    return {"what": "The laws of the usual rates, the steps and the levels of an exploratory program, set on the calibration half of the development companies before it met any other. See "
                    "PROTOCOL.md, section 10.",
            "name": NAME, "laws": {kind: without(None, kind) for kind in sorted(set(recipe.values()))}, "ladder": ladder,
            "level": choose_threshold(planted, quiet, release.false_alarm_budget), "levels": levels_by_count(quiet),
            "quiet": sum(q.kind == "twin" for q in quiet), "struck": len(planted), "readable": sum(map(counted, planted))}


def _cases(rows: Sequence[dict], scored: dict, release: Release, out: Path, name: str) -> tuple[list[Planted], list[Quiet]]:
    """The versions and the quiet companies of some rows, by the reader of the evaluation half, which takes every row that no level was learned from."""
    return informed.evaluation({"families": rows, "times": scored["times"]}, set(), release, out, name)


def read_half(source: CompanySource, release: Release, scored: dict, frozen: dict, levels: Mapping[str, dict], out: Path, workers: int) -> dict[str, tuple]:
    """The three programs on the evaluation half, on which none has a level. The registered one must give what is stored."""
    learned_from = set(frozen["families"])
    rows = [r for r in scored["families"] if r["family"] not in learned_from]
    groups = list(companies(_drawn(source, release, {r["family"] for r in rows})))

    def one(siblings: list[Family]) -> None:
        informed._versions(source, release, out, siblings, {**informed.PROGRAMS, NAME: partial(learned, known=levels[NAME]["laws"][siblings[0].recipe])})
    with ThreadPool(workers) as pool:
        pool.map(one, groups, chunksize=1)
    cases = {n: _cases(rows, scored, release, out, n) for n in (REGISTERED, INFORMED, NAME)}
    informed.as_stored(*cases[REGISTERED], scored, frozen["thresholds"][REGISTERED])
    return {**cases, NAME: scaled(cases[NAME], levels[NAME]["ladder"])}


def compare(cases: Mapping[str, tuple], own: Mapping[str, float], steps: Mapping[str, Sequence[float]], shown: tuple[set[str], set[str]], draws: int) -> dict:
    """The one comparison, and what is reported beside it. `shown`: the versions and the quiet companies that a language model would be shown."""
    everyone = {p.family: p for p in cases[NAME][0]}, {q.cluster for q in cases[NAME][1] if q.kind == "twin"}
    subset = {f: p for f, p in everyone[0].items() if f in shown[0]}, shown[1] & everyone[1]
    here = {n: levels_by_count([q for q in quiet if q.kind == "twin"]) for n, (_, quiet) in cases.items()}
    opus = RATES["first run"]["opus-graded"]
    rates = {"the registered program's own": rate_at(own[REGISTERED], steps[REGISTERED]), "Opus, first run": opus[0] / opus[1], "Astra, second run": 2 / 57}
    at = {"each at its own level": dict(own), **{r: {n: level_for(share, steps[n]) for n in cases} for r, share in rates.items()},
          **{f"{r}, looked up on these quiet companies": {n: level_for(share, here[n]) for n in cases} for r, share in list(rates.items())[:2]}}
    out: dict = {"rates": rates, "levels": at}
    for what, (struck, calm) in (("all versions", everyone), ("as a model is shown them", subset)):
        problems = {None: set(struck), **{p: {f for f, c in struck.items() if c.problem == p} for p in sorted({c.problem for c in struck.values()})}}
        out[what] = {}
        for where, level in at.items():
            rows = {}
            for problem, names in problems.items():
                read = partial(informed.side_by_side, at=level, struck=names, calm=calm, draws=draws, name=NAME)
                less = {n: read({n: cases[n], NAME: cases[NAME]}, against=n) for n in (REGISTERED, INFORMED)}
                rows[problem or "every problem"] = {"own": {**less[INFORMED]["own"], REGISTERED: less[REGISTERED]["own"][REGISTERED]},
                                                    **{k: v for one in less.values() for k, v in one.items() if k != "own"}}
            out[what][where] = rows
    return out


def sides(drawn: Sequence[Family]) -> tuple[set[str], set[str]]:
    """The versions, and the companies without a change, that a language model would be shown."""
    return {f.id for f in drawn if f.shown == "planted"}, {f.company for f in drawn if f.shown == "twin"}


def answer(found: dict) -> dict:
    """What the protocol reads, at Opus's rate, in time, over all versions."""
    row = found["all versions"]["Opus, first run"]["every problem"]
    gain = {"the registered program": row[f"{NAME}_less_registered"]["timely"], "the informed program": row[f"{NAME}_less_informed"]["timely"]}
    first = gain["the registered program"]
    return {"gain over": gain, "verdict": "stronger" if first["low"] > 0 else "weaker" if first["high"] < 0 else "no gain shown",
            "a gain of the size of Opus's lead is excluded here": first["high"] < 0.18 and gain["the informed program"]["high"] < 0.15}


def rates(quiet: Sequence[Quiet]) -> dict:
    """The levels at which it rings on none, one, two ... of quiet companies that set neither its laws nor its ladder."""
    levels = levels_by_count(quiet)
    return {"what": "The levels at which an exploratory trained program rings on none, one, two ... of 249 quiet open companies that set neither its laws nor its ladder. See PROTOCOL.md, section 10.",
            "name": NAME, "level_sha256": _digest(LEVEL), "levels": levels, "quiet": len(levels) - 1}


# ── The sealed companies, once ──


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state(folder: Path) -> dict[str, tuple[int, str]]:
    """Every file of a run, with the time it was last written and the digest of what it holds."""
    return {str(p.relative_to(folder)): (p.stat().st_mtime_ns, _digest(p)) for p in sorted(folder.rglob("*")) if p.is_file()}


def bound(config: Path, release: Release, run: Path, frozen: Path) -> None:
    """What `__main__.committed` asks of a sealed run, but for the key and the companies it draws: its folder is closed to whoever runs this."""
    said, made = (json.loads(p.read_text(encoding="utf-8")) for p in (config.with_name(f"{release.name}-commitment.json"), run / "manifest.json"))
    right = {"the release file": release.digest() == said["release"], "the release of the run": made["release"] == said["release"], "the engine": made["engine"] == said["engine"],
             "the engine's binary": made.get("engine_sha256") == said["engine_sha256"], "the frozen levels": _digest(frozen) == said["frozen_sha256"]}
    if other := [name for name, same in right.items() if not same]:
        raise ValueError(f"not what was committed before the sealed run: {', '.join(other)}")


class Trained(Split):
    """A run, with this program's answers kept in a folder of their own and put on its one scale."""

    def __init__(self, directory: Path, answers: Path, ladder: Mapping) -> None:
        super().__init__(directory)
        self._answers, self._ladder = answers, ladder

    def says(self, investigator: str, family: str, side: str) -> Answers | None:
        if investigator != NAME:
            return super().says(investigator, family, side)
        path = self._answers / NAME / f"{self.episodes(family)[side]}.npz"
        return on_one_scale(Answers.read(path), self._ladder) if path.exists() else None


def meet(source: CompanySource, run: Path, second: Path, out: Path, known: Mapping[str, Laws], workers: int) -> None:
    """This program on every company of two runs that the informed one read there."""
    split = Split(run)

    def one(need: tuple[Family, str, str]) -> None:
        informed._met(source, split.release, out, need, {NAME: partial(learned, known=known[need[0].recipe])})
    with ThreadPool(workers) as pool:
        pool.map(one, informed.needed(split, run, second), chunksize=1)


def beside(run: Path, models: Sequence[str], out: Path, level: Mapping, matched: Mapping) -> dict[str, dict]:
    """Each model of a scored run less this program at the model's rate of false alarms, on both headlines, by the scorer's function. Totals only.

    `matched` decides: the program's levels on quiet companies that set nothing else. Those of the companies that set it stand beside it."""
    split = Trained(run, out, level["ladder"])
    times, draws = split.times(json.loads((run / "results.json").read_text(encoding="utf-8"))["frozen"]["levels"]), split.release.resamples
    theirs, found = split.cases(NAME, times, "evaluation"), {}
    for model in models:
        mine = split.cases(model, times, "evaluation")
        calm = [q for q in mine[1] if q.kind == "twin"]
        row: dict = {"struck": len(mine[0]), "quiet": len(calm), "false_alarms": sum(first_alarm(q.said, None) is not None for q in calm)}
        for score, second in (("in_time", False), ("before_the_end", True)):
            row[score] = {}
            for name, steps in (("deciding", matched["levels"]), ("secondary", level["levels"])):
                scorers, counts = primary(*mine, NAME, theirs, steps, draws, second=second), contrast(mine, theirs, steps, level["level"], second, draws)
                if counts["interval"] != {k: scorers[k] for k in ("low", "high")} or counts["value"] != scorers["value"]:
                    raise ValueError(f"the counts of {model} are not those of the scorer's comparison")
                row[score][name] = {**{k: counts[k] for k in ("families", "model", "matched", "value", "interval", "joint", "model_only", "program_only")},
                                    "false_alarms": scorers["rival_false_alarms"]["same_companies"], "allowed": [int(row["false_alarms"] / len(calm) * (len(steps) - 1) + 1e-9), len(steps) - 1]}
        found[model] = row
    return found


def word(row: Mapping) -> str:
    """The words that the protocol fixed for a model beside this program."""
    return ("also named more in time than a program trained on this simulator" if row["interval"]["low"] > 0 else
            "a trained program named more" if row["interval"]["high"] < 0 else "not shown to differ from a trained program; the lead is over the untrained programs only")


def both_runs(source: CompanySource, runs: Sequence[tuple[Path, Sequence[str]]], out: Path, levels: Mapping[str, dict], matched: Mapping, kept: Mapping | None, workers: int) -> dict:
    """The one table. The registered program's half must be what each run holds, and the informed one's what was kept of its own reading, or nothing comes out."""
    before = {run: state(run) for run, _ in runs}
    (first, _), (second, _) = runs
    informed.answer(source, first, out, workers, second)                       # stops unless the registered program says on every day what is stored
    again = {m: row for run, models in runs for m, row in informed.beside(run, models, out, levels[INFORMED]).items()}
    if kept is not None and json.loads(json.dumps(again)) != kept["models"]:
        raise ValueError("the informed program's rows do not come out as they were read")
    meet(source, first, second, out, levels[NAME]["laws"], workers)
    found = {m: row for run, models in runs for m, row in beside(run, models, out, levels[NAME], matched).items()}
    if before != {run: state(run) for run, _ in runs}:
        raise ValueError("a file of a run has changed")
    return {"models": found, "words": {m: word(row["in_time"]["deciding"]) for m, row in found.items()}, "files_unchanged": [len(before[run]) for run, _ in runs]}


def _sealed(a: argparse.Namespace, release: Release) -> dict:
    """Refuse anything but the two sealed runs as they were read, a program or a list that the protocol does not name, and a second computation."""
    protocol = (ROOT / "PROTOCOL.md").read_text(encoding="utf-8").partition("the trained program on the sealed companies, specified before it is computed")[2]
    if not all(_digest(p) in protocol for p in (LEVEL, MATCHED, INFORMED_KEPT)):
        raise ValueError("the protocol does not name this program, this list and the informed program's rows")
    if (a.out / "trained-sealed.json").exists():
        raise ValueError("this was computed already, and is computed once")
    for run, (digest, _) in zip((a.run, a.second), informed.READ, strict=True):
        bound(ROOT / "releases" / "panel.json", release, run, a.frozen)
        if _digest(run / "results.json") != digest:
            raise ValueError(f"{run} does not hold the results that were read")
        if a.out.resolve().is_relative_to(run.resolve()):
            raise ValueError("nothing is written into a sealed run")
    return json.loads(INFORMED_KEPT.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("set", "read", "rates", "sealed"))
    parser.add_argument("--scored", type=Path, help="results.json of the development companies")
    parser.add_argument("--frozen", type=Path, required=True, help="the levels frozen from them")
    parser.add_argument("--run", type=Path, help="the folder of the first sealed run")
    parser.add_argument("--second", type=Path, help="the folder of the second sealed run")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    a = parser.parse_args()
    release = Release.read(ROOT / "releases" / "panel.json")
    if a.command == "sealed":
        kept, levels = _sealed(a, release), {n: json.loads(p.read_text(encoding="utf-8")) for n, p in ((INFORMED, informed.LEVEL), (NAME, LEVEL))}
        with Engine(binary(), builds=a.workers, stores=a.stores, checkout=a.checkout) as engine, drawn_from(engine, release.populations, a.checkout) as source:
            found = both_runs(source, [(run, models) for run, (_, models) in zip((a.run, a.second), informed.READ, strict=True)], a.out / "sealed", levels,
                              json.loads(MATCHED.read_text(encoding="utf-8")), kept, a.workers)
        write_json(a.out / "trained-sealed.json", {"status": "exploratory, after both sealed readings; totals only", "computed_from": [digest for digest, _ in informed.READ],
                                                   "level_sha256": _digest(LEVEL), "rates_sha256": _digest(MATCHED), **found})
        print(json.dumps(found["words"], indent=1))
        return
    scored, frozen = (json.loads(p.read_text(encoding="utf-8")) for p in (a.scored, a.frozen))
    if not {r["family"] for r in scored["families"]} <= {f.id for f in families(release, "development", KEYS["development"], lambda recipe, number: 1)}:
        parser.error("this program reads the development companies and no other")
    if a.command == "rates":
        rows = [r for r in scored["families"] if r["family"] not in set(frozen["families"])]
        write_json(MATCHED, rates(scaled(_cases(rows, scored, release, a.out / "development", NAME), json.loads(LEVEL.read_text(encoding="utf-8"))["ladder"])[1]))
        print("SHA-256", _digest(MATCHED))
        return
    if a.command == "read":
        if hashlib.sha256(LEVEL.read_bytes()).hexdigest() not in (ROOT / "PROTOCOL.md").read_text(encoding="utf-8"):
            parser.error("the protocol does not hold the digest of releases/learned.json yet: it is written there before the reading")
        if (a.out / "learned.json").exists():
            parser.error("this was read already, and is read once")
    with Engine(binary(), builds=a.workers, stores=a.stores, checkout=a.checkout) as engine, drawn_from(engine, release.populations, a.checkout) as source:
        if a.command == "set":
            found = set_all(source, release, scored, frozen, json.loads(informed.LEVEL.read_text(encoding="utf-8")), a.out / "calibration", a.workers)
            write_json(LEVEL, found)
            print("level", found["level"], "SHA-256", hashlib.sha256(LEVEL.read_bytes()).hexdigest())
            return
        levels = {n: json.loads(p.read_text(encoding="utf-8")) for n, p in ((INFORMED, informed.LEVEL), (NAME, LEVEL))}
        cases = read_half(source, release, scored, frozen, levels, a.out / "development", a.workers)
        shown = sides(_drawn(source, release, {r["family"] for r in scored["families"]} - set(frozen["families"])))
    own = {REGISTERED: frozen["thresholds"][REGISTERED], **{n: one["level"] for n, one in levels.items()}}
    found = compare(cases, own, {REGISTERED: frozen["rival_levels"], **{n: one["levels"] for n, one in levels.items()}}, shown, release.resamples)
    row = found["all versions"]["each at its own level"]["every problem"]["own"][INFORMED]
    if (round(row["timely"]["value"] * row["timely"]["families"]), round(row["identified_by_end"]["value"] * row["identified_by_end"]["families"]),
            row["false_alarms"]["count"], row["alarms_before_start"]["count"]) != INFORMED_READ:
        raise ValueError("the informed program does not give the counts of its own reading")
    write_json(a.out / "learned.json", {"status": "exploratory, after both sealed readings; open development companies, the evaluation half", "level_sha256": hashlib.sha256(LEVEL.read_bytes()).hexdigest(),
                                        "answer": answer(found), **found})
    print(json.dumps(answer(found), indent=1))


if __name__ == "__main__":
    main()
