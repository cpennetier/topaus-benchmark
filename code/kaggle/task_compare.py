"""An agent beside the program to beat, at about the agent's own rate of false alarms, on the practice companies. No engine, no model, no Docker.

    python3 kaggle/task_compare.py jobs/<job> --companies ../companies
    python3 kaggle/task_compare.py --alarmed 5 --companies ../companies      # no job: the program, as set for an agent that alarmed 5 of the 30

It is the comparison of the result, by the scorer's own function, on other companies. The program reads each company's records here, from the
task itself. Its level comes from `data/rival-levels.json`, frozen on 244 other healthy companies, so its rate here is about the agent's, not the same.

Only open companies are read, and the first line says which prompt the agent was given. It needs the packages of `pyproject.toml`."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "src"), str(HERE)]

import task_company  # noqa: E402
import task_prompt  # noqa: E402
from task_collect import one_run, outside  # noqa: E402
from task_replay import drawn_openly  # noqa: E402
from task_verify import key, lay  # noqa: E402

from topaus_bench import changes  # noqa: E402
from topaus_bench.answers import Answers  # noqa: E402
from topaus_bench.design import KEYS, Release, episode_id  # noqa: E402
from topaus_bench.results import Split, primary  # noqa: E402
from topaus_bench.run import write_json  # noqa: E402
from topaus_bench.scoring import Planted, Quiet, counted, first_alarm, judge, level_for  # noqa: E402
from topaus_bench.signals import Owners, Watch, opening_teams  # noqa: E402
from topaus_bench.times import Times  # noqa: E402

LEVELS = ROOT / "data" / "rival-levels.json"


def program(task: Path) -> Answers:
    """What the program to beat says of one task's company, on every day of the watch.

    A project belongs to the team most of its people were in on the day it opened. A task keeps the list of people of
    the days that may be looked at, so the first of those after the opening stands."""
    told = json.loads((task / "environment" / "company" / "episode.json").read_text(encoding="utf-8"))
    last = told["visits"][-1]
    after = task_company.opened(task / "environment" / "company" / "records", last)
    full, homes, people = after(last), {}, {}
    for project, day in Owners(full, {}).opened.items():
        close = next((visit for visit in told["visits"] if visit > day), last)
        if close not in people:
            roster = after(close).tables["roster"]
            people[close] = dict(zip(roster["person"].to_pylist(), roster["team"].to_pylist(), strict=True))
        homes[project] = opening_teams(full, project, people[close])
    return changes.posterior(Watch(full, told["visits"], homes), told["problems"])


def cases(told: Iterable[Mapping]) -> tuple[list[Planted], list[Quiet], Release]:
    """The companies of some tasks with what was answered on them, as the scorer reads them."""
    planted, quiet = [], []
    for case in told:
        family = case["truth"]["family"]["family"]
        with tempfile.TemporaryDirectory() as made:
            lay(case, "agent", Path(made))
            write_json(Path(made) / "truth" / "key.json", key(case))
            split = Split(Path(made))
            struck, calm = split.cases("agent", {family["id"]: Times(**case["truth"]["times"])} if case["truth"]["times"] else {}, family["half"])
        planted += struck
        quiet += calm
    return planted, quiet, split.release


def prompt(trial: Path, case: Mapping) -> dict:
    """The prompt of one trial. That it was the registered one is believed only where Harbor's record of the run and the words of its task both show it,
    not because the task said so of itself when it was built."""
    found = task_prompt.given(trial, case)
    if found["version"] == task_prompt.REGISTERED and task_prompt.record(trial)[1] is None:
        return {**found, "version": task_prompt.UNKNOWN, "sha256": None}
    return found


def met(job: Path) -> tuple[list[dict], dict[str, dict]]:
    """Every finished watch of a Harbor job, and the prompt each was given. A trial without a result is a fault of the machinery, not an answer."""
    told, prompts = [], {}
    for path in sorted(job.glob("*/verifier/reward.json")):
        trial = path.parents[1]
        if outside(trial):
            continue
        case = json.loads(path.with_name("case.json").read_text(encoding="utf-8"))
        name = case["episode"]["id"]
        if name in prompts:
            raise ValueError(f"{name} was watched twice in this job; one watch a company counts")
        told.append(case)
        prompts[name] = prompt(trial, case)
    if told:
        one_run(told)
    return told, prompts


def check_open(case: Mapping) -> None:
    """Refuse a company that no public key draws, and a name that is not the one that key gives it: the records are found by that name."""
    truth, name = case["truth"], case["episode"]["id"]
    drawn = drawn_openly(truth)
    if name != episode_id(KEYS[drawn.split], drawn, truth["side"]):
        raise ValueError(f"{name} is not the name the open key gives this company")


def nobody(task: Path) -> dict:
    """One company with nothing said of it."""
    truth = json.loads((task / "tests" / "truth.json").read_text(encoding="utf-8"))
    return {"truth": truth, "episode": {"id": truth["episode"], "events": [], "reports": [], "session": None}}


def rival(planted: list[Planted], quiet: list[Quiet], said: Mapping[tuple[str, str], Answers]) -> tuple[list[Planted], list[Quiet]]:
    """The same companies, read by the program. Hits count as said on both sides, as in the result. The two versions of one company have the
    same family, so an answer is kept by family and side."""
    return [replace(p, said=said[p.family, "planted"], twin=None) for p in planted], [replace(q, said=said[q.family, "twin"]) for q in quiet]


def count(planted: list[Planted], quiet: list[Quiet], level: float | None) -> dict[str, tuple[int, int]]:
    outcomes = [(counted(p), judge(p, level)) for p in planted]
    clear = [o for seen, o in outcomes if seen]
    return {"named in time": (sum(o.timely_as_said for o in clear), len(clear)),
            "named before it ended": (sum(o.by_end_as_said for _, o in outcomes), len(outcomes)),
            "alarmed for nothing": (sum(first_alarm(q.said, level) is not None for q in quiet), len(quiet))}


def points(share: float) -> str:
    return f"{100 * share:+.0f}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", type=Path, nargs="?", help="the folder of one finished Harbor job")
    parser.add_argument("--companies", type=Path, default=ROOT.parent / "companies", help="the folder of the practice companies")
    parser.add_argument("--alarmed", type=int, help="without a job: how many of the healthy companies an agent alarmed")
    given = parser.parse_args(argv)
    if (given.job is None) == (given.alarmed is None):
        parser.error("give a job, or --alarmed and a number")
    try:
        told, prompts = met(given.job) if given.job else ([nobody(p.parents[1]) for p in sorted(given.companies.glob("*/tests/truth.json"))], {})
        for case in told:
            check_open(case)
    except ValueError as why:       # no records of any company have been read yet, and none are
        parser.error(str(why))
    if not told:
        parser.error(f"no finished watch in {given.job}" if given.job else f"no company in {given.companies}")
    if gone := [c["episode"]["id"] for c in told if not (given.companies / c["episode"]["id"]).is_dir()]:
        parser.error(f"{given.companies} does not hold {gone[0]}: give the folder of the companies with --companies")
    if prompts:
        print("\n".join(task_prompt.lines(prompts)))
    planted, quiet, release = cases(told)
    frozen = json.loads(LEVELS.read_text(encoding="utf-8"))
    if given.job:
        mine = count(planted, quiet, None)
        rang, healthy = mine["alarmed for nothing"]
    else:
        rang, healthy = given.alarmed, len(quiet)
        if not 0 <= rang <= healthy:
            parser.error(f"--alarmed is a number from 0 to {healthy}")
    if not healthy or not any(counted(p) for p in planted):
        parser.error("the comparison needs healthy companies and companies with a problem that could be seen")
    print(f"reading {len(told)} companies with the program to beat ...", file=sys.stderr, flush=True)
    said = {(c["truth"]["family"]["family"]["id"], c["truth"]["side"]): program(given.companies / c["episode"]["id"]) for c in told}
    theirs = rival(planted, quiet, said)
    its = count(*theirs, level_for(rang / healthy, frozen["levels"]))
    print(f"{'':24}{'your agent':>14}" + f"{frozen['program']:>20}" if given.job else f"{'':24}{frozen['program']:>20}")
    for name, (n, of) in its.items():
        print(f"{name:24}" + (f"{f'{mine[name][0]} of {mine[name][1]}':>14}" if given.job else "") + f"{f'{n} of {of}':>20}")
    print(f"The program is set as for an agent that alarms {rang} of {healthy} healthy companies.")
    if given.job:
        for name, second in (("In time", False), ("Before it ended", True)):
            found = primary(planted, quiet, frozen["program"], theirs, frozen["levels"], release.resamples, second=second)
            print(f"{name}, your agent less the program: {points(found['value'])} points, 95% range {points(found['low'])} to {points(found['high'])}")
        print("Where a range holds zero, these companies cannot tell the two apart.")


if __name__ == "__main__":
    main()
