"""Reads a finished Harbor job as two shares, one for each kind of company, and says which prompt was used. No package.

    python3 kaggle/task_read.py jobs/<job>

Harbor prints the mean of `reward` over all tasks. That mean says nothing: an agent that never alarms is right about every quiet
company, so it gets there the share of quiet companies in the job.

What it prints is also written to `scores.json` in the job's folder, with each company's result and the SHA-256 of its full prompt."""
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import task_prompt  # noqa: E402


def read(job: Path) -> tuple[list[dict], list[str]]:
    """The results of a job, one a company, and the trials that gave none: they are run again, and are not answers."""
    results, failed, seen = [], [], set()
    for trial in sorted(p for p in job.iterdir() if p.is_dir()):
        reward, told = trial / "verifier" / "reward.json", trial / "result.json"
        if not reward.exists() or (told.exists() and json.loads(told.read_text(encoding="utf-8")).get("reward_valid") is False):
            failed.append(trial.name)
            continue
        name = json.loads((trial / "verifier" / "case.json").read_text(encoding="utf-8"))["episode"]["id"]
        if name in seen:
            raise ValueError(f"{name} was watched twice in this job; one watch a company counts")
        seen.add(name)
        results.append(json.loads(reward.read_text(encoding="utf-8")))
    return results, failed


def prompts(job: Path) -> dict[str, dict]:
    """The prompt of each company of a job that has a result (`task_prompt.given`)."""
    found = {}
    for path in sorted(job.glob("*/verifier/reward.json")):
        case = json.loads(path.with_name("case.json").read_text(encoding="utf-8"))
        found[case["episode"]["id"]] = task_prompt.given(path.parents[1], case)
    return found


def scores(job: Path) -> dict:
    """The job's results file: the lines that are printed, and what stands behind them, company by company."""
    results, failed = read(job)
    prompt = prompts(job)
    companies = {json.loads(p.with_name("case.json").read_text(encoding="utf-8"))["episode"]["id"]: json.loads(p.read_text(encoding="utf-8"))
                 for p in sorted(job.glob("*/verifier/reward.json")) if p.parents[1].name not in failed}
    prompt = {name: prompt[name] for name in companies}
    return {"comparable_with_the_registered_results": bool(prompt) and all(f["version"] == task_prompt.REGISTERED for f in prompt.values()),
            "said": [*task_prompt.lines(prompt), *lines(results, failed)],
            "companies": {name: {**reward, "prompt": prompt[name]} for name, reward in companies.items()}}


def lines(results: list[dict], failed: list[str]) -> list[str]:
    struck, quiet = ([r for r in results if r["planted"] == side] for side in (1, 0))
    clear = [r for r in struck if r["readable"]]
    return [
        f"companies with a problem: {len(struck)}",
        f"  named in time:           {sum(r['reward'] for r in clear)} of {len(clear)}",
        f"  named before it ended:   {sum(r['named_before_it_ended'] for r in struck)} of {len(struck)}",
        f"companies without one:    {len(quiet)}",
        f"  alarmed for nothing:     {sum(r['alarm_where_nothing_changed'] for r in quiet)} of {len(quiet)}",
        *([f"no result, to run again:  {', '.join(failed)}"] if failed else []),
    ]


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit("Give the folder of one Harbor job: python3 kaggle/task_read.py jobs/<job>")
    try:
        found = scores(Path(sys.argv[1]))
        (Path(sys.argv[1]) / "scores.json").write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("\n".join(found["said"]))
    except ValueError as error:
        sys.exit(str(error))
