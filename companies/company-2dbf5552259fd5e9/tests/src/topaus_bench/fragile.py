"""The side study: does a shock break a company that is already close to the edge?

    python -m topaus_bench.fragile --config releases/fragile.json

Plain companies are screened first. A fragile one has at most so many months of runway on some day of the window,
and its shock starts on the first such day. Each is matched with a company of its kind that stayed above a longer
runway throughout the window, struck on the same day by the same shock. The start therefore depends on the
company's state, which is right for this question and for no other: the benchmark's own starts never do."""
from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from itertools import product
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

from topaus_bench.chains import chain, runway_months, shortfall
from topaus_bench.design import Plant, draw
from topaus_bench.run import write_json
from topaus_bench.signals import outcomes
from topaus_bench.source import CompanySource, PlantRefused

BREAKS = ("company-closed", "cut-decided", "raise-failed")
STRATA = ("fragile", "sound")


@dataclass(frozen=True)
class Study:
    name: str
    status: str
    question: str
    recipes: tuple[str, ...]
    horizon: int
    runway_months: tuple[float, float]
    window: tuple[int, int]
    strengths: tuple[float, ...]
    duration: int
    families: int
    screened_at_most: int
    problems: tuple[str, ...] = ("delivery-shock",)
    populations: dict[str, str] | None = None    # see `design.Release`
    sound_above: float | None = None              # months of runway; None is the most a fragile company may have

    @classmethod
    def read(cls, path: Path) -> Study:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in data.items()})


def verdict(months: np.ndarray, study: Study) -> dict:
    """Whether a plain company was fragile in the window, from which day, or sound throughout."""
    (low, high), (first, last) = study.runway_months, study.window
    seen = months[first:last + 1]
    inside = np.flatnonzero((seen >= low) & (seen <= high))
    return {"start": first + int(inside[0]) if len(inside) else None, "sound": bool((seen > (study.sound_above or high)).all()),
            "least": float(seen.min()) if np.isfinite(seen.min()) else None}


def screen(source: CompanySource, study: Study, recipe: str, pool: ThreadPool) -> list[dict]:
    """Plain companies in a fixed order, until there are enough of both or the limit is reached."""
    def one(i: int) -> dict:
        number = draw(b"development", f"{study.name}/{recipe}/{i}", "company")
        plain = source.record(recipe, number, study.window[1] + 1, None, "twin")
        return {"index": i, "draw": number, **verdict(runway_months(plain), study)}

    seen: list[dict] = []
    while len(seen) < study.screened_at_most:
        seen += pool.map(one, range(len(seen), min(len(seen) + 60, study.screened_at_most)), chunksize=1)
        if min(sum(s["start"] is not None for s in seen), sum(s["sound"] for s in seen)) >= study.families:
            break
    return seen


def matched(study: Study, recipe: str, seen: Iterable[dict]) -> list[dict]:
    """The families: each fragile company, and a sound one struck on the same day by the same shock."""
    seen, shocks = list(seen), list(product(study.strengths, study.problems))
    fragile, sound = [s for s in seen if s["start"] is not None], [s for s in seen if s["sound"]]
    out = []
    for i, (weak, strong) in enumerate(zip(fragile[:study.families], sound, strict=False)):
        strength, problem = shocks[i % len(shocks)]
        for stratum, company in zip(STRATA, (weak, strong), strict=True):
            out.append({"id": f"{recipe}-{i:03d}-{stratum}", "recipe": recipe, "stratum": stratum, "pair": i, "draw": company["draw"],
                        "plant": Plant(problem, 0, weak["start"], study.duration, strength=strength)})
    return out


def measure(source: CompanySource, study: Study, family: dict) -> dict:
    plant = family["plant"]
    said = {**family, "plant": asdict(plant)}
    try:
        truth = source.truth(family["recipe"], family["draw"], study.horizon, plant)
    except PlantRefused as error:
        return {**said, "refused": str(error)}
    teams = {s.team for s in truth.teams}
    records = {side: source.record(family["recipe"], family["draw"], study.horizon, plant, side) for side in ("planted", "twin")}
    shown = {side: {k: [None if np.isnan(x) else x for x in v.tolist()] for k, v in outcomes(r, teams).items() if k in ("revenue", "people")}
             for side, r in records.items()}
    return {**said, "refused": None, "identical": truth.identical,
            "events": {side: [e for e in rows if e["day"] >= plant.start] for side, rows in truth.events.items()},
            "gaps": {k: shortfall(shown, k, plant.start) for k in ("revenue", "people")},
            "chain": chain(records["planted"], records["twin"], plant.start, {s.team for s in truth.teams if s.on(plant.start)})}


def cell(families: list[dict]) -> dict:
    """One line of the table: events on one side and not the other, and the tail of the gaps."""
    built = [f for f in families if f["refused"] is None]

    def compare(kinds: tuple[str, ...]) -> dict:
        has = {side: [any(e["kind"] in kinds for e in f["events"][side]) for f in built] for side in ("planted", "twin")}
        mine = sum(p and not t for p, t in zip(has["planted"], has["twin"], strict=True))
        other = sum(t and not p for p, t in zip(has["planted"], has["twin"], strict=True))
        return {"planted_only": mine, "twin_only": other, "both": sum(map(all, zip(has["planted"], has["twin"], strict=True))),
                "p": float(binomtest(mine, mine + other).pvalue) if mine + other else None}

    def tail(name: str) -> dict | None:
        found = [f["gaps"][name][0] for f in built]
        return dict(zip(("p50", "p90", "p99", "max"), [*np.percentile(found, [50, 90, 99]).tolist(), max(found)], strict=True)) if found else None

    return {"families": len(families), "built": len(built), "any_break": compare(BREAKS), **{k: compare((k,)) for k in (*BREAKS, "raise-started")},
            "revenue": tail("revenue"), "people": tail("people")}


def summarise(study: Study, screened: dict[str, list[dict]], families: list[dict]) -> dict:
    groups = {}
    for recipe in study.recipes:
        for stratum in STRATA:
            of = [f for f in families if (f["recipe"], f["stratum"]) == (recipe, stratum)]
            for strength in (None, *study.strengths):
                groups[f"{recipe} | {stratum} | {'all' if strength is None else f'{strength:g}x'}"] = cell(
                    [f for f in of if strength in (None, f["plant"]["strength"])])
            for problem in study.problems if len(study.problems) > 1 else ():
                groups[f"{recipe} | {stratum} | {problem}"] = cell([f for f in of if f["plant"]["problem"] == problem])
    return {"study": asdict(study), "cells": groups, "screened": {r: {
        "companies": len(s), "fragile": sum(x["start"] is not None for x in s), "sound": sum(x["sound"] for x in s),
        "least_runway": min((x["least"] for x in s if x["least"] is not None), default=None)} for r, s in screened.items()}}


def table(result: dict) -> str:
    lines = ["| Kind, state, strength | Built | Closure, cut or failed raise: planted only / twin only / both | p | Closed | Cut | Raise failed "
             "| Raise started | Revenue gap p50 / p90 / p99 / max | People gap p50 / p90 / p99 / max |",
             "| :-- | --: | :-- | --: | :-- | :-- | :-- | :-- | :-- | :-- |"]
    three = lambda c: f"{c['planted_only']} / {c['twin_only']} / {c['both']}"  # noqa: E731
    tail = lambda t: " / ".join(f"{v:.1%}" for v in t.values()) if t else "none"  # noqa: E731
    for name, c in result["cells"].items():
        p = c["any_break"]["p"]
        lines.append(f"| {name.replace(' | ', ', ')} | {c['built']} of {c['families']} | {three(c['any_break'])} | {'' if p is None else f'{p:.2g}'} "
                     f"| {three(c['company-closed'])} | {three(c['cut-decided'])} | {three(c['raise-failed'])} | {three(c['raise-started'])} "
                     f"| {tail(c['revenue'])} | {tail(c['people'])} |")
    for recipe, s in result["screened"].items():
        least = "never burned cash" if s["least_runway"] is None else f"{s['least_runway']:.1f} months"
        lines.append(f"\n{recipe}: {s['companies']} plain companies screened, {s['fragile']} fragile, {s['sound']} sound; shortest runway in the window: {least}.")
    return "\n".join(lines)


def run(source: CompanySource, study: Study, out: Path, workers: int = 1, say: Callable[[str], None] = print) -> dict:
    """Screen, build and read. Finished steps are kept, so the same command goes on."""
    if (kept := out / "study.json").exists() and Study.read(kept) != study:
        raise ValueError(f"{out} holds another study")
    write_json(kept, asdict(study))
    screened, families = {}, []
    with ThreadPool(workers) as pool:
        for recipe in study.recipes:
            path = out / "screened" / f"{recipe}.json"
            if not path.exists():
                write_json(path, screen(source, study, recipe, pool))
            screened[recipe] = json.loads(path.read_text(encoding="utf-8"))
            say(f"{recipe}: {len(screened[recipe])} screened")

            def one(family: dict) -> dict:
                file = out / "families" / f"{family['id']}.json"
                if not file.exists():
                    write_json(file, measure(source, study, family))
                return json.loads(file.read_text(encoding="utf-8"))

            families += pool.map(one, matched(study, recipe, screened[recipe]), chunksize=1)
    result = summarise(study, screened, families)
    write_json(out / "results.json", result)
    (out / "table.md").write_text(table(result) + "\n", encoding="utf-8")
    return result


def main() -> None:
    from topaus_bench.populations import companies
    from topaus_bench.source import Engine, binary

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    study = Study.read(args.config)
    with Engine(binary(), builds=args.workers, stores=args.stores, checkout=args.checkout) as engine:
        write_json(args.out / study.name / "engine.json", {"engine": engine.commit, "engine_sha256": engine.digest()})
        with companies(engine, study.populations, args.lab or args.checkout) as source:
            print(table(run(source, study, args.out / study.name, args.workers)))


if __name__ == "__main__":
    main()
