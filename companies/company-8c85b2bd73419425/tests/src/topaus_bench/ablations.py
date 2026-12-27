"""What helps an investigator: the same companies watched as usual twice, and once under each arm of `arms.py`.

    python -m topaus_bench.ablations run   --config releases/<panel>.json --model sonnet
    python -m topaus_bench.ablations score --config releases/<panel>.json --model sonnet

One question an arm, decided beforehand: does it change how soon the right problem is named, or how often a quiet company is
alarmed, by more than two runs of the usual words differ? The companies are drawn under a public key of this experiment, so no
other split holds one of them."""
from __future__ import annotations

import argparse
import json
import platform
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from functools import partial
from itertools import cycle
from pathlib import Path

import numpy as np
from scipy.stats import fisher_exact, t as student

from topaus_bench import claude
from topaus_bench.arms import ARMS
from topaus_bench.design import Family, Release, Units, families
from topaus_bench.graded import base_rates, brier, truth
from topaus_bench.results import Split
from topaus_bench.run import UNBUILT, Built, Drive, Plan, run_split, write_json
from topaus_bench.scoring import Planted, Quiet, Stay, first_alarm, judge
from topaus_bench.source import CompanySource
from topaus_bench.times import Times

NAME = "ablations"               # the split and its key: public, and no other run's
KEY = b"ablations"
STRUCK = QUIET = 5
LEFT_OUT = "series-a-product@1"  # its companies are too small for most problems
POOL = 40                        # companies of each kind among which the ten are found
LATEST = 180                     # a problem not named rightly by then, or never, counts as named this many days after its start
AT_MOST = 4                      # model processes at a time
RISK = 0.05 / len(ARMS)          # the risk of a false finding, shared by the arms
DAYS_APART = 15.0                # a smaller mean change in days is called no change that matters
FINEST = {"delay": 1.0, "brier": 0.005}      # two runs are never taken to differ by less


def pool(release: Release, units: Units | None) -> list[Family]:
    if release.siblings is None:
        raise ValueError("the arms are read on a release of siblings, as the panel is")
    wide = replace(release, recipes={r: n for r, n in release.recipes.items() if r != LEFT_OUT},
                   populations=release.populations and {r: d for r, d in release.populations.items() if r != LEFT_OUT}, siblings={**release.siblings, "companies": {NAME: POOL}})
    return list(families(wide, NAME, KEY, units))


def choose(release: Release, all_: Sequence[Family], source: CompanySource) -> tuple[list[Family], list[dict]]:
    """Five struck companies and five quiet ones, going round the kinds, each struck one with a problem of its own while there
    are any. One that cannot be built, or that its problem leaves unchanged, gives its place to the next, before any episode."""
    taken: list[Family] = []
    passed: list[dict] = []
    problems: set[str] = set()

    def fits(family: Family) -> bool:
        try:
            built = Built.open(source, family, release)
            why = "the plant changes nothing" if family.shown == "planted" and built.truth.identical else None
        except tuple(UNBUILT) as error:
            why = str(error)
        if why:
            passed.append({"family": family.id, "recipe": family.recipe, "why": why})
        return why is None

    for side, count in (("planted", STRUCK), ("twin", QUIET)):
        # Siblings share the quiet company, so only one of them stands for it.
        found = {recipe: list({f.company: f for f in reversed(all_) if f.recipe == recipe and f.shown == side}.values())[::-1] for recipe in sorted({f.recipe for f in all_})}
        chosen, kinds = 0, cycle(sorted(found))
        while chosen < count:
            if not any(found.values()):
                raise ValueError(f"too few companies to find {count} ({side})")
            kind = next(kinds)
            while found[kind]:
                fresh = [f for f in found[kind] if side == "twin" or f.plant.problem not in problems] or found[kind]
                family = fresh[0]
                found[kind].remove(family)
                if fits(family):
                    taken.append(family)
                    problems.add(family.plant.problem if side == "planted" else "")
                    chosen += 1
                    break
    return taken, passed


def names(model: str) -> tuple[str, ...]:
    """The usual words twice, then each arm."""
    return (f"{model}-graded", f"{model}-graded~2", *(f"{model}-{arm}" for arm in ARMS))


def drives(model: str) -> dict[str, Drive]:
    return {name: partial(claude.investigate, model=claude.Model.named(name)) for name in names(model)}


def run(source: CompanySource, release: Release, out: Path, models: Mapping[str, Drive], note: Mapping[str, object], units: Units | None = None, workers: int = AT_MOST) -> bool:
    """The ten companies, then their episodes, company by company, so that every arm of a company runs close in time."""
    if not 1 <= workers <= AT_MOST:
        raise ValueError(f"at most {AT_MOST} model processes run at a time")
    everyone, kept = pool(release, units), out / "chosen.json"
    if not kept.exists():
        found, passed = choose(release, everyone, source)
        write_json(kept, {"release": release.digest(), "families": [f.id for f in found], "passed_over": passed})
    chosen = json.loads(kept.read_text(encoding="utf-8"))
    if chosen["release"] != release.digest():
        raise ValueError(f"{out} was begun with another release")
    of = {f.id: f for f in everyone}
    plan = Plan(release, NAME, KEY, programs=False, models=models, out=out)
    return run_split(source, plan, [of[i] for i in chosen["families"]], note, workers)


# ── The score ──


def measured(split: Split, investigator: str) -> dict[str, dict]:
    """What one run of one arm did in each company it met."""
    out = {}
    for name, f in split.families.items():
        side = f["family"]["shown"]
        said = split.says(investigator, name, side)
        if said is None:
            continue
        recipe, plant = f["family"]["recipe"], f["plant"]
        base = base_rates(split.release, NAME, recipe, said.days)
        if side == "planted":
            case = Planted(name, recipe, plant["problem"], f["family"]["dose"], plant["strength"], f["family"]["units"], tuple(Stay(**s) for s in f["struck"]),
                           plant["start"] + plant["duration"], Times(plant["start"], None, None, None, None, None), said)
            right = judge(case, None).identified
            mine: dict = {"delay": float(LATEST if right is None else min(right - plant["start"], LATEST)), "named": right is not None}
        else:
            case = Quiet(name, recipe, "twin", f["natural_event"], said)
            mine = {"alarm": first_alarm(said, None) is not None}
        given = base if said.chances is None else np.where(np.isnan(said.chances), base, said.chances)
        episode = json.loads((split.directory / "episodes" / investigator / f"{split.episodes(name)[side]}.json").read_text(encoding="utf-8"))
        session = episode["session"] or {}
        out[name] = {**mine, "brier": float(brier(given, truth(case)).mean()), "looks": int(said.looked.sum()), "tokens": sum((session.get("usage") or {}).values()),
                     "minutes": session.get("seconds", 0) / 60, "compactions": session.get("compactions", 0), "ended": session.get("ended")}
    return out


def against_repeats(arm: Sequence[float], first: Sequence[float], second: Sequence[float], finest: float) -> dict:
    """The mean change from the usual words, against how far two runs of the usual words differ in the same companies.

    Were the arm one more such run, its distance from the mean of the two would have one and a half times the variance of a
    single run. The answer is about these companies: whether others would show the same is not asked."""
    a, b, c = (np.asarray(v, dtype=float) for v in (arm, first, second))
    n = len(a)
    change = float((a - (b + c) / 2).mean())
    single = max(float(((b - c) ** 2).mean() / 2), finest ** 2 / 2)
    error = float(np.sqrt(1.5 * single / n))
    reach = float(student.ppf(1 - RISK / 2, n)) * error
    return {"change": change, "low": change - reach, "high": change + reach, "p": float(2 * student.sf(abs(change) / error, n)), "companies": n, "between_repeats": float(np.abs(b - c).mean())}


def compare(found: Mapping[str, Mapping[str, Mapping]], model: str) -> dict:
    """Every arm against the two usual runs, over the companies that all of them finished."""
    usual, again, *others = names(model)
    met = sorted(set.intersection(*(set(found[n]) for n in names(model))))
    struck, quiet = ([c for c in met if key in found[usual][c]] for key in ("delay", "alarm"))
    out: dict = {"companies": {"struck": len(struck), "quiet": len(quiet)}, "arms": {}}
    if not struck or not quiet:
        raise ValueError("no company was finished by every arm")
    of = lambda name, key, where: [found[name][c][key] for c in where]  # noqa: E731
    rang = {n: sum(of(n, "alarm", quiet)) for n in names(model)}
    for name in others:
        delay, chances = (against_repeats(of(name, key, where), of(usual, key, where), of(again, key, where), FINEST[key]) for key, where in (("delay", struck), ("brier", met)))
        both = rang[usual] + rang[again]
        p = float(fisher_exact([[rang[name], len(quiet) - rang[name]], [both, 2 * len(quiet) - both]])[1])
        out["arms"][name] = {
            "delay": {**delay, "changes": delay["p"] < RISK and abs(delay["change"]) >= DAYS_APART},
            "false_alarms": {"arm": rang[name], "usual": [rang[usual], rang[again]], "of": len(quiet), "p": p, "changes": p < RISK},
            "brier": {**chances, "changes": chances["p"] < RISK},
        }
    out["runs"] = {n: {"named": sum(of(n, "named", struck)), "delay": float(np.mean(of(n, "delay", struck))), "false_alarms": rang[n], "brier": float(np.mean(of(n, "brier", met))),
                       **{k: float(np.mean(of(n, k, met))) for k in ("looks", "tokens", "minutes", "compactions")}, "unfinished": sum(e != "finished" for e in of(n, "ended", met))}
                   for n in names(model)}
    return out


def table(result: Mapping) -> str:
    n = result["companies"]
    lines = [f"{n['struck']} struck and {n['quiet']} quiet companies. Days are counted from the start of the change; never, or later than {LATEST}, counts as {LATEST}.", "",
             "| Run | Right problem named | Mean days | Quiet companies alarmed | Daily Brier score | Looks | Tokens | Minutes | Compactions |", "| :-- " + "| --: " * 8 + "|"]
    lines += [f"| {name} | {r['named']} of {n['struck']} | {r['delay']:.0f} | {r['false_alarms']} of {n['quiet']} | {r['brier']:.3f} | {r['looks']:.0f} | {r['tokens']:,.0f} | {r['minutes']:.1f} | {r['compactions']:.1f} |"
              for name, r in result["runs"].items()]
    lines += ["", f"| Arm | Change in days ({1 - RISK:.1%} interval) | More than repeats? | False alarms, p | More than repeats? | Change in Brier score | More than repeats? |", "| :-- " + "| --: " * 6 + "|"]
    yes = lambda v: "yes" if v["changes"] else "no"  # noqa: E731
    lines += [f"| {name} | {a['delay']['change']:+.0f} ({a['delay']['low']:+.0f} to {a['delay']['high']:+.0f}) | {yes(a['delay'])} | {a['false_alarms']['p']:.3f} | {yes(a['false_alarms'])} "
              f"| {a['brier']['change']:+.3f} ({a['brier']['low']:+.3f} to {a['brier']['high']:+.3f}) | {yes(a['brier'])} |" for name, a in result["arms"].items()]
    return "\n".join(lines)


def main() -> None:
    from topaus_bench.populations import companies
    from topaus_bench.source import Engine, binary

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("run", "score"))
    parser.add_argument("--config", type=Path, required=True, help="the release whose panel, doses and words are used")
    parser.add_argument("--model", required=True, help="sonnet or opus")
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path)
    parser.add_argument("--workers", type=int, default=AT_MOST, help=f"model processes at a time, {AT_MOST} at most")
    args = parser.parse_args()
    release = Release.read(args.config)
    out = args.out / f"{NAME}-{release.name}" / NAME
    if args.step == "run":
        with Engine(binary(), builds=2, stores=args.stores, checkout=args.checkout) as engine:
            note = {"engine": engine.commit, "engine_sha256": engine.digest(), "platform": f"{platform.system()} {platform.machine()}"}
            with companies(engine, release.populations, args.lab or args.checkout) as source:
                if not run(source, release, out, drives(args.model), note, source.drawn and source.drawn.units, args.workers):
                    raise SystemExit("Stopped before the end. The same command goes on.")
        return
    split = Split(out)
    result = {"release": release.digest(), "model": args.model, "arms_of": {n: asdict(a) for n, a in ARMS.items()}, **compare({n: measured(split, n) for n in names(args.model)}, args.model)}
    write_json(out / f"{args.model}.json", result)
    (out / f"{args.model}.md").write_text(table(result) + "\n", encoding="utf-8")
    print(table(result))


if __name__ == "__main__":
    main()
