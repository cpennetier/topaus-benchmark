"""What every reader did on the same open companies, for the page. Reads a finished run and writes nothing into it.

    python kaggle/task_baselines.py --run <run folder> --example <family> > kaggle/baselines.json

The companies are those a language model met. A program reads every company of a run, so its scores there stand on others; here it is
read on these alone. A quiet company serves several families, so it is known by its `company`. The frozen levels are the file `frozen.json`
beside the run."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "src")]

from topaus_bench.env import TOOLS  # noqa: E402
from topaus_bench.investigators import FLOORS, REFERENCE  # noqa: E402
from topaus_bench.reader import Linear  # noqa: E402
from topaus_bench.results import READER, Split, _middle  # noqa: E402
from topaus_bench.scoring import counted, first_alarm, judge  # noqa: E402

RINGS = "always"         # it alarms by its own word every day; a level would silence it
# How the page calls each one, and what it is.
NAMES = {
    "opus-graded": "Claude Opus 5.6", "sonnet-graded": "Claude Sonnet 5.6", "haiku-graded": "Claude Haiku 5.5",
    "change-posterior": "`change-posterior`, Bayes' rule: the program to beat", "betting-test": "`betting-test`, bets against \"nothing changed\"",
    "company-test": "`company-test`, one test over the whole company", "group-scan": "`group-scan`, the group of teams that stands out most",
    "team-detector": "`team-detector`, each team against its own past", "team-cusum": "`team-cusum`, a running sum for each team",
    READER: "`linear-reader`, a linear model taught on other companies",
    "never": "`never`: does nothing", "always": "`always`: alarms every day", "prior-only": "`prior-only`: more afraid as time passes", "lottery": "`lottery`: a random day",
    REFERENCE: "`reference-reader`: is told the problem and the place",
}


def baselines(run: Path, frozen: Mapping, example: str) -> dict:
    """Every reader once, on the largest set of companies that a language model met. Second runs, and models that met fewer, are left out."""
    if run.resolve().name == "sealed":
        raise ValueError("the page shows open companies only")
    split, half = Split(run), "evaluation"
    times = split.times(frozen["levels"])
    if (run / "truth" / "features").exists():
        split.reader = Linear.of(frozen["reader"])
    names = [*split.investigators(), *([READER] if split.reader else [])]
    met = {n: {(c["family"], c["side"]) for c in cost["companies"]} for n in names if n != READER and "~" not in n and (cost := split.cost(n))}
    whole = max(met.values(), key=len)
    struck = {f for f, side in whole if side == "planted"}
    calm = {split.company(f) for f, side in whole if side == "twin"}
    rows, of = [], None
    for name in names:
        if name.partition("~")[0] in met and met.get(name) != whole:
            continue
        planted, quiet = split.cases(name, times, half)
        planted, quiet = [p for p in planted if p.family in struck], [q for q in quiet if q.kind == "twin" and q.cluster in calm]
        level = None if name in met or name == RINGS else frozen["thresholds"][name]
        said = [(judge(p, level), counted(p)) for p in planted]
        size = {"readable": sum(c for _, c in said), "struck": len(planted), "quiet": len(quiet)}
        if of not in (None, size):
            raise ValueError(f"{name} was not read on the same companies: {size}, not {of}")
        of, cost = size, split.cost(name) if name in met else None
        spent = cost and cost["companies"]
        rows.append({"name": name, "kind": "model" if spent else "told" if name == REFERENCE else "floor" if name in FLOORS else "program",
                     "timely": sum(o.timely for o, c in said if c), "by_end": sum(o.by_end for o, _ in said),
                     "false_alarms": sum(first_alarm(q.said, level) is not None for q in quiet),
                     "looks": _middle(s["looks"] for s in spent) if spent else len(split.release.visits),
                     **({**{f: _middle(s[f] for s in spent) for f in ("minutes", "tokens_in", "tokens_out")}, "ended": cost["ended"], "most_actions": _most(run, name)} if spent else {})})
    order = ("model", "program", "floor", "told")
    rows.sort(key=lambda r: (order.index(r["kind"]), -r["timely"], r["false_alarms"], r["name"]))
    # One company, and what each model said of it.
    if example not in struck:
        raise ValueError(f"no language model met the family {example}")
    f, t, planted = split.families[example], times[example], split.episodes(example)["planted"]
    said = {n: json.loads((run / "episodes" / n / f"{planted}.json").read_text(encoding="utf-8"))["reports"] for n in met if met[n] == whole}
    return {
        "run": {"engine": json.loads((run / "engine.json").read_text(encoding="utf-8"))["engine"], "results_sha256": hashlib.sha256((run / "results.json").read_bytes()).hexdigest()},
        "of": of, "readers": rows, "left_out": {n: len(m) for n, m in sorted(met.items()) if m != whole},
        "example": {"family": example, "recipe": f["family"]["recipe"], "people": f["people"]["company"], "problem": f["plant"]["problem"], "strength": f["plant"]["strength"],
                    "start": t.start, "readable": t.readable, "end": f["plant"]["start"] + f["plant"]["duration"],
                    "said": {n: [{"day": r["visit"], "alarm": r["alarm"], "what": r["what"], "chance": round(r["chances"][r["what"]], 2)} for r in reports]
                             for n, reports in said.items()}},
    }


def _most(run: Path, name: str) -> int:
    """The most calls of a tool that this model made in one watch, without the refused ones. An advance is an arrival in the log; the first
    arrival is no call, and the last advance leaves none."""
    told = [json.loads(p.read_text(encoding="utf-8"))["events"] for p in (run / "episodes" / name).glob("*.json")]
    return max(sum(e["action"]["type"] in {*TOOLS, "arrive"} for e in events) for events in told)


def table(kept: Mapping) -> list[str]:
    """The page's table."""
    of, dash = kept["of"], "–"
    out = [f"| Reader | Named in time, of {of['readable']} | Named before it ended, of {of['struck']} | False alarms, of {of['quiet']} | Looks | Minutes | Tokens read | Tokens written |",
           "| :-- | --: | --: | --: | --: | --: | --: | --: |"]
    for r in kept["readers"]:
        spent = [f"{r['minutes']:.1f}", f"{r['tokens_in']:,}", f"{r['tokens_out']:,}"] if r["kind"] == "model" else [dash, "0", "0"]
        out.append("| " + " | ".join([NAMES[r["name"]], str(r["timely"]), str(r["by_end"]), str(r["false_alarms"]), str(r["looks"]), *spent]) + " |")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--example", required=True, help="the family of the worked example")
    given = parser.parse_args()
    made = baselines(given.run, json.loads((given.run.parent / "frozen.json").read_text(encoding="utf-8")), given.example)
    print(json.dumps(made, indent=1, ensure_ascii=False))
    print("\n".join(table(made)), file=sys.stderr)
