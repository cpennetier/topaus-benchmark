"""The numbers an episode shows for teams, people and queues.

The engine numbers a company's opening teams unit by unit, its people team by team and its queues with their
teams, so the numbers alone would tell which teams belong together. Each episode shuffles the numbers in use at
its first day. Later ones are given in order of arrival and stay. One shuffle serves every table and day."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cached_property

import numpy as np
import pyarrow as pa

from topaus_bench.record import Record

KINDS = ("team", "person", "queue")
NOBODY = 65535           # what the engine writes where a number belongs and none is meant, as in a move to any team


@dataclass(frozen=True)
class Where:
    """A column that holds such a number: always, or only in the rows whose other column has one of some values."""

    kind: str
    when: str | None = None
    values: tuple[int, ...] = ()
    low_bits: int | None = None        # the number is only the lowest bits of the column


def _in(kind: str, when: str, *values: int) -> Where:
    return Where(kind, when, values)


# Every column of every permitted table that holds the number of a team, a person or a queue.
# The codes are those of `data/observables.json`.
HOLDS: dict[str, dict[str, tuple[Where, ...]]] = {
    "activity": {"entity": (_in("team", "owner", 0), _in("queue", "owner", 2))},
    "company_log": {"subject": (_in("team", "kind", 7, 11),), "a": (_in("person", "kind", 7),)},
    "customer_teams": {"team": (Where("team"),)},
    "customers": {"team": (Where("team"),)},
    "decisions": {
        "actor": (Where("person"),),
        "target": (_in("person", "act", 0, 2, 5, 6, 7, 10), _in("team", "act", 1, 3, 4, 11)),
        "arg0": (_in("person", "act", 1, 3, 8), _in("team", "act", 2)),
        "arg1": (_in("person", "act", 8),),
    },
    "founder_skills": {"person": (Where("person"),)},
    "hours": {"entity": (_in("team", "scope", 0),)},
    "operations_events": {"entity": (_in("queue", "kind", 1),), "arg": (Where("person", "kind", (1,), low_bits=16),)},
    "people": {"person": (Where("person"),), "team": (Where("team"),)},
    "project_staff": {"person": (Where("person"),)},
    "projects": {"queues": (Where("queue"),)},
    "queues": {"queue": (Where("queue"),), "owner": (_in("team", "owner_family", 1),)},
    "reporting_lines": {"person": (Where("person"),), "manager": (Where("person"),), "leads": (Where("team"),)},
    "roster": {"person": (Where("person"),), "team": (Where("team"),)},
    "teams": {"team": (Where("team"),), "lead": (Where("person"),)},
    "weekly_contacts": {"person_a": (Where("person"),), "person_b": (Where("person"),)},
}
_MEETINGS = (1, 2)       # contacts whose pair is written lower number first


@dataclass(frozen=True)
class Numbers:
    """For each kind, the number shown for each number in use on the first day."""

    shown: Mapping[str, tuple[int, ...]]

    @classmethod
    def draw(cls, first: Record, seed: int) -> Numbers:
        rng = np.random.default_rng(seed)
        used = {kind: 1 + max((int(v.max()) for v in _values(first, kind) if len(v)), default=-1) for kind in KINDS}
        return cls({kind: tuple(rng.permutation(used[kind]).tolist()) for kind in KINDS})

    def show(self, kind: str, number: int) -> int:
        return self.shown[kind][number] if number < len(self.shown[kind]) else number

    def true(self, kind: str, number: int) -> int:
        return self._back[kind].get(number, number)

    @cached_property
    def _back(self) -> dict[str, dict[int, int]]:
        return {kind: {shown: number for number, shown in enumerate(order)} for kind, order in self.shown.items()}

    def relabel(self, record: Record) -> Record:
        """The record under this episode's numbers. Rows are put in order again, since their order would tell too."""
        return Record(record.days, {name: self._table(name, table) for name, table in record.tables.items()})

    def _table(self, name: str, table: pa.Table) -> pa.Table:
        for column, places in HOLDS.get(name, {}).items():
            if column in table.column_names:
                table = _replace(table, column, places, self._many)
        if name == "weekly_contacts":
            table = _pairs_in_order(table)
        order = [c for c, kind in zip(table.column_names, table.schema.types, strict=True) if not pa.types.is_list(kind)]
        return table.sort_by([(c, "ascending") for c in order]) if name in HOLDS else table

    def _many(self, kind: str, numbers: np.ndarray) -> np.ndarray:
        order = np.asarray(self.shown[kind], dtype=np.int64)
        known = (numbers >= 0) & (numbers < len(order))
        out = numbers.copy()
        out[known] = order[numbers[known]]
        return out


def _rows(table: pa.Table, place: Where, valid: np.ndarray) -> np.ndarray:
    return valid if place.when is None else valid & np.isin(table[place.when].to_numpy(zero_copy_only=False), place.values)


def _plain(column: pa.ChunkedArray) -> tuple[pa.Array, np.ndarray, np.ndarray]:
    """A column as one array, its values with 0 for none, and which rows have one."""
    array = column.combine_chunks()
    array = array if isinstance(array, pa.Array) else pa.concat_arrays(array.chunks)
    return array, np.asarray(array.fill_null(0)).astype(np.int64), ~np.asarray(array.is_null())


def _replace(table: pa.Table, column: str, places: tuple[Where, ...], many: Callable[[str, np.ndarray], np.ndarray]) -> pa.Table:
    at = table.column_names.index(column)
    if pa.types.is_list(table.schema.field(column).type):
        inner = [None if row is None else sorted(many(places[0].kind, np.array(row, dtype=np.int64)).tolist()) for row in table[column].to_pylist()]
        return table.set_column(at, column, pa.array(inner, table.schema.field(column).type))
    array, values, valid = _plain(table[column])
    out = values.copy()
    for place in places:
        rows = _rows(table, place, valid)
        if place.low_bits is None:
            out[rows] = many(place.kind, values[rows])
        else:
            mask = (1 << place.low_bits) - 1
            out[rows] = (values[rows] & ~mask) | many(place.kind, values[rows] & mask)
    return table.set_column(at, column, pa.array(out, mask=~valid).cast(array.type))


def _pairs_in_order(table: pa.Table) -> pa.Table:
    """A meeting's pair is written lower number first, so under new numbers it is turned again where needed."""
    a, b = (np.asarray(table[c].combine_chunks()) for c in ("person_a", "person_b"))
    turn = np.isin(table["channel"].to_numpy(zero_copy_only=False), _MEETINGS) & (a > b)
    kinds = [table.schema.field(c).type for c in ("person_a", "person_b")]
    for name, values, kind in (("person_a", np.where(turn, b, a), kinds[0]), ("person_b", np.where(turn, a, b), kinds[1])):
        table = table.set_column(table.column_names.index(name), name, pa.array(values).cast(kind))
    return table


def _values(record: Record, kind: str) -> list[np.ndarray]:
    """Every number of a kind the record holds. `NOBODY` is no number: it is shown as it stands."""
    out = []
    for name, columns in HOLDS.items():
        if name not in record.tables:
            continue
        table = record.tables[name]
        for column, places in columns.items():
            if column not in table.column_names:
                continue
            for place in (p for p in places if p.kind == kind):
                if pa.types.is_list(table.schema.field(column).type):
                    out.append(np.array([q for row in table[column].to_pylist() for q in row or ()], dtype=np.int64))
                else:
                    _, values, valid = _plain(table[column])
                    found = values[_rows(table, place, valid)]
                    out.append(found if place.low_bits is None else found & ((1 << place.low_bits) - 1))
    return [values[values != NOBODY] for values in out]
