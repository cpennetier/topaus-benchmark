"""What followed a planted change, read from the two companies' own books: customers, people, decisions.

    python -m topaus_bench.chains runs/damage-by-dose/development --count 10

builds the families of a finished run that lost the most revenue again, from their recipe and draw."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Collection
from pathlib import Path

import numpy as np

from topaus_bench.design import Plant
from topaus_bench.record import Record
from topaus_bench.run import write_json
from topaus_bench.signals import daily
from topaus_bench.source import CompanySource

# The engine's codes; `data/observables.json` tells them to the investigators.
_CHANGES = {0: "signed", 1: "renewed", 2: "expanded", 3: "lost", 4: "ended with the company"}
_GONE = {3: "lost", 4: "ended with the company"}
_CAUSES = {1: "resigned", 2: "dismissed", 3: "cut", 4: "company wound down", 5: "let go in probation",
           6: "let go for performance", 7: "let go for budget"}
_FREE = 8
_WORK_KINDS = {0: "building", 1: "service"}
_SLACK_DAYS = 30


def contracts(record: Record, before: int) -> dict[int, int]:
    """Each customer's yearly contract value at the opening of a day."""
    rows = zip(*(record.column("contracts", c).tolist() for c in ("day", "customer", "change", "annual_cents")), strict=True)
    book: dict[int, int] = {}
    for day, customer, change, value in rows:
        if day >= before:
            break
        if change in _GONE:
            book.pop(int(customer), None)
        elif value is not None and not np.isnan(value):
            book[int(customer)] = int(value)
    return book


def flows(record: Record, start: int, until: int) -> dict[str, dict]:
    """How the yearly contract value moved from a day to another, by kind of change: how many, and how much.

    A renewal states no value: the contract goes on as it was, and a change of value is a row of its own."""
    out = {name: {"count": 0, "value": 0} for name in _CHANGES.values()}
    book = contracts(record, start)
    for day, customer, change, value in zip(*(record.column("contracts", c).tolist() for c in ("day", "customer", "change", "annual_cents")), strict=True):
        if start <= day <= until:
            before = book.get(int(customer), 0)
            now = 0 if change in _GONE else before if value is None or np.isnan(value) else int(value)
            out[_CHANGES[change]]["count"] += 1
            out[_CHANGES[change]]["value"] += now - before
            book[int(customer)] = now
    return out


def failures(record: Record, start: int, end: int) -> dict[str, dict]:
    """Whose work failed: tasks done in the teams' own queues by kind of work while the change lasted, and the
    work of each customer over the contract terms that ended on or after its start, which is what renewal reads."""
    kind_of = {q: k for q, k, owner in zip(*(record.column("queues", c).tolist() for c in ("queue", "kind", "owner_family")), strict=True) if owner == 1}
    work = (record.column("activity", "what") == 1) & (record.column("activity", "owner") == 2)
    days, queue = record.column("activity", "day"), record.column("activity", "entity")
    out = {}
    for code, name in _WORK_KINDS.items():
        rows = work & (days >= start) & (days < end) & np.isin(queue, [q for q, k in kind_of.items() if k == code])
        failed, tasks = (float(np.nansum(record.column("activity", c)[rows].astype(float))) for c in ("failed", "n"))
        out[name] = {"failed": failed, "of": tasks}
    ended = (record.column("contracts", "day") >= start) & np.isin(record.column("contracts", "change"), (1, 3))
    failed, done = (float(np.nansum(record.column("contracts", c)[ended].astype(float))) for c in ("failed", "delivered"))
    return {**out, "customers_terms": {"failed": failed, "of": done}}


def losses(record: Record, start: int) -> dict[int, dict]:
    """The customers that left on or after a day, with their share of the contracts on the day they left, and whether they
    already were customers on that first day."""
    out, then = {}, contracts(record, start)
    for day, customer, change in zip(*(record.column("contracts", c).tolist() for c in ("day", "customer", "change")), strict=True):
        if day >= start and change == 3:
            book = contracts(record, day)
            out[int(customer)] = {"day": int(day), "share": book.get(int(customer), 0) / (sum(book.values()) or 1), "existing": int(customer) in then}
    return out


def exits(record: Record, start: int) -> dict[str, int]:
    """Why people left on or after a day."""
    gone = (record.column("people", "change") == 1) & (record.column("people", "day") >= start)
    return dict(sorted(Counter(_CAUSES.get(int(c), "not written") for c in np.nan_to_num(record.column("people", "cause")[gone])).items()))


def runway_months(record: Record) -> np.ndarray:
    """Months of cash at each close, as the company's books say; infinite when it burns none."""
    out = np.full(record.days, np.inf)
    days = record.column("runway", "day").astype(np.int64)
    out[days] = np.where(np.isnan(v := record.column("runway", "runway_days").astype(float)), np.inf, v / 30)
    return out


def slack(record: Record, teams: Collection[int], day: int) -> float | None:
    """The share of the teams' tracked time that was free over the 30 days before a day."""
    days, scope, entity = (record.column("hours", c) for c in ("day", "scope", "entity"))
    mine = (scope == 0) & np.isin(entity, list(teams)) & (days < day) & (days >= day - _SLACK_DAYS)
    minutes, use = record.column("hours", "minutes")[mine], record.column("hours", "used_for")[mine]
    return float(minutes[use == _FREE].sum() / minutes.sum()) if minutes.sum() > 0 else None


def state(record: Record, teams: Collection[int], day: int) -> dict:
    """What a company was like at the opening of a day."""
    book = sorted(contracts(record, day).values(), reverse=True)
    whole = sum(book) or 1
    months = runway_months(record)[day - 1]
    return {
        "customers": len(book),
        "largest_customer": book[0] / whole if book else None,
        "largest_three": sum(book[:3]) / whole,
        "runway_months": float(months) if np.isfinite(months) else None,
        "unit_slack": slack(record, teams, day),
        "people": int(daily(record.column("headcount", "day"), record.column("headcount", "present"), record.days)[day - 1]),
    }


def chain(planted: Record, twin: Record, start: int, teams: Collection[int]) -> dict:
    """What happened after the start in the planted company, beside its twin."""
    mine, other = losses(planted, start), losses(twin, start)
    signed = {side: int(((r.column("contracts", "change") == 0) & (r.column("contracts", "day") >= start)).sum())
              for side, r in (("planted", planted), ("twin", twin))}
    return {
        "at_start": state(twin, teams, start),
        "lost_only_planted": [{"customer": c, **v} for c, v in sorted(mine.items(), key=lambda i: i[1]["day"]) if c not in other],
        "lost_only_twin": [{"customer": c, **v} for c, v in sorted(other.items(), key=lambda i: i[1]["day"]) if c not in mine],
        "lost_by_both": [{"customer": c, "planted": mine[c]["day"], "twin": other[c]["day"]} for c in sorted(mine.keys() & other.keys())],
        "signed": signed,
        "exits": {"planted": exits(planted, start), "twin": exits(twin, start)},
    }


def worst(directory: Path, count: int) -> list[dict]:
    """The families of a run by the largest revenue shortfall on any day."""
    found = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((directory / "truth" / "families").glob("*.json"))]
    return sorted(found, key=lambda f: -shortfall(f["outcomes"], "revenue", f["plant"]["start"])[0])[:count]


def shortfall(outcomes: dict, name: str, start: int) -> tuple[float, int | None]:
    """The largest gap below the twin on or after the start, as a share of the twin, and its day."""
    mine, other = (np.array([np.nan if v is None else v for v in outcomes[side][name]], dtype=float) for side in ("planted", "twin"))
    ok = other > 0
    less = np.nan_to_num(np.divide(other - mine, other, out=np.zeros(len(other)), where=ok))[start:]
    return (float(less.max()), start + int(less.argmax())) if len(less) and less.max() > 0 else (0.0, None)


def rebuild(source: CompanySource, family: dict) -> dict:
    """One stored family's chain, from the same recipe, draw and plant."""
    plant, days = Plant(**family["plant"]), len(family["outcomes"]["twin"]["revenue"])
    records = {side: source.record(family["family"]["recipe"], family["family"]["draw"], days, plant, side) for side in ("planted", "twin")}
    gap, day = shortfall(family["outcomes"], "revenue", plant.start)
    return {"family": family["family"]["id"], "recipe": family["family"]["recipe"], "plant": family["plant"], "worst_gap": gap,
            "worst_day": day, "events": family["events"],
            "failures": {side: failures(r, plant.start, plant.start + plant.duration) for side, r in records.items()},
            "contracts_to_worst_day": None if day is None else {side: flows(r, plant.start, day) for side, r in records.items()},
            **chain(records["planted"], records["twin"], plant.start, {t["team"] for t in family["teams"] if t["first"] <= plant.start})}


def main() -> None:
    from topaus_bench.populations import companies
    from topaus_bench.source import Engine, binary

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path)
    args = parser.parse_args()
    release = json.loads((args.run / "release.json").read_text(encoding="utf-8"))
    with Engine(binary(), stores=args.stores, checkout=args.checkout) as engine:
        with companies(engine, release.get("populations"), args.lab or args.checkout) as source:
            found = [rebuild(source, f) for f in worst(args.run, args.count)]
    write_json(args.run / "chains.json", found)
    print(f"{len(found)} chains in {args.run / 'chains.json'}")


if __name__ == "__main__":
    main()
