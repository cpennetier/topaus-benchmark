"""Makes a page of your own run: what your model believed on each day it looked, what it asked, when it called; then, when you ask, what was true.

    python3 kaggle/task_replay.py jobs/<job>                        every company of a finished Harbor job
    python3 kaggle/task_replay.py jobs/<job> --only company-19822159f34e3bbd --out pages

One HTML file a company, in `build/replays/<job>` unless `--out` says otherwise. It opens with a double click, and nothing in it asks the network for anything. It needs the packages of
`pyproject.toml`, and neither the engine nor Docker. Only open companies are accepted.

The model's name is the one Harbor recorded; `--name` gives another."""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE)]

import task_prompt  # noqa: E402
from task_collect import outside, session  # noqa: E402
from task_verify import key, lay  # noqa: E402

from topaus_bench import own, replay  # noqa: E402
from topaus_bench.design import KEYS, SIDES, Family, Release, episode_id, families  # noqa: E402
from topaus_bench.env import Pace  # noqa: E402
from topaus_bench.results import Split  # noqa: E402
from topaus_bench.run import write_json  # noqa: E402


def drawn_openly(truth: Mapping) -> Family:
    """The family of a task's company, drawn again with the public key of its split. A company that no such key draws is refused."""
    known = truth["family"]["family"]
    if known["split"] not in KEYS:
        raise replay.NotDevelopment("only an open company is shown")
    drawn = next((f for f in families(Release.of(truth["release"]), known["split"], KEYS[known["split"]], lambda *_: known["units"]) if f.id == known["id"]), None)
    if drawn is None:
        raise replay.NotDevelopment("this family is not one the open key draws")
    return drawn


def recorded(case: Mapping, words: str) -> dict:
    """One finished trial as a recording of the public page: the company it met, and the other run of that company, where nobody was sent."""
    truth, side = case["truth"], case["truth"]["side"]
    known, by = truth["family"]["family"], f"run-{re.sub(r'[^a-z0-9]+', '-', words.lower()).strip('-')}"
    drawn = drawn_openly(truth)
    if side == "planted" and truth["family"]["identical"]:
        raise ValueError("the planted company is identical to its twin; there is nothing to show")
    if side == "twin":
        # A healthy company carries the name of a family whose problem was never planted in it. The dose of that problem has gone round
        # otherwise since some of these companies were drawn; the company itself has not changed, and all else must still be what the key draws.
        known = {**known, **{part: json.loads(json.dumps(asdict(drawn)))[part] for part in ("plant", "dose")}}
        case = {**case, "truth": {**truth, "family": {**truth["family"], "family": known}}}
    with tempfile.TemporaryDirectory() as made:
        lay(case, by, Path(made))
        write_json(Path(made) / "truth" / "key.json", key(case))
        split = Split(Path(made))
    said = json.loads(json.dumps({**case["episode"], "session": {"ask": truth["ask"]}}))
    companies = {s: replay.as_met(split, known["id"], s, said, by, None) if s == side else replay.unmet(split, known["id"], s, episode_id(KEYS[known["split"]], drawn, s)) for s in SIDES}
    return replay.assembled(split, known["id"], {"name": by, "words": words, "ask": truth["ask"]}, companies, case["times"] or truth["times"], case["outcome"])


def page(trial: Path, name: str | None = None) -> tuple[str, str]:
    """The company of one trial and its page."""
    case, reward = (json.loads((trial / "verifier" / f"{part}.json").read_text(encoding="utf-8")) for part in ("case", "reward"))
    told = trial / "result.json"
    info = (json.loads(told.read_text(encoding="utf-8")) if told.exists() else {}).get("agent_info") or {}
    words = name or (info.get("model_info") or {}).get("name") or info.get("name") or "An unnamed agent"
    prompt, truth = task_prompt.given(trial, case), case["truth"]
    recording = recorded(case, words)
    spent = session(trial, case["episode"]["events"], Pace(*truth["pace"]).budget(Release.of(truth["release"]).visits).actions)
    agent = f"{info['name']} {info['version']}" if info.get("name") else None
    return case["episode"]["id"], own.page(recording, truth["side"], reward, {**prompt, "words": task_prompt.words(prompt["version"])}, agent, spent)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", type=Path, help="the folder of one finished Harbor job")
    parser.add_argument("--only", help="one company of the job")
    parser.add_argument("--name", help="what to call the model on the page")
    parser.add_argument("--out", type=Path, help="a folder for the pages; without it, build/replays/<job>")
    args = parser.parse_args()
    trials = [p.parents[1] for p in sorted(args.job.glob("*/verifier/reward.json")) if not outside(p.parents[1])]
    out, made = args.out or Path("build") / "replays" / args.job.resolve().name, 0
    for trial in trials:
        if args.only and json.loads((trial / "verifier" / "case.json").read_text(encoding="utf-8"))["episode"]["id"] != args.only:
            continue
        try:
            company, text = page(trial, args.name)
        except ValueError as why:       # of one company: the others are still made
            print(f"{trial.name}: {why}", file=sys.stderr)
            continue
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{company}.html").write_text(text, encoding="utf-8")
        print(out / f"{company}.html")
        made += 1
    if not made:
        sys.exit("No page was made: this job holds no finished company that can be shown.")


if __name__ == "__main__":
    main()
