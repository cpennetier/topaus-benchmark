"""What a recorded decision costs: the company that lets people go, beside the same company that does not.

    python -m topaus_bench.decisions --config releases/decisions.json

Nothing is hidden here and nobody is asked anything: the record states the decision. One draw is one company and
one day, and every decision is taken on that company on that day, so the decisions differ by nothing but who
goes. Who goes is chosen from what the record showed at that day's opening."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import product
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np

from topaus_bench.design import draw
from topaus_bench.record import Record, differing_rows
from topaus_bench.run import write_json
from topaus_bench.signals import OUTCOME_DAYS, daily, outcomes
from topaus_bench.source import CompanySource, DecisionRefused, Unreadable
from topaus_bench.stats import family_interval, family_quantile, share_interval

KEY = b"development"
AMONG = ("ordinary", "leads", "connected", "department", "company")
BY_SIZE = ("ordinary", "department", "company")      # drawn from everybody, so only the size differs
OUTCOMES = ("people", "work_delivered", "revenue", "cash")
DEPARTMENTS = {0: "build", 1: "serve", 3: "sell"}      # a department is the teams of one kind, their managers included
# The engine's codes; `data/observables.json` tells them to the investigators.
_WORK, _CUT = 1, 6
_NOTICE, _DEPARTED, _DISMISSED = 0, 1, 2
_IN_PERSON = (0, 1)                  # conversations and one-to-one meetings
_OUTSIDE, _DISMISS, _APPLIED = 0, 0, 0


@dataclass(frozen=True)
class Study:
    """`releases/decisions.json`. A decision lets go of one person or, with a `share`, of part of a group."""

    name: str
    status: str
    question: str
    recipes: tuple[str, ...]
    days: int
    draws: int
    first_day: int
    last_day: int
    horizons: tuple[int, ...]
    decisions: dict[str, dict]
    least_department: int            # the fewest people a department has for a share of it to be let go
    contact_weeks: int               # complete weeks of contacts that say who is the most connected
    sizes: tuple[float, ...]         # edges of the size classes, as shares of the company let go
    resamples: int
    populations: dict[str, str] | None = None    # see `design.Release`

    def __post_init__(self) -> None:
        if not 7 * self.contact_weeks <= self.first_day <= self.last_day or self.last_day + min(self.horizons) > self.days:
            raise ValueError("a decision needs weeks of contacts before it and its first horizon after it")
        if any(d.get("among") not in AMONG or ("share" in d) != (d["among"] in ("department", "company")) for d in self.decisions.values()):
            raise ValueError("a decision is about one ordinary, leading or connected person, or a share of a department or of the company")
        if any("department" in d and (d["among"] != "department" or d["department"] not in DEPARTMENTS.values()) for d in self.decisions.values()):
            raise ValueError(f"a decision may name its department: {', '.join(DEPARTMENTS.values())}")
        if list(self.sizes) != sorted(set(self.sizes)):
            raise ValueError("the size classes must increase")

    @classmethod
    def read(cls, path: Path) -> Study:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in data.items()})


@dataclass(frozen=True)
class Company:
    """One draw: which company, and on which day it decides."""

    recipe: str
    index: int
    draw: int
    day: int

    @classmethod
    def drawn(cls, study: Study, recipe: str, index: int) -> Company:
        name = f"{study.name}/{recipe}/{index}"
        return cls(recipe, index, draw(KEY, name, "company"), study.first_day + draw(KEY, name, "day") % (study.last_day - study.first_day + 1))

    @property
    def id(self) -> str:
        return f"{self.recipe}-{self.index:03d}"

    def pick(self, purpose: str, of: int = 0) -> int:
        """A number of this company's own, the same for every decision."""
        return draw(KEY, f"{self.draw}/{of}", purpose)


class Nobody(ValueError):
    """The rule finds no one to let go in this company."""


class Staff:
    """Who is there at the opening of a day, and who may be let go: whoever has not already given or got notice."""

    def __init__(self, before: Record, company: Company) -> None:
        kind = dict(zip(before.column("teams", "team").tolist(), before.column("teams", "kind").tolist(), strict=True))
        self.present = {p: kind[t] for p, t in zip(before.column("roster", "person").tolist(), before.column("roster", "team").tolist(), strict=True)}
        change, until = before.column("people", "change"), np.nan_to_num(before.column("people", "until").astype(float))
        leaving = set(before.column("people", "person")[(change == _NOTICE) & (until >= before.days)].tolist())
        teams = zip(before.column("teams", "lead").tolist(), before.column("teams", "size").tolist(), strict=True)
        self.leads = {int(lead) for lead, size in teams if size and lead is not None and lead == lead} & self.present.keys()
        # One order for the whole company, so that a smaller share is always part of the larger one.
        self.order = sorted(self.present.keys() - leaving, key=lambda p: company.pick("person", p))

    def contacts(self, record: Record, weeks: int) -> dict[int, int]:
        """Each person's conversations and one-to-one meetings over the last complete weeks.

        Group meetings are left out: they are written once for every pair in the room, so they count the room."""
        week, last = record.column("weekly_contacts", "week"), record.days // 7
        kept = (week >= last - weeks) & (week < last) & np.isin(record.column("weekly_contacts", "channel"), _IN_PERSON)
        n = record.column("weekly_contacts", "n")[kept]
        total: Counter = Counter()
        for side in ("person_a", "person_b"):
            for person, count in zip(record.column("weekly_contacts", side)[kept].tolist(), n.tolist(), strict=True):
                total[person] += count
        return {p: total[p] for p in self.present}


def part(share: float, people: int) -> int:
    """A share of a group as whole people, a half rounded up, at least one."""
    return max(1, int(share * people + 0.5))


def choose(rule: Mapping, study: Study, company: Company, before: Record) -> dict:
    """Who is let go under one decision, and out of whom. Reads nothing later than the opening of the day."""
    staff = Staff(before, company)
    contacts = staff.contacts(before, study.contact_weeks)
    connected = min(staff.order, key=lambda p: (-contacts[p], p), default=None)
    said: dict = {"department": None, "group": len(staff.present), "present": len(staff.present)}
    if rule["among"] == "connected":
        people = [] if connected is None else [connected]
    elif rule["among"] == "leads":
        people = [p for p in staff.order if p in staff.leads][:1]
    elif rule["among"] == "ordinary":
        people = [p for p in staff.order if p != connected and p not in staff.leads][:1]
    elif rule["among"] == "company":
        people = staff.order[:part(rule["share"], len(staff.present))]
    else:
        size = Counter(staff.present.values())
        large = sorted(k for k, n in size.items() if n >= study.least_department and rule.get("department") in (None, DEPARTMENTS.get(k)))
        if not large:
            raise Nobody(f"no department has {study.least_department} people" if "department" not in rule else f"fewer than {study.least_department} people {rule['department']}")
        kind = large[company.pick("department") % len(large)]
        people = [p for p in staff.order if staff.present[p] == kind][:part(rule["share"], size[kind])]
        said |= {"department": DEPARTMENTS[kind], "group": size[kind]}
    if not people:
        raise Nobody("nobody can be let go")
    return {**said, "people": people, "share": len(people) / len(staff.present), "leads": sum(p in staff.leads for p in people),
            "contacts": sum(contacts[p] for p in people) / len(people), "usual_contacts": float(np.median(list(contacts.values())))}


def script(people: Iterable[int], day: int) -> list[dict]:
    """One decision in the engine's words: all of these people leave that day, or the decision is refused whole."""
    return [{"submitted_day": day, "day": day, "act": {"Dismiss": {"person": p}}, "group": 1} for p in people]


def taken(record: Record, people: Sequence[int], day: int) -> str | None:
    """Why the record does not show the whole decision as carried out on its day; None when it does."""
    asked = (record.column("decisions", "source") == _OUTSIDE) & (record.column("decisions", "act") == _DISMISS)
    applied = asked & (record.column("decisions", "outcome") == _APPLIED)
    left = (record.column("people", "change") == _DEPARTED) & (record.column("people", "day") == day) & (record.column("people", "cause") == _DISMISSED)
    done = set(record.column("decisions", "target")[applied].tolist()) & set(record.column("people", "person")[left].tolist()) & set(people)
    return None if len(done) == len(people) else f"the company carried out {len(done)} of {len(people)} dismissals"


def levels(record: Record, day: int, horizons: Iterable[int]) -> dict[str, dict[str, float]]:
    """The outcomes at the close of the last of `horizon` days from the decision, over the 30 days to it.

    A horizon past the end of the record is left out."""
    found = outcomes(record, ())
    # Whole numbers over 30 days, summed as fractions: put back exactly, so that two equal companies read equal.
    exact = lambda value: round(float(value) * OUTCOME_DAYS) / OUTCOME_DAYS  # noqa: E731
    return {str(h): {o: exact(found[o][day + h - 1]) for o in OUTCOMES} for h in horizons if day + h <= record.days}


YEAR = 365
DRAWN = 3                            # companies of each kind whose every day is kept, for a drawing
FOLLOWED = ("work_delivered", "revenue")


def day_by_day(record: Record, day: int) -> dict[str, list[int]] | None:
    """What a company delivered and earned on each day of the year from the decision; None when the record ends before."""
    if day + YEAR > record.days:
        return None
    work = record.column("activity", "what") == _WORK
    made = np.nan_to_num(record.column("activity", "done")[work].astype(float)) - np.nan_to_num(record.column("activity", "returned")[work].astype(float))
    found = {"work_delivered": daily(record.column("activity", "day")[work], made, record.days),
             "revenue": daily(record.column("finances", "day"), record.column("finances", "revenue"), record.days)}
    return {name: [round(v) for v in values[day:day + YEAR].tolist()] for name, values in found.items()}


def later_cuts(record: Record, day: int) -> int | None:
    """How many people the company itself decided to let go in the year after a day; None when the record ends before. The decision studied is not one."""
    if day + YEAR > record.days:
        return None
    if "company_log" not in record.tables:
        return 0
    when = record.column("company_log", "day")
    mine = (record.column("company_log", "kind") == _CUT) & (when > day) & (when < day + YEAR)
    return int(record.column("company_log", "subject")[mine].sum())


def spared(companies: Sequence[Mapping], names: Iterable[str]) -> list[dict]:
    """Whether a decision keeps the company from a cut of its own later in the year, or brings one: against the same company without it."""
    out = []
    for recipe in sorted({c["recipe"] for c in companies}):
        for name in names:
            both = [(c["later_cuts"], d["later_cuts"], d["department"]) for c in companies if c["recipe"] == recipe and c.get("later_cuts") is not None
                    and (d := c["decisions"][name])["refused"] is None and d["later_cuts"] is not None]
            for which in (None, *sorted({w for *_, w in both if w})):
                of = [(a, b) for a, b, w in both if which in (None, w)]
                out.append({"recipe": recipe, "decision": name, "department": which, "companies": len(of), "cut_without_it": sum(a > 0 for a, _ in of), "cut_with_it": sum(b > 0 for _, b in of),
                            "spared": sum(bool(a and not b) for a, b in of), "brought": sum(bool(b and not a) for a, b in of), "people_cut_without_it": sum(a for a, _ in of), "people_cut_with_it": sum(b for _, b in of)})
    return out


def followed(companies: Sequence[Mapping]) -> list[dict]:
    """The companies to draw: of each kind the first few, in the order drawn, that carried out every decision and lived a year of record after it."""
    out: dict[str, list[dict]] = {}
    for c in sorted(companies, key=lambda c: (c["recipe"], c["index"])):
        days = c.get("days")
        if days and len(kept := out.setdefault(c["recipe"], [])) < DRAWN and all(d["refused"] is None for d in c["decisions"].values()):
            kept.append({"company": c["id"], "recipe": c["recipe"], "day": c["day"], "without": days,
                         "decisions": {n: {"let_go": len(d["people"]), "share": d["share"], "department": d["department"], **d["days"]} for n, d in c["decisions"].items()}})
    return [c for kept in out.values() for c in kept]


def measure(source: CompanySource, study: Study, company: Company) -> dict:
    """One company: every decision beside the company without it."""
    out = {}
    try:
        before = source.record(company.recipe, company.draw, company.day, None, "twin")
        without = source.record(company.recipe, company.draw, study.days, None, "twin")
    except Unreadable as error:
        return {**asdict(company), "id": company.id, "decisions": {name: {"refused": str(error)} for name in study.decisions}, "without": {}}
    for name, rule in study.decisions.items():
        try:
            who = choose(rule, study, company, before)
        except Nobody as error:
            out[name] = {"refused": str(error)}
            continue
        try:
            record = source.decided(company.recipe, company.draw, study.days, script(who["people"], company.day))
            refused = taken(record, who["people"], company.day)
        except (DecisionRefused, Unreadable) as error:
            refused = str(error)
        if refused:
            out[name] = {**who, "refused": refused}
            continue
        if differing_rows(record, without)[:company.day].any():
            raise ValueError(f"{company.id}, {name}: the company differs from itself before the decision")
        out[name] = {**who, "refused": None, "levels": levels(record, company.day, study.horizons), "days": day_by_day(record, company.day), "later_cuts": later_cuts(record, company.day)}
    return {**asdict(company), "id": company.id, "without": levels(without, company.day, study.horizons),
            "days": day_by_day(without, company.day), "later_cuts": later_cuts(without, company.day), "decisions": out}


@dataclass(frozen=True)
class Gap:
    """One company at one horizon: an outcome after the decision, beside the same without it."""

    company: str
    after: float
    without: float

    @property
    def difference(self) -> float:
        return self.after - self.without

    @property
    def relative(self) -> float | None:
        """As a share of the company without the decision; none when that is zero or less."""
        return self.difference / self.without if self.without > 0 else None


def summary(gaps: Sequence[Gap], resamples: int) -> dict | None:
    """A set of gaps: middle, spread and mean, with intervals by company, and how many companies moved."""
    if not gaps:
        return None

    def spread(found: Mapping[str, list[float]]) -> dict | None:
        if not found:
            return None
        middle = family_quantile(found, 0.5, resamples)
        pooled = [v for values in found.values() for v in values]
        return {"median": middle, "mean": family_interval(found, resamples), "values": len(pooled),
                **{f"p{q:.0f}": float(np.quantile(pooled, q / 100, method="inverted_cdf")) for q in (10, 90)}}

    def by_company(value: Callable[[Gap], float | None]) -> dict[str, list[float]]:
        found: dict[str, list[float]] = {}
        for g in gaps:
            if (v := value(g)) is not None:
                found.setdefault(g.company, []).append(v)
        return found

    def share(test: Callable[[Gap], bool]) -> dict:
        k = sum(map(test, gaps))
        low, high = share_interval(k, len(gaps))
        return {"count": k, "of": len(gaps), "low": low, "high": high}

    return {"relative": spread(by_company(lambda g: g.relative)), "difference": spread(by_company(lambda g: g.difference)),
            "same": share(lambda g: g.difference == 0), "below": share(lambda g: g.difference < 0)}


def gaps(companies: Iterable[dict], names: Iterable[str], horizon: int, outcome: str, sizes: tuple[float, float] = (0.0, np.inf),
         department: str | None = None) -> list[Gap]:
    """The gaps of every decision carried out, of these names, of a size inside [low, high) and in one department or any."""
    return [Gap(c["id"], d["levels"][str(horizon)][outcome], c["without"][str(horizon)][outcome])
            for c in companies for name in names if not (d := c["decisions"][name])["refused"]
            and str(horizon) in d["levels"] and sizes[0] <= d["share"] < sizes[1]
            and department in (None, d["department"])]


def people_let_go(companies: Sequence[dict], name: str) -> dict:
    """What a decision was, over the companies: how many carried it out, how many people it took and who they were."""
    rows = [c["decisions"][name] for c in companies]
    done = [d for d in rows if not d["refused"]]
    middle = lambda key: float(np.median([d[key] for d in done])) if done else None  # noqa: E731
    return {"asked": len(rows), "carried_out": len(done), "refused": dict(Counter(d["refused"] for d in rows if d["refused"])),
            "people": None if not done else {"median": float(np.median([len(d["people"]) for d in done])),
                                              "least": min(len(d["people"]) for d in done), "most": max(len(d["people"]) for d in done)},
            "present": middle("present"), "share": middle("share"), "contacts": middle("contacts"), "usual_contacts": middle("usual_contacts"),
            "departments": dict(Counter(d["department"] for d in done if d["department"])),
            "leads": sum(d["leads"] > 0 for d in done)}


def threshold(points: Sequence[dict]) -> float | None:
    """The smallest size class from which on nine companies in ten are below themselves without the decision."""
    found = None
    for p in reversed(points):
        if p["relative"] is None or p["relative"]["p90"] >= 0:
            break
        found = p["from"]
    return found


def summarise(study: Study, companies: Sequence[dict]) -> dict:
    """The table's cells, and the curve of cost against size. The curve holds the decisions that draw from everybody."""
    cells, curve, thresholds, decided = [], [], [], []
    by_size = [n for n, d in study.decisions.items() if d["among"] in BY_SIZE]
    for recipe in (*study.recipes, None):
        of = [c for c in companies if recipe in (None, c["recipe"])]
        if recipe:
            decided += [{"recipe": recipe, "decision": n, **people_let_go(of, n)} for n in study.decisions]
            cells += [{"recipe": recipe, "decision": n, "department": None, "horizon": h, "outcome": o, **found}
                      for n, h, o in product(study.decisions, study.horizons, OUTCOMES) if (found := summary(gaps(of, [n], h, o), study.resamples))]
            cells += [{"recipe": recipe, "decision": n, "department": which, "horizon": h, "outcome": o, **found}
                      for n, which, h, o in product((n for n, d in study.decisions.items() if d["among"] == "department"), DEPARTMENTS.values(), study.horizons, OUTCOMES)
                      if (found := summary(gaps(of, [n], h, o, department=which), study.resamples))]
        for h, o in product(study.horizons, OUTCOMES):
            points = []
            for low, high in zip(study.sizes, study.sizes[1:], strict=False):
                if found := summary(gaps(of, by_size, h, o, (low, high)), study.resamples):
                    sizes = [d["share"] for c in of for n in by_size if not (d := c["decisions"][n])["refused"] and str(h) in d["levels"] and low <= d["share"] < high]
                    points.append({"recipe": recipe, "horizon": h, "outcome": o, "from": low, "to": high, "size": float(np.median(sizes)), **found})
            curve += points
            thresholds.append({"recipe": recipe, "horizon": h, "outcome": o, "from": threshold(points)})
    return {"study": asdict(study), "decisions": decided, "cells": cells, "curve": curve, "thresholds": thresholds, "followed": followed(companies), "later_cuts": spared(companies, study.decisions)}


def table(result: dict) -> str:
    """The results in words a reader can check: medians, the middle eight in ten, and who did not move."""
    head = [*(o.replace("_", " ") for o in OUTCOMES)]
    lines = ["| Company | Decision | Carried out | People let go, median (least to most) | Share of the company | Led a team | Contacts, against the usual |",
             "| :-- | :-- | --: | --: | --: | --: | --: |"]
    for d in result["decisions"]:
        if d["people"]:
            p = d["people"]
            lines.append(f"| {d['recipe']} | {d['decision']} | {d['carried_out']} of {d['asked']} | {p['median']:g} ({p['least']} to {p['most']}) | {d['share']:.1%} "
                         f"| {d['leads']} | {d['contacts']:.0f} / {d['usual_contacts']:.0f} |")
        else:
            lines.append(f"| {d['recipe']} | {d['decision']} | 0 of {d['asked']} | | | | |")
    lines += [f"\nRefused, {d['recipe']}, {d['decision']}: {n} × {why}." for d in result["decisions"] for why, n in d["refused"].items()]

    def cell(c: dict | None) -> str:
        if c is None or c["relative"] is None:
            return "–"
        r = c["relative"]
        m = r["median"]
        return f"{m['value']:+.1%} ({m['low']:+.1%} to {m['high']:+.1%}); {r['p10']:+.1%} to {r['p90']:+.1%}; same {c['same']['count']}/{c['same']['of']}"

    found = {(c["recipe"], c["decision"], c["department"], c["horizon"], c["outcome"]): c for c in result["cells"]}
    lines += ["\nGap to the same company without the decision, as a share of it: median (95% interval by company); 10th to 90th percentile; companies exactly the same.\n",
              f"| Company | Decision | Days after | {' | '.join(head)} |", "| :-- | :-- | --: | " + " | ".join(["--:"] * len(head)) + " |"]
    for recipe, name, h in product(result["study"]["recipes"], result["study"]["decisions"], result["study"]["horizons"]):
        lines.append(f"| {recipe} | {name} | {h} | " + " | ".join(cell(found.get((recipe, name, None, h, o))) for o in OUTCOMES) + " |")
    lines += ["\nThe same for each department.\n", f"| Company | Decision | Department | Days after | {' | '.join(head)} |",
              "| :-- | :-- | :-- | --: | " + " | ".join(["--:"] * len(head)) + " |"]
    for recipe, name, which, h in sorted({k[:4] for k in found if k[2]}, key=lambda k: (result["study"]["recipes"].index(k[0]), k[1:])):
        lines.append(f"| {recipe} | {name} | {which} | {h} | " + " | ".join(cell(found.get((recipe, name, which, h, o))) for o in OUTCOMES) + " |")
    points = {(p["recipe"], p["horizon"], p["outcome"], p["from"]): p for p in result["curve"]}
    lines += ["\nBy the share of the company let go, drawn from everybody (one ordinary person, or a share), every kind of company together.\n",
              f"| Share let go | Days after | {' | '.join(head)} |", "| :-- | --: | " + " | ".join(["--:"] * len(head)) + " |"]
    sizes = result["study"]["sizes"]
    for (low, high), h in product(zip(sizes, sizes[1:], strict=False), result["study"]["horizons"]):
        if any((None, h, o, low) in points for o in OUTCOMES):
            lines.append(f"| {low:.1%} to {high:.1%} | {h} | " + " | ".join(cell(points.get((None, h, o, low))) for o in OUTCOMES) + " |")
    lines += ["\nThe smallest size class from which on nine companies in ten are below themselves without the decision:\n",
              f"| Company | Days after | {' | '.join(head)} |", "| :-- | --: | " + " | ".join(["--:"] * len(head)) + " |"]
    edge = {(t["recipe"], t["horizon"], t["outcome"]): t["from"] for t in result["thresholds"]}
    said = lambda v: "never" if v is None else f"from {v:.1%}"  # noqa: E731
    for recipe, h in product((*result["study"]["recipes"], None), result["study"]["horizons"]):
        lines.append(f"| {recipe or 'all'} | {h} | " + " | ".join(said(edge[recipe, h, o]) for o in OUTCOMES) + " |")
    return "\n".join(lines)


def run(source: CompanySource, study: Study, out: Path, workers: int = 1) -> dict:
    """Build, compare and read. A finished company is kept as its numbers alone, so the same command goes on."""
    if (kept := out / "study.json").exists() and Study.read(kept) != study:
        raise ValueError(f"{out} holds another study")
    write_json(kept, asdict(study))

    def one(cell: tuple[str, int]) -> dict:
        company = Company.drawn(study, *cell)
        file = out / "families" / f"{company.id}.json"
        if not file.exists():
            write_json(file, measure(source, study, company))
        return json.loads(file.read_text(encoding="utf-8"))

    with ThreadPool(workers) as pool:
        companies = pool.map(one, product(study.recipes, range(study.draws)), chunksize=1)
    result = summarise(study, companies)
    write_json(out / "results.json", result)
    (out / "table.md").write_text(table(result) + "\n", encoding="utf-8")
    return result


def main() -> None:
    from topaus_bench.populations import companies
    from topaus_bench.source import Engine, binary

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    study = Study.read(args.config)
    with Engine(binary(), builds=args.workers, stores=args.stores, checkout=args.checkout) as engine:
        note, kept = {"engine": engine.commit, "engine_sha256": engine.digest()}, args.out / study.name / "engine.json"
        if kept.exists() and json.loads(kept.read_text(encoding="utf-8")) != note:
            parser.error(f"{kept.parent} was begun with another engine")
        write_json(kept, note)
        with companies(engine, study.populations, args.lab or args.checkout) as source:
            print(table(run(source, study, args.out / study.name, args.workers)))


if __name__ == "__main__":
    main()
