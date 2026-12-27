"""The calibrated populations: every company with its own settings, drawn by the engine's lab.

One number per company draws its settings and its history. The lab keeps its own Python and packages, so it runs beside
this program and answers line by line (`lab_side.py`). A population is named by the digest that the release pins."""
from __future__ import annotations

import json
import os
import subprocess
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import TracebackType

from topaus_bench.source import Engine, EngineFamilies

AI = "ai"         # the switch of AI spending. A family's route has none; what that changes is in PROTOCOL.md


@dataclass(frozen=True)
class Drawn:
    """One company before its first day."""

    recipe: dict
    laws: tuple[str, ...]
    anchor: int          # the complete setting it is drawn around

    @property
    def units(self) -> int:
        return self.recipe["founding"]["units"]


class Populations:
    """The lab's draws, for as long as it is open."""

    def __init__(self, digests: Mapping[str, str], checkout: Path, python: Path) -> None:
        self._digests, self._checkout, self._python = dict(digests), checkout, python
        self._lock = threading.Lock()
        self.company = cache(self._company)

    def __enter__(self) -> Populations:
        side = Path(__file__).with_name("lab_side.py")
        # Isolated (-I): this package's own modules would hide the standard library's from the lab.
        self._process = subprocess.Popen([self._python, "-I", side, self._checkout, *sorted(self._digests)], text=True,
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            found = self._answer()
            if wrong := sorted(k for k, digest in self._digests.items() if found[k] != digest):
                raise ValueError(f"the lab in {self._checkout} holds other populations than the release names: {', '.join(wrong)}")
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self._process.stdin.close()
        self._process.stdout.close()
        self._process.wait(10)

    def _answer(self) -> dict:
        if not (line := self._process.stdout.readline()):
            raise RuntimeError("the lab drew no company; what it said is above")
        return json.loads(line)

    def _company(self, kind: str, draw: int) -> Drawn:
        with self._lock:
            self._process.stdin.write(f"{kind} {draw}\n")
            self._process.stdin.flush()
            said = self._answer()
        if said["ai"] != "spend":
            raise ValueError(f"{kind}: a family holds no AI that works, only a company that spends on it")
        return Drawn(said["recipe"], tuple(law for law in said["laws"] if law != AI), said["anchor"])

    def units(self, kind: str, draw: int) -> int:
        return self.company(kind, draw).units


@contextmanager
def companies(engine: Engine, digests: Mapping[str, str] | None, lab: Path | None) -> Iterator[EngineFamilies]:
    """The engine's families: of the published kinds, or of the populations a release names, drawn by the lab of a checkout."""
    if digests is None:
        yield EngineFamilies(engine)
        return
    python = os.environ.get("TOPAUS_LAB_PYTHON")
    if lab is None or not python:
        raise RuntimeError("Calibrated companies need the engine's checkout (--checkout or --lab) and TOPAUS_LAB_PYTHON, its lab's Python.")
    with Populations(digests, lab, Path(python)) as drawn:
        yield EngineFamilies(engine, drawn)
