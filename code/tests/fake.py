"""A tiny company made by hand for the tests. It is no benchmark company and gives no result."""
from __future__ import annotations

from functools import cache

import numpy as np
import pyarrow as pa

from topaus_bench.design import PROBLEMS, Plant
from topaus_bench.record import Record
from topaus_bench.scoring import Stay
from topaus_bench.source import PlantRefused, Truth, snapshot

TEAMS = 4          # team t belongs to unit t % 2, and owns queue t
PEOPLE = 40        # person p sits in team p % 4
TASKS = 200        # tasks a day in each queue
CHANCES = 5        # customers who may sign, terms that end and hires that may be made, each day


# Nobody joins, leaves or moves in these companies.
FRAME = {
    "people": [{"id": p, "team": p % TEAMS, "function": 0, "band": 1, "arrival": 0} for p in range(PEOPLE)],
    "teams": [{"id": t, "kind": 0, "status": 1, "members": [p for p in range(PEOPLE) if p % TEAMS == t]} for t in range(TEAMS)],
    "customers": [{"id": c, "status": 1} for c in range(5)],
}


def ints(**columns: list) -> pa.Table:
    return pa.table({k: pa.array(v, pa.int64()) for k, v in columns.items()})


@cache
def _day(draw: int, day: int) -> tuple[list[np.ndarray], list[float], list[float], np.ndarray, float]:
    rng = np.random.default_rng([draw % 2**32, day])
    return [np.sort(u) for u in rng.random((TEAMS, TASKS))], *rng.random((2, 2)).tolist(), rng.random((3, CHANCES)), float(rng.normal())


class FakeCompanies:
    """Every day is drawn from (draw, day) alone, so a longer run extends a shorter one."""

    def __init__(self, refuse: frozenset[str] = frozenset(), extra_column: bool = False) -> None:
        self.refuse, self.extra_column, self.calls = refuse, extra_column, []

    def record(self, recipe, draw, days, plant: Plant | None, side):
        self.calls.append((draw, days, side))
        changed = plant if side == "planted" and plant is not None and plant.strength != 1.0 else None
        activity, log, arrived, terms, paid = [], [(0, 5, 2 * PEOPLE, None, None)], [], [], []
        for day in range(days):
            tasks, ordinary, extra, chances, noise = _day(draw, day)
            struck = changed if changed and changed.start <= day < changed.start + changed.duration else None
            # A signature follows ninety days of selling, which starts with the record.
            worse = lambda *names: struck.strength if struck and struck.problem in names else 1.0  # noqa: E731, B023
            signed, ended, hired = chances < np.array([[0.4 * min(day + 1, 90) / 90 / worse("sales-stop-closing", "market-turns-cold")], [0.1 * worse("customers-harder-to-keep")], [0.4 / worse("hiring-stalls")]])
            terms += [(day, 0)] * int(signed.sum()) + [(day, 3 if lost else 1) for lost in ended]
            log += [(day, 0, 0, day, None)] * int(hired.sum())
            if day % 30 == 0:
                log.append((day, 9, 0, None, float(np.exp(0.15 * noise)) / worse("market-turns-cold")))
            paid.append(0.17 * worse("service-cost-jump"))
            for team, u in enumerate(tasks):
                share = 0.05
                if struck and struck.problem == "delivery-shock" and team % 2 == struck.unit:
                    share *= struck.strength
                failed = int(np.searchsorted(u, share))
                activity.append((day, 1, 2, team, None, TASKS, TASKS * 10, failed, failed * 10))
            for unit in range(2):
                n = int(ordinary[unit] < 0.05 / worse("fewer-projects"))
                if struck and struck.problem == "unit-under-load" and unit == struck.unit:
                    n += int(extra[unit] < 0.05 * (struck.strength - 1))
                arrived += [(day, unit)] * n
        # Project ids are given in order of arrival; one person of the unit's first team staffs each.
        for project, (day, _) in enumerate(arrived):
            log.append((day, 8, project, None, None))
        log.sort(key=lambda row: row[0])
        a = list(zip(*activity, strict=True))
        done = np.array(a[6]).reshape(days, TEAMS).sum(1) - np.array(a[8]).reshape(days, TEAMS).sum(1)
        served = {
            "counts.arrow": ints(day=a[0], what=a[1], owner=a[2], entity=a[3], kind=a[4], count=a[5], done=a[6], failed=a[7], returned=a[8]),
            "laws.arrow": ints(day=[x[0] for x in log], kind=[x[1] for x in log], subject=[x[2] for x in log], until=[x[3] for x in log])
            .append_column("figure", pa.array([x[4] for x in log], pa.float64())),
            "contracts.arrow": ints(day=[d for d, _ in terms], change=[c for _, c in terms]),
            "hours.arrow": ints(day=range(days), scope=[1] * days, entity=[3] * days, use=[7] * days, minutes=[600] * days),
            "entries.arrow": ints(day=range(days), posting=[51] * days, cents=np.rint(done * 100 * np.array(paid)).astype(int).tolist()),
            "series.arrow": ints(day=range(days), present=[PEOPLE] * days, teams=[TEAMS] * days, customers=[5] * days),
            "economy.arrow": ints(day=range(days), revenue=(done * 100).tolist(), pay=[1] * days, cash=[1] * days),
            "projects.arrow": pa.table({"id": pa.array(range(len(arrived)), pa.int64()),
                                        "queue_ids": pa.array([[100 + p] for p in range(len(arrived))], pa.list_(pa.int64()))}),
            "project_staff.arrow": ints(day=[d for d, _ in arrived], project=range(len(arrived)),
                                        change=[0] * len(arrived), person=[u for _, u in arrived]),
            "queues.arrow": ints(day=[0] * TEAMS, queue=range(TEAMS), owner_family=[1] * TEAMS, owner=range(TEAMS), kind=[0] * TEAMS),
            **snapshot(FRAME),
        }
        if self.extra_column:
            served["series.arrow"] = served["series.arrow"].append_column("plant", pa.array([1] * days))
        return Record.of_served(days, served)

    def lists(self, recipe, draw, days, plant, side, close):
        return dict(Record.of_served(close + 1, snapshot(FRAME)).tables)

    def anchor(self, recipe, draw):
        return None

    def truth(self, recipe, draw, days, plant: Plant):
        if plant.problem in self.refuse:
            raise PlantRefused("422 plantRefused: day 200")
        whole = PROBLEMS[plant.problem].work is None
        return Truth(plant=plant, state="ended", teams=tuple(Stay(t, 0, None) for t in range(TEAMS) if t % 2 == plant.unit),
                     unit_people=None if whole else PEOPLE // 2, company_people=None if whole else PEOPLE, identical=plant.strength == 1.0,
                     events={"planted": (), "twin": ()}, engine="fake", raw={"engine": "fake"})
