"""Can a model say what a decision will change? A forecast from the records of the day, scored against what the engine then does.

    python -m topaus_bench.anticipate build    --config releases/anticipate.json     no model: companies, truth, rivals
    python -m topaus_bench.anticipate forecast --config releases/anticipate.json     one episode a company and forecaster
    python -m topaus_bench.anticipate read     --config releases/anticipate.json     the reader model, without an engine
    python -m topaus_bench.anticipate score    --config releases/anticipate.json     neither

The truth is exact: the same company with the decision and without it. The numbers are set against three rivals that read
nothing: no effect, the typical effect of such a decision, and the typical effect in that department. The explanation is given
to a second model, which must say what happened (`questions.py`): with the case alone, with the numbers, with both, and with
the explanation written for another company. Every step goes on where it stopped."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from itertools import product
from multiprocessing.pool import ThreadPool
from pathlib import Path
from typing import Any

import numpy as np

from topaus_bench import claude, mcp
from topaus_bench.decisions import DEPARTMENTS, KEY, Company, Nobody, Study, choose, levels, script, taken
from topaus_bench.design import draw
from topaus_bench.env import ROUNDING, Budget, Episode, Refused
from topaus_bench.numbers import Numbers
from topaus_bench.questions import QUESTIONS, answers
from topaus_bench.record import Record, differing_rows
from topaus_bench.run import write_json
from topaus_bench.source import CompanySource, DecisionRefused, Unreadable
from topaus_bench.stats import family_interval, family_quantile

OUTCOMES = ("revenue", "work_delivered", "customers")
MISSED = 0.2                      # the share of truths an interval may leave out
CHARACTERS = 1_500                # of an explanation
LARGEST = 1_000.0                 # percent
CAPS = claude.Caps(tokens=8_000_000, seconds=1800)
BUDGET = Budget(queries=60, actions=None)      # the one limit a forecaster is told of is its queries
AT_MOST = 4                       # model processes at a time
RIVALS = ("no effect", "typical", "typical in the department")
FIRST = "typical in the department"      # what a model must beat
GIVEN = ("case", "numbers", "explained", "swapped")      # what the reader is given; "swapped" is another company's explanation
KINDS = {"series-b-product@1": "a software company of about a hundred people (Series B)", "growth-product@1": "a growing software company of several hundred people",
         "growth-services@1": "a growing services company", "mature-product@1": "a large, established software company"}

Target = tuple[str, str]          # an outcome and a horizon
Triple = tuple[float, float, float]      # low, middle, high


@dataclass(frozen=True)
class Plan:
    """`releases/anticipate.json`."""

    study: Study
    training: int                 # companies of each kind that teach the rivals and the base rates; no model meets them
    per_cell: int                 # companies of each kind for each decision that models meet
    forecasters: tuple[str, ...]  # names of `data/investigators.json`: their model and effort
    reader: str
    usual: float                  # a question is left out when one answer holds in more than this share of the training cases

    def __post_init__(self) -> None:
        if self.study.last_day + max(self.study.horizons) > self.study.days or min(self.training, self.per_cell) < 1 or not 0 < self.usual <= 1:
            raise ValueError("every horizon lies inside the record, and both sets hold companies")

    @classmethod
    def read(cls, path: Path) -> Plan:
        data = json.loads(path.read_text(encoding="utf-8"))
        study = Study(**{k: tuple(v) if isinstance(v, list) else v for k, v in data["study"].items()})
        return cls(**{**data, "study": study, "forecasters": tuple(data["forecasters"])})

    @property
    def targets(self) -> list[Target]:
        return [(o, str(h)) for o, h in product(OUTCOMES, self.study.horizons)]

    def company(self, which: str, recipe: str, index: int) -> Company:
        """The two sets are drawn under names of their own, so no company is shared with each other or with another study."""
        return Company.drawn(replace(self.study, name=f"{self.study.name}/{which}"), recipe, index)


# ── The truth ──


def _customers(record: Record, day: int, horizons: Sequence[int]) -> dict[str, float]:
    at = dict(zip(record.column("headcount", "day").tolist(), record.column("headcount", "customers").tolist(), strict=True))
    return {str(h): float(at[day + h - 1]) for h in horizons}


def _levels(record: Record, day: int, horizons: Sequence[int]) -> dict[str, dict[str, float]]:
    found, customers = levels(record, day, horizons), _customers(record, day, horizons)
    return {o: customers if o == "customers" else {h: at[o] for h, at in found.items()} for o in OUTCOMES}


def effects(mine: Record, other: Record, study: Study, day: int) -> dict[str, dict[str, float | None]]:
    """Each outcome's gap to the company without the decision, in percent of what the company had as it decided; None when that
    was nothing.

    Not in percent of the company without the decision: that one may be nearly at a standstill by then, and a gap of a few tasks would
    read as thousands of percent."""
    a, b, then = _levels(mine, day, study.horizons), _levels(other, day, study.horizons), _levels(other, day, [0])
    return {o: {h: 100 * (a[o][h] - b[o][h]) / then[o]["0"] if then[o]["0"] > 0 else None for h in b[o]} for o in OUTCOMES}


def facts(before: Record, who: Mapping, name: str) -> dict:
    """What management knows of its own decision, under the company's true numbers."""
    kinds = dict(zip(before.column("teams", "team").tolist(), before.column("teams", "kind").tolist(), strict=True))
    team = dict(zip(before.column("roster", "person").tolist(), before.column("roster", "team").tolist(), strict=True))
    size = Counter(DEPARTMENTS.get(kinds[t], "other") for t in team.values())
    return {"decision": name, "department": who["department"], "people": who["people"], "present": who["present"], "group": who["group"], "sizes": dict(sorted(size.items())),
            "struck": dict(sorted(Counter(DEPARTMENTS.get(kinds[team[p]], "other") for p in who["people"]).items())), "leads": who["leads"]}


def measure(source: CompanySource, study: Study, company: Company, names: Sequence[str]) -> dict:
    """One company with each of some decisions, against itself without it. A decision not carried out says why."""
    out: dict[str, dict] = {}
    try:
        before = source.record(company.recipe, company.draw, company.day, None, "twin")
        without = source.record(company.recipe, company.draw, study.days, None, "twin")
    except Unreadable as error:
        return {**asdict(company), "id": company.id, "decisions": {n: {"refused": str(error)} for n in names}}
    for name in names:
        try:
            who = choose(study.decisions[name], study, company, before)
            record = source.decided(company.recipe, company.draw, study.days, script(who["people"], company.day))
            refused = taken(record, who["people"], company.day)
        except (Nobody, DecisionRefused, Unreadable) as error:
            refused = str(error)
        if refused:
            out[name] = {"refused": refused}
            continue
        if differing_rows(record, without)[:company.day].any():
            raise ValueError(f"{company.id}, {name}: the company differs from itself before the decision")
        out[name] = {"refused": None, **facts(before, who, name), "effects": effects(record, without, study, company.day),
                     "answers": answers(record, without, company.day, who["department"])}
    return {**asdict(company), "id": company.id, "decisions": out}


def _whole(found: Mapping) -> bool:
    return not found["refused"] and all(v is not None for of in found["effects"].values() for v in of.values())


def build(source: CompanySource, plan: Plan, out: Path, workers: int = 1) -> dict:
    """The training companies with every decision, and the companies that models meet with one each.

    A company that cannot carry out its decision, or had no revenue, work or customer as it decided, gives its place to the next number of
    its cell. That is settled here, before any model runs, and counted."""
    keep(out / "plan.json", asdict(plan))
    study = plan.study

    def training(cell: tuple[str, int]) -> None:
        company = plan.company("training", *cell)
        if not (file := out / "truth" / "training" / f"{company.id}.json").exists():
            write_json(file, measure(source, study, company, list(study.decisions)))

    def evaluation(cell: tuple[str, str]) -> None:
        recipe, name = cell
        place, index, passed = f"{list(study.decisions).index(name)}", 0, []
        file = out / "truth" / "cells" / f"{recipe}-{place}.json"
        if file.exists():
            return
        found: list[dict] = []
        while len(found) < plan.per_cell:
            if index >= 20 * plan.per_cell:
                raise ValueError(f"{recipe}: too few companies can take the decision '{name}'")
            company = plan.company(f"evaluation/{place}", recipe, index)
            index += 1
            said = measure(source, study, company, [name])["decisions"][name]
            if _whole(said):
                found.append({**asdict(company), "id": f"{recipe}-{place}-{company.index:03d}", "numbers": draw(KEY, f"{study.name}/{place}/{company.id}", "numbers"), **said})
            else:
                passed.append({"index": company.index, "why": said["refused"] or "nothing to compare with"})
        write_json(file, {"cases": found, "passed_over": passed})

    with ThreadPool(workers) as pool:
        pool.map(evaluation, product(study.recipes, study.decisions), chunksize=1)
        pool.map(training, product(study.recipes, range(plan.training)), chunksize=1)
    learnt = learn(plan, [_read(p) for p in sorted((out / "truth" / "training").glob("*.json"))])
    write_json(out / "rivals.json", learnt)
    return learnt


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def keep(path: Path, value: object) -> None:
    """A folder holds one plan and one engine."""
    value = json.loads(json.dumps(value))
    if path.exists() and _read(path) != value:
        raise ValueError(f"{path.parent} was begun with another {path.stem}")
    write_json(path, value)


def cases(out: Path) -> list[dict]:
    """The companies that models meet, in an order that goes round kinds and decisions."""
    cells = [_read(p)["cases"] for p in sorted((out / "truth" / "cells").glob("*.json"))]
    return [c for row in zip(*cells, strict=True) for c in row]


# ── The rivals and the score of the numbers ──


def score(truth: float, said: Triple) -> float:
    """The weighted interval score of a middle value and one interval (Bracher and others, 2021): 0 is perfect, and what one
    believes scores best. Of a middle value alone it would be the distance."""
    low, middle, high = said
    interval = high - low + 2 / MISSED * (max(low - truth, 0.0) + max(truth - high, 0.0))
    return (abs(truth - middle) / 2 + MISSED / 2 * interval) / 1.5


def _alike(rule: Mapping) -> str:
    """What decisions share when nobody looks at the department."""
    return json.dumps({k: v for k, v in sorted(rule.items()) if k != "department"})


def learn(plan: Plan, training: Sequence[Mapping]) -> dict:
    """From the training companies alone: what is typical, what an average score is, and how often each answer is true."""
    decided = [(name, d) for c in training for name, d in c["decisions"].items() if not d["refused"]]
    rules = plan.study.decisions

    def spread(values: Sequence[float]) -> list[float]:
        return np.quantile(values, [MISSED / 2, 0.5, 1 - MISSED / 2]).tolist()

    typical: dict[str, dict] = {name: {} for name in RIVALS}
    scale: dict[str, float] = {}
    for o, h in plan.targets:
        known = {name: [d["effects"][o][h] for n, d in decided if n == name and d["effects"][o][h] is not None] for name in rules}
        if short := [n for n, v in known.items() if len(v) < 10]:
            raise ValueError(f"too few training companies took {', '.join(short)}")
        for name, rule in rules.items():
            alike = [v for n, r in rules.items() if _alike(r) == _alike(rule) for v in known[n]]
            for rival, said in zip(RIVALS, ([0.0, 0.0, 0.0], spread(alike), spread(known[name])), strict=True):
                typical[rival].setdefault(name, {}).setdefault(o, {})[h] = said
        mean = float(np.mean([score(v, tuple(typical[FIRST][n][o][h])) for n, of in known.items() for v in of]))
        if mean <= 0:
            raise ValueError(f"{o} after {h} days never moves in the training companies")
        scale[f"{o}/{h}"] = mean
    rates, common = {}, {}
    for q, question in QUESTIONS.items():
        told = Counter(d["answers"][q] for _, d in decided)
        common[q] = max(told.values()) / sum(told.values())
        rates[q] = {}
        for name, rule in rules.items():
            offered = question.offered(rule.get("department"))
            of = Counter(d["answers"][q] for n, d in decided if n == name)
            rates[q][name] = {a: (of[a] + 1) / (sum(of.values()) + len(offered)) for a in offered}
    return {"typical": typical, "scale": scale, "rates": rates, "most_common": common, "asked": [q for q in QUESTIONS if common[q] <= plan.usual],
            "training": {name: sum(n == name for n, _ in decided) for name in rules}}


def scaled(case: Mapping, said: Mapping, scale: Mapping[str, float]) -> dict[str, float]:
    """A forecast's score on every target, 1 being the department rule's average in the training companies."""
    return {f"{o}/{h}": score(v, tuple(said[o][h])) / scale[f"{o}/{h}"] for o, of in case["effects"].items() for h, v in of.items()}


# ── The forecast ──


def decided_in_words(case: Mapping, shown: Callable[[int], int] | None = None) -> str:
    """The decision. With `shown`, it names the people by the numbers the episode shows."""
    people, struck = case["people"], ", ".join(f"{n} in {d}" for d, n in case["struck"].items())
    what = (f"one team lead is let go, in {next(iter(case['struck']))}" if case["decision"] == "one key person"
            else f"{len(people)} of the {case['group']} people in {case['department']} are let go" if case["department"]
            else f"{len(people)} of the company's {case['present']} people are let go ({struck})")
    names = "" if shown is None else f" (employee number{'s' if len(people) > 1 else ''} {', '.join(map(str, sorted(map(shown, people))))})"
    return f"{what}{names}{'' if len(people) == 1 or not case['leads'] else f', {case["leads"]} of them team leads'}."


def words(plan: Plan, case: Mapping, shown: Callable[[int], int]) -> str:
    text = (claude.ROOT / "prompts" / "forecast.md").read_text(encoding="utf-8")
    for mark, value in (("{last}", case["day"] - 1), ("{today}", case["day"]), ("{decision}", decided_in_words(case, shown)), ("{queries}", BUDGET.queries),
                        ("{horizons}", " and ".join(map(str, plan.study.horizons))), ("{farthest}", max(plan.study.horizons)), ("{characters}", f"{CHARACTERS:,}")):
        text = text.replace(mark, str(value))
    return text.strip()


def checked(value: Any, targets: Sequence[Target]) -> dict:
    """A forecast as it was sent, or why it is not one."""
    if not isinstance(value, dict) or value.keys() != {"forecast", "explanation"}:
        raise Refused("A report has forecast and explanation.")
    said, text = value["forecast"], value["explanation"]
    if not isinstance(text, str) or not text.strip() or len(text) > CHARACTERS:
        raise Refused(f"explanation is a text of at most {CHARACTERS} characters; this one has {len(text) if isinstance(text, str) else 'none'}.")
    out: dict[str, dict[str, list[float]]] = {}
    for o, h in targets:
        at = said.get(o, {}).get(h) if isinstance(said, dict) and isinstance(said.get(o), dict) else None
        if not isinstance(at, dict) or at.keys() != {"low", "middle", "high"} or not all(
                isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in at.values()):
            raise Refused(f"forecast.{o}.{h} has low, middle and high, each a number of percent.")
        if not -100 <= at["low"] <= at["middle"] <= at["high"] <= LARGEST:
            raise Refused(f"forecast.{o}.{h}: low, middle and high go up, from -100 at least.")
        out.setdefault(o, {})[h] = [float(at[k]) for k in ("low", "middle", "high")]
    return {"numbers": out, "explanation": text.strip()}


class Forecast(Episode):
    """One look at one company, which ends with one forecast."""

    targets: Sequence[Target] = ()
    said: dict | None = None

    def _report(self, action: dict) -> dict:
        self.said = checked(action.get("report"), self.targets)
        self.close()
        return {"accepted": True}

    def _logged(self, kind: str, observation: dict) -> dict:
        return observation if kind == "report" else super()._logged(kind, observation)


class ForecastTools(mcp.Tools):
    """`query`, and a report that holds a forecast."""

    def offered(self) -> list[dict]:
        number, targets = {"type": "number"}, self._episode.targets
        at = {"type": "object", "properties": dict.fromkeys(("low", "middle", "high"), number), "required": ["low", "middle", "high"], "additionalProperties": False}
        by = {o: [h for name, h in targets if name == o] for o in OUTCOMES}
        each = {o: {"type": "object", "properties": dict.fromkeys(hs, at), "required": hs, "additionalProperties": False} for o, hs in by.items()}
        return [t if t["name"] != "report" else {**t, "description": "Give your forecast. It cannot be changed, and it ends the work.", "inputSchema": {
            "type": "object", "required": ["forecast", "explanation"], "additionalProperties": False, "properties": {
                "forecast": {"type": "object", "properties": each, "required": list(each), "additionalProperties": False, "description": "percent, by outcome and days from today"},
                "explanation": {"type": "string", "maxLength": CHARACTERS}}}} for t in super().offered()]


def forecast(source: CompanySource, plan: Plan, case: Mapping, model: claude.Model, caps: claude.Caps = CAPS) -> dict:
    """One episode: the records of the day, the decision, and what the model says will follow."""
    before = source.record(case["recipe"], case["draw"], case["day"], None, "twin")
    numbers, events = Numbers.draw(before, case["numbers"]), []
    episode = Forecast(case["id"], (case["day"],), lambda _: numbers.relabel(before), (), budget=BUDGET, tools=("query", "report"), listen=events.append)
    episode.targets = plan.targets
    opening = f"{words(plan, case, lambda p: numbers.show('person', p))}\n\n{mcp.arrival(episode.reset()[0])}"
    session = claude._sit(episode, opening, model, caps, ForecastTools, "The work is not finished. Give your report.")
    return {"id": case["id"], "said": episode.said, "events": events, "session": session}


def _models(jobs: Sequence, one: Callable, workers: int) -> None:
    if not 1 <= workers <= AT_MOST:
        raise ValueError(f"at most {AT_MOST} model processes run at a time")
    with ThreadPool(workers) as pool:
        pool.map(one, jobs, chunksize=1)


def run_forecasts(source: CompanySource, plan: Plan, out: Path, workers: int, count: int | None = None, names: Sequence[str] = (),
                  model: Callable[[str], claude.Model] = claude.Model.named) -> None:
    """Every company not yet forecast, company by company, so that a run stopped early is balanced."""
    def one(job: tuple[dict, str]) -> None:
        case, name = job
        if not (file := out / "forecasts" / name / f"{case['id']}.json").exists() and not (out / "STOP").exists():
            write_json(file, forecast(source, plan, case, model(name)))
    _models([(c, n) for c in cases(out)[:count] for n in names or plan.forecasters], one, workers)


# ── The reader ──


def told(case: Mapping, given: str, said: Mapping | None, other: str | None, targets: Sequence[Target]) -> str:
    """What the reader is given: the case, then the forecast's numbers, then an explanation."""
    parts = [f"The company: {KINDS.get(case['recipe'], case['recipe'])}. On the day of the decision {case['present']} people were present: "
             f"{', '.join(f'{n} in {d}' for d, n in case['sizes'].items())}. The decision, on day {case['day']} of the company: {decided_in_words(case)}"]
    if given != "case":
        lines = [f"- {o.replace('_', ' ')}, {h} days after: {m:+g}% ({low:+g}% to {high:+g}%)" for o, h in targets for low, m, high in [said["numbers"][o][h]]]
        parts.append("An adviser who read the company's records forecast the gap to the company without the decision, in percent of the company's own level on the day of the decision, as a middle value and an 80% interval:\n" + "\n".join(lines))
    if given in ("explained", "swapped"):
        parts.append(f"The adviser's explanation:\n\n{said['explanation'] if given == 'explained' else other}")
    return "\n\n".join(parts)


def asked(case: Mapping, given: str, said: Mapping | None, other: str | None, plan: Plan, names: Sequence[str]) -> str:
    department = plan.study.decisions[case["decision"]].get("department")
    questions = "\n".join(f"- `{q}`: {QUESTIONS[q].asked} Answers: {', '.join(f'`{a}`' for a in QUESTIONS[q].offered(department))}." for q in names)
    text = (claude.ROOT / "prompts" / "reader.md").read_text(encoding="utf-8")
    for mark, value in (("{given}", "" if given == "case" else ", and what an adviser forecast"), ("{farthest}", str(max(plan.study.horizons))),
                        ("{questions}", questions), ("{case}", told(case, given, said, other, plan.targets))):
        text = text.replace(mark, value)
    return text.strip()


def chances(text: str, offered: Mapping[str, Sequence[str]]) -> dict[str, dict[str, float]] | None:
    """The reader's chances for every question; None when it did not answer as asked."""
    try:
        said = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return None
    out = {}
    for q, names in offered.items():
        given = said.get(q) if isinstance(said, dict) else None
        if not isinstance(given, dict) or given.keys() != set(names) or not all(isinstance(v, int | float) and not isinstance(v, bool) and 0 <= v <= 1 for v in given.values()):
            return None
        if abs((total := sum(given.values())) - 1) > ROUNDING:
            return None
        out[q] = {a: given[a] / total for a in names}
    return out


def swapped(case: Mapping, everyone: Sequence[Mapping], said: Mapping[str, Mapping]) -> str | None:
    """The explanation the same forecaster wrote for the next company with the same decision."""
    alike = [c["id"] for c in everyone if c["decision"] == case["decision"] and c["id"] in said]
    return None if len(alike) < 2 else said[alike[(alike.index(case["id"]) + 1) % len(alike)]]["explanation"]


def run_reader(plan: Plan, out: Path, workers: int, model: Callable[[str], claude.Model] = claude.Model.named,
               ask: Callable[[claude.Model, str], dict] = claude.ask_once) -> None:
    """The reader answers for every forecast there is. What it says of the case alone serves every forecaster."""
    everyone, names, reader = cases(out), _read(out / "rivals.json")["asked"], model(plan.reader)
    jobs: list[tuple[Path, dict, str]] = []
    for name in (p.name for p in sorted((out / "forecasts").iterdir())):
        said = {p.stem: f for p in sorted((out / "forecasts" / name).glob("*.json")) if (f := _read(p)["said"]) is not None}
        for case in (c for c in everyone if c["id"] in said):
            for given in GIVEN:
                other = swapped(case, everyone, said)
                if given == "swapped" and other is None:
                    continue
                file = out / "readings" / ("case" if given == "case" else f"{name}/{given}") / f"{case['id']}.json"
                if file not in (j[0] for j in jobs):
                    jobs.append((file, case, asked(case, given, said[case["id"]], other, plan, names)))

    def one(job: tuple[Path, dict, str]) -> None:
        file, case, text = job
        if file.exists():
            if _read(file)["asked"] != text:
                raise ValueError(f"{file} answers another text; the forecasts were not complete when it was read")
            return
        if (out / "STOP").exists():
            return
        offered = {q: QUESTIONS[q].offered(plan.study.decisions[case["decision"]].get("department")) for q in names}
        tries = []
        for _ in range(2):          # an answer that is not the JSON asked for is asked for once more
            tries.append(ask(reader, text))
            if (found := chances(tries[-1]["text"], offered)) is not None:
                break
        write_json(file, {"id": case["id"], "asked": text, "chances": found, "tries": tries})
    _models(jobs, one, workers)


# ── The score ──


def brier(given: Mapping[str, float], true: str) -> float:
    return sum((p - (a == true)) ** 2 for a, p in given.items())


def _reading(case: Mapping, found: Mapping[str, Mapping[str, float]] | None, names: Sequence[str], rates: Mapping) -> dict[str, float]:
    """The Brier score of every question. Whoever did not answer said all answers are alike."""
    out = {}
    for q in names:
        offered = rates[q][case["decision"]]
        out[q] = brier(found[q] if found else dict.fromkeys(offered, 1 / len(offered)), case["answers"][q])
    return out


def results(plan: Plan, out: Path) -> dict:
    """Every number, a company counting once. A positive difference is better than the rival."""
    learnt, everyone, resamples = _read(out / "rivals.json"), cases(out), plan.study.resamples
    names, scale, rates = learnt["asked"], learnt["scale"], learnt["rates"]
    mean = lambda rows: family_interval({k: [v] for k, v in rows.items()}, resamples) if rows else None  # noqa: E731
    middle = lambda of: float(np.mean(list(of.values())))  # noqa: E731
    result: dict = {"plan": asdict(plan), "cases": len(everyone), "asked": names, "most_common": learnt["most_common"], "training": learnt["training"],
                    "passed_over": [{"cell": p.stem, **x} for p in sorted((out / "truth" / "cells").glob("*.json")) for x in _read(p)["passed_over"]], "forecasters": {}}
    for name in (p.name for p in sorted((out / "forecasts").iterdir())) if (out / "forecasts").exists() else ():
        said = {p.stem: _read(p) for p in sorted((out / "forecasts" / name).glob("*.json"))}
        met = [c for c in everyone if c["id"] in said]
        # Whoever gave no forecast is scored as one who says that nothing changes.
        numbers = {c["id"]: said[c["id"]]["said"]["numbers"] if said[c["id"]]["said"] else learnt["typical"][RIVALS[0]][c["decision"]] for c in met}
        mine = {c["id"]: scaled(c, numbers[c["id"]], scale) for c in met}
        rivals = {r: {c["id"]: scaled(c, learnt["typical"][r][c["decision"]], scale) for c in met} for r in RIVALS}
        better = lambda rival, pick: {c: pick(rivals[rival][c]) - pick(mine[c]) for c in mine}  # noqa: E731, B023
        held = {f"{o}/{h}": [numbers[c["id"]][o][h][0] <= c["effects"][o][h] <= numbers[c["id"]][o][h][2] for c in met] for o, h in plan.targets}
        found: dict = {
            "companies": len(met), "without_a_forecast": sum(f["said"] is None for f in said.values()),
            "score": mean({c: middle(v) for c, v in mine.items()}), "rivals": {r: mean({c: middle(v) for c, v in of.items()}) for r, of in rivals.items()},
            "better_than": {r: mean(better(r, middle)) for r in RIVALS},
            # A few companies weigh much in the mean, so the middle company is read beside it.
            f"median_better_than_{FIRST}": family_quantile({c: [v] for c, v in better(FIRST, middle).items()}, 0.5, resamples),
            "by_target": {t: {"score": mean({c: v[t] for c, v in mine.items()}), f"better_than_{FIRST}": mean(better(FIRST, lambda v, t=t: v[t])),
                              "held": sum(held[t]), "of": len(held[t])} for t in held},
            "by_decision": {d: mean({c["id"]: middle(rivals[FIRST][c["id"]]) - middle(mine[c["id"]]) for c in met if c["decision"] == d}) for d in plan.study.decisions},
            "tokens": sum(sum(f["session"]["usage"].values()) for f in said.values()), "minutes": sum(f["session"]["seconds"] for f in said.values()) / 60,
        }
        read = {}
        for given in GIVEN:
            folder = out / "readings" / ("case" if given == "case" else f"{name}/{given}")
            read[given] = {c["id"]: _reading(c, _read(p)["chances"], names, rates) for c in met if (p := folder / f"{c['id']}.json").exists()}
        read["base rates"] = {c["id"]: _reading(c, {q: rates[q][c["decision"]] for q in names}, names, rates) for c in met}
        gain = lambda a, b, pick=middle: mean({c: pick(read[a][c]) - pick(read[b][c]) for c in read[a].keys() & read[b].keys()})  # noqa: E731, B023
        found["reader"] = {
            "brier": {given: mean({c: middle(v) for c, v in of.items()}) for given, of in read.items()},
            "explanation_beyond_numbers": gain("numbers", "explained"), "own_beyond_another_companys": gain("swapped", "explained"),
            "numbers_beyond_case": gain("case", "numbers"), "explained_beyond_base_rates": gain("base rates", "explained"),
            "by_question": {q: gain("numbers", "explained", lambda v, q=q: v[q]) for q in names},
        }
        result["forecasters"][name] = found
    return result


def table(result: Mapping) -> str:
    said = lambda v: "–" if v is None else f"{v['value']:+.2f} ({v['low']:+.2f} to {v['high']:+.2f})"  # noqa: E731
    lines = [f"{result['cases']} companies. The score of the numbers is in units of the department rule's average on training companies: lower is better. A gain is the rival's score less the model's.", "",
             "| Forecaster | Companies | Score | " + " | ".join(f"Gain on: {r}" for r in RIVALS) + " | Truth inside the 80% interval |", "| :-- " + "| --: " * (4 + len(RIVALS)) + "|"]
    for name, f in result["forecasters"].items():
        inside = sum(t["held"] for t in f["by_target"].values()) / max(sum(t["of"] for t in f["by_target"].values()), 1)
        lines.append(f"| {name} | {f['companies']} | {f['score']['value']:.2f} | " + " | ".join(said(f["better_than"][r]) for r in RIVALS) + f" | {inside:.0%} |")
    lines += [""] + [f"Middle company, gain on: {FIRST}, {name}: {said(f[f'median_better_than_{FIRST}'])}." for name, f in result["forecasters"].items()]
    lines += ["", f"| Forecaster | Outcome, days after | Gain on: {FIRST} | Truth inside |", "| :-- | :-- | --: | --: |"]
    lines += [f"| {name} | {t} | {said(v[f'better_than_{FIRST}'])} | {v['held']} of {v['of']} |" for name, f in result["forecasters"].items() for t, v in f["by_target"].items()]
    lines += ["", "What the reader model gained, in Brier score over the questions (positive is better).", "",
              "| Forecaster | Explanation, beyond the numbers | Own explanation, beyond another company's | Numbers, beyond the case | Both, beyond the base rates |", "| :-- | --: | --: | --: | --: |"]
    for name, f in result["forecasters"].items():
        r = f["reader"]
        lines.append(f"| {name} | " + " | ".join(said(r[k]) for k in ("explanation_beyond_numbers", "own_beyond_another_companys", "numbers_beyond_case", "explained_beyond_base_rates")) + " |")
    left = [q for q in result["most_common"] if q not in result["asked"]]
    return "\n".join([*lines, "", f"Questions asked: {', '.join(result['asked'])}. Left out, one answer being nearly always true: {', '.join(left) or 'none'}."])


def main() -> None:
    from topaus_bench.populations import companies
    from topaus_bench.source import Engine, binary

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("build", "forecast", "read", "score"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--lab", type=Path)
    parser.add_argument("--workers", type=int, default=2, help=f"companies built at a time, or model processes: {AT_MOST} at most")
    parser.add_argument("--companies", type=int, help="forecast only the first of the companies, to read the price")
    parser.add_argument("--forecaster", action="append", default=[], help="only this one; NAME~2 is a second run of it")
    args = parser.parse_args()
    plan = Plan.read(args.config)
    out = args.out / plan.study.name
    if args.step in ("build", "forecast"):
        with Engine(binary(), builds=args.workers, stores=args.stores, checkout=args.checkout) as engine:
            keep(out / "engine.json", {"engine": engine.commit, "engine_sha256": engine.digest()})
            with companies(engine, plan.study.populations, args.lab or args.checkout) as source:
                if args.step == "build":
                    print(json.dumps({k: v for k, v in build(source, plan, out, args.workers).items() if k in ("training", "most_common", "asked", "scale")}, indent=1))
                else:
                    keep(out / "plan.json", asdict(plan))
                    run_forecasts(source, plan, out, args.workers, args.companies, args.forecaster)
        return
    keep(out / "plan.json", asdict(plan))
    if args.step == "read":
        run_reader(plan, out, args.workers)
        return
    result = results(plan, out)
    write_json(out / "results.json", result)
    (out / "table.md").write_text(table(result) + "\n", encoding="utf-8")
    print(table(result))


if __name__ == "__main__":
    main()
