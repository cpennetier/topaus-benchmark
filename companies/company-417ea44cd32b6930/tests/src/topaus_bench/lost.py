"""The episodes that a run lost by no fault of its model, counted for each model from what the run wrote down. No answer is read or printed.

The rule is in PROTOCOL.md, section 8: an episode lost after its model had begun is written under `lost/`, its company is met again once, and the episode
that is kept says so; lost twice, or ended by a tool that is not the episode's, the company is given up. The first run's code kept no such record.

    python3 -m topaus_bench.lost <run folder> [<log> …]      # with logs: how many of the recorded losses stand in them"""
from __future__ import annotations

import json
import sys
from collections.abc import Iterable
from pathlib import Path

AGAIN = 1        # how often a company is met again


def _read(path: Path) -> list | dict:
    return json.loads(path.read_text(encoding="utf-8"))


def losses(directory: Path) -> dict[str, dict[str, int]]:
    """For each model: the episodes kept, the episodes lost, the companies they were with, and what became of those companies. A record that does not
    agree with itself is refused, so that it is found before a run is read and not after."""
    given_up = _read(directory / "manifest.json").get("lost", {})
    out = {}
    for name in sorted({p.name for of in ("episodes", "lost") if (directory / of).is_dir() for p in (directory / of).iterdir() if p.is_dir()}):
        kept = {p.stem: _read(p).get("lost_before", []) for p in (directory / "episodes" / name).glob("*.json")}
        lost = {p.stem: _read(p) for p in (directory / "lost" / name).glob("*.json")}
        gone = {n for n, each in lost.items() if n not in kept and (len(each) > AGAIN or any(one["breach"] for one in each))}
        if {n: before for n, before in kept.items() if before} != {n: each for n, each in lost.items() if n in kept}:
            raise ValueError(f"{name}: the episodes that were kept and the record of those lost do not agree")
        if sorted(gone) != sorted(given_up.get(name, ())):
            raise ValueError(f"{name}: the companies given up are not those that the run's list names")
        out[name] = {"kept": len(kept), "lost": sum(map(len, lost.values())), "companies": len(lost), "met_again": len(lost.keys() & kept.keys()), "given_up": len(gone),
                     "waiting": len(lost.keys() - kept.keys() - gone), "foreign_tool": sum(bool(one["breach"]) for each in lost.values() for one in each)}
    return out


def in_logs(directory: Path, logs: Iterable[Path]) -> dict[str, tuple[int, int]]:
    """For each model, how many of its recorded losses have their error in these logs, and how many were recorded."""
    said = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in logs)
    errors: dict[str, list[str]] = {}
    for path in sorted((directory / "lost").glob("*/*.json")):
        for one in _read(path):                     # an error without a message is known by its kind
            kind, _, message = one["error"].partition(": ")
            errors.setdefault(path.parent.name, []).append((message.strip() or kind).splitlines()[0])
    return {name: (sum(e in said for e in found), len(found)) for name, found in errors.items()}


def table(found: dict[str, dict[str, int]]) -> str:
    head = ("| Model | Episodes kept | Episodes lost | Companies they were with | Of these: met again and kept | Given up | Still to be met again | Lost to a foreign tool |", "| :-- |" + " --: |" * 7)
    rows = ["| " + " | ".join([name, *(str(of[k]) for k in ("kept", "lost", "companies", "met_again", "given_up", "waiting", "foreign_tool"))]) + " |" for name, of in found.items()]
    return "\n".join([*head, *rows]) + "\n\nLost: ended by the harness, the network or the service after the model had begun. As the run recorded it; code older than the second run's kept no record."


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    print(table(losses(folder)))
    if len(sys.argv) > 2:
        for model, (there, of_) in in_logs(folder, map(Path, sys.argv[2:])).items():
            print(f"{model}: {there} of {of_} recorded losses stand in the logs")
