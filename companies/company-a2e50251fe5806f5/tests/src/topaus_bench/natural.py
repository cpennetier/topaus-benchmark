"""What companies do by themselves: the changes an untouched company makes that look like a planted problem.

    python -m topaus_bench.natural --config releases/calibrated-survey.json --count 100

A problem is planted in a kind of company only at strengths that untouched companies of that kind do not reach. For each problem,
the signal it moves (`signals.Watch.counts`) is read over every 90 days against all the days before. A stretch counts as a
natural change when it is worse than chance explains, one time in ten thousand after paying for the teams looked at: so chance itself
flags next to no company. Its size is how many times worse it was. Beside it stands the dispersion: how uneven the signal is over
blocks of 60 days, where 1 is as even as coin tosses.

The rule is on all the problems of a kind together. Of the untouched companies, those that reach any strength planted in their kind, for
any of its problems, must be so few that the upper end of the 95% interval stays under half the false-alarm budget. Where they are more, the
weakest strength of the problem that flags most is dropped, and again until the rule holds. It was fixed before any language model was read under it."""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from topaus_bench.design import PROBLEMS, Release, draw
from topaus_bench.record import Record
from topaus_bench.signals import FEWER, WINDOWS, Watch
from topaus_bench.source import CompanySource, Engine, Unreadable, binary
from topaus_bench.stats import share_interval

STRETCH, EVERY = 90, 5      # days a change must last to count, and between the days on which one is looked for
SURE = 0.0001               # how rarely chance alone would do it
RARE = 0.05                 # half the false-alarm budget: the most that the upper end of the interval may be, for all problems of a kind together
LARGEST = 100.0             # what is written when nothing at all happened for a stretch
BLOCK = 60
USUAL = (1.5, 2.0, 3.0, 6.0)       # the strengths shown of a problem that the release does not plant in a kind
assert STRETCH in WINDOWS


def swings(record: Record, problems: Sequence[str] = tuple(PROBLEMS), homes: Mapping[int, int] | None = None) -> dict[str, dict]:
    """For each problem whose signal this company moved by itself: the first day that proves it, the first day of that stretch, and the
    largest size it reached. A careful reader may see it before it is proven."""
    if record.days < 2 * STRETCH:
        return {}
    watch, out = Watch(record, range(2 * STRETCH, record.days + 1, EVERY), homes), {}
    for problem in problems:
        _, born, events, chances = watch.counts(problem)
        if not len(born):
            continue
        (x1, x0), (n1, n0) = watch.split(events, STRETCH), watch.split(chances, STRETCH)
        tail = watch.tail(problem, x1, x0, n1, n0, STRETCH) * (born[:, None] < watch.days).sum(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            size = (x0 / n0) / (x1 / n1) if problem in FEWER else (x1 / n1) / (x0 / n0)
        size = np.where((tail <= SURE) & (n1 > 0) & (n0 > 0) & (x0 > 0), np.minimum(np.nan_to_num(size, posinf=LARGEST), LARGEST), 0.0).max(axis=0)
        if size.max() > 1:
            day = int(watch.days[(size > 1).argmax()])
            out[problem] = {"since": day - STRETCH, "day": day, "size": round(float(size.max()), 2)}
    return out


def dispersion(record: Record, problem: str) -> float | None:
    """The variance of the signal over blocks of days, as a multiple of what even chances give. The middle place's, where there are several."""
    _, _, events, chances = Watch(record, [record.days]).counts(problem)
    blocks, found = record.days // BLOCK, []
    for x, n in zip(events, chances, strict=True):
        x, n = (v[: blocks * BLOCK].reshape(blocks, BLOCK).sum(axis=1) for v in (x, n))
        if x.sum() < blocks or (n > 0).sum() < blocks / 2:
            continue
        rate = x.sum() / n.sum()
        mean, some = n * rate, n > 0
        spread = mean * (1 - rate) if problem in ("customers-harder-to-keep", "delivery-shock", "service-shock", "service-cost-jump") else mean
        if (spread[some] > 0).all():
            found.append(float((((x - mean) ** 2)[some] / spread[some]).sum() / (some.sum() - 1)))
    return float(np.mean(found)) if found else None


def reaches(own: Mapping[str, Mapping], least: Mapping[str, float]) -> list[str]:
    """The problems for which a company changed by itself as much as the weakest strength planted in its kind."""
    return sorted(p for p, s in least.items() if own.get(p, {"size": 0.0})["size"] >= s)


def stands_apart(own: Mapping[str, Mapping], release: Release, recipe: str) -> list[str]:
    """What a company did by itself as strongly as this release plants it in companies of its kind. Such a company is neither quiet nor struck."""
    return reaches(own, {p: min(d["size"] for d in release.doses(p, recipe).values()) for p in release.possible(recipe) if release.problems[p]["measure"] == "strength"})


def admit(companies: Sequence[Mapping[str, Mapping]], strengths: Mapping[str, Sequence[float]]) -> tuple[dict[str, list[float]], list[dict]]:
    """The strengths of each problem that may be planted together in one kind of company, and what was dropped, in order."""
    left, steps = {p: sorted(s) for p, s in strengths.items() if s}, []
    while left:
        flagged = [reaches(own, {p: s[0] for p, s in left.items()}) for own in companies]
        count = sum(map(bool, flagged))
        upper = share_interval(count, len(companies))[1]
        if upper < RARE:
            break
        # The problem that flags the most companies gives up its weakest strength.
        most = min(left, key=lambda p: (-sum(p in f for f in flagged), p))
        steps.append({"problem": most, "strength": left[most].pop(0), "flagged": count, "upper": upper})
        if not left[most]:
            del left[most]
    return left, steps


def measure(source: CompanySource, release: Release, count: int) -> dict:
    """The table of admission, kind by kind, on untouched companies of their own."""
    out = {}
    for recipe in sorted(release.recipes):
        own, uneven = [], {p: [] for p in PROBLEMS}
        for i in range(count):
            try:
                record = source.record(recipe, draw(b"natural", f"{recipe}/{i}", "company"), release.horizon, None, "twin")
            except Unreadable:
                continue
            own.append(swings(record))
            for problem in PROBLEMS:
                if (d := dispersion(record, problem)) is not None:
                    uneven[problem].append(d)
        asked = {p: sorted(d["size"] for d in release.doses(p, recipe).values()) for p in release.possible(recipe)}
        left, steps = admit(own, asked)
        flagged = sum(bool(reaches(o, {p: s[0] for p, s in left.items()})) for o in own)
        out[recipe] = {"companies": len(own), "together": {"flagged": flagged, "interval": share_interval(flagged, len(own))}, "dropped": steps, "own": own, "problems": {
            p: {"dispersion": float(np.median(uneven[p])) if uneven[p] else None, "admitted": left.get(p, []) if p in asked else None,
                "reach": {f"{s:g}x": sum(o.get(p, {"size": 0.0})["size"] >= s for o in own) for s in strengths}}
            for p, strengths in {**dict.fromkeys(PROBLEMS, USUAL), **asked}.items()}}
    return {"stretch": STRETCH, "sure": SURE, "rare": RARE, "kinds": out}


def table(found: Mapping) -> str:
    lines = ["| Kind | Problem | Dispersion | Untouched companies that reach each strength | Planted at |", "| :-- | :-- | --: | :-- | :-- |"]
    for recipe, r in found["kinds"].items():
        for problem, p in sorted(r["problems"].items()):
            lines.append(f"| {recipe} | {problem} | {'none' if p['dispersion'] is None else format(p['dispersion'], '.1f')} "
                         f"| {', '.join(f'{s}: {k}' for s, k in p['reach'].items())} of {r['companies']} | {'not in the release' if p['admitted'] is None else ', '.join(f'{s:g}x' for s in p['admitted']) or 'refused'} |")
        low, high = r["together"]["interval"]
        lines.append(f"| {recipe} | all together | | {r['together']['flagged']} of {r['companies']} ({low:.1%} to {high:.1%}) | |")
    return "\n".join(lines)


def main() -> None:
    from topaus_bench.populations import companies

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--count", type=int, default=100, help="untouched companies of each kind")
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path)
    args = parser.parse_args()
    release = Release.read(args.config)
    with Engine(binary(), stores=args.stores, checkout=args.checkout) as engine, companies(engine, release.populations, args.lab or args.checkout) as source:
        found = {"engine": engine.commit, **measure(source, release, args.count)}
    path = args.out / "natural" / "results.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, sort_keys=True), encoding="utf-8")
    print(table(found))


if __name__ == "__main__":
    main()
