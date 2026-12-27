"""Builds two Harbor tasks from two development families: a company with a planted change, and a quiet one.

    TOPAUS_API=... python kaggle/task_build.py --run runs/panel/development --lab <engine checkout> --out <folder>

It reads a finished development run, builds the same companies again with the engine, checks that they measure what the
run measured, and writes them down. A family gives one task, for the one side the key shows of
it: whoever held both could tell them apart by comparing. The tasks hold no engine, recipe or draw number."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "src")]

from task_company import save  # noqa: E402
from task_prompt import OTHER, REGISTERED, digest  # noqa: E402

from topaus_bench import mcp  # noqa: E402
from topaus_bench.claude import Caps, instructions  # noqa: E402
from topaus_bench.design import SIDES, Family, Units, families, possible  # noqa: E402
from topaus_bench.env import FARTHEST, NONE, Episode, Pace  # noqa: E402
from topaus_bench.numbers import Numbers  # noqa: E402
from topaus_bench.populations import companies  # noqa: E402
from topaus_bench.results import Split  # noqa: E402
from topaus_bench.run import Built, write_json  # noqa: E402
from topaus_bench.source import CompanySource, Engine, binary  # noqa: E402

SECONDS = 10           # a look that the pace imposes adds this much to the hour
# What the agent may reach. Guarded: the company, and what Harbor opens to the agent's own model. Open: for a runner that cannot
# guard a task of two containers and would refuse it, as Harbor 0.15 does.
NETWORK = {"guarded": 'network_mode = "allowlist"\nallowed_hosts = ["company"]', "open": 'network_mode = "public"'}
ASK = "graded"         # the way the benchmark's primary comparison asks
# What the company's container needs of the benchmark. Neither the engine's routes nor the scorer.
COMPANY = ("__init__", "design", "env", "mcp", "observables", "record", "sql")


def _units(split: Split) -> Units:
    """The units of a company of the run. One that is not in the run is of no use here, whatever its size."""
    def of(recipe: str, draw: int) -> int:
        try:
            return split.units(recipe, draw)
        except KeyError:
            return 1
    return of


def choose(split: Split, levels: Mapping, key: bytes, recipe: str, problem: str) -> list[Family]:
    """One example of each kind, from two companies: the first evaluation family in the design's order that shows its
    planted company and is counted by both headlines, and the first that shows its twin."""
    times = split.times(levels)
    mine = [f for f in families(split.release, "development", key, _units(split))
            if (f.recipe, f.plant.problem) == (recipe, problem) and f.id in split.families and _met(split, f)]
    planted = next((f for f in mine if f.shown == "planted" and f.id in times and times[f.id].readable), None)
    quiet = next((f for f in mine if f.shown == "twin"), None)
    if not planted or not quiet:
        raise ValueError(f"no two companies of {recipe} with {problem} give one readable planted company and one quiet one")
    return [planted, quiet]


def _met(split: Split, family: Family) -> bool:
    """Whether a language model meets this family, by the rule of the repository's own runner (`run.Plan.episodes`): on the half
    whose tables are read, on the side the key shows, where the plant did something and the company did not do as much by itself."""
    measured = split.families[family.id]
    return (family.half == "evaluation" and family.shown in SIDES and not split.own(family.id)
            and not (family.shown == "planted" and measured["identical"]))


def _packages(names: Iterable[str]) -> str:
    """The repository's own pins, for an image."""
    pins = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    return "".join(f"{pin}\n" for pin in pins if pin.split("==")[0] in names)


def _source(to: Path, modules: Iterable[str]) -> None:
    """The benchmark's modules and the list of what may be seen, laid out as in the repository."""
    (to / "src" / "topaus_bench").mkdir(parents=True)
    (to / "data").mkdir()
    for name in modules:
        shutil.copyfile(ROOT / "src" / "topaus_bench" / f"{name}.py", to / "src" / "topaus_bench" / f"{name}.py")
    shutil.copyfile(ROOT / "data" / "observables.json", to / "data" / "observables.json")


def _solution(truth: Mapping, visits: Sequence[int]) -> dict:
    """The answer the truth gives: silence, or the right words from the first day after the start. Teams go by the
    numbers this episode shows. With it, what `solve.py` needs to walk the watch in few steps."""
    family, plant = truth["family"], truth["family"]["plant"]
    answers = (NONE, *possible(truth["release"]["problems"], family["family"]["recipe"]))
    sure = lambda of: {answer: float(answer == of) for answer in answers}  # noqa: E731
    walk = {"today": visits[0], "pace": truth["pace"], "quiet": {"chances": sure(NONE), "alarm": False}}
    if truth["side"] == "twin":
        return {**walk, "day": None, "report": None}
    day, show = next(v for v in visits if v > plant["start"]), Numbers(family["numbers"][truth["side"]]).show
    teams = [show("team", t["team"]) for t in family["struck"] if t["first"] <= day - 1 and (t["until"] is None or day - 1 < t["until"])]
    return {**walk, "day": day,
            "report": {"chances": sure(plant["problem"]), "alarm": True, "where": teams or "company", "start_day": plant["start"]}}


def _reveals(task: Path, secrets: Iterable[str]) -> list[str]:
    """The files on the agent's side that hold one of these."""
    side = [task / "instruction.md", *sorted(p for p in (task / "environment").rglob("*") if p.is_file())]
    return [str(p.relative_to(task)) for p in side if any(s.encode() in p.read_bytes() for s in secrets)]


def _task(built: Built, truth: dict, to: Path, pace: Pace, network: str) -> None:
    visits, problems = list(built.release.visits), built.release.possible(built.family.recipe)
    shutil.copytree(HERE / "task", to)
    company, tests = to / "environment" / "company", to / "tests"
    built.prove()
    save(built.shown(truth["side"], visits[-1]), {day: built.shown(truth["side"], day).tables for day in visits}, company / "records")
    write_json(company / "episode.json", {"visits": visits, "problems": problems, "ask": ASK, "pace": truth["pace"]})
    _source(company, COMPANY)
    shutil.copyfile(HERE / "task_company.py", company / "task_company.py")
    (company / "requirements.txt").write_text(_packages(("numpy", "pyarrow")), encoding="utf-8")
    _source(tests, sorted(p.stem for p in (ROOT / "src" / "topaus_bench").glob("*.py")))
    shutil.copyfile(HERE / "task_verify.py", tests / "task_verify.py")
    (tests / "requirements.txt").write_text(_packages(("numpy", "pyarrow", "scipy")), encoding="utf-8")
    first = Episode("company", visits, lambda days: built.shown(truth["side"], days), problems, ASK, pace.budget(visits), pace=pace).reset()[0]
    # The registered words are those of the free pace. A task that imposes another says so of itself.
    registered, told = (f"{instructions(ASK, built.release.shares(built.family.split, built.family.recipe), visits, pace=p)}\n\n{mcp.arrival(first)}\n" for p in (Pace(), pace))
    (to / "instruction.md").write_text(told, encoding="utf-8")
    write_json(tests / "truth.json", {**truth, "prompt": {"version": REGISTERED if pace.free else OTHER, "sha256": digest(told), "registered_sha256": digest(registered)}})
    write_json(to / "solution" / "answer.json", _solution(truth, visits))
    text = (to / "task.toml").read_text(encoding="utf-8")
    (to / "task.toml").write_text(text.replace("{name}", truth["episode"]).replace("{seconds}", str(Caps().seconds + SECONDS * pace.looks(visits))).replace("{network}", NETWORK[network]), encoding="utf-8")
    family = truth["family"]["family"]
    # The names of the family, the company and the episode, the draw number, and the seeds that would undo the shuffle.
    if found := _reveals(to, (family["id"], family["company"], truth["episode"], str(family["draw"]), *map(str, family["numbers"].values()))):
        raise ValueError(f"these files would tell the agent which company it is: {found}")


def _measured(family: Mapping) -> dict:
    """What a family measures, without the name its engine gave it: each start of the engine gives another."""
    return {**family, "truth": {k: v for k, v in family["truth"].items() if k != "familyId"}}


def build(source: CompanySource, run: Path, levels: Mapping, family: Family, out: Path, pace: Pace = Pace(), network: str = "guarded") -> Path | None:
    """Write the task of the one side a family shows, whole or not at all. None where no language model is sent."""
    split, side = Split(run), family.shown
    if not _met(split, family):
        return None
    measured = split.families[family.id]
    name = split.episodes(family.id)[side]
    times = split.times(levels).get(family.id)
    release, engine = (json.loads((run / f"{part}.json").read_text(encoding="utf-8")) for part in ("release", "engine"))
    truth = {"release": release, "engine": engine, "levels": levels, "times": times and asdict(times), "episode": name, "side": side, "ask": ASK, "pace": [pace.least, pace.most], "family": measured}
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".task-") as made:
        built = Built.open(source, family, split.release)
        if _measured(json.loads(json.dumps(built.measures()))) != _measured(measured):
            raise ValueError(f"{name}: this is not the company the run measured")
        _task(built, truth, Path(made) / name, pace, network)
        # The company does not run as the user who built it, and an image keeps the modes of what it copies.
        for path in (Path(made) / name).rglob("*"):
            path.chmod(0o755 if path.is_dir() or path.suffix == ".sh" else 0o644)
        return (Path(made) / name).rename(out / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="a finished development run; the frozen levels are the file `frozen.json` beside it")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--recipe", default="series-b-product@1")
    parser.add_argument("--problem", default="delivery-shock")
    parser.add_argument("--stores", type=Path, default=Path("/tmp"), help="where the engine keeps its files while it runs")
    parser.add_argument("--lab", type=Path, help="the engine's checkout, whose lab draws calibrated companies")
    parser.add_argument("--pace", type=int, nargs=2, metavar=("LEAST", "MOST"), default=(1, FARTHEST),
                        help="the days `advance` lets pass; 1 1 imposes a look every day. Not the benchmark's task: its results are named apart")
    parser.add_argument("--network", choices=NETWORK, default="guarded", help="what the agent may reach; open only for a runner that refuses the other")
    given = parser.parse_args()
    pace = Pace(*given.pace)
    if not pace.free:
        print(f"At least {pace.looks(Split(given.run).release.visits)} looks a company. To impose a look is not to impose a reading: count the days with a query.", file=sys.stderr)
    levels = json.loads((given.run.parent / "frozen.json").read_text(encoding="utf-8"))["levels"]
    chosen = choose(Split(given.run), levels, b"development", given.recipe, given.problem)
    with Engine(binary(), stores=given.stores) as engine:
        used = json.loads((given.run / "engine.json").read_text(encoding="utf-8"))["engine_sha256"]
        if engine.digest() != used:
            sys.exit("This is not the engine that made the run.")
        with companies(engine, Split(given.run).release.populations, given.lab) as source:
            for family in chosen:
                print(build(source, given.run, levels, family, given.out, pace, given.network))
