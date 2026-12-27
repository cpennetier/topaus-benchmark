"""Puts the tasks of a Harbor job back into a run directory, which the repository scores like any other.

    python kaggle/task_collect.py --job jobs/<job> --investigator <name> --out runs
    ./reproduce --config releases/<release>.json --out runs --score-only

`runs` is the folder of the run the tasks were built from, or a copy: the levels, and the detector a language model is
compared with, are there. A job whose agent was given other words than the registered ones is named apart: `<name>+own-words`."""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src")]

from task_prompt import REGISTERED, given as prompt_of  # noqa: E402
from task_verify import key, lay  # noqa: E402

from topaus_bench.design import Release  # noqa: E402
from topaus_bench.env import TOOLS, Pace  # noqa: E402
from topaus_bench.results import Split  # noqa: E402
from topaus_bench.run import write_json  # noqa: E402


def session(trial: Path, events: list[dict], allowed: int) -> dict | None:
    """What a language model spent and said, from Harbor's own files in the repository's words. None for a program. `allowed` is
    the number of actions of its watch."""
    path = trial / "result.json"
    result = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    spent = result.get("agent_result") or {}
    if spent.get("n_output_tokens") is None:
        return None
    clock, trouble, agent = result["agent_execution"], result.get("exception_info") or {}, result["agent_info"]
    said = trial / "agent" / "trajectory.json"
    steps = json.loads(said.read_text(encoding="utf-8"))["steps"] if said.exists() else []
    left = events[-1]["observation"]["days_left"] if events[-1]["action"]["type"] == "abandon" else 0
    read, cached = spent["n_input_tokens"] or 0, spent["n_cache_tokens"] or 0
    turns = [{"text": s["message"], "calls": [{"name": c["function_name"].rsplit("__", 1)[-1], "input": c["arguments"]} for c in s.get("tool_calls") or []]}
             for s in steps if s["source"] == "agent"]
    out_of_actions = sum(call["name"] in TOOLS for turn in turns for call in turn["calls"]) >= allowed
    return {
        "harness": "harbor", "agent": f"{agent['name']} {agent['version']}", "model": (agent["model_info"] or {}).get("name"),
        "ended": "finished" if not left else "actions" if out_of_actions else "time" if trouble.get("exception_type") == "AgentTimeoutError" else "stopped",
        "days_unwatched": left,
        "seconds": (datetime.fromisoformat(clock["finished_at"]) - datetime.fromisoformat(clock["started_at"])).total_seconds(),
        "usage": {"input_tokens": read - cached, "cache_read_input_tokens": cached, "output_tokens": spent["n_output_tokens"]},
        "turns": turns,
    }


def outside(trial: Path) -> bool:
    """Whether Harbor says the agent failed for a reason of its own. Such a visit is made again."""
    path = trial / "result.json"
    return path.exists() and json.loads(path.read_text(encoding="utf-8")).get("reward_valid") is False


def one_run(cases: Sequence[Mapping]) -> None:
    """Refuse the cases of a job that were not all made by the same release, engine, levels and pace."""
    first = cases[0]["truth"]
    if any(c["truth"][part] != first[part] for c in cases for part in ("release", "engine", "levels", "pace")):
        raise ValueError("the job mixes releases, engines, levels or paces")


def collect(job: Path, investigator: str, out: Path) -> Path:
    """Add one investigator's finished trials to a run directory, family by family."""
    trials = [p.parents[1] for p in sorted(job.glob("*/verifier/case.json")) if not outside(p.parents[1])]
    cases = [json.loads((t / "verifier" / "case.json").read_text(encoding="utf-8")) for t in trials]
    if not cases:
        raise ValueError(f"{job} holds no finished trial")
    names = [case["episode"]["id"] for case in cases]
    if len(set(names)) != len(names):
        raise ValueError("a company was visited twice in this job; the protocol sends an investigator once")
    if any(case["truth"]["side"] != case["truth"]["family"]["family"]["shown"] for case in cases):
        raise ValueError("an investigator is shown one side of a family, the one the key drew")
    one_run(cases)
    first = cases[0]["truth"]
    if not (pace := Pace(*first["pace"])).free:
        investigator = f"{investigator}@{pace.least}-{pace.most}"       # another task than the benchmark's, so another name
    prompts = [prompt_of(trial, case) for trial, case in zip(trials, cases, strict=True)]
    if len(versions := {p["version"] for p in prompts}) > 1:
        raise ValueError(f"the job mixes prompts: {', '.join(sorted(versions))}")
    if (version := versions.pop()) != REGISTERED and pace.free:
        investigator = f"{investigator}+{version}"                      # other words than the registered ones, so another name
    release = Release.of(first["release"])
    folder = out / release.name / first["family"]["family"]["split"]
    if any((folder / "episodes" / investigator / f"{name}.json").exists() for name in names):
        raise ValueError(f"{investigator} already visited a company of this job; the protocol sends an investigator once")
    for trial, case, prompt in zip(trials, cases, prompts, strict=True):
        if version != REGISTERED:
            case["episode"]["prompt"] = prompt
        case["episode"]["session"] = session(trial, case["episode"]["events"], pace.budget(release.visits).actions)
        lay(case, investigator, folder)
    path = folder / "truth" / "key.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    write_json(path, known | {name: where for case in cases for name, where in key(case).items()})
    split, path = Split(folder), folder / "manifest.json"
    known, came = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}, split.investigators()
    built = len(split.families)
    write_json(path, {
        "release": release.digest(), "families": built, "built": built, **first["engine"], **known,
        "programs": [n for n in came if split.cost(n) is None], "models": [n for n in came if split.cost(n)]})
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--investigator", required=True)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    given = parser.parse_args()
    print(collect(given.job, given.investigator, given.out))
