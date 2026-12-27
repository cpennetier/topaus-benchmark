"""What an investigator's question to the records was about: read from the SQL it wrote, and never more than the SQL says.

A statement is cut into its SELECT blocks. For each block: the tables it reads, the kinds of row it asks for by their codes
(`data/observables.json`), the days its filter bounds, the teams it names. Two readings serve two claims:

- `subjects` says what a question was about. It names a kind of row only where the statement names it; else the table.
- `reaches` says whether a question could have returned a kind of row. Where the statement does not settle it, the answer is
  yes: "it did not ask" is said only where no question could have.

The words are in `story.py`; there is no sentence here."""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache

from topaus_bench import observables

# The column whose code says what kind of row a table's row is.
CODED = {"contracts": "change", "operations_events": "kind", "company_log": "kind", "activity": "what", "people": "change", "queues": "kind", "teams": "kind"}
# Lists that a question joins to name or sort what another table counts: not what it was about, unless it reads nothing else.
LOOKUPS = frozenset({"queues", "teams", "roster", "customers", "customer_teams"})
WORDS = frozenset("where group order join left right inner outer cross natural limit union having on using window as select with except intersect".split())
WORK = 1                                                        # the code of work, not talk, in `activity.what`
LOOSE = re.compile(r"\b(?:or|case)\b|\bnot\s*\(")              # a filter that does not simply add one bound to another
CLAUSE = re.compile(r"\b(?:where|group|order|join|left|inner|cross|natural|limit|having|on|window)\b")


@dataclass(frozen=True)
class Read:
    """One table read by one block. `codes`: the kinds of row it names, None if it names none. `closed`: no other kind can come back."""

    table: str
    codes: frozenset[int] | None
    closed: bool


@dataclass(frozen=True)
class Question:
    reads: tuple[Read, ...]
    first: int | None             # the days its filter keeps, where one filter says it
    last: int | None
    teams: tuple[int, ...]
    unsure: frozenset[str] = frozenset()      # tables it names in a place this reading does not follow

    @property
    def subjects(self) -> list[tuple[str, tuple[int, ...] | None]]:
        """The tables it was about, each with the kinds of row it named; lists used to join are left out."""
        asked: dict[str, set[int] | None] = {}
        for read in self.reads:
            if read.table in asked and asked[read.table] is None or read.codes is None:
                asked[read.table] = None
            else:
                asked.setdefault(read.table, set()).update(read.codes)
        main = {t: c for t, c in asked.items() if t not in LOOKUPS} or asked
        return [(t, None if c is None else tuple(sorted(c))) for t, c in main.items()]

    def work(self) -> int | None:
        """The one kind of work (building or service) a question on the work done is limited to, if it is."""
        kinds = [r.codes for r in self.reads if r.table in ("queues", "teams") and r.closed]
        return next(iter(kinds[0])) if len(kinds) == 1 and len(kinds[0]) == 1 else None

    def reaches(self, table: str, code: int | None = None) -> bool:
        """Whether a row of this table, of this kind, could have come back."""
        return table in self.unsure or any(r.table == table and (code is None or not r.closed or code in r.codes) for r in self.reads)


@cache
def tables() -> frozenset[str]:
    return frozenset(f.table for f in observables.files().values() if f.permitted)


def _blocks(sql: str) -> list[str]:
    """Every SELECT of a statement, each without the ones inside it; the parts of a union stand apart."""
    found, stack = [], [""]
    opened: list[bool] = []
    for i, letter in enumerate(sql):
        if letter == "(":
            inner = bool(re.match(r"\s*(?:select|with|values)\b", sql[i + 1:]))
            opened.append(inner)
            if inner:
                stack.append("")
                continue
        elif letter == ")" and opened:
            if opened.pop():
                found.append(stack.pop())
                stack[-1] += " inner_block "
                continue
        stack[-1] += letter
    return [part for block in [*found, *reversed(stack)] for part in re.split(r"\b(?:union(?:\s+all)?|except|intersect)\b", block) if re.search(r"\bselect\b", part)]


def _sources(block: str) -> dict[str, str]:
    """The names a block gives to the tables it reads: the alias, or the table's own name."""
    named = {}
    parts = re.findall(r"\bjoin\s+(\w+(?:\s+(?:as\s+)?\w+)?)", block)
    for clause in re.findall(r"\bfrom\s+(.*)", block, re.DOTALL):
        parts += CLAUSE.split(clause)[0].split(",")
    for part in parts:
        words = [w for w in part.split() if w != "as"]
        if words and words[0] in tables():
            named[words[1] if len(words) > 1 and words[1] not in WORDS else words[0]] = words[0]
    return named


def _numbers(words: str) -> frozenset[int]:
    return frozenset(int(n) for n in re.findall(r"\d+", words))


def _codes(block: str, name: str, table: str, sources: Mapping[str, str]) -> tuple[frozenset[int] | None, bool]:
    """The kinds of row a block asks of one table, and whether its filter lets no other through."""
    column = CODED.get(table)
    if column is None:
        return None, False
    alone = sum(CODED.get(t) == column or column in _columns(t) for t in sources.values()) == 1
    said = rf"(?:\b{name}\s*\.\s*{column}\b" + (rf"|(?<![\w.]){column}\b" if alone else "") + ")"
    head, _, tail = block.partition(" from ")
    listed = rf"{said}\s*(?:=\s*(\d+)|in\s*\(([\d,\s]+)\))"
    kept, counted = ([_numbers(" ".join(m)) for m in re.findall(listed, part)] for part in (tail, head))
    loose = bool(LOOSE.search(tail) or re.search(rf"{said}\s*(?:<|>|!=|between|is\b|not\b)", tail))
    if kept and not loose:
        return frozenset.intersection(*kept), True
    # Named in what it counts and nowhere else: it asked for these, and others may have come back beside them.
    others = re.sub(listed, "", head)
    if counted and not kept and not loose and not re.search(said, others) and not re.search(r"\bcase\b", others):
        return frozenset.union(*counted), False
    if counted and not kept and not re.search(said, re.sub(listed, "", block)) and not re.search(rf"{said}\s*(?:<|>|!=|not\b)", block):
        return frozenset.union(*counted), False
    # Only work has these columns filled: a question that adds them up is about work, whatever else its rows are.
    if table == "activity" and re.search(r"\b(?:failed|returned|done|lapsed)\b", block):
        return frozenset({WORK}), False
    return None, False


@cache
def _columns(table: str) -> frozenset[str]:
    file = next(f for f in observables.files().values() if f.table == table)
    return frozenset(c.get("as", name) for name, c in file.columns.items())


def _days(block: str) -> tuple[int | None, int | None]:
    """The days one block's filter keeps, where it bounds them plainly and once."""
    where = re.split(r"\b(?:group|order|limit|having)\b", block.partition(" where ")[2])[0]
    if LOOSE.search(where):
        return None, None
    day = r"(?<![\w.])(?:\w+\s*\.\s*)?day\s*"
    between = re.findall(rf"{day}between\s+(\d+)\s+and\s+(\d+)", where)
    after = [int(n) + (sign == ">") for sign, n in re.findall(rf"{day}(>=?)\s*(\d+)(?!\s*[-+*/\d])", where)]
    before = [int(n) - (sign == "<") for sign, n in re.findall(rf"{day}(<=?)\s*(\d+)(?!\s*[-+*/\d])", where)]
    if len(between) == 1 and not after and not before:
        return int(between[0][0]), int(between[0][1])
    return (after[0] if len(after) == 1 and not between and len(before) < 2 else None), (before[0] if len(before) == 1 and not between and len(after) < 2 else None)


def _teams(block: str, sources: Mapping[str, str]) -> set[int]:
    """The teams a block's filter names by number."""
    where = re.split(r"\b(?:group|order|limit|having)\b", block.partition(" where ")[2])[0]
    if LOOSE.search(where):
        return set()
    said = [r"\bteam"] + [rf"\b{name}\s*\.\s*owner" for name, table in sources.items() if table == "queues"]
    return {n for one in said for m in re.findall(rf"{one}\s*(?:=\s*(\d+)|in\s*\(([\d,\s]+)\))", where) for n in _numbers(" ".join(m))}


def question(sql: str) -> Question:
    """One statement, read."""
    plain = re.sub(r"'[^']*'", " text ", re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.DOTALL)).replace('"', "").lower()
    plain = re.sub(r"\s+", " ", re.sub(r"\)", " ) ", plain))
    # A block that only looks up the last day reads no row of anything.
    blocks = [(b, _sources(b)) for b in _blocks(plain) if not re.fullmatch(r"\s*(?:with \w+ as )?\s*select max\s*\(\s*day\s*\)\s*(?:as )?\w*\s*from \w+\s*", b)]
    reads = [Read(table, *_codes(block, name, table, sources)) for block, sources in blocks for name, table in sources.items()]
    dated = [(b, s) for b, s in blocks if any("day" in _columns(t) and t not in LOOKUPS for t in s.values())]
    # A bound is told only where it holds for everything the question was about: one block reads the dated rows.
    first, last = _days(dated[0][0]) if len(dated) == 1 and len({t for t in dated[0][1].values() if t not in LOOKUPS}) == 1 else (None, None)
    teams = _teams(*blocks[0]) if len(blocks) == 1 else set()
    unsure = {t for t in tables() if re.search(rf"\b(?:from|join)\s*{t}\b|,\s*{t}\b", plain)} - {r.table for r in reads}
    return Question(tuple(dict.fromkeys(reads)), first, last, tuple(sorted(teams)), frozenset(unsure))
