"""Builds the families of a split, sends investigators through them and writes what happened.

One directory per release and split:

    release.json, engine.json             what is run, and with which engine; a run keeps to one of each
    manifest.json                         written when every family is done
    programs/<program>/<id>.npz           what a program says of a company on every day of the watch
    episodes/<investigator>/<id>.json     what a language model saw and did; never says which company it was
    truth/key.json                        which family and side each episode was
    truth/families/<family>.json          the plant, the twin, the outcomes: what was really happening
    truth/reference/<family>.<side>.npz   what the reference reader says, who is told the plant
    truth/features/<id>.npy               what the trained readers see of a company, day by day
    truth/unbuilt/<family>.json           a plant the engine refused, a unit too small for its dose, or a company it cannot read back

Everything outside `truth/` may be shown while a split is sealed. No company is stored: a recipe and
a draw number rebuild it."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
import pyarrow as pa

from topaus_bench import investigators
from topaus_bench.design import SIDES, Family, Plant, Release, companies, episode_id, in_turn
from topaus_bench.env import Episode
from topaus_bench.natural import stands_apart, swings
from topaus_bench.numbers import Numbers
from topaus_bench.reader import features
from topaus_bench.record import Record, apart, patterns, standing
from topaus_bench.signals import Owners, Watch, opening_teams, outcomes
from topaus_bench.source import CompanySource, PlantRefused, Truth, Unreadable
from topaus_bench.times import Distance

# Takes an episode to its end, told which problems can occur and how common each is. Returns what the investigator said
# and spent.
Drive = Callable[[Episode, Mapping[str, float]], dict | None]


def write_json(path: Path, value: object) -> None:
    """Write whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".partial-")
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)
        out.write("\n")
    os.replace(name, path)


def _finite(values: Iterable[float]) -> list[float | None]:
    return [None if v != v or v in (float("inf"), float("-inf")) else float(v) for v in values]


class Outside(ValueError):
    """The release's own rule plants nothing in a unit this small."""


# Why a family of the design is not built, in the words of the tables.
UNBUILT = {PlantRefused: "refused", Outside: "outside", Unreadable: "unreadable"}


@dataclass
class Built:
    """A family's companies, held only while its episodes run."""

    family: Family
    plant: Plant
    truth: Truth
    source: CompanySource
    horizon: int
    release: Release
    # What was built of each side. Siblings hold one twin between them.
    _kept: dict[str, dict] = field(default_factory=lambda: {side: {} for side in SIDES})

    @classmethod
    def open(cls, source: CompanySource, family: Family, release: Release, twin: dict | None = None) -> Built:
        """Fix the plant's strength, then build to the horizon, where every refusal shows. `twin` is what a sibling has
        already built of the company without a change."""
        plant, horizon = family.plant, release.horizon
        if plant.strength is None:
            unit = source.truth(family.recipe, family.draw, horizon, replace(plant, strength=1.0, extra_projects=None))
            if why := release.outside(plant, unit.unit_people):
                raise Outside(why)
            plant = plant.with_people(unit.unit_people)
        plant = replace(plant, extra_projects=None)
        built = cls(family, plant, source.truth(family.recipe, family.draw, horizon, plant), source, horizon, release)
        if twin is not None:
            built._kept["twin"] = twin
        return built

    def side(self, side: str, days: int) -> str:
        """Before its first changed day a planted company is its twin; `Distance.between` checks it."""
        return "twin" if self.truth.identical or days <= self.plant.start else side

    def full(self, side: str) -> Record:
        """One side's record to the last day, as the engine built it."""
        side = self.side(side, self.horizon)
        kept = self._kept[side]
        if "full" not in kept:
            kept["full"] = self.source.record(self.family.recipe, self.family.draw, self.horizon, self.plant, side)
        return kept["full"]

    def _lists(self, side: str, close: int) -> dict[str, pa.Table]:
        kept = self._kept[side]
        if ("lists", close) not in kept:
            kept["lists", close] = self.source.lists(self.family.recipe, self.family.draw, self.horizon, self.plant, side, close)
        return kept["lists", close]

    def record(self, side: str, days: int) -> Record:
        """One side's record as it stood after some days."""
        side = self.side(side, days)
        return standing(self.full(side), days, self._lists(side, days - 1))

    def prove(self) -> None:
        """On one day of this family, which its own name draws, what stood must be what the engine builds to that day."""
        days = self.release.visits[int(self.family.id, 16) % len(self.release.visits)]
        side = self.side("planted", days)
        built = self.source.record(self.family.recipe, self.family.draw, days, self.plant, side)
        if wrong := apart(built, self.record(side, days)):
            raise ValueError(f"family {self.family.id}: what stood after {days} days is not what the engine builds to that day: {wrong}")

    def homes(self, side: str) -> dict[int, int | None]:
        """Each project's team, from the people list of the day it opened."""
        full = self.full(side)
        out = {}
        for project, day in Owners(full, {}).opened.items():
            if day < self.horizon:
                roster = self._lists(self.side(side, day + 1), day)["roster"]
                out[project] = opening_teams(full, project, dict(zip(roster["person"].to_pylist(), roster["team"].to_pylist(), strict=True)))
        return out

    def watch(self, side: str) -> Watch:
        """Every day of one side, for the programs."""
        kept = self._kept[self.side(side, self.horizon)]
        if "watch" not in kept:
            kept["watch"] = Watch(self.full(side), self.release.visits, self.homes(side))
        return kept["watch"]

    def numbers(self, side: str) -> Numbers:
        """The numbers this side's episode shows, fixed on the first day."""
        kept = self._kept[side]
        if "numbers" not in kept:
            kept["numbers"] = Numbers.draw(self.record(side, self.release.visits[0]), self.family.numbers[side])
        return kept["numbers"]

    def shown(self, side: str, days: int) -> Record:
        """The record of a day, as the episode shows it."""
        return self.numbers(side).relabel(self.record(side, days))

    def faint(self) -> Distance:
        """How far the barely changed company is from the same twin."""
        plant = self.family.faint_plant()
        made = self.source.record(self.family.recipe, self.family.draw, self.horizon, plant, "planted")
        return Distance.between(made, self.full("twin"), plant.start, self.teams())

    def measures(self) -> dict:
        """Everything the score and a replay need, without the records."""
        planted, twin = (self.full(side) for side in SIDES)
        whole = self.plant.unit is None
        everyone = int(twin.column("headcount", "present")[self.plant.start]) if whole else self.truth.company_people
        distance = Distance.between(planted, twin, self.plant.start, self.teams())
        return {
            "family": asdict(self.family),
            "plant": asdict(self.plant),
            "truth": self.truth.raw,
            "anchor": self.source.anchor(self.family.recipe, self.family.draw),
            "teams": [asdict(s) for s in self.truth.teams],
            "struck": [] if whole else [asdict(s) for s in self.truth.teams if s.team in self.watch("planted").owners.doing(self.plant.problem)],
            "identical": self.truth.identical,
            "numbers": {side: {k: list(v) for k, v in self.numbers(side).shown.items()} for side in SIDES},
            "natural_event": self.truth.natural_event,
            "events": {side: list(rows) for side, rows in self.truth.events.items()},
            # What the company did by itself that looks like a problem: read from the one without a change, which the planted one is until its start.
            "natural": swings(self.full("twin"), homes=self.homes("twin")),
            # What a problem of the whole company strikes is all of it.
            "people": {"unit": everyone if whole else self.truth.unit_people, "company": everyone},
            "distance": distance_json(distance),
            "faint": distance_json(self.faint()) if self.family.faint else None,
            "outcomes": {side: {k: _finite(v) for k, v in outcomes(r, self.teams()).items()} for side, r in zip(SIDES, (planted, twin), strict=True)},
            "patterns": {side: patterns(r) for side, r in zip(SIDES, (planted, twin), strict=True)},
        }

    def teams(self) -> list[int] | None:
        """Every team the struck unit ever held; None when the whole company is struck."""
        return None if self.plant.unit is None else sorted({s.team for s in self.truth.teams})


def distance_json(d: Distance) -> dict:
    return {"start": d.start, "rows": d.rows, "gaps": {k: _finite(v) for k, v in d.gaps.items()}, "shortfall": d.shortfall}


def read_distance(value: Mapping) -> Distance:
    """A stored distance; an empty gap is one with nothing left to compare to."""
    gaps = {k: tuple(float("inf") if x is None else x for x in v) for k, v in value["gaps"].items()}
    return Distance(value["start"], tuple(value["rows"]), gaps, tuple(value["shortfall"]))


AT_ONCE = 2


class Spent(RuntimeError):
    """What an investigator may use of its subscription is used. Nothing of this episode is kept, and nobody else is sent."""


class Breach(RuntimeError):
    """A tool that is none of the episode's ran. The model is stopped, and this company is not met again."""


AGAIN = 1        # how often a company is met again after the harness lost its episode


@dataclass(frozen=True)
class Plan:
    """What to do with every family. Without programs a run only measures what the plants moved."""

    release: Release
    split: str
    key: bytes
    programs: bool
    models: Mapping[str, Drive]
    out: Path
    # How many families are built and read by programs at a time. Episodes of language models mostly wait, so more of them may run.
    building: threading.Semaphore = field(default_factory=lambda: threading.Semaphore(AT_ONCE), compare=False)

    def readings(self, family: Family) -> dict[tuple[str, str], Path]:
        """The file of every program that reads the record, on each side. Siblings share those of their twin."""
        names = {side: episode_id(self.key, family, side) for side in SIDES}
        return {} if not self.programs else {(name, side): self.out / "programs" / name / f"{episode}.npz" for name in investigators.READING for side, episode in names.items()}

    def seen(self, family: Family) -> dict[str, Path]:
        """What the trained readers see of each side."""
        return {} if not self.programs else {side: self.out / "truth" / "features" / f"{episode_id(self.key, family, side)}.npy" for side in SIDES}

    def told(self, family: Family) -> dict[str, Path]:
        """What the reference reader says of each side. Told the plant, it stays with the truth."""
        return {} if not self.programs else {side: self.out / "truth" / "reference" / f"{family.id}.{side}.npz" for side in SIDES}

    def pointless(self, family: Family, measured: Mapping) -> bool:
        """Whether no language model is sent there: the plant did nothing, or the company did as much by itself."""
        return measured["identical"] and family.shown == "planted" or bool(stands_apart(measured["natural"], self.release, family.recipe))

    def episodes(self, family: Family, pointless: bool) -> Iterator[tuple[str, Drive, Path]]:
        """Name, investigator and file of every episode of a language model with this family.

        It sees the one side the family shows, because two companies that are equal to the byte until the change give it away;
        none where the plant did nothing or the company did as much by itself, nor on the half that levels are chosen on, where no table is read."""
        if self._sends(family) and not pointless:
            name = episode_id(self.key, family, family.shown)
            for investigator, drive in self.models.items():
                yield name, drive, self.out / "episodes" / investigator / f"{name}.json"

    @staticmethod
    def _sends(family: Family) -> bool:
        return family.shown in SIDES and family.half == "evaluation"

    def meets(self, siblings: Sequence[Family]) -> bool:
        """Whether language models are sent to this company, once it has been built and measured."""
        there = [f for f in siblings if self._sends(f) and self.measured(f).exists()]
        return any(not self.pointless(f, json.loads(self.measured(f).read_text(encoding="utf-8"))) for f in there)

    def lost(self, path: Path) -> list[dict]:
        """The episodes an investigator had with one company that ended by no fault of its model, once it had begun to work. `path` is
        where the one that is kept belongs."""
        kept = self.out / "lost" / path.parent.name / path.name
        return json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else []

    def given_up(self, path: Path) -> bool:
        lost = self.lost(path)
        return len(lost) > AGAIN or any(one["breach"] for one in lost)

    def meet(self, built: Built, drive: Drive, path: Path) -> None:
        """One episode. One that is lost is written down, and the next that is kept says so."""
        begun: list = []
        try:
            kept = play(built, built.family.shown, path.stem, drive, self.release.shares(self.split, built.family.recipe), begun)
        except Exception as error:
            # Before the first thing a model does nothing is lost: a sign-in, a network or a check that failed.
            if begun and not isinstance(error, Spent) or isinstance(error, Breach):
                write_json(self.out / "lost" / path.parent.name / path.name, [*self.lost(path), {
                    "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "error": f"{type(error).__name__}: {error}"[:500], "breach": isinstance(error, Breach)}])
            raise
        write_json(path, kept | ({"lost_before": lost} if (lost := self.lost(path)) else {}))

    def measured(self, family: Family) -> Path:
        return self.out / "truth" / "families" / f"{family.id}.json"

    def unbuilt(self, family: Family) -> Path:
        return self.out / "truth" / "unbuilt" / f"{family.id}.json"

    def _programs_done(self, family: Family) -> bool:
        return self.measured(family).exists() and all(p.exists() for files in (self.readings(family), self.seen(family), self.told(family)) for p in files.values())

    def done(self, family: Family) -> bool:
        """Whether an earlier run of this plan finished the family."""
        if self.unbuilt(family).exists():
            return True
        if not self._programs_done(family):
            return False
        pointless = self.pointless(family, json.loads(self.measured(family).read_text(encoding="utf-8")))
        return all(path.exists() or self.given_up(path) for *_, path in self.episodes(family, pointless))

    def run(self, source: CompanySource, family: Family, twin: dict | None = None) -> None:
        """Build one family, measure it, let every program read both its companies and send the models through one."""
        try:
            with self.building:
                built = Built.open(source, family, self.release, twin)
                if not self._programs_done(family):
                    built.prove()
                    measures = built.measures()
                    self._read(built)
                    write_json(self.measured(family), measures)
        except tuple(UNBUILT) as error:
            write_json(self.unbuilt(family), {"family": asdict(family), "why": UNBUILT[type(error)], "reason": str(error)})
            return
        for _, drive, path in self.episodes(family, self.pointless(family, json.loads(self.measured(family).read_text(encoding="utf-8")))):
            if not path.exists() and not self.given_up(path):
                if (self.out / "STOP").exists():
                    return
                self.meet(built, drive, path)

    def _read(self, built: Built) -> None:
        """What every program says of both companies, on every day."""
        family = built.family
        problems, everything = self.release.possible(family.recipe), sorted(self.release.problems)
        for (name, side), path in self.readings(family).items():
            if not path.exists():
                investigators.READING[name](built.watch(side), problems).keep(path)
        for side, path in self.seen(family).items():
            if not path.exists():
                write_array(path, features(built.watch(side), everything))
        planted = investigators.Planted(built.plant.problem, built.truth.teams)
        for side, path in self.told(family).items():
            investigators.reference(built.watch(side), planted).keep(path)


def write_array(path: Path, values: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".partial.npy")
    np.save(part, values.astype(np.float32))
    part.replace(path)


def run_split(source: CompanySource, plan: Plan, families: Sequence[Family], note: Mapping[str, object],
              workers: int = 1, until: float = float("inf")) -> bool:
    """Run every family not yet done, and stop starting new ones at `until`. Once a file named STOP lies in the run's
    folder no episode starts, and those that run go on to their end. Whether all are done."""
    for name, value in (("release.json", plan.release.plain()), ("engine.json", dict(note))):
        before, value = plan.out / name, json.loads(json.dumps(value))
        if before.exists() and json.loads(before.read_text(encoding="utf-8")) != value:
            raise ValueError(f"{plan.out} holds a run of another configuration or engine: see {name}")
        write_json(before, value)

    spent, failed = threading.Event(), []

    def one(siblings: Sequence[Family]) -> bool:
        twin: dict = {}
        for family in siblings:
            if plan.done(family):
                continue
            if time.monotonic() >= until or spent.is_set() or (plan.out / "STOP").exists():
                return False
            try:
                plan.run(source, family, twin)
            except (Spent, Breach) as used:
                spent.set()
                print(f"Stopped: {used}", file=sys.stderr, flush=True)
                return False
            except Exception as error:      # the other companies go on, and the run says so when it has written down what there is
                failed.append(error)
                return False
            if not plan.done(family):           # told to stop between two of its episodes
                return False
        return True

    with ThreadPool(workers) as pool:
        finished = all(pool.map(one, in_turn(families) if plan.release.siblings else companies(families), chunksize=1))
    # What there is can always be scored; a run that stopped says so. Several commands may share a run, each with its own models and families.
    built = [f for f in families if plan.measured(f).exists()]
    known, before = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {} for p in (plan.out / "truth" / "key.json", plan.out / "manifest.json"))
    write_json(plan.out / "truth" / "key.json", known | {
        episode_id(plan.key, f, side): {"family": f.id, "side": side} for f in built for side in SIDES})
    mine, asked = set(plan.models) or {"programs"}, max(len(families), before.get("families", 0))
    # A model that stopped is named until it has met as many companies as it was sent to.
    waits = {name: before.get("sent_to", {}).get(name, asked) for name in before.get("stopped", ())}
    waits = {n: size for n, size in waits.items() if not (finished and n in mine and len(families) >= size)}
    waits |= {} if finished else {n: max(len(families), waits.get(n, 0)) for n in mine}
    lost = {d.name: sorted(p.stem for p in d.glob("*.json") if plan.given_up(p)) for d in (plan.out / "lost").glob("*")}
    write_json(plan.out / "manifest.json", {
        **({"lost": found} if (found := {n: names for n, names in sorted(lost.items()) if names}) else {}),
        "release": plan.release.digest(), "families": asked, "built": len(list((plan.out / "truth" / "families").glob("*.json"))),
        **({"unfinished": True, "stopped": sorted(waits), "sent_to": waits} if waits else {}),
        "programs": list(investigators.PROGRAMS) if plan.programs else before.get("programs", []),
        "models": sorted(set(before.get("models", ())) | set(plan.models)), **note})
    if failed:
        raise failed[0]
    return finished


def play(built: Built, side: str, name: str, drive: Drive, shares: Mapping[str, float], begun: list | None = None) -> dict:
    """One episode, as everything that was shown and done. `begun` gets what its investigator did, even if the episode is lost."""
    events: list[dict] = []

    def hear(event: dict) -> None:
        events.append(event)
        if begun is not None and event["action"]["type"] != "arrive":
            begun.append(event["action"]["type"])
    episode = Episode(name, built.release.visits, lambda days: built.shown(side, days), tuple(shares), listen=hear)
    session = drive(episode, shares)
    return {"id": name, "events": events, "reports": [asdict(r) for r in episode.reports], "session": session}
