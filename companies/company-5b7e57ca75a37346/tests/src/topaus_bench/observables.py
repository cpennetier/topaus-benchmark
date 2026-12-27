"""What an investigator may see: one data file, `data/observables.json`, read here and nowhere else."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pyarrow as pa

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "observables.json"


class Undecided(ValueError):
    """The engine serves something the list does not mention."""


@dataclass(frozen=True)
class File:
    """One served file as the investigator sees it."""

    name: str
    table: str | None
    permitted: bool
    row: str
    why: str
    columns: dict[str, dict]
    codes: dict[str, dict[str, str]]

    def shown(self, served: str) -> str:
        """The name a permitted column is shown under."""
        return self.columns[served].get("as", served)

    def project(self, table: pa.Table) -> pa.Table:
        """The permitted columns, in served order, under their shown names."""
        unknown = set(table.column_names) - self.columns.keys()
        if unknown:
            raise Undecided(f"{self.name}: no decision on {sorted(unknown)}")
        keep = [c for c in table.column_names if self.columns[c]["permitted"]]
        return table.select(keep).rename_columns([self.shown(c) for c in keep])


@cache
def files() -> dict[str, File]:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    return {
        name: File(name, f["table"], f["permitted"], f.get("row", ""), f["why"],
                   f.get("columns", {}), f.get("codes", {}))
        for name, f in data["files"].items()
    }


def file(name: str) -> File:
    try:
        return files()[name]
    except KeyError:
        raise Undecided(f"no decision on the file {name}") from None
