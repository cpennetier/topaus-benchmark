"""Where companies come from. The only module that knows the engine's routes."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Protocol

import pyarrow as pa
from pyarrow import ipc

from topaus_bench import observables
from topaus_bench.design import Plant
from topaus_bench.record import Record
from topaus_bench.scoring import Stay

if TYPE_CHECKING:
    from topaus_bench.populations import Populations


class PlantRefused(RuntimeError):
    """The engine will not plant this on this company. Reported, never redrawn."""


class Unreadable(RuntimeError):
    """The engine built a company and cannot say who is in it at its last close. Seen in some companies that closed.
    Reported, never redrawn."""


# What the engine answers when a command cannot be taken, or when the company cannot go on with it.
REFUSED_DECISION = ("commandRefused", "refused", "plantRefused")


class DecisionRefused(RuntimeError):
    """The engine will not take these management commands on this company. Reported, never counted."""


@dataclass(frozen=True)
class Truth:
    """What the engine says it planted and what happened on both sides. Never shown to an investigator.

    A problem of the whole company has no unit: no teams, and no count of people."""

    plant: Plant
    state: str
    teams: tuple[Stay, ...]
    unit_people: int | None
    company_people: int | None
    identical: bool
    events: Mapping[str, tuple[dict, ...]]
    engine: str
    raw: dict

    @property
    def natural_event(self) -> bool:
        """The twin itself went through a cut, a raise or a closure."""
        return bool(self.events["twin"])


class CompanySource(Protocol):
    """Builds a family's two companies to any day."""

    def record(self, recipe: str | dict, draw: int, days: int, plant: Plant | None, side: str) -> Record:
        """The permitted record of one side after `days` days."""

    def lists(self, recipe: str | dict, draw: int, days: int, plant: Plant | None, side: str, close: int) -> dict[str, pa.Table]:
        """The people, teams and customers at an earlier close of the company built to `days`."""

    def truth(self, recipe: str | dict, draw: int, days: int, plant: Plant) -> Truth:
        """What was planted, for the scorer only."""

    def decided(self, recipe: str | dict, draw: int, days: int, script: list[dict]) -> Record:
        """The company without a plant, with management commands added to its own."""

    def anchor(self, recipe: str | dict, draw: int) -> int | None:
        """The complete setting a company of a population is drawn around; None for a published recipe."""


class EngineError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code = status, code


class Engine:
    """A private `topaus-api` on a free port, with its own store, stopped on exit."""

    _LISTENING = re.compile(r"topaus-api listening on (http://127\.0\.0\.1:\d+)")

    def __init__(self, binary: Path, store_bytes: int = 1 << 30, builds: int = 1,
                 stores: Path = Path("/tmp"), checkout: Path | None = None) -> None:
        """`stores` holds the engine's own folder, deleted on exit; not under a cache folder or a source
        checkout, which the engine refuses. With a `checkout` the engine proves it was built from it."""
        self._binary, self._store_bytes, self._builds = binary, store_bytes, builds
        self._stores, self._checkout = stores, checkout
        self.base = ""
        self.commit = ""

    def __enter__(self) -> Engine:
        self._directory = tempfile.TemporaryDirectory(prefix="topaus-bench-", dir=self._stores)
        root = Path(self._directory.name).resolve()
        (root / "store").mkdir(mode=0o700)
        (root / "catalogue").mkdir(mode=0o700)
        log = root / "engine.log"
        with log.open("w") as out:
            self._process = subprocess.Popen(
                [self._binary, "--port", "0", "--model3-store-dir", root / "store", "--model3-store-bytes",
                 str(self._store_bytes), "--catalogue-dir", root / "catalogue", "--case-registry",
                 "--max-concurrent-generations", str(self._builds),
                 *(("--verify-checkout", self._checkout) if self._checkout else ())],
                stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            )
        end = time.monotonic() + 30
        while not (found := self._LISTENING.search(log.read_text())):
            if self._process.poll() is not None or time.monotonic() > end:
                said = log.read_text()[-2000:]
                self.__exit__(None, None, None)
                raise RuntimeError(f"the engine did not start: {said}")
            time.sleep(0.05)
        self.base = found[1]
        health = self.json("GET", "/health")
        self.commit = health["commit"] + ("" if health.get("tree") == "clean" else "-dirty")
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self._process.terminate()
        try:
            self._process.wait(10)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._directory.cleanup()

    def digest(self) -> str:
        """The SHA-256 of the binary that runs."""
        with self._binary.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()

    def bytes(self, method: str, path: str, body: object = None) -> bytes:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data, {"content-type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(request, timeout=600) as reply:
                return reply.read()
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            try:
                detail = json.loads(text)
                detail = detail.get("error", detail)
            except json.JSONDecodeError:
                detail = {"message": text}
            raise EngineError(error.code, str(detail.get("code", "")), str(detail.get("message", detail))) from None

    def json(self, method: str, path: str, body: object = None) -> dict:
        return json.loads(self.bytes(method, path, body))


def binary() -> Path:
    """The engine binary named by TOPAUS_API."""
    path = os.environ.get("TOPAUS_API")
    if not path or not Path(path).is_file():
        raise RuntimeError("Set TOPAUS_API to a topaus-api binary.")
    return Path(path)


def _table(rows: list[dict], columns: Mapping[str, pa.DataType]) -> pa.Table:
    return pa.table({name: pa.array([r.get(name) for r in rows], kind) for name, kind in columns.items()})


def snapshot(frame: dict) -> dict[str, pa.Table]:
    """The engine's public state at a close, as the lists an HR or customer system would show."""
    number = pa.int64()
    teams = [{**t, "team": t["id"], "size": len(t["members"])} for t in frame["teams"]]
    people = [{**p, "person": p["id"]} for p in frame["people"]]
    customers = [{**c, "customer": c["id"]} for c in frame["customers"]]
    return {
        "roster.json": _table(people, dict.fromkeys(("person", "team", "function", "band", "arrival"), number)),
        "teams.json": _table(teams, dict.fromkeys(("team", "kind", "status", "lead", "size"), number)),
        "customers.json": _table(customers, dict.fromkeys(("customer", "team"), number)),
    }


class EngineFamilies:
    """The operator routes, `/model3/families`: a planted company and its twin, built to any day.

    With `drawn`, a recipe's name is a population's, and each company has the settings its draw number gives it."""

    def __init__(self, engine: Engine, drawn: Populations | None = None) -> None:
        self._engine, self.drawn = engine, drawn

    def anchor(self, recipe: str | dict, draw: int) -> int | None:
        return self.drawn.company(recipe, draw).anchor if self.drawn else None

    def record(self, recipe: str | dict, draw: int, days: int, plant: Plant | None, side: str) -> Record:
        return self._kept(lambda: self._record(recipe, draw, days, plant, side))

    def lists(self, recipe: str | dict, draw: int, days: int, plant: Plant | None, side: str, close: int) -> dict[str, pa.Table]:
        def read() -> dict[str, pa.Table]:
            family = self._open(recipe, draw, days, plant)
            served = self._lists(f"/model3/families/{family['familyId']}/{side if family[side] is not None else 'twin'}", close)
            return dict(Record.of_served(close + 1, served).tables)
        return self._kept(read)

    def truth(self, recipe: str | dict, draw: int, days: int, plant: Plant) -> Truth:
        return self._kept(lambda: self._truth(recipe, draw, days, plant))

    def decided(self, recipe: str | dict, draw: int, days: int, script: list[dict]) -> Record:
        return self._kept(lambda: self._decided(recipe, draw, days, script))

    @staticmethod
    def _kept[T](read: Callable[[], T]) -> T:
        """Read again when the engine's store dropped the family in between; its request rebuilds it."""
        for _ in range(3):
            try:
                return read()
            except EngineError as error:
                if error.code != "familyEvicted":
                    raise
        return read()

    def _record(self, recipe: str | dict, draw: int, days: int, plant: Plant | None, side: str) -> Record:
        family = self._open(recipe, draw, days, plant)
        # Before the start the engine builds one company, which is both sides.
        side = side if family[side] is not None else "twin"
        return self._read(family["familyId"], side, family[side]["manifest"], days)

    def _decided(self, recipe: str | dict, draw: int, days: int, script: list[dict]) -> Record:
        family = self._open(recipe, draw, days, None)["familyId"]
        try:
            branch = self._engine.json("POST", f"/model3/families/{family}/twin/whatif", {"script": script})
        except EngineError as error:
            if error.code in REFUSED_DECISION:
                raise DecisionRefused(str(error)) from error
            raise
        return self._read(family, branch["companyId"], branch["manifest"], days)

    def _read(self, family: str, company: str, manifest: dict, days: int) -> Record:
        """What a company of a family serves, with the lists of its last close."""
        root = f"/model3/families/{family}/{company}"
        served = {}
        for member in manifest["members"]:
            name = member["name"]
            if observables.file(name).permitted:
                served[name] = ipc.open_file(io.BytesIO(self._engine.bytes("GET", f"{root}/{name}"))).read_all()
        return Record.of_served(days, served | self._lists(root, days - 1))

    def _lists(self, root: str, close: int) -> dict[str, pa.Table]:
        try:
            return snapshot(self._engine.json("GET", f"{root}/keyframe?day={close}"))
        except EngineError as error:
            if error.code != "internalError":
                raise
            raise Unreadable(f"no list of the close of day {close}: {error}") from error

    def _truth(self, recipe: str | dict, draw: int, days: int, plant: Plant) -> Truth:
        family = self._open(recipe, draw, days, plant)
        raw = self._engine.json("GET", f"/model3/families/{family['familyId']}/truth")
        said, unit = raw["plant"], raw["unit"] or {"teams": (), "atStart": {}}
        return Truth(
            plant=Plant(said["problem"], said["unit"], said["start"], said["duration"], strength=said["strength"]),
            state=said["state"],
            teams=tuple(Stay(t["team"], t["from"], t["to"]) for t in unit["teams"]),
            unit_people=unit["atStart"].get("unitPeople"),
            company_people=unit["atStart"].get("companyPeople"),
            identical=bool(raw["identical"]),
            events={side: tuple(raw["events"][side]) for side in ("planted", "twin")},
            engine=raw["engine"],
            raw=raw,
        )

    def _open(self, recipe: str | dict, draw: int, days: int, plant: Plant | None) -> dict:
        body = {"recipe": recipe, "draw": str(draw), "days": days, "plant": None}
        if self.drawn:
            company = self.drawn.company(recipe, draw)
            body |= {"recipe": company.recipe, "laws": list(company.laws)}
        if plant is not None:
            if plant.strength is None:
                raise ValueError("this plant still needs the unit's size")
            body["plant"] = {"problem": plant.problem, **({} if plant.unit is None else {"unit": plant.unit}), "start": plant.start,
                             "duration": plant.duration, "strength": plant.strength}
        try:
            return self._engine.json("POST", "/model3/families", body)
        except EngineError as error:
            if error.code in ("familyRefused", "plantRefused"):
                raise PlantRefused(str(error)) from error
            raise
