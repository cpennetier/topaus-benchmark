"""Runs under the engine's lab and its Python, and never here: draws companies from the calibrated populations.

    <lab python> lab_side.py <engine checkout> <kind> ...

It prints one line of digests, then one line of JSON for every line `<kind> <seed>` it reads. Nothing is drawn here
that the lab does not draw: `regions.deliver.population(data).draw(seed)` is its own published way."""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.dont_write_bytecode = True          # the checkout stays as it was
sys.path[:0] = [str(ROOT / "lab"), str(ROOT / "lab" / "src")]

from regions import deliver  # noqa: E402

data = {kind: json.loads((ROOT / "lab" / "results" / "regions" / f"{kind}.json").read_bytes()) for kind in sys.argv[2:]}
populations = {kind: deliver.population(found) for kind, found in data.items()}
published = {kind: {int(row["seed"]) for row in found["sample"]} for kind, found in data.items()}
print(json.dumps({kind: p.digest for kind, p in populations.items()}), flush=True)
for line in sys.stdin:
    kind, seed = line.split()
    if int(seed) in published[kind]:
        raise SystemExit(f"seed {seed} is one of the published examples of {kind}")
    anchor, job = populations[kind].draw(int(seed))
    print(json.dumps({"anchor": anchor, "recipe": job["recipe"], "laws": job["laws"], "ai": job["aiSwitch"]["mode"]}), flush=True)
