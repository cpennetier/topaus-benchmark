"""Which words an agent was given: the registered prompt, or another one, and then a score that is not comparable.

    python3 kaggle/task_prompt.py ../companies/company-19822159f34e3bbd --out build/own --add my-words.md
    python3 kaggle/task_prompt.py ../companies/* --out build/longer --version all-three

The first writes copies of the tasks whose prompt is the registered one followed by a file of your own, exactly as Harbor's own
`--extra-instruction-path my-words.md` would send it; the second, copies with a version of the words that this repository
holds. A copy says so beside its truth, where no agent can read it. The tasks given are never changed.

`given` reads what a finished trial was told, from the task's folder and from Harbor's own record of the run. It is what `task_read.py`,
`task_collect.py` and `task_replay.py` print. Only `--version` needs the repository's packages."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path

HERE = Path(__file__).resolve().parent
KNOWN = HERE / "registered-prompts.json"        # of each practice company
REGISTERED, OWN, OTHER, UNKNOWN = "registered", "own-words", "other", "unknown"
SAID = {
    REGISTERED: "the registered one",
    OWN: "the registered one plus words of your own",
    "all-three": "all-three, the longer prompt of this repository",
    OTHER: "not the registered one: its words were changed, or the agent was given more",
    UNKNOWN: "not known: this run does not say which words the agent was given",
}
APART = "NOT COMPARABLE with the registered results."


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def joined(instruction: str, added: list[str]) -> str:
    """The words and what follows them, as Harbor puts them together."""
    return "\n\n".join([instruction, *added])


def words(version: str) -> str:
    """The one sentence every output prints of the prompt."""
    return f"prompt: {SAID[version]}" + ("" if version == REGISTERED else f". {APART}")


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def registered_digest(name: str, made: Mapping) -> str | None:
    """Of a practice company, the published digest. Of another, what the task was told of itself when it was built."""
    return _json(KNOWN)["companies"].get(name) or made.get("registered_sha256")


def _found(path: str, trial: Path) -> Path | None:
    """A path of Harbor's record. One that is not whole starts where Harbor was called: here, or beside the folder of jobs."""
    return next((p for p in (Path(path).expanduser(), trial.parent.parent.parent / path) if p.exists()), None)


def record(trial: Path) -> tuple[dict, str | None]:
    """What Harbor wrote of how a trial was run, empty if it wrote nothing, and the words of its task, None if they are gone."""
    config = _json(trial / "result.json").get("config") or {}
    task = (config.get("task") or {}).get("path")
    folder = _found(task, trial) if task else None
    return config, (folder / "instruction.md").read_text(encoding="utf-8") if folder and (folder / "instruction.md").exists() else None


def given(trial: Path, case: Mapping) -> dict:
    """The prompt of one trial: its `version`, the SHA-256 of its full text and of the registered one, None where the run does not say.

    The text is read where the task still stands. If its folder is gone, what the task said of itself when it was made stands, if it said it."""
    truth, name = case.get("truth", {}), case["episode"]["id"]
    made = truth.get("prompt") or {}
    registered = registered_digest(name, made)
    config, text = record(trial)
    agent = config.get("agent") or {}
    # Other ways Harbor has to tell an agent something: a skill, a second agent that speaks to it, a prompt of the agent's own.
    more = bool(agent.get("skills") or config.get("user_agent") or any(value and ("prompt" in key or "instruction" in key) for key, value in (agent.get("kwargs") or {}).items()))
    files, inline = config.get("extra_instruction_paths") or [], config.get("extra_instructions") or []
    base = digest(text) if text is not None else made.get("sha256")
    read = [_found(path, trial) for path in files]
    added = bool(files or inline)
    full = None if more else base       # what a skill or a template added is not at hand
    if added and not more:
        full = digest(joined(text, [*(p.read_text(encoding="utf-8") for p in read), *inline])) if text is not None and all(read) else None
    if base is None or registered is None:
        version = OTHER if more or added else UNKNOWN
    elif more:
        version = OTHER
    elif base == registered:
        version = OWN if added else REGISTERED
    else:
        version = made["version"] if base == made.get("sha256") and made.get("version") in SAID and not added else OTHER
    return {"version": version, "sha256": full, "registered_sha256": registered}


def lines(found: Mapping[str, Mapping]) -> list[str]:
    """What is printed above the scores of a job, from the prompt of each company: which prompt, and the digest of any that is not the registered one."""
    versions = list(dict.fromkeys(f["version"] for f in found.values()))
    out = []
    for version in versions:
        mine = {name: f for name, f in found.items() if f["version"] == version}
        out.append(words(version) + (f" ({len(mine)} of {len(found)} companies)" if len(versions) > 1 else ""))
        if version != REGISTERED:
            out += [f"  SHA-256 of the full prompt, {name}: {f['sha256'] or 'not known'}" for name, f in mine.items()]
    return out


def changed(task: Path, out: Path, *, add: str | None = None, version: str | None = None) -> Path:
    """A copy of one task with other words. Exactly one of `add`, a text of one's own, and `version`, a name of the repository's."""
    if (add is None) == (version is None):
        raise ValueError("give words of your own, or the name of a version")
    if add is not None and not add.strip():
        raise ValueError("the file of your own words is empty")
    text, truth = (task / "instruction.md").read_text(encoding="utf-8"), _json(task / "tests" / "truth.json")
    if not truth:
        raise ValueError(f"{task} is not the folder of a task")
    registered = registered_digest(truth["episode"], truth.get("prompt") or {})
    if digest(text) != registered:
        raise ValueError(f"{task.name}: its prompt is not the registered one; start from the task as it was published")
    if version is not None:
        sys.path[:0] = [str(HERE.parent / "src")]
        from topaus_bench.arms import reworded
        told = reworded(text, version)
    else:
        told = joined(text, [add])
    to = out / task.name
    shutil.copytree(task, to)       # refuses a folder that exists
    (to / "instruction.md").write_text(told, encoding="utf-8")
    truth["prompt"] = {"version": version or OWN, "sha256": digest(told), "registered_sha256": registered}
    (to / "tests" / "truth.json").write_text(json.dumps(truth, ensure_ascii=False), encoding="utf-8")
    return to


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tasks", type=Path, nargs="+", help="the folders of the tasks to copy")
    parser.add_argument("--out", type=Path, required=True, help="a folder for the copies")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--add", type=Path, help="a file of your own words, put after the registered prompt")
    which.add_argument("--version", choices=[v for v in SAID if v not in (REGISTERED, OWN, OTHER, UNKNOWN)], help="a version of the words that this repository holds")
    args = parser.parse_args()
    tasks = [t for t in args.tasks if (t / "instruction.md").exists()]
    if not tasks:
        parser.error("none of these is the folder of a task")
    try:
        add = args.add.read_text(encoding="utf-8") if args.add else None
        for task in tasks:
            print(changed(task, args.out, add=add, version=args.version))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
    print(words(args.version or OWN))


if __name__ == "__main__":
    main()
