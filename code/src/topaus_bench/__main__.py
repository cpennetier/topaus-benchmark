"""The one command. Builds the companies, runs the investigators, scores them and writes the tables."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import threading
import time
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from topaus_bench import lost, makers, results
from topaus_bench.design import KEYS, SIDES, SPLITS, Family, Plant, Release, companies, episode_id, families, in_turn
from topaus_bench.populations import companies as drawn_from
from topaus_bench.run import AT_ONCE, Plan, run_split, write_json
from topaus_bench.source import Engine, binary


def spread(all_: list[Family], count: int | None) -> list[Family]:
    """`count` companies, each with its siblings, so that a pilot meets every recipe and problem: the first in turn of a
    release of siblings, and at even steps of any other."""
    found = companies(all_)
    if count is not None and len(found) < len(all_):
        return [family for siblings in in_turn(all_)[:count] for family in siblings]
    if count is None or count >= len(found):
        return all_
    return [family for i in range(count) for family in found[(2 * i + 1) * len(found) // (2 * count)]]


def later(all_: list[Family], after: int) -> list[Family]:
    """The companies after the first `after` in the run's order, each with its siblings."""
    return [family for siblings in in_turn(all_)[after:] for family in siblings] if after else all_


def only(all_: list[Family], cells: list[str]) -> list[Family]:
    """The families of the recipes, or of the recipes' problems, that are named."""
    found = [f for f in all_ if not cells or {f.recipe, f"{f.recipe}/{f.plant.problem}"} & set(cells)]
    if missing := [c for c in cells if not any(c in (f.recipe, f"{f.recipe}/{f.plant.problem}") for f in found)]:
        raise ValueError(f"the release plants nothing in {', '.join(missing)}")
    return found


def named(all_: list[Family], file: Path | None) -> list[Family]:
    """The families of the companies a file names, in the design's order."""
    if file is None:
        return all_
    wanted = set(json.loads(file.read_text(encoding="utf-8"))["companies"])
    if missing := wanted - {f.company for f in all_}:
        raise ValueError(f"no company of this split: {', '.join(sorted(missing))}")
    return [f for f in all_ if f.company in wanted]


def part(all_: list[Family], share: str | None) -> list[Family]:
    """One of N shares of the companies, in the design's order, siblings together: "2/3" is the second, the fifth and so on.

    Four neighbours stay together, two of each half, so every share has both halves and shows both sides."""
    if share is None:
        return all_
    which, of = map(int, share.split("/"))
    if not 1 <= which <= of:
        raise ValueError(f"{share} is no share")
    cells: dict[tuple, int] = {}
    out = []
    for siblings in companies(all_):
        first = siblings[0]
        cell = (first.recipe, None if len(siblings) > 1 else (first.plant.problem, first.dose))
        cells[cell] = cells.get(cell, -1) + 1
        if cells[cell] // 4 % of == which - 1:
            out += siblings
    return out


def committed(config: Path, release: Release, directory: Path, frozen: Path, key: bytes) -> dict:
    """The frozen levels of a sealed run, once the key, the run and the levels are shown to be the ones committed before it, with the
    levels at which the chances of language models are read. Those come from the rehearsal: no sealed company sets them.

    Every family is drawn again and compared with the one stored, in every field but `units`, which the simulator draws
    and which is read back from the stored file. A run that says it is unfinished may lack some."""
    bound = json.loads(config.with_name(f"{release.name}-commitment.json").read_text(encoding="utf-8"))
    made = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    told, unbuilt = ([json.loads(p.read_text(encoding="utf-8"))["family"] for p in (directory / "truth" / of).glob("*.json")] for of in ("families", "unbuilt"))
    # The names alone do not show it: a release file with its lines in another order draws other companies under the same names.
    units = {(f["recipe"], f["draw"]): f["units"] for f in (*told, *unbuilt)}
    whole = {f.id: json.loads(json.dumps(asdict(f))) for f in families(release, "sealed", key, lambda recipe, number: units.get((recipe, number), 1))}
    same = all(whole.get(f["id"]) == f for f in (*told, *unbuilt)) and (made.get("unfinished", False) or len(whole) == len(told) + len(unbuilt))
    drawn = {episode_id(key, one, side): side for f in told for one in [Family(**{**f, "plant": Plant(**f["plant"])})] for side in SIDES}
    right = {
        "the key": hashlib.sha256(key).hexdigest() == bound["key_sha256"],
        "the companies the key draws": same and {n: of["side"] for n, of in json.loads((directory / "truth" / "key.json").read_text(encoding="utf-8")).items()} == drawn,
        "the release file": release.digest() == bound["release"],
        "the release of the run": made["release"] == bound["release"],
        "the engine": made["engine"] == bound["engine"],
        "the engine's binary": made["engine_sha256"] == bound["engine_sha256"],
        "the frozen levels": hashlib.sha256(frozen.read_bytes()).hexdigest() == bound["frozen_sha256"],
    }
    if other := [name for name, same in right.items() if not same]:
        raise ValueError(f"not what was committed before the sealed run: {', '.join(other)}")
    return json.loads(frozen.read_text(encoding="utf-8")) | {"model_levels": bound["model_levels"]}


def main() -> None:
    parser = argparse.ArgumentParser(prog="./reproduce", description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="a file of releases/")
    parser.add_argument("--split", choices=SPLITS, default="development")
    parser.add_argument("--key-file", type=Path, help="the sealed split's secret, kept outside this repository")
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--investigate", action="append", default=[], metavar="NAME",
                        help="also run this language model of data/investigators.json; NAME~2 is a second run of it. Finished episodes are kept")
    parser.add_argument("--families", type=int, help="only this many families, spread evenly over the split, for a pilot")
    parser.add_argument("--after", type=int, default=0, metavar="N", help="leave out the first N companies in the run's order; --families then counts from there")
    parser.add_argument("--meets", type=int, metavar="N", help="of the companies chosen, only the first N to which a language model is sent; they must have been built")
    parser.add_argument("--count", action="store_true", help="only say how many companies are chosen and how many of them language models are sent to")
    parser.add_argument("--only", action="append", default=[], metavar="RECIPE[/PROBLEM]",
                        help="only these families, so that several machines share a survey; the release's list of problems stays whole")
    parser.add_argument("--part", metavar="I/N", help="only the I-th of N shares of the companies, every cell alike")
    parser.add_argument("--companies", type=Path, metavar="FILE", help="only the companies this file of data/ names; not for the sealed split")
    parser.add_argument("--stores", type=Path, default=Path("/tmp"), help="where the engine keeps its files while it runs")
    parser.add_argument("--checkout", type=Path, help="the engine's source checkout, for the engine to check itself against")
    parser.add_argument("--lab", type=Path, help="the checkout whose lab draws calibrated companies; --checkout by default")
    parser.add_argument("--damage", action="store_true", help="only measure what the plants move; no investigator")
    parser.add_argument("--workers", type=int, default=1, help="families built at the same time")
    parser.add_argument("--minutes", type=float, help="start no family after this long; the same command goes on")
    parser.add_argument("--score-only", action="store_true", help="read a finished run; start no engine")
    args = parser.parse_args()
    release = Release.read(args.config)
    sealed = args.split == "sealed"
    frozen_first = args.split != "development"
    if sealed != (args.key_file is not None):
        parser.error("the sealed split, and only it, needs --key-file")
    if sealed and args.damage:
        parser.error("a survey sets its own threshold, on the companies it reads, so none is made of the sealed split")
    if sealed and args.companies:
        parser.error("the sealed split is met in its own order, not by a list")
    key = args.key_file.read_bytes().strip() if sealed else KEYS[args.split]
    root = args.out / release.name
    directory = root / args.split
    if sealed and not args.score_only and (directory / "results.json").exists():
        parser.error("this sealed run has been scored, and nothing is added to it any more")
    if not args.score_only:
        until = time.monotonic() + args.minutes * 60 if args.minutes else float("inf")
        # Beside language models a machine builds two families at a time, however many episodes run.
        plan = Plan(release, args.split, key, out=directory, building=threading.Semaphore(AT_ONCE if args.investigate else args.workers),
                    programs=not args.damage,
                    models={name: makers.named(name) for name in args.investigate})
        with Engine(binary(), builds=args.workers, stores=args.stores, checkout=args.checkout) as engine:
            note = {"engine": engine.commit, "engine_sha256": engine.digest(), "platform": f"{platform.system()} {platform.machine()}", "python": platform.python_version(),
                    "packages": {p: version(p) for p in ("numpy", "scipy", "pyarrow")}}
            with drawn_from(engine, release.populations, args.lab or args.checkout) as source:
                everyone = list(families(release, args.split, key, source.drawn and source.drawn.units))
                chosen = spread(later(part(only(named(everyone, args.companies), args.only), args.part), args.after), args.families)
                if args.meets is not None or args.count:
                    sent = [siblings for siblings in in_turn(chosen) if plan.meets(siblings)]
                    if args.count:
                        print(f"{len(in_turn(chosen))} companies, {len(sent)} of them met by a language model")
                        return
                    if args.meets > len(sent):
                        sys.exit(f"only {len(sent)} companies are built and met by a language model")
                    chosen = [family for siblings in sent[:args.meets] for family in siblings]
                if not run_split(source, plan, chosen, note, args.workers, until):
                    sys.exit("Stopped before the end. Run the same command again to go on, or with --score-only to read what there is.")
        if sealed:          # another investigator may still have to meet these companies
            print("Done, and nothing was read. When the last investigator is done, --score-only reads the sealed run, once and for all.")
            return
    if args.damage:
        result = results.survey(directory)
        parts = [results.flow_table(result), results.timing_table(result), results.damage_table(result), results.row_kinds_table(result)]
    else:
        kept = root / "frozen.json"
        frozen = committed(args.config, release, directory, kept, key) if sealed else json.loads(kept.read_text(encoding="utf-8")) if frozen_first else None
        episodes = lost.losses(directory)           # first, so that a record at odds with itself is known before anything is read
        result = results.score(directory, frozen)
        if not frozen_first and kept.exists() and json.loads(kept.read_text(encoding="utf-8")) != json.loads(json.dumps(result["frozen"])):
            print(f"{kept} holds other levels and is left as it is. Move it away to freeze these.", file=sys.stderr)
        elif not frozen_first:
            write_json(kept, result["frozen"])
        parts = ["## Evaluation families", results.table(result), results.curve_table(result), results.graded_table(result),
                 results.confusion_table(result), results.models_table(result), results.findable_table(result), results.pairs_table(result),
                 results.detection_table(result["detection"]), results.timing_table(result)]
        if episodes:
            parts += ["## Episodes lost", lost.table(episodes)]
        if result["calibration"]:
            parts += ["## Calibration families, on which every level was chosen", results.detection_table(result["calibration"])]
        parts += ["## All families", results.flow_table(result), results.damage_table(result), results.row_kinds_table(result)]
    text = "\n\n".join(parts)
    (directory / "table.md").write_text(text + "\n", encoding="utf-8")
    print(f"{release.name}, {args.split}. {release.status}.\n\n{text}")


if __name__ == "__main__":
    main()
