"""The third run, as PROTOCOL.md, section 10, fixes its analyses in the entry of 30 December 2026: a model's two halves of the list, and a model with and
without the task parameters. No engine and no model. A run that is not whole is refused before any answer is read.

    python3 -m topaus_bench.third join --base A --from FOLDER NAME[,NAME...] ... --out JOINED      one folder that the scorer reads as it is
    python3 -m topaus_bench.third halves --name NAME --first FOLDER --second FOLDER --out FILE
    python3 -m topaus_bench.third words --pair NAME FOLDER NAME FOLDER ... --out FILE               with the parameters, then without
    python3 -m topaus_bench.third again --watch NAME FOLDER (three times) --out FILE                two earlier watches of one model, then the new one
    python3 -m topaus_bench.third baselines --run JOINED --answers FOLDER --name NAME --out FILE    a scored model beside the informed and the trained program

A FOLDER is that of a split. Only totals are written."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
from scipy.stats import binom

from topaus_bench import informed, learned, scoring, stats
from topaus_bench.answers import Answers
from topaus_bench.design import SIDES
from topaus_bench.lost import losses
from topaus_bench.results import Split
from topaus_bench.run import write_json

ROOT = Path(__file__).resolve().parents[2]
BOUND = ROOT / "releases" / "panel-commitment.json"
MEASURES = ("in_time", "false_alarms", "before_the_end")
LEVEL = 0.05
MORE = 2                 # companies by which a third watch may disagree more than the first two do, before a caution is printed
KEPT = {"informed": ROOT / "data" / "informed-sealed.json", "trained": ROOT / "data" / "trained-sealed.json"}


def mcnemar(one: int, other: int) -> float:
    """The exact two-sided p-value: without a difference, a company on which only one of the two is right is as likely to be either's."""
    return min(1.0, 2 * float(binom.cdf(min(one, other), one + other, 0.5))) if one + other else 1.0


def holm(values: Mapping[str, float]) -> dict[str, float]:
    """The p-values of a family, corrected step by step from the smallest."""
    out, least = {}, 0.0
    for i, name in enumerate(sorted(values, key=values.__getitem__)):
        out[name] = least = max(least, min(1.0, (len(values) - i) * values[name]))
    return out


def apart(first: Sequence[bool], second: Sequence[bool], resamples: int, seed: int = 0) -> dict:
    """The share of the second less that of the first, two groups of companies, with an interval that resamples each group by itself."""
    a, b = (np.asarray(v, dtype=float) for v in (first, second))
    rng = np.random.default_rng(seed)
    again = [v[rng.integers(0, len(v), (resamples, len(v)))].mean(axis=1) for v in (a, b)]
    low, high = np.quantile(again[1] - again[0], [0.025, 0.975])
    return {"value": float(b.mean() - a.mean()), "low": float(low), "high": float(high)}


def middle(days: Sequence[float]) -> float | None:
    """The middle delay, a company without a right first alarm coming last; None where the middle is one of those."""
    half = float(np.median(days)) if len(days) else float("inf")
    return half if np.isfinite(half) else None


def qualifying(split: Split) -> set[str]:
    """The episodes that a language model is sent to, over all the companies built."""
    return {split.episodes(n)[side] for n, f in split.families.items()
            if (side := f["family"]["shown"]) in SIDES and f["family"]["half"] == "evaluation" and not split.own(n) and not (f["identical"] and side == "planted")}


def met(split: Split, name: str) -> set[str]:
    return {p.stem for p in (split.directory / "episodes" / name).glob("*.json")}


def given_up(split: Split, name: str) -> set[str]:
    """The companies lost twice, or ended by a foreign tool; the record must agree with itself."""
    losses(split.directory)
    return set(json.loads((split.directory / "manifest.json").read_text(encoding="utf-8")).get("lost", {}).get(name, ()))


def bound(folder: Path, commitment: Path = BOUND) -> tuple[Split, dict]:
    """A folder of the committed release and engine, with the frozen levels at which the readable days are set."""
    said, made = (json.loads(p.read_text(encoding="utf-8")) for p in (commitment, folder / "manifest.json"))
    frozen = (folder.parent / "frozen.json").read_bytes()
    right = {"release": made["release"] == said["release"], "engine": (made["engine"], made["engine_sha256"]) == (said["engine"], said["engine_sha256"]),
             "frozen levels": hashlib.sha256(frozen).hexdigest() == said["frozen_sha256"]}
    if other := [k for k, same in right.items() if not same]:
        raise ValueError(f"{folder}: not the committed {', '.join(other)}")
    return Split(folder), json.loads(frozen)["levels"]


def same(a: Split, b: Split) -> None:
    """The same companies on both sides, in every field of their definition."""
    if {n: (f["family"], f["plant"]) for n, f in a.families.items()} != {n: (f["family"], f["plant"]) for n, f in b.families.items()}:
        raise ValueError("the two folders do not hold the same companies")


def read(split: Split, name: str, levels: Mapping, only: set[str]) -> dict[str, dict[str, float]]:
    """What one model did on these episodes, by the alarms it declares, as said: a value for each company, measure by measure, and the delays."""
    planted, quiet = split.cases(name, split.times(levels), "evaluation")
    out: dict[str, dict[str, float]] = {m: {} for m in (*MEASURES, "delay")}
    for case in planted:
        if split.episodes(case.family)["planted"] in only:
            o = scoring.judge(case, None)
            out["before_the_end"][case.family] = o.by_end_as_said
            if scoring.counted(case):
                out["in_time"][case.family] = o.timely_as_said
                out["delay"][case.family] = float("inf") if o.delay is None else o.delay
    for case in quiet:
        if case.kind == "twin" and split.episodes(case.family)["twin"] in only:
            out["false_alarms"][case.cluster] = scoring.first_alarm(case.said, None) is not None
    return out


def _count(values: Mapping[str, float]) -> dict:
    return {"count": int(sum(values.values())), "of": len(values)}


def halves(name: str, first: Split, second: Split, levels: Mapping) -> dict:
    """One model on two parts of the list, which together must be every company that a model is sent to."""
    same(first, second)
    a, b, lost = met(first, name), met(second, name), given_up(first, name) | given_up(second, name)
    if a & b or a | b | lost != qualifying(second):
        raise ValueError(f"{name}: the two parts are not the whole list, once each: {len(a)} and {len(b)} met, {len(lost)} given up, of {len(qualifying(second))}")
    one, two = read(first, name, levels, a), read(second, name, levels, b)
    return {"name": name, "companies": [len(a), len(b)], "given_up": len(lost),
            "measures": {m: {"first": _count(one[m]), "second": _count(two[m]), "second_less_first": apart(list(one[m].values()), list(two[m].values()), second.release.resamples)} for m in MEASURES},
            "median_delay": {"first": middle(list(one["delay"].values())), "second": middle(list(two["delay"].values()))}}


def words(pairs: Sequence[tuple[str, Split, str, Split]], levels: Mapping, only: set[str] | None = None) -> dict:
    """Each model without the parameters less the same model with them, on the companies that both watches met. Every pair must be whole before one is read.

    The list is the companies that every model of the pairs met with the registered words: a model whose usual watch met more of them is read on the list alone.
    With `only`, the same figures on those of the companies met that it names, once the pairs are whole on the whole list."""
    on = {}
    for usual, there, _, here in pairs:
        same(there, here)
    listed = set.intersection(*(met(there, usual) for usual, there, _, _ in pairs))
    for usual, there, bare, here in pairs:
        b, lost = met(here, bare), given_up(here, bare) | given_up(there, usual)
        if not b <= listed or not listed - b <= lost:
            raise ValueError(f"{bare}: {len(b)} companies met and {len(lost)} given up, of the {len(listed)} that every model met with the registered words")
        on[bare] = b if only is None else b & only, len(listed - b)
    out: dict = {"pairs": {}}
    for usual, there, bare, here in pairs:
        both, left = on[bare]
        a, b = read(there, usual, levels, both), read(here, bare, levels, both)
        rows = {}
        for m in MEASURES:
            only = [sum(bool(x[f]) and not y[f] for f in x) for x, y in ((a[m], b[m]), (b[m], a[m]))]
            rows[m] = {"with": _count(a[m]), "without": _count(b[m]), "only_with": only[0], "only_without": only[1], "p": mcnemar(*only),
                       "without_less_with": stats.paired_interval({k: float(v) for k, v in b[m].items()}, {k: float(v) for k, v in a[m].items()}, here.release.resamples)}
        out["pairs"][bare] = {"with_name": usual, "companies": len(both), "left_out": left, "measures": rows,
                              "median_delay": {"with": middle(list(a["delay"].values())), "without": middle(list(b["delay"].values()))}}
    for m in MEASURES:
        for bare, p in holm({bare: row["measures"][m]["p"] for bare, row in out["pairs"].items()}).items():
            out["pairs"][bare]["measures"][m] |= {"p_holm": p, "differs": p < LEVEL}
    return out


def watched(split: Split, name: str, levels: Mapping, only: set[str]) -> dict[str, dict]:
    """What one watch of each company came to: an alarm or none, the problem its first alarm named, and whether it was in time; None where that cannot be."""
    planted, quiet = split.cases(name, split.times(levels), "evaluation")
    out = {}
    for case in (*planted, *(q for q in quiet if q.kind == "twin")):
        struck = isinstance(case, scoring.Planted)
        episode, day = split.episodes(case.family)["planted" if struck else "twin"], scoring.first_alarm(case.said, None)
        if episode in only:
            out[episode] = {"struck": struck, "alarm": day is not None, "named": None if day is None else scoring._name(case.said, day),
                            "in_time": scoring.judge(case, None).timely_as_said if struck and scoring.counted(case) else None}
    return out


def again(watches: Sequence[tuple[str, Split]], levels: Mapping) -> dict:
    """Three watches of the same companies by one model, the third under another version of its program: how often each two disagree. No test."""
    (_, first), (second, there), (third, here) = watches
    for _, split in watches[:2]:
        same(split, here)
    lost, on = given_up(here, third), met(there, second)
    now = met(here, third)
    if not now <= on or on - now != lost & on or not on <= met(first, watches[0][0]):
        raise ValueError(f"{third}: {len(now)} companies met and {len(lost)} given up, of the {len(on)} that {second} met")
    said = [watched(split, name, levels, now) for name, split in watches]
    if len({frozenset(one) for one in said}) != 1:
        raise ValueError("the three watches are not of the same companies")
    points = ("alarm", "named", "in_time")
    pairs = {}
    for label, a, b in (("first and second", 0, 1), ("first and third", 0, 2), ("second and third", 1, 2)):
        x, y = said[a], said[b]
        readable = [e for e in x if x[e]["in_time"] is not None]
        pairs[label] = {"disagree": sum(any(x[e][p] != y[e][p] for p in points) for e in x), "of": len(x),
                        "same": {p: {"count": sum(x[e][p] == y[e][p] for e in (readable if p == "in_time" else x)), "of": len(readable if p == "in_time" else x)} for p in points}}
    usual = pairs["first and second"]["disagree"]
    each = [{"name": name, "in_time": sum(bool(r["in_time"]) for r in rows.values()), "readable": sum(r["in_time"] is not None for r in rows.values()),
             "false_alarms": sum(r["alarm"] for r in rows.values() if not r["struck"]), "quiet": sum(not r["struck"] for r in rows.values())} for (name, _), rows in zip(watches, said, strict=True)]
    return {"companies": len(now), "left_out": len(on - now), "watches": each, "pairs": pairs, "caution": all(pairs[p]["disagree"] > usual + MORE for p in ("first and third", "second and third"))}


def baselines(run: Path, answers: Path, name: str, kept: Mapping[str, Path] = KEPT, unmoved: str = "opus-graded", levels: Mapping[str, Path] | None = None) -> dict:
    """A model of a joined and scored run beside the informed and the trained program, from what these said when they read the companies. `unmoved` met the same
    companies when they were read, so its rows must come out as they were kept."""
    files = levels or {"informed": informed.LEVEL, "trained": learned.LEVEL, "rates": learned.MATCHED}
    of, was = ({k: json.loads(p.read_text(encoding="utf-8")) for k, p in found.items()} for found in (files, kept))
    digest = lambda k: hashlib.sha256(files[k].read_bytes()).hexdigest()  # noqa: E731
    if (was["informed"]["level_sha256"], was["trained"]["level_sha256"], was["trained"]["rates_sha256"]) != (digest("informed"), digest("trained"), digest("rates")):
        raise ValueError("the programs' levels are not those of their readings")
    stored = sorted((answers / informed.REGISTERED).glob("*.npz"))
    for path in stored:
        a, b = Answers.read(path), Answers.read(run / "programs" / informed.REGISTERED / path.name)
        if not all(np.array_equal(getattr(a, k), getattr(b, k)) for k in ("level", "what", "since", "teams", "alarm", "chances")):
            raise ValueError("the registered program's saved answers are not those stored with the companies")
    split, there = Split(run), {p.stem for p in stored}
    need = met(split, name) | met(split, unmoved)
    for program in (informed.NAME, learned.NAME):
        there &= {p.stem for p in (answers / program).glob("*.npz")}
    if not need or not need <= there:
        raise ValueError(f"{len(need - there)} companies that a model met have no saved answer")
    models = (unmoved, name)
    rows = {"informed": informed.beside(run, models, answers, of["informed"]), "trained": learned.beside(run, models, answers, of["trained"], of["rates"])}
    if other := [k for k in rows if json.loads(json.dumps(rows[k][unmoved])) != was[k]["models"][unmoved]]:
        raise ValueError(f"the rows of {unmoved} beside the {' and the '.join(other)} program do not come out as they were read")
    return {"name": name, "unmoved": unmoved, **{k: rows[k][name] for k in rows}, "word_beside_the_trained": learned.word(rows["trained"][name]["in_time"]["deciding"])}


def join(base: Path, sources: Sequence[tuple[Path, Sequence[str]]], out: Path) -> dict:
    """A folder that holds the companies and programs of `base` and the episodes of models of several runs, for the scorer. A model may come in parts."""
    if out.exists():
        raise ValueError(f"{out} is there already")
    here, shown = Split(base), qualifying(Split(base))
    kept: dict[str, dict[str, Path]] = {}
    lost: dict[str, set[str]] = {}
    for folder, names in sources:
        split = Split(folder)
        same(here, split)
        for name in names:
            mine = {p.stem: p for p in (folder / "episodes" / name).glob("*.json")}
            if mine.keys() & kept.get(name, {}).keys():
                raise ValueError(f"{name}: a company stands in two of the parts")
            kept.setdefault(name, {}).update(mine)
            lost.setdefault(name, set()).update(given_up(split, name))
    if short := [n for n in kept if kept[n].keys() | lost[n] != shown]:
        raise ValueError(f"not whole: {', '.join(short)}")
    out.mkdir(parents=True)
    for part in ("truth", "programs"):
        shutil.copytree(base / part, out / part)
    for name in ("release.json", "engine.json"):
        shutil.copyfile(base / name, out / name)
    shutil.copyfile(base.parent / "frozen.json", out.parent / "frozen.json")
    for name, episodes in kept.items():
        (out / "episodes" / name).mkdir(parents=True)
        for stem, path in episodes.items():
            shutil.copyfile(path, out / "episodes" / name / f"{stem}.json")
    for folder, names in sources:
        for name in names:
            for path in (folder / "lost" / name).glob("*.json"):
                (out / "lost" / name).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, out / "lost" / name / path.name)
    made = {k: v for k, v in json.loads((base / "manifest.json").read_text(encoding="utf-8")).items() if k not in ("lost", "unfinished", "stopped", "sent_to")}
    gone = {n: sorted(v) for n, v in sorted(lost.items()) if v}
    write_json(out / "manifest.json", {**made, **({"lost": gone} if gone else {}), "models": sorted(kept)})
    return {n: len(e) for n, e in sorted(kept.items())}


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m topaus_bench.third", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    does = parser.add_subparsers(dest="does", required=True)
    one = does.add_parser("join")
    one.add_argument("--base", type=Path, required=True)
    one.add_argument("--from", dest="sources", nargs=2, action="append", required=True, metavar=("FOLDER", "NAMES"))
    two = does.add_parser("halves")
    two.add_argument("--name", required=True)
    two.add_argument("--first", type=Path, required=True)
    two.add_argument("--second", type=Path, required=True)
    three = does.add_parser("words")
    three.add_argument("--pair", nargs=4, action="append", required=True, metavar=("NAME", "FOLDER", "WITHOUT", "ITS_FOLDER"))
    three.add_argument("--only", type=Path, help="a JSON list of companies: the same figures on these alone")
    four = does.add_parser("again")
    four.add_argument("--watch", nargs=2, action="append", required=True, metavar=("NAME", "FOLDER"))
    five = does.add_parser("baselines")
    five.add_argument("--run", type=Path, required=True)
    five.add_argument("--answers", type=Path, required=True)
    five.add_argument("--name", required=True)
    for each in (one, two, three, four, five):
        each.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error(f"{args.out} is there already: it is computed once")
    if args.does == "join":
        print(join(args.base, [(Path(folder), names.split(",")) for folder, names in args.sources], args.out))
        return
    if args.does == "halves":
        (first, _), (second, levels) = bound(args.first), bound(args.second)
        found = halves(args.name, first, second, levels)
    elif args.does == "baselines":
        bound(args.run)
        found = baselines(args.run, args.answers, args.name)
    elif args.does == "again":
        if len(args.watch) != 3:
            parser.error("three watches: the two earlier ones, then the new one")
        opened = {folder: bound(Path(folder)) for _, folder in args.watch}
        found = again([(name, opened[folder][0]) for name, folder in args.watch], next(iter(opened.values()))[1])
    else:
        opened = {folder: bound(Path(folder)) for pair in args.pair for folder in (pair[1], pair[3])}
        only = set(json.loads(args.only.read_text(encoding="utf-8"))) if args.only else None
        found = words([(a, opened[there][0], b, opened[here][0]) for a, there, b, here in args.pair], next(iter(opened.values()))[1], only)
    write_json(args.out, found)
    print(json.dumps(found, indent=1))


if __name__ == "__main__":
    main()
