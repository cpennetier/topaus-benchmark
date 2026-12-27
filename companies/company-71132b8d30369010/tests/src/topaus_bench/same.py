"""Is this engine the one the numbers were made with? Builds a few families of a release and compares every record.

    python -m topaus_bench.same --config releases/calibrated-survey.json --kept data/same-engine.json

A binary built on another system has another digest. What must be equal is what it builds: the digest of both
companies' records, what the engine says it planted, and the commit it was built from. The settings of a calibrated company are
computed by the lab, and two systems' mathematics may differ in the last digit of a fraction. So fractions are compared to ten
digits, and the digest of the settings' text is left out: whether such a digit matters is what the records say. An empty field is left
out as well. `--write` keeps them. A file whose
`made_with` names another commit says that both commits must build the same companies."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from topaus_bench.__main__ import spread
from topaus_bench.design import SIDES, Family, Release, families
from topaus_bench.populations import companies
from topaus_bench.run import write_json
from topaus_bench.source import CompanySource, Engine, PlantRefused, Unreadable, binary


def digests(source: CompanySource, family: Family, horizon: int) -> dict:
    """What an engine makes of one family. A refusal is an answer too."""
    try:
        truth = source.truth(family.recipe, family.draw, horizon, family.plant)
        records = {side: source.record(family.recipe, family.draw, horizon, family.plant, side).digest for side in SIDES}
    except (PlantRefused, Unreadable) as error:
        return {"refused": type(error).__name__}
    # The family's number belongs to one engine's store, and the commit is compared on its own.
    told = {k: v for k, v in truth.raw.items() if k not in ("engine", "familyId")}
    if isinstance(told.get("recipe"), dict):
        told["recipe"] = {k: v for k, v in told["recipe"].items() if k != "sha256"}
    return {"truth": _to_ten_digits(told), **records}


def _to_ten_digits(value: object) -> object:
    if isinstance(value, float):
        return float(f"{value:.10g}")
    if isinstance(value, dict):          # a field that is empty says nothing, and a later engine may name one more
        return {k: _to_ten_digits(v) for k, v in value.items() if v is not None}
    return [_to_ten_digits(v) for v in value] if isinstance(value, list | tuple) else value


def differing(kept: dict, found: dict) -> dict[str, list[str]]:
    """The families that differ, and in what."""
    out = {}
    for name in sorted(kept.keys() | found.keys()):
        mine, other = kept.get(name, {}), found.get(name, {})
        if parts := sorted(k for k in mine.keys() | other.keys() if mine.get(k) != other.get(k)):
            out[name] = parts
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--kept", type=Path, required=True, help="the digests to compare with, or to write")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path, help="the checkout whose lab draws the companies; --checkout by default")
    args = parser.parse_args()
    release = Release.read(args.config)
    with Engine(binary(), stores=args.stores, checkout=args.checkout) as engine:
        with companies(engine, release.populations, args.lab or args.checkout) as source:
            chosen = spread(list(families(release, "development", b"development", source.drawn and source.drawn.units)), args.count)
            found = {"engine": engine.commit, "families": {f.id: digests(source, f, release.horizon) for f in chosen}}
    if args.write:
        write_json(args.kept, found)
        return
    kept = json.loads(args.kept.read_text(encoding="utf-8"))
    other = differing(kept["families"], json.loads(json.dumps(found["families"])))
    if other or kept["engine"] != found["engine"]:
        sys.exit(f"Another engine: built from {found['engine']}, kept from {kept['engine']}; {len(other)} of {len(kept['families'])} families differ: {other}")
    print(f"The same engine: {len(kept['families'])} families equal in every record, built from {found['engine']}.")


if __name__ == "__main__":
    main()
