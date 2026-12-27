"""A company's permitted record up to a day, and exact comparisons between records.

The engine builds each company once, to the last day. What stood at the close of an earlier day is `standing`: every row
dated by then, and the lists of people, teams and customers that the engine itself gives for that close. `apart` says
where such a record differs from one the engine built to that day; `run.py` asks it of a day of every family."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache, cached_property

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from topaus_bench import observables

# Lists of today, not logs: they describe the last close only.
SNAPSHOTS = frozenset({"roster", "teams", "customers", "projects"})
LISTS = ("roster", "teams", "customers")      # those the engine gives for any close
_PROJECT_ARRIVED = 8
ROW_KINDS = observables.ROOT / "data" / "row-kinds.json"


@dataclass(frozen=True)
class Record:
    """The permitted tables of one company after `days` days (days 0 to `days` - 1)."""

    days: int
    tables: Mapping[str, pa.Table]

    @classmethod
    def of_served(cls, days: int, served: Mapping[str, pa.Table]) -> Record:
        """Keep what the allow-list permits; refuse anything it does not mention."""
        tables = {}
        for name, table in served.items():
            decision = observables.file(name)
            if decision.permitted:
                tables[decision.table] = decision.project(table).combine_chunks()
        return cls(days, dict(sorted(tables.items())))

    def column(self, table: str, name: str) -> np.ndarray:
        """A column as numpy; an empty array when the company does not serve the table."""
        if table not in self.tables:
            return np.array([], dtype=np.int64)
        return self.tables[table][name].to_numpy(zero_copy_only=False)

    @cached_property
    def digest(self) -> str:
        """The digest of every permitted value, for replay checks. Computed once: every episode asks."""
        h = hashlib.sha256()
        for name, table in self.tables.items():
            columns = " ".join(f"{field.name}:{field.type}" for field in table.schema)
            h.update(f"{name} {columns} {table.num_rows}\n".encode())
            h.update(_hashes(table).tobytes())
        return h.hexdigest()


def clock(table: pa.Table) -> str | None:
    """The column that says on which day a row became known."""
    for name in ("day", "outcome_day", "week"):
        if name in table.column_names:
            return name
    return None


def prefix(table: pa.Table, days: int) -> pa.Table:
    """The rows known by day `days` - 1. A week is known once it has ended."""
    name = clock(table)
    if name is None:
        return table
    limit = days // 7 if name == "week" else days
    when = table[name].to_numpy()
    if len(when) == 0 or when[-1] < limit and (when <= when[-1]).all():
        return table
    if (when[:-1] <= when[1:]).all():
        return table.slice(0, int(np.searchsorted(when, limit)))
    return table.filter(pc.less(table[name], limit)).combine_chunks()


def _projects(record: Record, days: int) -> pa.Table:
    """The project list at an earlier close: those that had arrived, without an end that had not come."""
    table, log = record.tables["projects"], record.tables["company_log"]
    arrived = pc.and_(pc.equal(log["kind"], _PROJECT_ARRIVED), pc.less(log["day"], days))
    known = table.filter(pc.is_in(pc.cast(table["project"], pa.int64()), value_set=pc.cast(log["subject"].filter(arrived), pa.int64()).combine_chunks()))
    if "closed" not in known.column_names:
        return known.combine_chunks()
    open_ = pc.fill_null(pc.greater_equal(known["closed"], days), False)
    for name in ("closed", "outcome"):
        column = known[name]
        known = known.set_column(known.column_names.index(name), known.schema.field(name), pc.if_else(open_, pa.scalar(None, column.type), column))
    return known.combine_chunks()


def standing(record: Record, days: int, lists: Mapping[str, pa.Table]) -> Record:
    """The record after `days` days, from a longer one and the lists of that close."""
    if not days <= record.days:
        raise ValueError("a record cannot say what comes after it")
    tables = {name: lists[name] if name in lists else _projects(record, days) if name == "projects" else prefix(table, days)
              for name, table in record.tables.items()}
    return Record(days, tables)


def apart(built: Record, standing_: Record) -> list[str]:
    """The tables in which a record the engine built to a day differs from what stood that day in a longer one."""
    if built.days != standing_.days or built.tables.keys() != standing_.tables.keys():
        return sorted(built.tables.keys() ^ standing_.tables.keys()) or ["days"]
    # The engine writes the week still open as it stands; nobody is shown a week before it ends.
    return [name for name, table in built.tables.items()
            if not (prefix(table, built.days) if clock(table) == "week" else table).combine_chunks().equals(standing_.tables[name].combine_chunks())]


def _hashes(table: pa.Table) -> np.ndarray:
    """One 64-bit hash per row, equal for equal rows."""
    out = np.zeros(table.num_rows, dtype=np.uint64)
    for column in table.columns:
        if pa.types.is_floating(column.type):
            column = pc.cast(column, pa.float64())
            bits = pc.fill_null(column, 0.0).to_numpy().view(np.uint64)
        elif pa.types.is_integer(column.type):
            bits = pc.fill_null(column, 0).to_numpy().astype(np.int64, casting="unsafe").view(np.uint64)
        else:
            texts = column.to_pylist()
            known = {t: hashlib.blake2b(repr(t).encode(), digest_size=8).digest() for t in map(str, texts)}
            bits = np.array([int.from_bytes(known[str(t)], "little") for t in texts], dtype=np.uint64)
        missing = column.is_null().to_numpy().astype(np.uint64)
        with np.errstate(over="ignore"):
            # SplitMix64's finaliser over the running value, the cell and whether it is empty.
            z = out * np.uint64(0x9E3779B97F4A7C15) + bits + missing * np.uint64(0xD1B54A32D192ED03) + np.uint64(1)
            z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
            z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
            out = z ^ (z >> np.uint64(31))
    return out


def differing_rows(a: Record, b: Record) -> np.ndarray:
    """For each day, how many dated rows are in one record and not in the other."""
    if a.days != b.days:
        raise ValueError("records of different lengths")
    out = np.zeros(a.days, dtype=np.int64)
    for name in sorted(a.tables.keys() | b.tables.keys()):
        sides = [r.tables[name] for r in (a, b) if name in r.tables]
        when = clock(sides[0])
        if name in SNAPSHOTS or when is None or (len(sides) == 2 and sides[0].equals(sides[1])):
            continue
        days = np.concatenate([t[when].to_numpy().astype(np.int64) for t in sides])
        if when == "week":
            days = days * 7 + 6
        signs = np.repeat([1, -1][: len(sides)], [t.num_rows for t in sides])
        _, first, group = np.unique(
            np.concatenate([_hashes(t) for t in sides]), return_index=True, return_inverse=True
        )
        unmatched = np.abs(np.bincount(group, weights=signs, minlength=len(first))).astype(np.int64)
        np.add.at(out, np.minimum(days[first], a.days - 1), unmatched)
    return out


def patterns(record: Record) -> dict[str, list[str]]:
    """Per table, every kind of row it holds: its codes, and which of its columns are empty.

    A leak shows here first: a planted row with a cell empty that ordinary rows fill."""
    coded = {f.table: f.codes.keys() for f in observables.files().values() if f.permitted}
    out = {}
    for name, table in record.tables.items():
        kinds = np.zeros(table.num_rows, dtype=np.int64)
        for column in table.column_names:
            cells = table[column]
            values = pc.fill_null(pc.cast(cells, pa.int64()), -1).to_numpy() if column in coded[name] \
                else -cells.is_null().to_numpy().astype(np.int64)
            _, code = np.unique(values, return_inverse=True)
            _, kinds = np.unique(kinds * (code.max(initial=0) + 1) + code, return_inverse=True)
        _, first = np.unique(kinds, return_index=True)
        rows = table.take(first).to_pylist()
        out[name] = sorted(
            " ".join(f"{c}={'empty' if v is None else v}" for c, v in row.items() if v is None or c in coded[name])
            for row in rows)
    return out


@cache
def explained() -> dict[tuple[str, str], dict]:
    """The kinds of row shown to occur in untouched companies, by table and kind: `data/row-kinds.json`."""
    return {(k["table"], k["kind"]): k for k in json.loads(ROW_KINDS.read_text(encoding="utf-8"))["kinds"]}


def only_struck(planted: Iterable[dict[str, list[str]]], twins: Iterable[dict[str, list[str]]],
                known: Mapping[tuple[str, str], Mapping] | None = None) -> list[dict]:
    """Every kind of row that planted companies have and no twin of any family has, with its verdict.

    `consequence`: untouched companies are known to show it, so it is evidence like any other. `leak`: nothing shows
    that a company without a plant can hold such a row. A kind nobody has explained is a leak until somebody does."""
    known = explained() if known is None else known

    def seen(companies: Iterable[dict[str, list[str]]]) -> Counter[tuple[str, str]]:
        return Counter((name, kind) for company in companies for name, kinds in company.items() for kind in {"this table", *kinds})

    planted = list(planted)
    ordinary, struck = seen(twins), seen(planted)
    out = []
    for name, kind in sorted(struck.keys() - ordinary.keys()):
        found = known.get((name, kind), {})
        elsewhere = found.get("untouched", {})
        natural = sum(elsewhere.values()) > 0
        out.append({"table": name, "kind": kind, "struck": struck[name, kind], "of": len(planted), "verdict": "consequence" if natural else "leak",
                    "untouched": elsewhere, "why": found["why"] if natural else "No untouched company is known to hold such a row."})
    return out


def leaks(kinds: Iterable[Mapping]) -> dict[str, list[str]]:
    """Per table, the kinds of `only_struck` that are leaks."""
    out: dict[str, list[str]] = {}
    for k in kinds:
        if k["verdict"] == "leak":
            out.setdefault(k["table"], []).append(k["kind"])
    return out
