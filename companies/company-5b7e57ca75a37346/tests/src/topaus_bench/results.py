"""From a run directory to every number. No engine and no model."""
from __future__ import annotations

import json
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import asdict, replace
from functools import cache, cached_property
from itertools import combinations
from pathlib import Path

import numpy as np

from topaus_bench import graded, stats
from topaus_bench.answers import Answers, simple, standing
from topaus_bench.design import Release
from topaus_bench.env import NONE, Report
from topaus_bench.hypotheses import resilience, size
from topaus_bench.investigators import DECLARES, FLOORS, PROGRAMS, READING, REFERENCE, floor
from topaus_bench.natural import stands_apart
from topaus_bench.numbers import Numbers
from topaus_bench.reader import Linear
from topaus_bench.record import leaks, only_struck
from topaus_bench.run import UNBUILT, read_distance, write_json
from topaus_bench.scoring import (
    TIMELY_DAYS,
    Planted,
    Quiet,
    Stay,
    agreement,
    by_the_others,
    choose_threshold,
    counted,
    first_alarm,
    judge,
    level_for,
    levels_by_count,
    on_companies,
    rate_at,
    summarise,
)
from topaus_bench.signals import OUTCOMES
from topaus_bench.times import MATERIAL_GAP, Drift, Times, customer_consequence, first_difference, material, quiet_threshold, readable, widest


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _reports(path: Path, numbers: Numbers) -> tuple[Report, ...]:
    """A language model's reports, with the teams' true numbers in place of those its episode showed."""
    return tuple(
        Report(**{**r, "teams": None if r["teams"] is None else tuple(sorted(numbers.true("team", t) for t in r["teams"])), "evidence": tuple(r["evidence"])})
        for r in _read(path)["reports"])


def _unranked(level: np.ndarray) -> np.ndarray:
    """A program's level back as a reading in standard errors (`answers.rank`)."""
    u = 2 * level - 1
    with np.errstate(divide="ignore"):       # a place that does not exist yet reads minus infinity
        return u / (1 - np.abs(u))


def _days(values: Iterable[int | None]) -> dict:
    """How many there are, and the lower middle one."""
    found = sorted(v for v in values if v is not None)
    return {"families": len(found), "median": found[(len(found) - 1) // 2] if found else None}


def _window(t: Times) -> int | None:
    """Days between the readable day and the first revenue loss; negative when the loss came first."""
    return None if t.readable is None or t.customer is None else t.customer - t.readable


WORST = ("revenue", "work_delivered", "unit_work_delivered")


def _worst(planted: Sequence[float | None], twin: Sequence[float | None], start: int) -> float:
    """The largest shortfall against the twin on or after a day, as a share of the twin. An outcome on a day is its sum over
    the last 30 days, so this is the worst 30 days."""
    return max((1 - p / t for p, t in zip(planted[start:], twin[start:], strict=True) if p is not None and t), default=0.0) + 0.0


def _written(value: object) -> object:
    """A result as a file can hold it: a gap over a twin that had none of it at all is None."""
    if isinstance(value, dict):
        return {k: _written(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_written(v) for v in value]
    return None if isinstance(value, float) and not np.isfinite(value) else value


def _percent(gap: float | None) -> str:
    return "the twin had none" if gap is None else f"{gap:.1%}"


def _middle(values: Iterable[float]) -> float | None:
    found = sorted(values)
    return found[(len(found) - 1) // 2] if found else None


DETECTOR, READER = "team-detector", "linear-reader"
TAUGHT, SAMPLED = 7, 7    # days between the rows a trained reader learns from, and between those of a drawn curve


class Split:
    """One split's families and episodes."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.release = Release.of(_read(directory / "release.json"))
        self.families = {p.stem: _read(p) for p in sorted((directory / "truth" / "families").glob("*.json"))}
        self.key = _read(directory / "truth" / "key.json")
        self.reader: Linear | None = None
        self.unbuilt = [_read(p) for p in sorted((directory / "truth" / "unbuilt").glob("*.json"))]

    @property
    def part(self) -> str:
        """"development" or "sealed"."""
        return next(iter(self.families.values()))["family"]["split"]

    def head(self) -> dict:
        return {"status": self.release.status, "manifest": _read(self.directory / "manifest.json")}

    def levels(self) -> dict:
        """The frozen levels, from the calibration half, problem by problem: how far a barely changed company drifts, and
        the reference reading's threshold. A problem without a barely changed company borrows those of all the others.

        A survey runs no program, so it has readings of nothing and no threshold; one of a split without halves reads it whole."""
        learn = [f for f in self.families.values() if f["family"]["half"] == "calibration"] or list(self.families.values())
        faint: dict[str, list] = {}
        for f in learn:
            if f["faint"]:
                faint.setdefault(f["plant"]["problem"], []).append(read_distance(f["faint"]))
        everyone = [d for found in faint.values() for d in found]
        drift = {p: asdict(Drift.measure(faint.get(p, everyone))) for p in sorted({f["plant"]["problem"] for f in learn})}
        widest: dict[str, list[float]] = {}
        for f in learn:
            if not self.own(f["family"]["id"]) and (told := self.reference(f["family"]["id"], "twin")) is not None:
                widest.setdefault(f["plant"]["problem"], []).append(float(_unranked(told.level).max()))
        budget = self.release.false_alarm_budget
        return {"drift": drift, "readable": {p: quiet_threshold(w, budget) for p, w in sorted(widest.items())}}

    def times(self, levels: Mapping) -> dict[str, Times]:
        """The recorded times of every family whose plant had an effect."""
        drifts = {p: Drift(tuple(d["rows"]), d["gaps"], d["shortfall"]) for p, d in levels["drift"].items()}
        out = {}
        for name, f in self.families.items():
            if f["identical"]:
                continue
            distance, drift = read_distance(f["distance"]), drifts[f["plant"]["problem"]]
            mine, twin = (self.reference(name, side) for side in ("planted", "twin"))
            seen = None if mine is None else readable(mine.days, _unranked(mine.level), _unranked(twin.level), distance.start, levels["readable"][f["plant"]["problem"]])
            day, outcome = material(distance, drift)
            out[name] = Times(distance.start, first_difference(distance, drift), seen, day, outcome,
                              customer_consequence(distance, drift))
        return out

    def reference(self, family: str, side: str) -> Answers | None:
        """What the reference reader says of one side; None in a run without programs."""
        path = self.directory / "truth" / "reference" / f"{family}.{side}.npz"
        return Answers.read(path) if path.exists() else None

    def says(self, investigator: str, family: str, side: str) -> Answers | None:
        """What an investigator says of one side of a family, day by day; None when it did not meet it."""
        f = self.families[family]
        problems, episode = self.release.possible(f["family"]["recipe"]), self.episodes(family).get(side)
        if investigator == REFERENCE:
            return self.reference(family, side)
        if investigator == READER:
            return self._trained(family, side, problems)
        if investigator in FLOORS:
            return floor(investigator, episode, self.release.visits, problems)
        if investigator in READING:
            return Answers.read(self.directory / "programs" / investigator / f"{episode}.npz")
        path = self.directory / "episodes" / investigator / f"{episode}.json"
        return standing(_reports(path, Numbers(f["numbers"][side])), self.release.visits, problems) if path.exists() else None

    def _seen(self, family: str, side: str) -> np.ndarray:
        """What the trained readers see, one row a day."""
        return np.load(self.directory / "truth" / "features" / f"{self.episodes(family)[side]}.npy")

    def _trained(self, family: str, side: str, problems: Sequence[str]) -> Answers:
        """The linear reader's chances over the problems that can occur in this kind of company."""
        chances = self.reader.chances(self._seen(family, side), (NONE, *problems))
        said = simple(self.release.visits, problems, 1 - chances[:, 0], chances[:, 1:].argmax(axis=1))
        return replace(said, chances=chances, columns=(NONE, *problems))

    def units(self, recipe: str, draw: int) -> int:
        """The number of units of a company of this run, for `design.families`."""
        return self._units[recipe, draw]

    @cached_property
    def _units(self) -> dict[tuple[str, int], int]:
        return {(f["family"]["recipe"], f["family"]["draw"]): f["family"]["units"] for f in (*self.families.values(), *self.unbuilt)}

    def company(self, family: str) -> str:
        """What a family shares with its siblings. A run from before there were siblings names none."""
        return self.families[family]["family"].get("company", family)

    def episodes(self, family: str) -> dict[str, str]:
        """The episode of each side. Siblings share the one of the company without a change."""
        mine = self.siblings[self.company(family)]
        return {where["side"]: name for name, where in self.key.items() if where["family"] == family or (where["side"] == "twin" and where["family"] in mine)}

    @cached_property
    def siblings(self) -> dict[str, list[str]]:
        """The families of each company."""
        out: dict[str, list[str]] = {}
        for family in sorted(self.families):
            out.setdefault(self.company(family), []).append(family)
        return out

    def teach(self, half: str = "calibration") -> Linear:
        """The linear reader, taught on the calibration families: both sides of every version of a company, on every seventh day.

        Each side of each version weighs one, whatever its days. So a company weighs twice the number of versions it has, and its quiet side counts once for each."""
        x, answers, weight = [], [], []
        days = np.array(self.release.visits)
        for name, f in self.families.items():
            if f["family"]["half"] != half or self.own(name):
                continue
            for side in ("planted", "twin"):
                some = np.arange(0, len(days), TAUGHT if len(days) > 20 * TAUGHT else 1)
                begun = (days[some] > f["plant"]["start"]) & (side == "planted" and not f["identical"])
                x.append(self._seen(name, side)[some])
                answers += [f["plant"]["problem"] if b else NONE for b in begun]
                weight.append(np.full(len(some), 1 / len(some)))
        return Linear(np.concatenate(x), answers, (NONE, *sorted(self.release.problems)), np.concatenate(weight))

    def cases(self, investigator: str, times: Mapping[str, Times], half: str) -> tuple[list[Planted], list[Quiet]]:
        """One investigator's answers with their truth, over one half of the families. The linear reader names no place."""
        planted, quiet, twins = [], [], {}
        for name, f in self.families.items():
            cell, company = f["family"], self.company(name)
            if cell["half"] != half:
                continue
            if investigator == REFERENCE or company not in twins:       # one twin serves every sibling, but the reference reads it for each plant
                twins[company] = self.says(investigator, name, "twin")
            twin, mine, own = twins[company], self.says(investigator, name, "planted"), tuple(self.own(name))
            if twin is not None and name == self.siblings[company][0]:
                quiet.append(Quiet(name, cell["recipe"], "own-change" if own else "twin", f["natural_event"], twin, company, own))
            if mine is None or own:         # a company that did as much by itself is in neither headline
                continue
            if f["identical"]:
                quiet.append(Quiet(name, cell["recipe"], "no-effect", f["natural_event"], mine, company))
            else:
                planted.append(Planted(name, cell["recipe"], f["plant"]["problem"], cell["dose"], f["plant"]["strength"], cell["units"],
                                       () if investigator == READER else tuple(Stay(**s) for s in f["struck"]), f["plant"]["start"] + f["plant"]["duration"],
                                       times[name], mine, twin, company))
        return planted, quiet

    def own(self, family: str) -> list[str]:
        """The problems of its kind that this company did by itself, at a strength planted there."""
        f = self.families[family]
        return stands_apart(f.get("natural", {}), self.release, f["family"]["recipe"])

    def shown(self, case: Planted | Quiet) -> bool:
        """Whether a language model may be shown this company."""
        side = "planted" if isinstance(case, Planted) or case.kind == "no-effect" else "twin"
        return self.families[case.family]["family"]["shown"] == side

    def _cells(self, names: Iterable[str]) -> list[tuple[dict, list[str]]]:
        """The families of each recipe, problem and dose."""
        cells: dict[tuple, list[str]] = {}
        for name in names:
            f = self.families[name]
            cells.setdefault((f["family"]["recipe"], f["plant"]["problem"], f["family"]["dose"]), []).append(name)
        return [(dict(zip(("recipe", "problem", "dose"), c, strict=True)), found) for c, found in sorted(cells.items())]

    def timing(self, times: Mapping[str, Times]) -> list[dict]:
        """When things happen, cell by cell."""
        return [{
            **cell, "families": len(names),
            "people": _middle(self.families[n]["people"]["company"] for n in names),
            "unit_share": _middle(self.families[n]["people"]["unit"] / self.families[n]["people"]["company"] for n in names),
            "no_consequence": sum(times[n].customer is None for n in names),
            "days_readable_to_customer": _days(_window(times[n]) for n in names),
            **{f"days_to_{field}": _days(getattr(times[n], field) and getattr(times[n], field) - times[n].start for n in names)
               for field in ("first_difference", "readable", "material", "customer")},
        } for cell, names in self._cells(times)]

    def damage(self) -> list[dict]:
        """What each plant moved: how often, how late and how far, cell by cell. Idle plants count."""
        out = []
        for cell, names in self._cells(self.families):
            distances = [read_distance(self.families[n]["distance"]) for n in names]
            for outcome in OUTCOMES:
                late = [next((day - d.start for day, gap in enumerate(d.gaps[outcome]) if gap > 0), None) for d in distances]
                held = sorted(widest(d.gaps[outcome]) for d in distances)
                out.append({**cell, "outcome": outcome, "families": len(names), "differs": sum(x is not None for x in late),
                            "days_to_first": _days(late), "held_median": held[(len(held) - 1) // 2], "held_largest": held[-1],
                            "held_at_least_5_percent": sum(h >= MATERIAL_GAP for h in held)})
        return out

    def detection(self, times: Mapping[str, Times], outcomes: Mapping[str, Sequence[Mapping]]) -> list[dict]:
        """Cell by cell, the families each investigator names by the end of the change."""
        by_end = {name: {o["family"]: o["by_end"] for o in found} for name, found in outcomes.items()}
        return [{**cell, "families": len(names), "customer_consequence": sum(times[n].customer is not None for n in names),
                 "readable": sum(times[n].readable is not None for n in names),
                 "days_readable_to_customer": _days(_window(times[n]) for n in names),
                 "identified_by_end": {name: sum(found[n] for n in names if n in found) for name, found in by_end.items()}}
                for cell, names in self._cells(times)]

    def findable(self, outcomes: Mapping[str, Sequence[Mapping]], times: Mapping[str, Times]) -> list[dict]:
        """Problem by problem, over every kind of company (`recipe` is None) and in each: the share each investigator names
        by the end of the change at each strength, and whether that share rises with strength."""
        out = []
        cell = lambda n: (self.families[n]["plant"]["problem"], self.families[n]["family"]["recipe"])  # noqa: E731
        for problem, recipe in sorted({c for n in times for c in ((cell(n)[0], ""), cell(n))}):
            names = [n for n in times if cell(n)[0] == problem and recipe in ("", cell(n)[1])]
            strength = {n: self.families[n]["plant"]["strength"] for n in names}
            for investigator, found in sorted(outcomes.items()):
                hit = {o["family"]: o["by_end"] for o in found if o["family"] in strength}
                if not hit:
                    continue
                out.append({"problem": problem, "recipe": recipe or None, "investigator": investigator, "rises": stats.rises([strength[n] for n in hit], list(hit.values())),
                            "by_strength": [{"strength": s, "families": len(of), "named": sum(of)} for s in sorted(set(strength.values()))
                                            if (of := [h for n, h in hit.items() if strength[n] == s])]})
        return out

    def rows(self, times: Mapping[str, Times]) -> list[dict]:
        """One row a family: its company, its plant, when damage came and how far each outcome moved."""
        out = []
        for name, f in self.families.items():
            plant, distance, t = f["plant"], read_distance(f["distance"]), times.get(name)
            out.append({
                "family": name, "company": self.company(name), "anchor": f.get("anchor"), "recipe": f["family"]["recipe"], "problem": plant["problem"], "dose": f["family"]["dose"],
                "strength": plant["strength"], "days": plant["duration"], "start": plant["start"],
                "people": f["people"]["company"], "unit_people": f["people"]["unit"],
                "unit_share": f["people"]["unit"] / f["people"]["company"], "identical": f["identical"],
                "readable": t and t.readable, "customer": t and t.customer, "readable_to_customer": t and _window(t), "material": t and t.material, "material_outcome": t and t.material_outcome,
                "held": {o: widest(distance.gaps[o]) for o in OUTCOMES},
                "worst": {o: _worst(*(f["outcomes"][side][o] for side in ("planted", "twin")), plant["start"]) for o in WORST},
            })
        return out

    def size(self, outcomes: Mapping[str, bool]) -> dict | None:
        """H1 for one investigator, one row a family."""
        rows = [(outcomes[n], f) for n, f in self.families.items() if n in outcomes]
        if not rows:
            return None
        return size([{"timely": hit, "company": self.company(f["family"]["id"]), "problem": f["plant"]["problem"], "strength": f["plant"]["strength"],
                      "people": f["people"]["company"], "unit_people": f["people"]["unit"]} for hit, f in rows])

    def resilience(self) -> dict[str, dict]:
        """H2, one row a family whose plant had an effect."""
        return {n: asdict(resilience(read_distance(f["distance"]), f["plant"]["start"] + f["plant"]["duration"], f["events"]))
                for n, f in self.families.items() if not f["identical"]}

    def investigators(self) -> list[str]:
        """The programs, if they ran, and every language model that met a company."""
        models = sorted(p.name for p in (self.directory / "episodes").iterdir() if any(p.glob("*.json"))) if (self.directory / "episodes").exists() else []
        ran = self.directory / "programs"
        return [*(p for p in PROGRAMS if ran.exists() and (p not in READING or (ran / p).exists())), *models]        # a run may be older than a program

    def cost(self, investigator: str) -> dict | None:
        """What a language model's episodes took. None for a program."""
        if investigator in PROGRAMS:
            return None
        told = [_read(p) for p in sorted((self.directory / "episodes" / investigator).glob("*.json"))]
        sessions = [e["session"] for e in told]
        if not sessions or not all(sessions):
            return None
        tokens = [sum(s["usage"].values()) for s in sessions]
        return {
            "episodes": len(sessions), "ended": dict(sorted(Counter(s["ended"] for s in sessions).items())),
            "tokens": {"median": _middle(tokens), "largest": max(tokens), "total": sum(tokens)},
            "output_tokens_median": _middle(s["usage"]["output_tokens"] for s in sessions),
            "minutes": {"median": _middle(s["seconds"] for s in sessions) / 60, "total": sum(s["seconds"] for s in sessions) / 60},
            "turns_median": _middle(len(s["turns"]) for s in sessions),
            "days_unwatched": sum(s["days_unwatched"] for s in sessions),
            "looks_median": _middle(len(e["reports"]) for e in told),
            "companies": [self._spent(e) for e in told],
            "answered_by": sorted({m for s in sessions for m in s.get("answered_by", ())}),
            "harness": sorted({s["claude_code"] for s in sessions if "claude_code" in s}),       # the command line's versions
        }

    def _spent(self, episode: Mapping) -> dict:
        """What one company took: how often it was looked at and how far apart, tokens in and out, minutes."""
        used, days = episode["session"]["usage"], [r["visit"] for r in episode["reports"]]
        out = used["output_tokens"]
        return {**self.key[episode["id"]], "looks": len(days), "days_between_looks": _middle(b - a for a, b in zip(days, days[1:], strict=False)),
                "tokens_in": sum(used.values()) - out, "tokens_out": out, "minutes": episode["session"]["seconds"] / 60, "calls": len(episode["session"].get("calls", ()))}

    def apart(self) -> dict[str, dict]:
        """Per recipe, the companies that did by themselves what a problem of their kind does, and what."""
        out: dict[str, dict] = {}
        for first, *_ in self.siblings.values():
            row, own = out.setdefault(self.families[first]["family"]["recipe"], {"companies": 0, "own_change": 0, "what": Counter()}), self.own(first)
            row["companies"] += 1
            row["own_change"] += bool(own)
            row["what"].update(own)
        return {recipe: {**row, "what": dict(sorted(row["what"].items()))} for recipe, row in sorted(out.items())}

    def flow(self) -> list[dict]:
        """Per recipe, problem and dose: families built, identical to their twin, refused by the engine, outside the rule, and unreadable."""
        built, same = Counter(), Counter()
        for f in self.families.values():
            cell = (f["family"]["recipe"], f["plant"]["problem"], f["family"]["dose"])
            built[cell] += 1
            same[cell] += f["identical"]
        unbuilt = {why: Counter((r["family"]["recipe"], r["family"]["plant"]["problem"], r["family"]["dose"])
                                for r in self.unbuilt if r["why"] == why) for why in UNBUILT.values()}
        return [{"recipe": c[0], "problem": c[1], "dose": c[2], "built": built[c], "identical": same[c],
                 **{why: found[c] for why, found in unbuilt.items()}}
                for c in sorted(built.keys() | {c for found in unbuilt.values() for c in found})]


    @cached_property
    def row_kinds(self) -> list[dict]:
        """What planted companies show and no twin does, over all families, each with its verdict."""
        return only_struck(*([f["patterns"][side] for f in self.families.values()] for side in ("planted", "twin")))


def survey(directory: Path) -> dict:
    """What the plants of a run moved, without any investigator."""
    split = Split(directory)
    times = split.times(split.levels())
    result = _written({"release": split.head(), "flow": split.flow(), "leaks": leaks(split.row_kinds), "row_kinds": split.row_kinds, "timing": split.timing(times),
                       "damage": split.damage(), "families": split.rows(times)})
    write_json(directory / "survey.json", result)
    return result




def primary(planted: list[Planted], quiet: list[Quiet], against: str, rival: tuple[list[Planted], list[Quiet]], levels: Sequence[float], resamples: int,
            second: bool = False) -> dict:
    """The primary comparison: a model, by the alarms it declares, against the rival program at the same false-alarm
    rate, on the first headline, or on the second one over every struck company, family by family.

    The rate is the share of quiet companies the model alarmed; the program's level is the one that alarms as large a
    share of the calibration twins, or the next smaller share there is. Both are read as said: at one rate, luck is worth the same to both.
    Beside the rate asked for stand the one the level reaches on those twins, and what it does on the quiet companies of this split."""
    twins = [q for q in quiet if q.kind == "twin"]
    others = {p.family: p for p in rival[0]}
    calm = {q.cluster: q for q in rival[1] if q.kind == "twin"}
    both = [p for p in planted if (second or counted(p)) and p.family in others]
    if not twins or not both or not levels:
        return {}
    rang = np.array([first_alarm(q.said, None) is not None for q in twins])
    rate = float(rang.mean())
    level = level_for(rate, levels)

    def hit(case: Planted, at: float | None) -> float:
        o = judge(case, at)
        return float(o.by_end_as_said if second else o.timely_as_said)

    @cache
    def its(at: float) -> np.ndarray:
        """The program's hits at a level, company by company."""
        return np.array([hit(others[p.family], at) for p in both])

    mine = np.array([hit(p, None) for p in both])
    # The rate is itself measured on few companies: every resample draws the quiet ones again and matches the level anew.
    rng = np.random.default_rng(0)
    clusters = np.unique([p.cluster for p in both], return_inverse=True)[1]
    again = []
    for _ in range(resamples):
        weight = rng.multinomial(clusters.max() + 1, np.full(clusters.max() + 1, 1 / (clusters.max() + 1)))[clusters]
        at = level_for(rang[rng.integers(0, len(rang), len(rang))].mean(), levels)
        again.append(float(np.average(mine - its(at), weights=weight)))
    low, high = np.quantile(again, [0.025, 0.975])
    end_day = {} if not second else {"on_the_end_day": {"model": sum(judge(p, None).on_the_end_day for p in both), "rival": sum(judge(others[p.family], level).on_the_end_day for p in both)}}
    said = {"value": float((mine - its(level)).mean()), "low": float(low), "high": float(high), "families": len(both)}
    return {**said, "against": against, "half_width": (said["high"] - said["low"]) / 2, "false_alarm_rate": rate, "quiet_companies": len(twins),
            "rival_level": level, "rival_calibration_rate": rate_at(level, levels), "rival_false_alarms": {
                where: {"count": sum(first_alarm(q.said, level) is not None for q in of), "of": len(of)}
                for where, of in (("same_companies", [calm[q.cluster] for q in twins if q.cluster in calm]), ("all_quiet", list(calm.values())))},
            "model": float(mine.mean()), "rival": float(its(level).mean()), **end_day}


PACES = (1, 7, 30, 45, 90)


def pace(split: Split, levels: Mapping, times: Mapping[str, Times]) -> list[dict]:
    """What looking seldom costs by itself: how soon after the start the reference reader calls the strongest delivery shock when it looks every
    day, every week, and so on. In the kind of company with the most of them; one never called counts as later than any other."""
    shocks = [n for n in times if split.families[n]["plant"]["problem"] == "delivery-shock" and split.reference(n, "planted") is not None]
    if not shocks:
        return []
    strongest = max(split.families[n]["plant"]["strength"] for n in shocks)
    of = Counter(split.families[n]["family"]["recipe"] for n in shocks if split.families[n]["plant"]["strength"] == strongest)
    recipe = max(sorted(of), key=of.__getitem__)
    cell = [n for n in shocks if split.families[n]["plant"]["strength"] == strongest and split.families[n]["family"]["recipe"] == recipe]
    out = []
    for every in PACES:
        late = []
        for name in cell:
            mine, twin = (split.reference(name, side) for side in ("planted", "twin"))
            called = readable(mine.days[::every], _unranked(mine.level[::every]), _unranked(twin.level[::every]), times[name].start, levels["readable"]["delivery-shock"])
            late.append(np.inf if called is None else called - times[name].start)
        middle = sorted(late)[(len(late) - 1) // 2]
        out.append({"problem": "delivery-shock", "strength": strongest, "recipe": recipe, "every": every, "families": len(cell),
                    "delay_days": {"median": int(middle) if np.isfinite(middle) else None}})
    return out


def operating_curve(planted: Sequence[Planted], quiet: Sequence[Quiet]) -> list[dict]:
    """What an investigator finds against how often it rings on quiet companies, level by level, from none to three in ten."""
    twins, points = [q for q in quiet if q.kind == "twin"], []
    seen, most = [p for p in planted if counted(p)], int(0.3 * sum(q.kind == "twin" for q in quiet))
    levels = levels_by_count(twins)
    for k in sorted({round(most * i / 12) for i in range(13)}) if twins and planted else ():
        judged = {p.family: judge(p, levels[k]) for p in planted}
        points.append({"level": levels[k], "false_alarms": sum(first_alarm(q.said, levels[k]) is not None for q in twins) / len(twins),
                       "timely": float(np.mean([judged[p.family].timely for p in seen])) if seen else None,
                       "by_end": float(np.mean([o.by_end for o in judged.values()]))})
    return points


def at_its_pace(planted: list[Planted], quiet: list[Quiet], against: str, split: Split) -> dict:
    """The rival read only on the days a language model looked, on the companies that model met: both then had the same
    records on the same days.

    The rival's level gives it the model's rate of false alarms on companies the model never saw: the twins of those it met
    with a change, read on the same days."""
    twins = [q for q in quiet if q.kind == "twin"]
    met, rate = [p for p in planted if counted(p)], sum(first_alarm(q.said, None) is not None for q in twins) / len(twins) if twins else None
    if not met or rate is None:
        return {}

    def only(says: Answers, looked: np.ndarray) -> Answers:
        """An answer holds from a look to the next."""
        last = np.maximum.accumulate(np.where(looked, np.arange(len(looked)), -1))
        level = np.where(last >= 0, says.level[last], 0.0)
        return replace(says, level=level, what=np.where(last >= 0, says.what[last], -1), looked=looked)

    unseen = [Quiet(p.family, p.recipe, "twin", False, only(split.says(against, p.family, "twin"), p.said.looked)) for p in planted]
    level, hits = level_for(rate, levels_by_count(unseen)), {}
    for p in met:
        rival = replace(p, said=only(split.says(against, p.family, "planted"), p.said.looked), twin=None)
        hits[p.family] = float(judge(rival, level).timely_as_said)
    mine = {p.family: float(judge(p, None).timely_as_said) for p in met}
    rang = sum(first_alarm(only(split.says(against, q.family, "twin"), q.said.looked), level) is not None for q in twins)
    return {**stats.paired_interval(mine, hits, split.release.resamples), "against": against, "model": sum(mine.values()) / len(met), "rival": sum(hits.values()) / len(met),
            "level": level, "false_alarm_rate": rate, "rival_false_alarms": rang, "quiet_companies": len(twins)}


AFTERMATH = 180          # days during which an alarm may still be about something the company did


def wrong_alarms(planted: Sequence[Planted], quiet: Sequence[Quiet], split: Split, level: float | None) -> dict:
    """Every first alarm where nothing had begun, beside what the company had just done by itself: a cut, a round, a closure, or a
    change of its own that looks like a problem (`natural.swings`). An alarm that follows one may be a reading of it."""
    found = []
    for case in (*[q for q in quiet if q.kind == "twin"], *planted):
        day = first_alarm(case.said, level)
        if day is None or (isinstance(case, Planted) and day > case.times.start):
            continue
        family, what = split.families[case.family], case.said.what[np.searchsorted(case.said.days, day)]
        did = [{"day": e["day"], "what": e["kind"]} for e in family["events"]["twin"]] + [{"what": p, **s} for p, s in sorted(family.get("natural", {}).items())]
        found.append({"family": case.family, "company": split.company(case.family), "recipe": case.recipe, "side": "twin" if isinstance(case, Quiet) else "planted", "day": day,
                      "named": case.said.problems[what] if what >= 0 else None, "after": [d for d in did if d.get("since", d["day"]) <= day <= d["day"] + AFTERMATH]})
    return {"alarms": found, "after_a_natural_change": sum(bool(a["after"]) for a in found),
            "naming_that_change": sum(any(d["what"] == a["named"] for d in a["after"]) for a in found)}


def by_name(planted: Sequence[Planted], quiet: Sequence[Quiet], level: float | None) -> dict[str, dict]:
    """For each name an investigator gave at its first alarm: how often it was right, how often another problem had begun, how often none had,
    and the middle of the chance it stated when right and when not. A name it cannot be trusted with shows here, and so does a chance that says nothing."""
    out: dict[str, dict] = {}
    for case in (*planted, *[q for q in quiet if q.kind == "twin"]):
        day = first_alarm(case.said, level)
        if day is None:
            continue
        at = int(np.searchsorted(case.said.days, day))
        name = case.said.problems[case.said.what[at]] if case.said.what[at] >= 0 else "no name"
        begun = isinstance(case, Planted) and day > case.times.start
        verdict = "right" if begun and name == case.problem else "another_problem" if begun else "nothing_had_begun"
        row = out.setdefault(name, {"right": 0, "another_problem": 0, "nothing_had_begun": 0, "stated": {"right": [], "wrong": []}})
        row[verdict] += 1
        if name in case.said.columns:
            row["stated"]["right" if verdict == "right" else "wrong"].append(float(case.said.chances[at][case.said.columns.index(name)]))
    return {name: {**row, "stated": {k: _middle(v) for k, v in row["stated"].items()}} for name, row in sorted(out.items())}


def price_of_time(investigators: Mapping[str, dict], days: int) -> list[dict]:
    """How soon each investigator is right, against what a company costs it: one point each, for a table and a drawing. A
    program looks every day and uses no token."""
    points = []
    for name, i in investigators.items():
        r, cost = i[i["reading"]], i["cost"]
        spent = cost["companies"] if cost else []
        middle = lambda field, spent=spent: _middle(s[field] for s in spent if s[field] is not None)  # noqa: E731
        points.append({
            "investigator": name, "kind": i["kind"], "companies": len(spent) or None,
            "looks": middle("looks") if spent else days, "days_between_looks": middle("days_between_looks") if spent else 1,
            "tokens_in": middle("tokens_in") if spent else 0, "tokens_out": middle("tokens_out") if spent else 0, "minutes": middle("minutes") if spent else None,
            "calls": middle("calls") if spent else 0,       # of a larger model
            "timely": r["timely"], "delay_days": r["delay_days"], "delay_from_look_days": r["delay_from_look_days"], "false_alarms": r["false_alarms"]})
    return points


def belief(cases: Sequence[Planted | Quiet], every: int, split: Split) -> list[dict]:
    """How the chances somebody gives move over the days of each company, for a drawing. A language model's row is a day it
    looked, and its answer stands until the next row; a program's rows are so many days apart. Alarms are those declared."""
    out = []
    for case in cases:
        said = case.said
        if said.chances is None:
            continue
        rows = np.flatnonzero(said.looked) if every == 1 else np.arange(0, len(said.days), every)
        out.append({"family": case.family, "company": split.company(case.family), "recipe": case.recipe, "side": "planted" if isinstance(case, Planted) else "twin", "answers": list(said.columns),
                    "days": said.days[rows].tolist(), "chances": np.round(said.chances[rows], 3).tolist(), "alarm": said.alarm[rows].tolist(),
                    "named": [said.problems[w] if w >= 0 else None for w in said.what[rows]],
                    "teams": [None if (t := said.named(int(d))) is None else list(t) for d in said.days[rows]],
                    "start_day": [int(s) if s >= 0 else None for s in said.since[rows]]})
    return out


def same_companies(cases: Mapping[str, tuple], investigators: Mapping[str, Mapping], resamples: int) -> dict[str, dict]:
    """For each language model, every program on the very companies that model met, one version of each.

    A program's own row is over every version of every company, so it does not stand beside a model's. A quiet company is found by its company
    and not by a family: it belongs to several."""
    out = {}
    for model in (n for n, i in investigators.items() if i["kind"] == "model" and "~" not in n):
        struck, calm = {p.family for p in cases[model][0]}, {q.cluster for q in cases[model][1] if q.kind == "twin"}
        out[model] = {n: on_companies(*cases[n], i[i["reading"]]["threshold"], struck, calm, resamples) for n, i in investigators.items() if i["kind"] == "program"}
    return out


def beside(mine: tuple, other: tuple, against: str, resamples: int) -> dict:
    """One language model against another on the companies both met, by the alarms each declares."""
    timely, rang = [], []
    for planted, quiet in (mine, other):
        timely.append({p.family: float(judge(p, None).timely_as_said) for p in planted if counted(p)})
        rang.append({q.cluster: first_alarm(q.said, None) is not None for q in quiet if q.kind == "twin"})
    both, calm = sorted(timely[0].keys() & timely[1].keys()), sorted(rang[0].keys() & rang[1].keys())
    if not both:
        return {}
    said = stats.paired_interval(*({n: t[n] for n in both} for t in timely), resamples)
    return {**said, "against": against, "mine": sum(timely[0][n] for n in both) / len(both), "other": sum(timely[1][n] for n in both) / len(both),
            "quiet_companies": len(calm), "false_alarms": [sum(r[n] for n in calm) for r in rang]}


def _rules(split: Split, learned: Collection[str], cases: Mapping[str, tuple], kinds: Mapping[str, str],
           compared: Mapping[str, Mapping], matched: Sequence[float]) -> dict[str, bool]:
    """What the design asks of a score, read from this one."""
    programs = {n: c for n, c in cases.items() if kinds[n] == "program"}
    models = {n: c for n, c in cases.items() if n not in programs}
    scored = {c.family for planted, quiet in cases.values() for c in (*planted, *quiet)}
    likeliest = {int(q.said.level.argmax()) for q in programs.get("lottery", ((), ()))[1]}
    return {
        "levels_from_other_families": bool(learned) and not scored & set(learned),
        "hits_need_a_quiet_twin": bool(programs) and all(p.twin is not None for planted, _ in programs.values() for p in planted),
        "one_side_per_family": all(split.shown(c) for planted, quiet in models.values() for c in (*planted, *quiet)),
        "primary_at_the_models_rate": bool(matched) and all(0 <= p["false_alarm_rate"] - p["rival_calibration_rate"] + 1e-9 < 1 / (len(matched) - 1) + 2e-9 for p in compared.values() if p),
        "lottery_rings_on_a_random_day": len(likeliest) > 1,
    }


def score(directory: Path, frozen: Mapping | None = None) -> dict:
    """Score a split. The development families choose every level on their calibration half and are read on their
    evaluation half; a sealed split is given the levels and read whole.

    A program is read at its level. A language model is read by the alarms it declares."""
    split = Split(directory)
    release = split.release
    levels = dict(frozen["levels"]) if frozen else split.levels()
    times = split.times(levels)
    chosen = dict(frozen["thresholds"]) if frozen else {}
    matched = list(frozen["rival_levels"]) if frozen else []
    learned = list(frozen["families"]) if frozen else sorted(n for n, f in split.families.items() if f["family"]["half"] == "calibration")
    investigators, cases, calibration, paced = {}, {}, {}, {}
    watched = {w["family"] for w in (split.key[p.stem] for p in (directory / "episodes").glob("*/*.json"))}       # what a language model met
    if (directory / "truth" / "features").exists():
        split.reader = Linear.of(frozen["reader"]) if frozen else split.teach()

    def learn(name: str) -> list[Quiet]:
        """A program's level, from the calibration half, and what it finds there."""
        struck, calm = split.cases(name, times, "calibration")
        chosen[name] = choose_threshold(struck, calm, release.false_alarm_budget)
        calibration[name] = [judge(p, chosen[name]) for p in struck]
        return calm

    # What a language model must beat is not named by hand: it is the program most often in time on the calibration half, at the false-alarm
    # budget. The release file then names it, before any evaluation number is read.
    rival, tried = release.rival or (frozen or {}).get("rival"), {}
    by_count: dict[str, list[float]] = {}
    if not frozen:
        read_ = {p for p, t in times.items() if t.readable is not None}
        for name in (n for n in READING if n in split.investigators()):
            calm = learn(name)
            hits = [o.timely for o in calibration[name] if o.family in read_]
            tried[name] = float(np.mean(hits)) if hits else 0.0
            by_count[name] = levels_by_count(calm)
        rival = rival or max(tried, key=tried.__getitem__, default=None)
        matched = by_count.get(rival, [])
    for name in [*split.investigators(), *([READER] if split.reader else [])]:
        planted, quiet = cases[name] = split.cases(name, times, "evaluation")
        met = [c for c in (*planted, *quiet) if split.shown(c)]
        cost = None if name == READER else split.cost(name)
        kind = "program" if cost is None else "model"
        if kind == "model":
            paced[name] = at_its_pace(planted, quiet, rival, split) if rival in split.investigators() else {}
        if kind == "program" and name not in chosen and not frozen:
            learn(name)
        if kind == "program" and name not in chosen:
            raise ValueError(f"{name} has no level from the development families")
        rules = ({"at_budget": chosen[name]} if kind == "program" else {}) | {"as_declared": None}
        reading, level = next(iter(rules.items()))
        starts = (release.first_start, release.last_start)
        said = {rule: summarise(planted, quiet, t, release.false_alarm_budget, release.resamples, starts) for rule, t in rules.items()}
        if kind == "model" and any(c.said.chances is not None for c in met):
            # The same footing as a program: its own chance of a change against a level, frozen or set by the other companies.
            fixed = (frozen or {}).get("model_levels", {}).get(name.partition("~")[0])
            if fixed is None and split.part == "sealed":
                raise ValueError(f"{name} has no level from the rehearsal, and no sealed company sets the level at which its chances are read")
            own = by_the_others(planted, quiet, release.false_alarm_budget) if fixed is None else (planted, quiet)
            said["at_level"] = {**summarise(*own, fixed, release.false_alarm_budget, release.resamples, starts),
                                "level": choose_threshold(planted, quiet, release.false_alarm_budget) if fixed is None else fixed, "set_by": "the other companies" if fixed is None else "an earlier run"}
        hits = {p.family: judge(p, level).timely for p in planted if counted(p)}
        investigators[name] = {"kind": kind, "reading": reading, "cost": cost, "size": split.size(hits), **said,
                               "wrong_alarms": wrong_alarms(planted, quiet, split, level), "by_name": by_name(planted, quiet, level),
                               "operating_curve": operating_curve(planted, quiet) if kind == "program" or "at_level" in said else [],
                               "graded": graded.read(met, release, split.part), "belief": belief([c for c in met if c.family in watched], every=1 if kind == "model" else SAMPLED, split=split)}
    models = [n for n, i in investigators.items() if i["kind"] == "model"]
    ours = {n: t for n, t in times.items() if not split.own(n)}
    read = {n: t for n, t in ours.items() if split.families[n]["family"]["half"] == "evaluation"}
    compared_by_end = {n: primary(*cases[n], rival, cases[rival], matched, release.resamples, second=True) for n in models if rival in cases}
    compared = {n: primary(*cases[n], rival, cases[rival], matched, release.resamples) for n in models if rival in cases}
    judged = {n: i[i["reading"]]["families"] for n, i in investigators.items()}
    first = {n: named_first(cases[n][0], judged[n]) for n in investigators}
    result = {
        "release": split.head(),
        "rules": _rules(split, learned, cases, {n: i["kind"] for n, i in investigators.items()}, compared, matched),
        "flow": split.flow(),
        "leaks": leaks(split.row_kinds),
        "row_kinds": split.row_kinds,
        "timing": split.timing(read),
        "damage": split.damage(),
        "resilience": split.resilience(),
        "times": {name: asdict(t) for name, t in sorted(times.items())},
        "detection": split.detection(read, judged),
        "findable": split.findable(judged, read),
        "named_first": first,
        "pairs": pairs({n: planted for n, (planted, _) in cases.items()}, first, release.resamples),
        "calibration": split.detection({n: t for n, t in ours.items() if n not in read}, {n: list(map(asdict, o)) for n, o in calibration.items()}),
        "families": split.rows(times),
        "investigators": investigators,
        "primary": compared,
        "primary_by_end": compared_by_end,       # the same comparison on the second headline
        "pace": pace(split, levels, read),
        "same_days": paced,
        "same_companies": same_companies(cases, investigators, release.resamples),
        "price_of_time": price_of_time(investigators, len(release.visits)),
        "base_rates": {recipe: {"answers": [NONE, *release.possible(recipe)], "days": days, "chances": np.round(graded.base_rates(release, split.part, recipe, days), 4).tolist()}
                       for days in [list(release.visits[::SAMPLED])] for recipe in sorted(release.recipes)},
        "models": {n: {o: beside(cases[n], cases[o], o, release.resamples) for o in models if o != n and "~" not in o} for n in models if "~" not in n},
        "repeats": {n: agreement(*(sum(cases[k], []) for k in (n.partition("~")[0], n)))
                    for n in models if "~" in n and n.partition("~")[0] in cases},
        "frozen": {"levels": levels, "thresholds": chosen, "rival": rival, "rival_levels": matched, "families": learned, "reader": split.reader and split.reader.kept(),
                   "model_levels": {n: i["at_level"]["level"] for n, i in investigators.items() if "at_level" in i}},
        "apart": split.apart(),
        "rival": {"name": rival, "timely_on_calibration": tried},
    }
    result = _written(result)
    write_json(directory / "results.json", result)
    return result


def named_first(cases: Sequence[Planted], outcomes: Sequence[Mapping]) -> dict[str, dict[str, int]]:
    """What was planted against what an investigator's first alarm after the start names; "none" for no such alarm."""
    first, table = {o["family"]: o["first"] or NONE for o in outcomes}, {}
    for case in cases:
        table.setdefault(case.problem, Counter())[first[case.family]] += 1
    return {true: dict(sorted(found.items())) for true, found in sorted(table.items())}


def pairs(cases: Mapping[str, Sequence[Planted]], first: Mapping[str, Mapping[str, Mapping[str, int]]], resamples: int) -> list[dict]:
    """For each two problems, how well anybody tells one from the other.

    `chances`: on the first day that has seen the whole change, how often the reader that gives chances holds the first
    problem more likely, against the second, in a company struck by it than in one struck by the other; 0.5 is chance.
    `intervals`: the same, from below to above, companies resampled.
    `named`: of the companies whose first alarm names one of the two, the share named right, the mean of both problems."""
    def leaning(case: Planted, a: str, b: str) -> float | None:
        said = case.said
        if a not in said.columns or b not in said.columns:
            return None
        row = said.chances[min(int(np.searchsorted(said.days, case.end)), len(said.days) - 1)]
        x, y = row[said.columns.index(a)], row[said.columns.index(b)]
        return float(x / (x + y)) if x + y > 0 else None

    out = []
    for a, b in combinations(sorted({c.problem for found in cases.values() for c in found}), 2):
        said, intervals, named = {}, {}, {}
        for name, found in cases.items():
            mine, other = ([(c.cluster, v) for c in found if c.problem == p and (v := leaning(c, a, b)) is not None] for p in (a, b))
            if mine and other:
                apart = stats.told_apart(mine, other, resamples)
                said[name], intervals[name] = apart["value"], [apart["low"], apart["high"]]
            right = [(first[name].get(p, {}).get(p, 0), first[name].get(p, {}).get(q, 0)) for p, q in ((a, b), (b, a))]
            if all(r + w for r, w in right):
                named[name] = {"right": sum(r / (r + w) for r, w in right) / 2, "of": [r + w for r, w in right]}
        out.append({"pair": [a, b], "chances": said, "intervals": intervals, "named": named})
    return out


def _share(p: Mapping | None) -> str:
    return f"{p['value']:.2f} [{p['low']:.2f}, {p['high']:.2f}] ({p['families']})" if p else "none"


def table(result: Mapping) -> str:
    """The main table, for a reader: the two headlines of each investigator, and what they are worth. A language model that gives chances has
    two lines: by the alarms it declares, and by its own chance of a change at a level the other companies set."""
    lines = [f"| Investigator | Read by | Named within {TIMELY_DAYS} days of readable | Named before the change ended, all struck companies | Of these, first named on the very day it ended | False alarms | Alarms before the start "
             "| Wrong name first, the right one later | As said, luck included | By chance | Median days, readable to named | From the first look after it | Median days, start to named, all | Strength for one half |",
             "| :-- | :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | --: | --: | --: | :-- |"]
    days = lambda d: "more than half never" if d["median"] is None else str(d["median"])  # noqa: E731
    read = {"at_budget": "a level within the budget", "as_declared": "its own alarms", "at_level": "its chances, at the others' level"}
    for name, i in sorted(result["investigators"].items()):
        for rule in (i["reading"], *(["at_level"] if "at_level" in i else []), *(["as_declared"] if name in DECLARES else [])):
            r = i[rule]
            ever, early, later, half, chance = r["false_alarms"], r["alarms_before_start"], r["corrected_later"], r["half_strength"], r["timely_by_chance"]
            lines.append(f"| {name} | {read[rule]} | {_share(r['timely'])} | {_share(r['identified_by_end'])} | {r['on_the_end_day']['credited']} | {ever['count']} of {ever['of']} | {early['count']} of {early['of']} | {later['count']} "
                         f"| {r['timely_as_said']['value'] if r['timely_as_said'] else 0:.2f} | {'none' if chance is None else f'{chance:.2f}'} | {days(r['delay_days'])} | {days(r['delay_from_look_days'])} "
                         f"| {days(r['days_from_start'])} | {f'{half["value"]:.2f}x [{half["low"]:.2f}, {half["high"]:.2f}]' if half else 'not in the range tried'} |")
    lines += ["", "| Kind | Companies | Changed by themselves as much as a planted problem, and set apart | What they did |", "| :-- | --: | --: | :-- |"]
    lines += [f"| {recipe} | {a['companies']} | {a['own_change']} | {', '.join(f'{p} {n}' for p, n in a['what'].items())} |" for recipe, a in result["apart"].items()]
    return "\n".join(lines)


def curve_table(result: Mapping) -> str:
    """The first headline by strength, problem by problem: each investigator's dose-response curve."""
    size = {(f["problem"], f["dose"]): f["strength"] for f in result["families"]}
    out = []
    for problem in sorted({p for p, _ in size}):
        doses = sorted((d for p, d in size if p == problem), key=lambda d: size[problem, d])
        out += [f"| {problem} | " + " | ".join(doses) + " |", "| :-- | " + " | ".join([":--"] * len(doses)) + " |"]
        out += [f"| {name} | " + " | ".join(_share(i[i["reading"]]["by_problem_and_dose"].get(problem, {}).get(d)) for d in doses) + " |"
                for name, i in sorted(result["investigators"].items())] + [""]
    return "\n".join(out).rstrip()


def models_table(result: Mapping) -> str:
    """The primary comparison and the cost of each language model; empty without one."""
    models = {n: i for n, i in sorted(result["investigators"].items()) if i["kind"] == "model"}
    if not models:
        return "No language model ran."
    rival = result["rival"]["name"]
    of = lambda c: f"{c['count']} of {c['of']}"  # noqa: E731
    lines = [f"| Model | Less {rival} at the same false-alarm rate | Half-width | That rate | Episodes | Tokens, median | Minutes, median "
             "| Same alarm, problem and time in a second run |", "| :-- | :-- | --: | --: | --: | --: | --: | :-- |"]
    for name, i in models.items():
        again, cost, p = result["repeats"].get(name), i["cost"], result["primary"].get(name)
        same = f"{again['same_alarm']}, {again['same_problem']}, {again['same_time']} of {again['companies']}" if again else ""
        width, rate = (f"{p['half_width']:.2f}", f"{p['false_alarm_rate']:.2f}") if p else ("none", "none")
        lines.append(f"| {name} | {_share(p)} | {width} | {rate} | {cost['episodes']} | {cost['tokens']['median']:,} "
                     f"| {cost['minutes']['median']:.1f} | {same} |")
    late = {n: p for n in models if (p := result["primary_by_end"].get(n))}
    if late:
        lines += ["", f"| On the second headline | Less {rival} at the same false-alarm rate | Half-width | Hits of the model first raised on the very day the change ended | Hits of {rival} on that day |", "| :-- | :-- | --: | --: | --: |"]
        lines += [f"| {n} | {_share(p)} | {p['half_width']:.2f} | {p['on_the_end_day']['model']} | {p['on_the_end_day']['rival']} |" for n, p in late.items()]
    asked = {n: p for n in models if (p := result["primary"].get(n))}
    if asked:
        lines += ["", f"| False alarms: the rate of the model, and {rival} at the level that matches it | The model's, asked for | Reached on the calibration companies | On the model's quiet companies | On all quiet companies |",
                  "| :-- | --: | --: | --: | --: |"]
        lines += [f"| {n} | {p['false_alarm_rate']:.3f} | {p['rival_calibration_rate']:.3f} | {of(p['rival_false_alarms']['same_companies'])} | {of(p['rival_false_alarms']['all_quiet'])} |" for n, p in asked.items()]
    pairs_ = [(n, o, p) for n, of in sorted(result["models"].items()) for o, p in sorted(of.items()) if p and n < o]
    if pairs_:
        lines += ["", "| Model | Against | Companies both met | Timely | Timely, the other | Difference | False alarms on the same quiet companies |",
                  "| :-- | :-- | --: | --: | --: | :-- | :-- |"]
        lines += [f"| {n} | {o} | {p['families']} | {p['mine']:.2f} | {p['other']:.2f} | {_share(p)} | {p['false_alarms'][0]} and {p['false_alarms'][1]} of {p['quiet_companies']} |"
                  for n, o, p in pairs_]
    why = ("actions", "tokens", "time", "stopped")
    lines += ["", "| How episodes ended | Episodes | At the last day | Out of actions | At the token limit | At the time limit | Left early | Another way |", "| :-- | --: | --: | --: | --: | --: | --: | --: |"]
    lines += [f"| {n} | {i['cost']['episodes']} | {of.get('finished', 0)} | {' | '.join(str(of.get(w, 0)) for w in why)} | {sum(k for w, k in of.items() if w not in ('finished', *why))} |"
              for n, i in models.items() for of in (i["cost"]["ended"],)]
    said = lambda v, form="{:,.0f}": "–" if v is None else form.format(v)  # noqa: E731
    lines += ["", f"| How soon, and at what price | Looks, median | Days between looks | Tokens read | Tokens written | Minutes | Named within {TIMELY_DAYS} days | Median days to it | False alarms |",
              "| :-- | --: | --: | --: | --: | --: | :-- | --: | --: |"]
    for p in sorted(result["price_of_time"], key=lambda p: (p["kind"], p["investigator"])):
        rang = p["false_alarms"]
        lines.append(f"| {p['investigator']} | {said(p['looks'])} | {said(p['days_between_looks'])} | {said(p['tokens_in'])} | {said(p['tokens_out'])} | {said(p['minutes'], '{:.1f}')} "
                     f"| {_share(p['timely'])} | {said(p['delay_days']['median'])} | {rang['count']} of {rang['of']} |")
    lines += ["", "| Alarms where nothing had begun | On quiet companies and before a start | After something the company did by itself | Naming that very thing | What they name |",
              "| :-- | --: | --: | --: | :-- |"]
    for name, i in sorted(result["investigators"].items()):
        if (wrong := i["wrong_alarms"])["alarms"]:
            named = Counter(a["named"] or "nothing" for a in wrong["alarms"]).most_common()
            lines.append(f"| {name} | {len(wrong['alarms'])} | {wrong['after_a_natural_change']} | {wrong['naming_that_change']} | {', '.join(f'{w} {n}' for w, n in named)} |")
    lines += ["", "| Investigator | Name at the first alarm | Right | Another problem had begun | Nothing had begun | Chance it stated when right, median | when wrong |", "| :-- | :-- | --: | --: | --: | --: | --: |"]
    lines += [f"| {name} | {what} | {r['right']} | {r['another_problem']} | {r['nothing_had_begun']} | {said(r['stated']['right'], '{:.2f}')} | {said(r['stated']['wrong'], '{:.2f}')} |"
              for name, i in models.items() for what, r in i["by_name"].items()]
    together = {n: p for n, p in sorted(result["same_companies"].items()) if p}
    if together:
        lines += ["", f"| On the companies of | Program, at its level | Named within {TIMELY_DAYS} days of readable | As said | Named before the change ended | As said | False alarms | Alarms before the start |",
                  "| :-- | :-- | :-- | --: | :-- | --: | --: | --: |"]
        value = lambda c: "none" if c is None else f"{c['value']:.2f}"  # noqa: E731
        lines += [f"| {n} | {program} | {_share(p['timely'])} | {value(p['timely_as_said'])} | {_share(p['identified_by_end'])} | {value(p['by_end_as_said'])} | {of(p['false_alarms'])} | {of(p['alarms_before_start'])} |"
                  for n, programs in together.items() for program, p in sorted(programs.items())]
    paced = {n: p for n, p in sorted(result["same_days"].items()) if p}
    if paced:
        lines += ["", f"| Model | {rival} read on the model's own days: the model, luck included | {rival} | Difference |", "| :-- | --: | --: | :-- |"]
        lines += [f"| {n} | {p['model']:.2f} | {p['rival']:.2f} | {_share(p)} |" for n, p in paced.items()]
    return "\n".join(lines)


def graded_table(result: Mapping) -> str:
    """How good the chances are of those who give them, against the base rates. Lower losses are better."""
    given = {n: i["graded"] for n, i in sorted(result["investigators"].items()) if i["graded"]}
    if not given:
        return "Nobody gave chances."
    lines = ["| Investigator | Which problem: Brier | the base rates' | better by | A change or not: Brier | the base rates' | better by |",
             "| :-- | :-- | --: | :-- | :-- | --: | :-- |"]
    for name, g in given.items():
        cells = [f"{_share(p['brier'])} | {p['brier_base']['value']:.2f} | {_share(p['brier_better_than_base'])}" if p else "not asked | |" for p in (g["problem"], g["change"])]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def confusion_table(result: Mapping) -> str:
    """What was true, down, against what was said to be likeliest, across."""
    out = []
    for name, i in sorted(result["investigators"].items()):
        if not i["graded"]:
            continue
        found = i["graded"]["confusion"]
        answers = sorted({a for row in found.values() for a in row} | set(found))
        out += [f"{name}:", "", "| True | " + " | ".join(answers) + " |", "| :-- | " + " | ".join(["--:"] * len(answers)) + " |"]
        out += [f"| {true} | " + " | ".join(str(row.get(a, 0)) for a in answers) + " |" for true, row in found.items()] + [""]
    return "\n".join(out).strip() or "Nobody gave chances."


_FLOORS = {"always", "never", "lottery", "prior-only"}


def findable_table(result: Mapping) -> str:
    """Does anybody find more of a problem as it grows? The share named by the end of the change, strength by strength."""
    out = []
    for problem, recipe in sorted({(c["problem"], c["recipe"] or "") for c in result["findable"]}):
        rows = [c for c in result["findable"] if (c["problem"], c["recipe"] or "") == (problem, recipe) and c["investigator"] not in _FLOORS]
        strengths = sorted({s["strength"] for c in rows for s in c["by_strength"]})
        out += [f"{problem}, {recipe or 'every kind'}:", "", "| Investigator | " + " | ".join(f"{s:g}x" for s in strengths) + " | Chance of such a rise |", "| :-- | " + "--: | " * len(strengths) + "--: |"]
        for c in rows:
            cells = {s["strength"]: f"{s['named']} of {s['families']}" for s in c["by_strength"]}
            out.append(f"| {c['investigator']} | " + " | ".join(cells.get(s, "") for s in strengths) + f" | {'none' if c['rises'] is None else f'{c['rises']:.1g}'} |")
        out.append("")
    return "\n".join(out).strip()


def pairs_table(result: Mapping) -> str:
    """Which two problems can be told apart, by whom best."""
    lines = ["| Problem | Problem | By chances, the best reader | Named right when one of the two is named, the best program |", "| :-- | :-- | :-- | :-- |"]
    for p in result["pairs"]:
        chances = max(p["chances"].items(), key=lambda c: c[1], default=None)
        named = max(((n, v) for n, v in p["named"].items() if n not in _FLOORS and n != "reference-reader"), key=lambda c: c[1]["right"], default=None)
        lines.append(f"| {p['pair'][0]} | {p['pair'][1]} | {f'{chances[1]:.2f} [{p["intervals"][chances[0]][0]:.2f}, {p["intervals"][chances[0]][1]:.2f}] ({chances[0]})' if chances else 'none'} "
                     f"| {f'{named[1]['right']:.2f} ({named[0]}, {named[1]['of'][0]} and {named[1]['of'][1]} named)' if named else 'none'} |")
    return "\n".join(lines)


def _said(days: Mapping) -> str:
    return f"{days['median']} ({days['families']})" if days["families"] else "never"


def timing_table(result: Mapping) -> str:
    """When things happen, against when somebody looks. Days are medians from the start."""
    lines = ["| Recipe | Problem | Dose | Families | People | Unit's share | No revenue lost "
             "| To first difference | To readable | To material | To first lost sale | Days from readable to it |",
             "| :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | --: | --: | --: |"]
    for c in result["timing"]:
        days = " | ".join(_said(c[f"days_to_{f}"]) for f in ("first_difference", "readable", "material", "customer"))
        lines.append(f"| {c['recipe']} | {c['problem']} | {c['dose']} | {c['families']} | {c['people']} | {c['unit_share']:.0%} | {c['no_consequence']} | {days} | {_said(c['days_readable_to_customer'])} |")
    return "\n".join(lines)


def damage_table(result: Mapping) -> str:
    """What the plants moved, against the twin."""
    lines = ["| Recipe | Problem | Dose | Outcome | Families | Differs | Days to first difference | Gap held 30 days, median | largest | At least 5% |",
             "| :-- | :-- | :-- | :-- | --: | --: | --: | --: | --: | --: |"]
    for c in result["damage"]:
        lines.append(f"| {c['recipe']} | {c['problem']} | {c['dose']} | {c['outcome']} | {c['families']} | {c['differs']} | {_said(c['days_to_first'])} "
                     f"| {_percent(c['held_median'])} | {_percent(c['held_largest'])} | {c['held_at_least_5_percent']} |")
    return "\n".join(lines)


def flow_table(result: Mapping) -> str:
    """How many families each cell asked for, and what became of them."""
    lines = ["| Recipe | Problem | Dose | Built | Identical to the twin | Refused | Outside the rule | Unreadable |", "| :-- | :-- | :-- | --: | --: | --: | --: | --: |"]
    lines += [f"| {c['recipe']} | {c['problem']} | {c['dose']} | {c['built']} | {c['identical']} | {c['refused']} | {c['outside']} | {c['unreadable']} |" for c in result["flow"]]
    return "\n".join(lines)


def row_kinds_table(result: Mapping) -> str:
    """The kinds of row only struck companies of this run show: leaks first, then what untouched companies show elsewhere."""
    if not result["row_kinds"]:
        return "Every kind of row a struck company shows, an untouched one shows too."
    lines = ["| Verdict | Table | Kind of row | Struck companies | Untouched companies elsewhere | Why |", "| :-- | :-- | :-- | --: | :-- | :-- |"]
    for k in sorted(result["row_kinds"], key=lambda k: k["verdict"] != "leak"):
        elsewhere = ", ".join(f"{n} {recipe}" for recipe, n in k["untouched"].items()) or "none"
        lines.append(f"| {k['verdict'].upper() if k['verdict'] == 'leak' else k['verdict']} | {k['table']} | {k['kind']} | {k['struck']} of {k['of']} | {elsewhere} | {k['why']} |")
    return "\n".join(lines)


def detection_table(cells: Sequence[Mapping]) -> str:
    """How visible each dose is: families each program names by the end of the change, at the budget."""
    names = sorted({n for c in cells for n in c["identified_by_end"]} - _FLOORS)
    lines = ["| Recipe | Problem | Dose | Families | " + " | ".join(names) + " | Ever readable | Loses revenue | Days from readable to it |",
             "| :-- | :-- | :-- | --: | " + "--: | " * len(names) + "--: | --: | --: |"]
    for c in cells:
        shares = " | ".join(f"{c['identified_by_end'][n] / c['families']:.0%}" for n in names)
        lines.append(f"| {c['recipe']} | {c['problem']} | {c['dose']} | {c['families']} | {shares} | {c['readable'] / c['families']:.0%} "
                     f"| {c['customer_consequence'] / c['families']:.0%} | {_said(c['days_readable_to_customer'])} |")
    return "\n".join(lines)
