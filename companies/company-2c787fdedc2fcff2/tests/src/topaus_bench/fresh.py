"""Draws the open companies on which a result of the practice companies is confirmed, by a rule. No language model is asked.

    python3 -m topaus_bench.fresh pool --out FILE                            the open companies nobody has met, for `--companies` of the main command
    python3 -m topaus_bench.fresh draw --run RUN --frozen FROZEN --out FILE  the ones that are met, from a run that built the pool

The pool is the open rehearsal's split without its companies that were already built. From it, in the design's order: as many healthy companies of each kind as
were met before, and for each struck company met before, one of the same kind with the same problem, which the yardstick can read. When the kind has no such
company left, the next struck one of that kind takes the place, whatever its problem. PROTOCOL.md, section 10."""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from topaus_bench.design import KEYS, Family, Release, companies, families, in_turn
from topaus_bench.results import Split
from topaus_bench.run import write_json

ROOT = Path(__file__).resolve().parents[2]
SPLIT = "rehearsal"
MET = ROOT / "data" / "practice-companies.json"
BUILT = frozenset({"eb4ff89a327ef5f0"})          # built for the rehearsal's programs, and met by no language model


def everyone(release: Release) -> list[list[Family]]:
    """The open companies in the order in which they would be met. Their numbers of units are not needed to choose."""
    return in_turn(families(release, SPLIT, KEYS[SPLIT], lambda recipe, number: 1))


def cell(siblings: Sequence[Family]) -> tuple[str, str | None]:
    """The kind of a company, and the problem with which it is shown; None for a healthy one."""
    return siblings[0].recipe, next((f.plant.problem for f in siblings if f.shown == "planted"), None)


def pool(all_: Sequence[Sequence[Family]], met: set[str]) -> list[Sequence[Family]]:
    return [s for s in all_ if s[0].company not in met | BUILT]


def draw(all_: Sequence[Sequence[Family]], met: set[str], fits: Mapping[str, bool]) -> list[str]:
    """The fresh companies, in the design's order. `fits` says of each company of the pool whether it may be met."""
    left = [s for s in pool(all_, met) if fits.get(s[0].company)]
    taken: set[str] = set()
    before = sorted((s for s in all_ if s[0].company in met), key=lambda s: cell(s)[1] is not None)
    missing = []
    for siblings in before:
        found = next((s for s in left if cell(s) == cell(siblings) and s[0].company not in taken), None)
        if found is None:
            missing.append(siblings)
        else:
            taken.add(found[0].company)
    for siblings in missing:            # after all the others, so that nobody's own cell is emptied
        kind, problem = cell(siblings)
        found = next((s for s in left if cell(s)[0] == kind and (cell(s)[1] is None) == (problem is None) and s[0].company not in taken), None)
        if found is None:
            raise ValueError(f"no company is left for {kind}, {problem}")
        taken.add(found[0].company)
    return [s[0].company for s in all_ if s[0].company in taken]


def fitting(split: Split, levels: Mapping) -> dict[str, bool]:
    """Whether each company of a run may be met: it was built and did not change by itself; and a struck one differs from its twin and is readable."""
    times, out = split.times(levels), {}
    for name, f in split.families.items():
        side, company = f["family"]["shown"], split.company(name)
        if side == "planted":
            out[company] = not split.own(name) and name in times and times[name].readable is not None
        elif side == "twin":
            out[company] = not split.own(name)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("pool", "draw"))
    parser.add_argument("--run", type=Path)
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    all_, met = everyone(Release.read(ROOT / "releases" / "panel.json")), set(json.loads(MET.read_text(encoding="utf-8"))["companies"])
    if a.step == "pool":
        write_json(a.out, {"companies": [s[0].company for s in pool(all_, met)]})
        return
    split = Split(a.run)
    if split.part != SPLIT:
        parser.error("fresh companies are drawn from the open rehearsal's split")
    fits = fitting(split, json.loads(a.frozen.read_text(encoding="utf-8"))["levels"])
    chosen = draw(all_, met, fits)
    about = "Open companies for the confirmation of 25 December 2026, drawn by the rule of src/topaus_bench/fresh.py, in the order of the design. Their key is public."
    a.out.write_text(json.dumps({"about": about, "split": SPLIT, "companies": chosen}, indent=1) + "\n", encoding="utf-8")
    kinds = {s[0].company: cell(s) for s in all_}
    print(len(fits), "built and shown,", sum(fits.values()), "may be met,", len(chosen), "drawn,", sum(kinds[c][1] is not None for c in chosen), "struck")


if __name__ == "__main__":
    main()
