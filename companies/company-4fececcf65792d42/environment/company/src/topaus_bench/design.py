"""The design matrix: which companies exist, fixed before any is built.

Every draw comes from one key and the cell's own name, so adding a cell moves no other."""
from __future__ import annotations

import hashlib
import hmac
import itertools
import json
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, replace
from itertools import zip_longest
from pathlib import Path

BUILDING, SERVICE = 0, 1        # kinds of work, the engine's codes of a queue


@dataclass(frozen=True)
class Problem:
    """A change that can be planted, and what an investigator is told of it.

    `work` is the kind of work it strikes, in one unit. None: it strikes the company as a whole and no unit is chosen."""

    work: int | None
    told: str


# Every problem the benchmark knows. A release names those it plants, and nobody hears of the others.
PROBLEMS = {
    "delivery-shock": Problem(BUILDING, "from some day, for a while, the building work of one unit fails more often than it did."),
    "service-shock": Problem(SERVICE, "from some day, for a while, the work one unit does for existing customers fails more often than it did."),
    "unit-under-load": Problem(BUILDING, "from some day, for a while, one unit is sent more new projects than before."),
    "sales-stop-closing": Problem(None, "from some day, for a while, the same selling work brings the company fewer new customers than it did, in a market that did not change."),
    "customers-harder-to-keep": Problem(None, "from some day, for a while, more of the company's customers leave at the end of their term than did."),
    "market-turns-cold": Problem(None, "from some day, for a while, the whole market buys less, and this company sells less for that reason."),
    "fewer-projects": Problem(None, "from some day, for a while, the company takes on fewer new projects than it did."),
    "hiring-stalls": Problem(None, "from some day, for a while, the company's open seats take longer to fill than they did."),
    "service-cost-jump": Problem(None, "from some day, for a while, serving the same revenue costs the company more than it did."),
}
# Projects a unit's people start in a year at strength 1, from the engine's recipes.
PROJECTS_PER_PERSON_YEAR = 0.0335
# What a release says about a problem: how its doses are measured ("strength" or "extra_projects"), its
# doses, each a size and a number of days, its families per recipe and dose in each split, the strongest
# plant the engine registers, and the smallest unit it is planted in (people times days; 0 for any).
RULE = {"measure", "doses", "replicates", "max_strength", "least_person_days"}
# It may also name the only `recipes` the problem is planted in, where in others it has nothing to strike. So may one dose, where in other
# kinds companies reach that strength by themselves (`natural.py`).
MAY = {"recipes"}
# What a release of siblings says beside that: its companies per recipe in each split (one number for every recipe, or one
# for each), and for each problem the doses at which a language model may meet it. Each problem is then planted in every company, and `replicates` has no use.
SIBLINGS = {"companies", "shown"}
FAINT = 1.02
SIDES = ("planted", "twin")
HALVES = ("calibration", "evaluation")
# The rehearsal is the sealed run on companies anybody may draw: levels frozen first, every company for evaluation.
SPLITS = ("development", "rehearsal", "sealed")
KEYS = {"development": b"development", "rehearsal": b"rehearsal"}      # the sealed key is secret


@dataclass(frozen=True)
class Plant:
    """One latent change, from a day, for some days: in one unit, or in the whole company (`unit` is None).

    A delivery shock is set by its strength. A load is set by the extra projects it is expected to
    bring, because its strength means nothing without the unit's size (`with_people`)."""

    problem: str
    unit: int | None
    start: int
    duration: int
    strength: float | None = None
    extra_projects: float | None = None

    def __post_init__(self) -> None:
        if self.problem not in PROBLEMS or (self.strength is None and self.extra_projects is None):
            raise ValueError(f"incomplete plant {self}")
        if (self.unit is None) != (PROBLEMS[self.problem].work is None):
            raise ValueError(f"a problem of one unit names it, and one of the whole company names none: {self}")

    def with_people(self, people: int) -> Plant:
        """The same plant with the strength that brings its extra projects to a unit of this size."""
        if self.strength is not None:
            return self
        if people < 1:
            raise ValueError("a unit without people receives no project")
        ordinary = PROJECTS_PER_PERSON_YEAR * people * self.duration / 365
        return replace(self, strength=round(1 + self.extra_projects / ordinary, 6))


@dataclass(frozen=True)
class Family:
    """A planted company and its twin, on one recipe and one draw number.

    In a release of siblings one draw carries every problem in turn: families of one `company` share its draw number, its
    start, its unit and its twin, and differ in what is planted.

    `faint` families also build a third company: the same day and unit with a barely changed failure
    rate. It shows how far any change, however small, moves a company from its twin."""

    id: str
    split: str
    recipe: str
    units: int
    draw: int
    plant: Plant
    dose: str
    faint: bool
    half: str       # "calibration": levels and doses are chosen on it. "evaluation": tables are read on it
    shown: str      # the one side a language model or an outside entrant may see; "neither" when it sees a sibling
    numbers: dict[str, int]      # for each side, what draws the numbers its episode shows (`numbers.py`)
    company: str    # what its siblings share; its own id when it has none

    def faint_plant(self) -> Plant:
        """The plant's own kind of failure, barely changed; a load has none and borrows the delivery shock."""
        problem = self.plant.problem if self.plant.extra_projects is None else "delivery-shock"
        return Plant(problem, self.plant.unit, self.plant.start, self.plant.duration, strength=FAINT)


@dataclass(frozen=True)
class Release:
    """A frozen release configuration, `releases/*.json`."""

    name: str
    status: str                                 # "calibrated" or "design ranges, not calibrated"
    horizon: int
    visits: tuple[int, ...]                     # the days on which somebody may look; in a file, {"first", "last", "every"}
    recipes: dict[str, int | None]              # recipe name to number of units; None where each company has its own
    problems: dict[str, dict]                   # see `RULE`
    first_start: int
    last_start: int
    faint_every: int
    false_alarm_budget: float
    resamples: int
    siblings: dict | None = None                # see `SIBLINGS`
    # The digest of the calibrated population each recipe is drawn from; None for the engine's published recipes.
    populations: dict[str, str] | None = None
    # The program a language model must beat: the one most often in time on the calibration half of the development companies.
    rival: str | None = None

    def __post_init__(self) -> None:
        if list(self.visits) != sorted(set(self.visits)) or not 0 < self.visits[0] <= self.visits[-1] <= self.horizon:
            raise ValueError("visits must increase inside the horizon")
        if not self.problems or not set(self.problems) <= set(PROBLEMS):
            raise ValueError("unknown problem")
        if set(self.populations or self.recipes) != set(self.recipes) or any((units is None) != (self.populations is not None) for units in self.recipes.values()):
            raise ValueError("either every recipe has its number of units, or every one a population whose companies have their own")
        if self.siblings is not None and (self.siblings.keys() != SIBLINGS or self.siblings["shown"].keys() != self.problems.keys()):
            raise ValueError(f"siblings have {sorted(SIBLINGS)}, and every problem is shown at some dose")
        needed = RULE if self.siblings is None else RULE - {"replicates"}
        for name, p in self.problems.items():
            if not needed <= p.keys() <= needed | MAY:
                raise ValueError(f"{name}: a problem's rule has {sorted(needed)}, and may have {sorted(MAY)}")
            if self.siblings and not (self.siblings["shown"][name] and set(self.siblings["shown"][name]) <= p["doses"].keys()):
                raise ValueError(f"{name}: shown at a dose it does not have")
            if any(not set(of.get("recipes", ())) <= set(self.recipes) or of.get("recipes") == [] for of in (p, *p["doses"].values())):
                raise ValueError(f"{name}: planted in a recipe the release does not have")
            if self.siblings and any(name in self.possible(r) and not self.shown(name, r) for r in self.recipes):
                raise ValueError(f"{name}: planted in a kind of company where no language model may meet it")
            if p["measure"] not in ("strength", "extra_projects") or any(
                    d.keys() - {"recipes"} != {"size", "days"} or self.last_start + d["days"] > self.horizon for d in p["doses"].values()):
                raise ValueError(f"{name}: unknown measure, or a dose that is malformed or can outlast the record")
        if not 0 <= self.first_start <= self.last_start:
            raise ValueError("invalid span of start days")
        if self.faint_every < 1 or not 0 < self.false_alarm_budget < 1:
            raise ValueError("invalid faint step or false-alarm budget")

    @classmethod
    def read(cls, path: Path) -> Release:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.of(data)

    @classmethod
    def of(cls, data: Mapping) -> Release:
        """From a file's content, where the days of the watch may be written as a span."""
        days = data["visits"]
        if isinstance(days, dict):
            days = range(days["first"], days["last"] + 1, days["every"])
        return cls(**{**data, "visits": tuple(days)})

    def possible(self, recipe: str) -> tuple[str, ...]:
        """The problems planted in this kind of company. Its investigators hear of these and no other."""
        return possible(self.problems, recipe)

    def doses(self, problem: str, recipe: str) -> dict[str, dict]:
        """The doses at which a problem is planted in this kind of company."""
        return doses(self.problems[problem], recipe)

    def shown(self, problem: str, recipe: str) -> list[str]:
        """Those at which a language model may meet it there."""
        return [d for d in self.siblings["shown"][problem] if d in self.doses(problem, recipe)]

    def shares(self, split: str, recipe: str) -> dict[str, float]:
        """Of the changes an investigator may meet in this kind of company, the share that is each problem."""
        if self.siblings is not None:
            return dict.fromkeys(self.possible(recipe), 1 / len(self.possible(recipe)))
        planned = {name: len(self.doses(name, recipe)) * self.problems[name]["replicates"].get(split, 0) for name in self.possible(recipe)}
        return {name: count / sum(planned.values()) for name, count in planned.items()}

    def outside(self, plant: Plant, people: int) -> str | None:
        """Why the rule plants nothing here: the unit is too small for the dose. Fixed before any planted run."""
        rule, days = self.problems[plant.problem], people * plant.duration
        if days < rule["least_person_days"]:
            return f"{people} people for {plant.duration} days are fewer than {rule['least_person_days']} person-days"
        if (strength := plant.with_people(people).strength) > rule["max_strength"]:
            return f"the dose needs strength {strength:g}, above {rule['max_strength']:g}"
        return None

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.plain(), sort_keys=True).encode()).hexdigest()

    def plain(self) -> dict:
        """What is written of it. A release without siblings does not mention them."""
        steps = {b - a for a, b in zip(self.visits, self.visits[1:], strict=False)}
        days = {"first": self.visits[0], "last": self.visits[-1], "every": steps.pop()} if len(steps) == 1 else list(self.visits)
        return {k: v for k, v in {**asdict(self), "visits": days}.items() if v is not None}


def possible(problems: Mapping[str, Mapping], recipe: str) -> tuple[str, ...]:
    """The problems a release plants in this kind of company, in order."""
    return tuple(sorted(name for name, rule in problems.items() if doses(rule, recipe)))


def doses(rule: Mapping, recipe: str) -> dict[str, dict]:
    """The doses of a problem's rule that are planted in this kind of company."""
    return {name: d for name, d in rule["doses"].items() if recipe in rule.get("recipes", (recipe,)) and recipe in d.get("recipes", (recipe,))}


def draw(key: bytes, name: str, purpose: str) -> int:
    """A 64-bit number that depends on the key, the name and what it is for."""
    return int.from_bytes(hmac.new(key, f"{purpose}\0{name}".encode(), hashlib.sha256).digest()[:8], "big")


Units = Callable[[str, int], int]        # the number of units of a company, by its recipe and draw number


def _units(release: Release, recipe: str, number: int, units: Units | None) -> int:
    if (fixed := release.recipes[recipe]) is not None:
        return fixed
    if units is None:
        raise ValueError(f"{recipe}: the companies of a population each have their own number of units")
    return units(recipe, number)


def _halved(split: str, i: int) -> tuple[str, int]:
    """Development companies alternate between the halves: the half of one, and its place there."""
    return (HALVES[i % 2], i // 2) if split == "development" else (HALVES[1], i)


def _siblings(release: Release, split: str, key: bytes, units: Units | None) -> Iterator[Family]:
    """Every company of a release of siblings, with each problem in turn.

    Doses go round from company to company. One sibling is shown: neighbours show the company without a change and a
    changed one, in an order the key draws, and the problems and their shown doses go round in turn."""
    count = 0
    for recipe in sorted(release.recipes):
        problems = release.possible(recipe)
        if not problems:
            continue
        asked = release.siblings["companies"].get(split, 0)
        for i in range(asked[recipe] if isinstance(asked, dict) else asked):
            cell, name = f"{split}/{recipe}", f"{split}/{recipe}/{i}"
            half, place = _halved(split, i)
            pair = place // 2
            side = SIDES[(draw(key, f"{cell}/{half}/{pair}", "side") + place) % 2]
            met = problems[pair % len(problems)]
            company = f"{draw(key, name, 'id'):016x}"
            start = release.first_start + draw(key, name, "start") % (release.last_start - release.first_start + 1)
            number = draw(key, name, "company")
            size = _units(release, recipe, number, units)
            for at, problem in enumerate(problems):
                rule = release.problems[problem]
                shown = side == "planted" and problem == met
                planted = release.doses(problem, recipe)
                met_at = release.shown(problem, recipe) if shown else list(planted)
                dose = met_at[(pair // len(problems) if shown else place + at) % len(met_at)]
                amount = planted[dose]
                yield Family(
                    id=f"{draw(key, f'{name}/{problem}', 'id'):016x}",
                    split=split,
                    recipe=recipe,
                    units=size,
                    draw=number,
                    plant=Plant(problem, None if PROBLEMS[problem].work is None else draw(key, name, "unit") % size,
                                start, amount["days"], **{rule["measure"]: amount["size"]}),
                    dose=dose,
                    faint=count % release.faint_every == 0,
                    half=half,
                    shown="twin" if side == "twin" else side if shown else "neither",
                    numbers={"planted": draw(key, f"{name}/{problem}", "numbers/planted"), "twin": draw(key, name, "numbers/twin")},
                    company=company,
                )
                count += 1


def companies(all_: Iterable[Family]) -> list[list[Family]]:
    """The families of each company together, in the order given."""
    out: dict[str, list[Family]] = {}
    for family in all_:
        out.setdefault(family.company, []).append(family)
    return list(out.values())


def in_turn(all_: Iterable[Family]) -> list[list[Family]]:
    """The companies, the first of each recipe, then the second of each, and so on.

    Siblings of a recipe already show the unchanged company and each problem in turn, so wherever a run stops, what is
    done is spread alike over kinds, problems, and struck and quiet companies."""
    of: dict[str, list[list[Family]]] = {}
    for siblings in companies(all_):
        of.setdefault(siblings[0].recipe, []).append(siblings)
    return [siblings for row in zip_longest(*of.values()) for siblings in row if siblings]


def families(release: Release, split: str, key: bytes, units: Units | None = None) -> Iterator[Family]:
    """Every family of a split, in a fixed order. The key is public for development, secret when sealed.

    `units` tells the size of a company drawn from a population."""
    if release.siblings is not None:
        yield from _siblings(release, split, key, units)
        return
    count = 0
    for recipe, problem in ((r, p) for r in sorted(release.recipes) for p in release.possible(r)):
        rule = release.problems[problem]
        whole = PROBLEMS[problem].work is None
        for replicate, (dose, amount) in itertools.product(range(rule["replicates"].get(split, 0)), release.doses(problem, recipe).items()):
            cell = f"{split}/{recipe}/{problem}/{dose}"
            name = f"{cell}/{replicate}"
            # Within a half, neighbours show opposite sides.
            half, place = _halved(split, replicate)
            coin = draw(key, f"{cell}/{half}/{place // 2}", "side")
            span = release.last_start - release.first_start + 1
            number = draw(key, name, "company")
            size = _units(release, recipe, number, units)
            yield Family(
                id=f"{draw(key, name, 'id'):016x}",
                split=split,
                recipe=recipe,
                units=size,
                draw=number,
                plant=Plant(problem, None if whole else draw(key, name, "unit") % size,
                            release.first_start + draw(key, name, "start") % span, amount["days"],
                            **{rule["measure"]: amount["size"]}),
                dose=dose,
                faint=count % release.faint_every == 0,
                half=half,
                shown=SIDES[(coin + place) % 2],
                numbers={side: draw(key, name, f"numbers/{side}") for side in SIDES},
                company=f"{draw(key, name, 'id'):016x}",
            )
            count += 1


def episode_id(key: bytes, family: Family, side: str) -> str:
    """A name that says nothing about the family or the side. Siblings share the episode of the company without a change."""
    return f"company-{draw(key, f'{family.company if side == "twin" else family.id}/{side}', 'episode'):016x}"
