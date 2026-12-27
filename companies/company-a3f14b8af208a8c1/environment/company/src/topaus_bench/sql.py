"""One read-only SQL statement over a record, with caps. SQLite, from Python's own library."""
from __future__ import annotations

import json
import sqlite3
import statistics
import time
from dataclasses import dataclass

import pyarrow as pa

from topaus_bench import observables
from topaus_bench.record import Record

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
_STEPS = 10_000  # virtual machine steps between two looks at the clock


@dataclass(frozen=True)
class Limits:
    rows: int = 200
    characters: int = 20_000
    seconds: float = 30.0


@dataclass(frozen=True)
class Answer:
    ok: bool
    text: str
    rows: int = 0
    cut: bool = False


class _Median:
    def __init__(self) -> None:
        self.values: list[float] = []

    def step(self, value: float | None) -> None:
        if value is not None:
            self.values.append(value)

    def finalize(self) -> float | None:
        return statistics.median(self.values) if self.values else None


class _Deviation(_Median):
    def finalize(self) -> float | None:
        return statistics.stdev(self.values) if len(self.values) > 1 else None


def _values(column: pa.ChunkedArray) -> list:
    values = column.to_pylist()
    return [None if v is None else json.dumps(v) for v in values] if pa.types.is_list(column.type) else values


def _affinity(kind: pa.DataType) -> str:
    if pa.types.is_integer(kind):
        return "INTEGER"
    return "REAL" if pa.types.is_floating(kind) else "TEXT"


class Database:
    """A record's tables in memory. `row` numbers a table's rows from 0, for citations."""

    def __init__(self, record: Record, limits: Limits = Limits()) -> None:
        self._limits = limits
        self._rows = {name: table.num_rows for name, table in record.tables.items()}
        db = self._db = sqlite3.connect(
            ":memory:", isolation_level=None, check_same_thread=False)  # one thread at a time; the harness joins them
        db.create_aggregate("median", 1, _Median)
        db.create_aggregate("stdev", 1, _Deviation)
        for name, table in record.tables.items():
            columns = ", ".join(f'"{f.name}" {_affinity(f.type)}' for f in table.schema)
            db.execute(f'CREATE TABLE "{name}" (row INTEGER PRIMARY KEY, {columns})')
            marks = ", ".join("?" * (table.num_columns + 1))
            db.execute("BEGIN")
            db.executemany(
                f'INSERT INTO "{name}" VALUES ({marks})',
                zip(range(table.num_rows), *map(_values, table.columns), strict=True),
            )
            db.execute("COMMIT")
        db.set_authorizer(self._authorize)

    @staticmethod
    def _authorize(action: int, first: str | None, second: str | None, *_: object) -> int:
        if action not in _ALLOWED or (action == sqlite3.SQLITE_FUNCTION and second == "load_extension"):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    def rows_of(self, table: str) -> int | None:
        return self._rows.get(table)

    def query(self, sql: str) -> Answer:
        """Run one statement and return tab-separated rows with a header."""
        limits, db = self._limits, self._db
        end = time.monotonic() + limits.seconds
        db.set_progress_handler(lambda: time.monotonic() > end, _STEPS)
        try:
            cursor = db.execute(sql)
            if cursor.description is None:
                return Answer(False, "Refused: write one SELECT statement.")
            rows = cursor.fetchmany(limits.rows + 1)
        except sqlite3.OperationalError as error:
            if "interrupted" in str(error):
                return Answer(False, f"Stopped after {limits.seconds:g} seconds. Aggregate or filter first.")
            return Answer(False, f"SQL error: {error}")
        except (sqlite3.Error, sqlite3.Warning, ValueError, OverflowError) as error:
            return Answer(False, f"SQL error: {error}")
        finally:
            db.set_progress_handler(None, 0)
        lines = ["\t".join(d[0] for d in cursor.description)]
        size, cut = len(lines[0]), len(rows) > limits.rows
        for row in rows[: limits.rows]:
            line = "\t".join("" if v is None else str(v) for v in row)
            if size + len(line) + 1 > limits.characters:
                cut = True
                break
            lines.append(line)
            size += len(line) + 1
        shown = len(lines) - 1
        if cut:
            lines.append(f"[cut: only the first {shown} rows are shown]")
        return Answer(True, "\n".join(lines), shown, cut)

    def close(self) -> None:
        self._db.close()


def describe(record: Record) -> list[dict]:
    """Every table with its rows, columns and codes, as an investigator is told them."""
    out = []
    for name, file in sorted((f.table, f) for f in observables.files().values() if f.permitted):
        if name in record.tables:
            table = record.tables[name]
            why = {file.shown(c): d["why"] for c, d in file.columns.items()}
            out.append({
                "table": name, "row": file.row, "source": file.why, "rows": table.num_rows,
                "columns": {c: why[c] for c in table.column_names}, "codes": file.codes,
            })
    return out
