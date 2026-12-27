"""What was known when a language model rang, on open companies. Exploratory and descriptive: PROTOCOL.md, section 10, 27 December 2026, says what is read.

    python3 -m topaus_bench.known REHEARSAL [MORE ...] --out data/known-when-it-rang.json

Each folder is an open rehearsal with its stored episodes and the registered program's stored answers. No engine and no model runs, and a sealed run is refused.
The evidence is the registered program's: how many times likelier the records are if a problem has begun than if nothing has. The file holds totals and
one point for each call, without the company's name."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from topaus_bench.answers import Answers
from topaus_bench.changes import ANY, STEP
from topaus_bench.env import NONE
from topaus_bench.graded import STRUCK
from topaus_bench.results import Split
from topaus_bench.run import write_json
from topaus_bench.scoring import Planted, Quiet, counted, first_alarm
from topaus_bench.story import KIND_OF_WORK, SHOWS_IN, asked
from topaus_bench.trail import question

PROGRAM = "change-posterior"
BANDS = (1.0, 10.0, 100.0)                   # times likelier: the edges of the four bands of evidence
BAND_NAMES = ("below 1", "1 to 10", "10 to 100", "100 and more")
BY_ITSELF = 180                              # days before a false call in which a company's own change may have led to it
# The registered words, by run: the first meeting of the three Claude models, then the later runs with the same words on open companies.
FIRST = ("opus-graded", "sonnet-graded", "haiku-graded")
AGAIN = ("sonnet-graded~3", "haiku-graded~2")
VERDICTS = ("right", "wrong name", "before the start", "false")


def evidence(said: Answers) -> np.ndarray:
    """Day by problem, how many times likelier the records are if that problem has begun than if nothing has, on the program's stored chances. One until a change can have begun."""
    begun = np.array([sum(s < d for s in ANY.starts) for d in said.days]) * STEP / ANY.among
    named = [said.columns.index(p) for p in said.problems]
    prior = STRUCK * begun / len(said.problems) / (1 - STRUCK * begun)
    nothing = np.maximum(said.chances[:, said.columns.index(NONE)], np.finfo(np.float32).tiny)
    odds = said.chances[:, named] / nothing[:, None]
    return np.where(prior[:, None] > 0, np.divide(odds, prior[:, None], out=np.ones_like(odds), where=prior[:, None] > 0), 1.0)


def band(times: float) -> int:
    return int(np.searchsorted(BANDS, times, side="right"))


def reached(sql: str, problem: str) -> bool:
    """Whether a question could bring back the count in which a problem shows."""
    q = question(sql)
    return any(q.reaches(table, code) for table, code in SHOWS_IN[problem][1]) and (problem not in KIND_OF_WORK or q.work() in (None, KIND_OF_WORK[problem]))


def _questions(episode: Mapping) -> list[tuple[int, str]]:
    """The day and the words of every question that got rows."""
    return [(e["visit"], e["action"]["sql"]) for e in episode["events"]
            if e["action"]["type"] == "query" and e["observation"].get("ok") and e["observation"].get("rows")]


def watch(case: Planted | Quiet, episode: Mapping, program: Answers, level: float, own: Mapping[str, Mapping]) -> dict:
    """One watch: the evidence at each look up to the first call, and what was known at that call."""
    looks, said, problems = [r["visit"] for r in episode["reports"]], evidence(program), program.problems
    at = lambda day: said[np.searchsorted(program.days, day)]  # noqa: E731
    call = next((r for r in episode["reports"] if r["alarm"]), None)
    day = None if call is None else call["visit"]
    if day != first_alarm(case.said, None):
        raise ValueError(f"the first alarm of {case.family} is not the one that is scored")
    until = [d for d in looks if day is None or d <= day]
    struck = isinstance(case, Planted)
    row: dict = {"company": case.cluster, "struck": struck, "looks": [{"band": None if d <= ANY.starts[0] else band(float(at(d).max())), "rang": d == day} for d in until], "call": None}
    if struck:
        start, right = case.times.start, problems.index(case.problem)
        row |= {"problem": case.problem, "readable": counted(case),
                # Looks after the start at which the program already held ten times for the true problem, and the model let them pass.
                "let_pass": sum(bool(at(d)[right] >= BANDS[1]) for d in until if start < d and d != day)}
    if call is None:
        return row
    questions = _questions(episode)
    mine = [d for d, sql in questions if d <= day and reached(sql, call["what"])]
    rang = first_alarm(program, level)
    verdict = "false" if not struck else "before the start" if day <= case.times.start else "right" if call["what"] == case.problem else "wrong name"
    read = None if not mine else float(at(max(mine))[problems.index(call["what"])])
    change = own.get(call["what"])
    row["call"] = {
        "verdict": verdict, "named": call["what"], "day": day, "from_start": day - case.times.start if struck else None,
        "from_evidence": day - case.times.readable if struck and counted(case) else None,
        "evidence": read, "evidence_that_day": float(at(day)[problems.index(call["what"])]), "asked_days_before": None if read is None else day - max(mine),
        "program_had_rung": rang is not None and rang <= day, "questions": sum(e["visit"] <= day and e["action"]["type"] == "query" for e in episode["events"]),
        "questions_that_day": sum(e["visit"] == day and e["action"]["type"] == "query" for e in episode["events"]),
        "counts_that_day": sum(any(reached(sql, p) for d, sql in questions if d == day) for p in problems), "counts": len(problems),
        "last_questions": [asked(sql) for d, sql in questions if d == day][-3:],
        "since_last_look": None if len(until) < 2 else day - until[-2],
        "own_change": None if struck else change is not None and day - BY_ITSELF <= change["day"] <= day}
    return row


def watches(folder: Path, model: str) -> list[dict]:
    """Every watch of a model in an open rehearsal, on the companies that count: struck ones, and quiet ones that did not change by themselves."""
    split = Split(folder)
    if split.part != "rehearsal":
        raise ValueError(f"{folder} is not an open rehearsal")
    scored = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    planted, quiet = split.cases(model, split.times(scored["frozen"]["levels"]), "evaluation")
    out = []
    for case in (*planted, *(q for q in quiet if q.kind == "twin")):
        if not split.shown(case):
            continue
        name = split.episodes(case.family)["planted" if isinstance(case, Planted) else "twin"]
        episode = json.loads((folder / "episodes" / model / f"{name}.json").read_text(encoding="utf-8"))
        program = Answers.read(folder / "programs" / PROGRAM / f"{name}.npz")
        out.append(watch(case, episode, program, scored["frozen"]["thresholds"][PROGRAM], split.families[case.family]["natural"]))
    return out


def _middle(values: Sequence[float | None]) -> float | None:
    found = sorted(v for v in values if v is not None)
    return found[(len(found) - 1) // 2] if found else None


def totals(rows: Sequence[Mapping]) -> dict:
    """The table of one model."""
    calls = [r["call"] | {"struck": r["struck"]} for r in rows if r["call"]]
    of = {v: [c for c in calls if c["verdict"] == v] for v in VERDICTS}
    timed = [c["from_evidence"] for c in of["right"] if c["from_evidence"] is not None]
    looks = [look for r in rows for look in r["looks"]]

    def known(some: Sequence[Mapping]) -> dict:
        found = [c["evidence"] for c in some if c["evidence"] is not None]
        return {"calls": len(some), "never_asked": len(some) - len(found), "bands": [sum(band(x) == i for x in found) for i in range(len(BAND_NAMES))],
                "middle": _middle(found), "program_had_rung": sum(c["program_had_rung"] for c in some),
                "count_asked_that_day": sum(c["asked_days_before"] == 0 for c in some), "middle_questions": _middle([c["questions"] for c in some]),
                "middle_questions_that_day": _middle([c["questions_that_day"] for c in some]), "middle_counts_that_day": _middle([c["counts_that_day"] for c in some]),
                "every_count_that_day": sum(c["counts_that_day"] == c["counts"] for c in some), "middle_days_since_last_look": _middle([c["since_last_look"] for c in some])}
    struck = [r for r in rows if r["struck"]]
    return {
        "struck": len(struck), "readable": sum(r["readable"] for r in struck), "quiet": sum(not r["struck"] for r in rows),
        "never_called_in_a_struck_company": sum(r["call"] is None for r in struck),
        "before_the_evidence_day": sum(d < 0 for d in timed), "on_it": sum(d == 0 for d in timed), "after_it": sum(d > 0 for d in timed), "right_and_never_readable": len(of["right"]) - len(timed),
        "middle_days_from_start": _middle([c["from_start"] for c in of["right"]]), "middle_days_from_evidence": _middle(timed),
        "false_after_a_like_change_of_its_own": sum(c["own_change"] for c in of["false"]),
        "at_the_call": {v: known(of[v]) for v in VERDICTS}, "at_every_call": known(calls),
        "looks_by_band": [{"evidence": name, "looks": sum(x["band"] == i for x in looks), "rang": sum(x["band"] == i and x["rang"] for x in looks)} for i, name in enumerate(BAND_NAMES)],
        "looks_before_any_evidence": {"looks": sum(x["band"] is None for x in looks), "rang": sum(x["band"] is None and x["rang"] for x in looks)},
        "right_calls_after_looks_let_pass": {"calls": sum(r["call"] is not None and r["call"]["verdict"] == "right" and r["let_pass"] > 0 for r in struck),
                                             "looks": sum(r["let_pass"] for r in struck if r["call"] is not None and r["call"]["verdict"] == "right")},
        "looks_let_pass_in_struck_companies": sum(r["let_pass"] for r in struck)}


def points(rows: Sequence[Mapping]) -> list[dict]:
    """One point for each call, for the figure: no company is named."""
    kept = ("verdict", "named", "from_start", "from_evidence", "evidence", "program_had_rung")
    return sorted(({k: r["call"][k] for k in kept} for r in rows if r["call"]), key=lambda c: (VERDICTS.index(c["verdict"]), c["from_start"] or 0, c["evidence"] or 0))


def same_companies(found: Mapping[str, Sequence[Mapping]]) -> dict:
    """For each two models, the companies in which one rang falsely and the other did not, and which of the two named a problem first where both were right."""
    out = {}
    names = list(found)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            mine, other = ({r["company"]: r["call"] for r in found[m]} for m in (a, b))
            if mine.keys() != other.keys():
                raise ValueError("the models did not meet the same companies")
            rang = lambda calls, c: calls[c] is not None and calls[c]["verdict"] == "false"  # noqa: E731
            right = lambda calls, c: calls[c] is not None and calls[c]["verdict"] == "right"  # noqa: E731
            gaps = [mine[c]["day"] - other[c]["day"] for c in sorted(mine) if right(mine, c) and right(other, c)]
            out[f"{a} and {b}"] = {"false_only_first": sum(rang(mine, c) and not rang(other, c) for c in mine), "false_only_second": sum(rang(other, c) and not rang(mine, c) for c in mine),
                                   "false_both": sum(rang(mine, c) and rang(other, c) for c in mine), "right_only_first": sum(right(mine, c) and not right(other, c) for c in mine),
                                   "right_only_second": sum(right(other, c) and not right(mine, c) for c in mine), "right_both": len(gaps),
                                   "first_earlier": sum(g < 0 for g in gaps), "same_day": sum(g == 0 for g in gaps), "second_earlier": sum(g > 0 for g in gaps), "middle_gap_days": _middle(gaps)}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("first", type=Path, help="the open rehearsal that the three Claude models met first")
    parser.add_argument("more", type=Path, nargs="*", help="later open runs with the registered words")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--each", type=Path, help="one row for each watch, kept outside the repository")
    args = parser.parse_args()
    rows = {"first": {m: watches(args.first, m) for m in FIRST}}
    for folder in args.more:
        for model in (m for m in AGAIN if (folder / "episodes" / m).is_dir()):
            found = watches(folder, model)
            same = {r["company"] for r in found} == {r["company"] for r in rows["first"][FIRST[0]]}
            rows.setdefault("again", {})[f"{model}, {'the same' if same else 'fresh'} companies"] = found
    write_json(args.out, {
        "about": "What the registered program held when each language model first rang, on open companies. Exploratory: PROTOCOL.md, section 10, 27 December 2026. Totals, and one point for each call; no sealed company.",
        "evidence": "times likelier the records are if the named problem has begun than if nothing has, on the last day on which the model had asked for that count", "bands": BAND_NAMES,
        "computed_from": [hashlib.sha256((f / "results.json").read_bytes()).hexdigest() for f in (args.first, *args.more)],
        "models": {run: {m: totals(r) for m, r in some.items()} for run, some in rows.items()},
        "same_companies": same_companies(rows["first"]), "points": {m: points(r) for m, r in rows["first"].items()}})
    if args.each:
        write_json(args.each, rows)


if __name__ == "__main__":
    main()
