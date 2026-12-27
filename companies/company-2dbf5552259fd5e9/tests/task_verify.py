"""The verifier's side of a task: the truth, the company's log, and the benchmark's own scorer.

It runs in its own container, after the agent. The result it gives one task is not the benchmark's headline,
which is a share of families; `task_collect.py` puts the tasks of a job back together for that."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "src")]

from topaus_bench import graded  # noqa: E402
from topaus_bench.design import Release, possible  # noqa: E402
from topaus_bench.env import Episode, Report  # noqa: E402
from topaus_bench.results import Split  # noqa: E402
from topaus_bench.run import write_json  # noqa: E402
from topaus_bench.scoring import counted, first_alarm, judge  # noqa: E402
from topaus_bench.times import Times  # noqa: E402


REGISTERED = "registered"      # as `task_prompt.py` says it; this file runs without that one


def replay(name: str, visits: tuple[int, ...], problems: Sequence[str], ask: str, log: Path) -> dict:
    """The episode as the repository's runner would have written it, from the company's log."""
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    if not events:
        raise ValueError("the company was never opened")
    reports, rows = [], {}
    for event in events:
        action = event["action"]
        if action["type"] == "arrive":
            rows = event["observation"]["rows"]
        elif action["type"] == "report":
            reports.append(Report.read(event["visit"], action["report"], rows.get, problems, ask))
    came = [e["visit"] for e in events if e["action"]["type"] == "arrive"]
    if came[0] != visits[0] or came != sorted(set(came) & set(visits)) or [r.visit for r in reports] != came[: len(reports)]:
        raise ValueError(f"the log's days {came} are not this task's")
    episode = Episode(name, visits, lambda _: None, problems, ask, listen=events.append, reports=reports)
    episode._at = visits.index(came[-1])          # where the agent was when it left
    if not reports or reports[-1].visit != visits[-1]:
        episode.abandon("unfinished")
    return {"id": name, "events": events, "reports": [asdict(r) for r in episode.reports], "session": None}


def lay(case: Mapping, investigator: str, out: Path) -> None:
    """Put one case where the repository's runner puts it, all but the key."""
    truth, episode = case["truth"], case["episode"]
    for path, value in ((out / "release.json", truth["release"]), (out / "engine.json", truth["engine"]),
                        (out / "truth" / "families" / f"{truth['family']['family']['id']}.json", truth["family"])):
        if not path.exists():
            write_json(path, value)
        elif json.loads(path.read_text(encoding="utf-8")) != value:
            raise ValueError(f"{path} is of another run")
    write_json(out / "episodes" / investigator / f"{episode['id']}.json", episode)


def key(case: Mapping) -> dict:
    """Which family and side the case's episode was."""
    return {case["episode"]["id"]: {"family": case["truth"]["family"]["family"]["id"], "side": case["truth"]["side"]}}


def verify(truth: Mapping, log: Path, out: Path) -> None:
    """Write `case.json`, everything a score or a replay needs, and `reward.json`, this one task's result."""
    visits = Release.of(truth["release"]).visits
    case = {"truth": truth, "episode": replay(truth["episode"], visits, possible(truth["release"]["problems"], truth["family"]["family"]["recipe"]), truth["ask"], log)}
    with tempfile.TemporaryDirectory() as made:
        lay(case, "agent", Path(made))
        write_json(Path(made) / "truth" / "key.json", key(case))
        split = Split(Path(made))
        planted, quiet = split.cases("agent", {truth["family"]["family"]["id"]: Times(**truth["times"])} if truth["times"] else {}, truth["family"]["family"]["half"])
    # As the investigator declared: a level for its probabilities needs the whole development split.
    outcome = judge(planted[0], None) if planted else None
    rang = bool(quiet) and first_alarm(quiet[0].said, None) is not None
    chances = graded.read([*planted, *quiet], split.release, split.part)
    answered = sum(e["action"]["type"] == "report" for e in case["episode"]["events"])
    write_json(out / "case.json", {**case, "outcome": outcome and asdict(outcome), "times": planted[0].times and asdict(planted[0].times) if planted else None})
    write_json(out / "reward.json", {
        # The first headline, and the second. Where nothing changed, both say whether the agent stayed quiet.
        "reward": int(outcome.timely if outcome else not rang),
        "named_before_it_ended": int(outcome.by_end if outcome else not rang),
        "planted": int(bool(planted)),
        # The first headline counts only the struck companies the reference reader calls; the second counts them all.
        "readable": int(bool(planted) and counted(planted[0])),
        "alarm_where_nothing_changed": int(rang),
        "days_answered": answered,
        # Averaged over companies, these two are the benchmark's own numbers. An agent that gave no chance has none.
        # Written only where the task itself says that its words are not the registered ones.
        **({"registered_prompt": 0} if truth.get("prompt", {}).get("version", REGISTERED) != REGISTERED else {}),
        **({"brier": chances["problem"]["brier"]["value"], "brier_of_the_base_rates": chances["problem"]["brier_base"]["value"]} if chances else {}),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    given = parser.parse_args()
    verify(json.loads((HERE / "truth.json").read_text(encoding="utf-8")), given.log, given.out)
