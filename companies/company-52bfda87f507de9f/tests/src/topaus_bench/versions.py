"""Two versions of the words, met by the same model in the same companies: what each did, and the difference company by company.

    python -m topaus_bench.versions price RUN USUAL OTHER                  the first ten watches: tokens and minutes, no answer
    python -m topaus_bench.versions read RUN USUAL OTHER --frozen FILE     everything, once every watch is done

RUN is the folder of the split. Exploratory: PROTOCOL.md, section 10, 25 December 2026. Every verdict is the scorer's (`scoring.judge`), by the alarms
the model declares. `read` writes `versions.json` in RUN and nothing else."""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from topaus_bench import stats
from topaus_bench.results import Split
from topaus_bench.run import write_json
from topaus_bench.scoring import counted, first_alarm, judge, Planted

ENOUGH = 8                                   # more companies handled right, or fewer false alarms: the rule for going on
FIRST = 10                                   # watches after which the price is read
TWICE = {"tokens": 25e6, "minutes": 19.2}    # twice what the design counted for a watch of Haiku
COUNTS = {"right": "handled right", "in_time": "named in time", "by_end": "named before the end", "false_alarm": "healthy companies alarmed",
          "early": "alarmed before the start", "wrong": "a wrong name first"}


def spent(episode: Mapping) -> dict:
    """What one watch took. An action is a call of a tool, accepted or not."""
    session = episode["session"]
    return {"looks": len(episode["reports"]), "actions": sum(len(t["calls"]) for t in session["turns"]), "tokens": sum(session["usage"].values()),
            "written": session["usage"]["output_tokens"], "minutes": session["seconds"] / 60, "ended": session["ended"]}


def price(run: Path, names: Sequence[str], most: Mapping[str, float] = TWICE) -> dict:
    """What the first watches took, in the order they ended. It opens no answer."""
    paths = sorted((p for n in names for p in (run / "episodes" / n).glob("*.json")), key=lambda p: p.stat().st_mtime)[:FIRST]
    took = [spent(json.loads(p.read_text(encoding="utf-8"))) for p in paths]
    means = {k: float(np.mean([t[k] for t in took])) for k in TWICE} if took else {}
    return {"watches": len(took), **means, "stop": len(took) == FIRST and any(means[k] > most[k] for k in TWICE)}


def watched(split: Split, name: str, levels: Mapping) -> dict[str, dict]:
    """What one version did in every company it met."""
    planted, quiet = split.cases(name, split.times(levels), "evaluation")
    out = {}
    for case in (*planted, *(q for q in quiet if q.kind == "twin")):
        if not split.shown(case):
            continue
        family = split.families[case.family]
        struck = isinstance(case, Planted)
        rang = first_alarm(case.said, None)
        what = None if rang is None else case.said.problems[case.said.what[np.searchsorted(case.said.days, rang)]]
        row = {"family": case.family, "recipe": case.recipe, "people": family["people"]["company"], "alarm": rang, "named": what}
        if struck:
            o = judge(case, None)
            row |= {"problem": case.problem, "start": case.times.start, "readable": case.times.readable, "visible": counted(case), "in_time": o.timely_as_said and counted(case),
                    "by_end": o.by_end_as_said, "false_alarm": None, "early": o.early, "wrong": o.detected is not None and what != case.problem}
        else:
            row |= {"problem": None, "visible": None, "in_time": None, "by_end": None, "false_alarm": rang is not None, "early": None, "wrong": None}
        # Handled right: a healthy company never alarmed, or a visible problem named in time. A problem nobody could see is counted in neither.
        row["right"] = rang is None if not struck else row["in_time"] if row["visible"] else None
        side = "planted" if struck else "twin"
        episode = split.episodes(case.family)[side]
        path = split.directory / "episodes" / name / f"{episode}.json"
        out[case.cluster] = row | {"episode": episode, **(spent(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {})}         # a program has no episode
    return out


def compare(usual: Mapping[str, Mapping], other: Mapping[str, Mapping], resamples: int) -> dict:
    """Both versions over the companies both met, and the other minus the usual, companies resampled."""
    if usual.keys() != other.keys():
        raise ValueError("the two versions did not meet the same companies")
    out: dict = {"companies": len(usual), "counts": {}, "middle": {}}
    for key in COUNTS:
        where = [c for c in sorted(usual) if usual[c][key] is not None and (key != "in_time" or usual[c]["visible"])]
        a, b = ({c: float(of[c][key]) for c in where} for of in (usual, other))
        if where:
            said = stats.paired_interval(b, a, resamples)
            out["counts"][key] = {"of": len(where), "usual": int(sum(a.values())), "other": int(sum(b.values())),
                                  "difference": {k: said[k] * len(where) for k in ("value", "low", "high")},
                                  "only_usual": sum(a[c] > b[c] for c in where), "only_other": sum(b[c] > a[c] for c in where)}
    for key in ("looks", "actions", "tokens", "written", "minutes"):
        if all(key in row for of in (usual, other) for row in of.values()):
            out["middle"][key] = {n: float(np.median([of[c][key] for c in of])) for n, of in (("usual", usual), ("other", other))}
    handled, rang = out["counts"].get("right"), out["counts"].get("false_alarm")
    out["go_on"] = bool(handled and handled["other"] - handled["usual"] >= ENOUGH or rang and rang["usual"] - rang["other"] >= ENOUGH)
    # The rule of the confirmation on fresh companies: the fall in false alarms alone decides.
    out["holds"] = bool(rang and rang["usual"] - rang["other"] >= ENOUGH)
    return out


def table(result: Mapping) -> str:
    lines = ["Exploratory, after the first sealed reading, on open companies.", "", f"| {result['companies']} companies | {result['names'][0]} | {result['names'][1]} | Difference (95% interval) |", "| :-- | --: | --: | --: |"]
    for key, c in result["counts"].items():
        d = c["difference"]
        lines.append(f"| {COUNTS[key]}, of {c['of']} | {c['usual']} | {c['other']} | {d['value']:+.0f} ({d['low']:+.0f} to {d['high']:+.0f}) |")
    lines += [f"| {key}, middle company | {m['usual']:,.1f} | {m['other']:,.1f} | |" for key, m in result["middle"].items()]
    return "\n".join([*lines, "", f"At least {ENOUGH} more handled right, or {ENOUGH} fewer false alarms: {'yes' if result['go_on'] else 'no'}. {ENOUGH} fewer false alarms: {'yes' if result['holds'] else 'no'}."])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("price", "read"))
    parser.add_argument("run", type=Path)
    parser.add_argument("names", nargs=2, metavar="VERSION")
    parser.add_argument("--frozen", type=Path, help="the levels frozen on development companies")
    parser.add_argument("--most-tokens", type=float, default=TWICE["tokens"], help="a mean watch above this stops the run")
    parser.add_argument("--most-minutes", type=float, default=TWICE["minutes"])
    args = parser.parse_args()
    if args.step == "price":
        print(json.dumps(price(args.run, args.names, {"tokens": args.most_tokens, "minutes": args.most_minutes})))
        return
    split = Split(args.run)
    if split.part == "sealed":
        parser.error("no version of the words is read on sealed companies")
    if args.frozen is None:
        parser.error("reading needs --frozen")
    levels = json.loads(args.frozen.read_text(encoding="utf-8"))["levels"]
    found = [watched(split, n, levels) for n in args.names]
    result = {"names": args.names, **compare(*found, split.release.resamples), "watches": dict(zip(args.names, found, strict=True))}
    write_json(args.run / "versions.json", result)
    print(table(result))


if __name__ == "__main__":
    main()
