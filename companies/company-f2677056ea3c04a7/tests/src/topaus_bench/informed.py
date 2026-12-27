"""An exploratory program, built after the first sealed run was read: `changes.informed`, the program to beat with what the language models are
told of a change. PROTOCOL.md, section 10, specified it before this file existed.

    python3 -m topaus_bench.informed level     --scored RESULTS --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]
    python3 -m topaus_bench.informed development --scored RESULTS --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]
    python3 -m topaus_bench.informed rehearsal --run REHEARSAL  --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]
    python3 -m topaus_bench.informed sealed    --run FIRST --second SECOND --key-file KEY --frozen FROZEN --out FOLDER [--checkout ENGINE] [--workers N]

`level` builds the calibration half of the development companies again, without a change, and sets the level by the rule and budget of every program.
A struck company is its twin until its start, so its alarms at or before the start are read there. `rehearsal` reads the 44 open companies.
`development` reads the other half of the
development companies in all their versions. The registered program is computed beside it every time and must give what was stored, or nothing is written.
`sealed` reads the sealed companies once, after both runs were read, and writes totals; it only reads the runs' folders, and refuses a run that is not the one read."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from multiprocessing.pool import ThreadPool
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from topaus_bench import changes
from topaus_bench.__main__ import committed
from topaus_bench.answers import Answers
from topaus_bench.contrast import contrast
from topaus_bench.design import KEYS, Family, Plant, Release, companies, families
from topaus_bench.natural import stands_apart, swings
from topaus_bench.populations import companies as drawn_from
from topaus_bench.results import Split, primary
from topaus_bench.run import Built, write_json
from topaus_bench.scoring import Planted, Quiet, choose_threshold, counted, first_alarm, judge, level_for, levels_by_count, on_companies
from topaus_bench.signals import Watch
from topaus_bench.source import CompanySource, Engine, binary
from topaus_bench.stats import family_interval
from topaus_bench.times import Times

ROOT = Path(__file__).resolve().parents[2]
NAME, REGISTERED = "change-posterior-informed", "change-posterior"
PROGRAMS: dict[str, Callable[[Watch, Sequence[str]], Answers]] = {REGISTERED: changes.posterior, NAME: changes.informed}
LEVEL = ROOT / "releases" / "informed.json"
# How many quiet companies each language model alarmed, of how many: the rates at which programs are matched.
RATES = {"first run": {"opus-graded": (15, 116), "sonnet-graded": (25, 116), "haiku-graded": (98, 116)},
         "rehearsal": {"opus-graded": (5, 30), "sonnet-graded": (9, 30), "haiku-graded": (23, 30)}}

# The two sealed runs as they were read (PROTOCOL.md, section 10): the digest of each `results.json`, and the three models compared in each.
READ = (("852c6182c14980146e905973ce9cbf2790d80acdd25da5e6d4e57eca9de6f2b7", ("opus-graded", "sonnet-graded", "haiku-graded")),
        ("c5f89769dc90566522bdf2cc58b813be698da2e5c5858086c8232b06b68df591", ("sol-graded", "astra-graded", "luna-graded")))


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def untouched(source: CompanySource, family: Family, release: Release) -> Built:
    """The company of a family without any change."""
    return Built(family, None, SimpleNamespace(identical=True), source, release.horizon, release)


def _keep(built: Built, side: str, names: dict[str, Path], programs: Mapping[str, Callable] = PROGRAMS) -> None:
    for name, path in names.items():
        if not path.exists():
            programs[name](built.watch(side), built.release.possible(built.family.recipe)).keep(path)


def _calm(source: CompanySource, release: Release, out: Path, family: Family, programs: Mapping[str, Callable] = PROGRAMS) -> None:
    """The programs on one company without a change, and what it did by itself."""
    if not (path := out / "natural" / f"{family.company}.json").exists():
        built = untouched(source, family, release)
        _keep(built, "twin", {name: out / name / f"{family.company}.npz" for name in programs}, programs)
        write_json(path, swings(built.full("twin"), homes=built.homes("twin")))


def calibration(rows: Sequence[dict], learned: set[str], release: Release, out: Path, name: str) -> tuple[list[Planted], list[Quiet]]:
    """The cases that set a level, from the companies without a change. The struck ones hold the answers of their twin: only alarms at or before the start are read."""
    said, own, planted, quiet = {}, {}, [], {}
    for row in (r for r in rows if r["family"] in learned):
        company = row["company"]
        if company not in said:
            said[company] = Answers.read(out / name / f"{company}.npz")
            own[company] = tuple(stands_apart(_json(out / "natural" / f"{company}.json"), release, row["recipe"]))
            quiet[company] = Quiet(row["family"], row["recipe"], "own-change" if own[company] else "twin", False, said[company], company, own[company])
        if not own[company] and not row["identical"]:
            planted.append(Planted(row["family"], row["recipe"], row["problem"], row["dose"], row["strength"], 0, (), row["start"] + row["days"],
                                   Times(row["start"], None, None, None, None, None), said[company], said[company], company))
    return planted, list(quiet.values())


def set_level(source: CompanySource, release: Release, scored: dict, frozen: dict, out: Path, workers: int) -> dict:
    learned = set(frozen["families"])
    first = {}
    for family in families(release, "development", KEYS["development"], source.drawn and source.drawn.units):
        if family.id in learned:
            first.setdefault(family.company, family)
    with ThreadPool(workers) as pool:
        pool.map(partial(_calm, source, release, out), first.values(), chunksize=1)
    levels = {}
    for name in PROGRAMS:
        planted, quiet = calibration(scored["families"], learned, release, out, name)
        levels[name] = {"level": choose_threshold(planted, quiet, release.false_alarm_budget), "levels": levels_by_count(quiet),
                        "quiet": sum(q.kind == "twin" for q in quiet), "struck": len(planted)}
    if (levels[REGISTERED]["level"], levels[REGISTERED]["levels"]) != (frozen["thresholds"][REGISTERED], frozen["rival_levels"]):
        raise ValueError("the registered program does not come out at its frozen level: these are not the companies that set it")
    return {"what": "The level of an exploratory program, set on the calibration half of the development companies before it met any other. See PROTOCOL.md, section 10.",
            "name": NAME, "stories": {"starts": [changes.TOLD.starts[0], changes.TOLD.starts[-1], changes.STEP], "factors": list(changes.TOLD.factors), "days": changes.TOLD.lasts},
            **levels[NAME]}


def _versions(source: CompanySource, release: Release, out: Path, siblings: list[Family], programs: Mapping[str, Callable] = PROGRAMS) -> None:
    """The programs on a company without a change and on each of its versions with one."""
    _calm(source, release, out, siblings[0], programs)
    twin: dict = {}
    for family in siblings:
        files = {name: out / name / f"{family.id}.npz" for name in programs}
        if not all(p.exists() for p in files.values()):
            _keep(Built.open(source, family, release, twin), "planted", files, programs)


def evaluation(scored: dict, learned: set[str], release: Release, out: Path, name: str) -> tuple[list[Planted], list[Quiet]]:
    """The cases of the half on which no level was chosen, from the stored times and this folder's answers. No team is scored here."""
    planted, quiet = [], {}
    for row in (r for r in scored["families"] if r["family"] not in learned):
        company = row["company"]
        if company not in quiet:
            own = tuple(stands_apart(_json(out / "natural" / f"{company}.json"), release, row["recipe"]))
            quiet[company] = Quiet(row["family"], row["recipe"], "own-change" if own else "twin", False, Answers.read(out / name / f"{company}.npz"), company, own)
        if not quiet[company].own and not row["identical"]:
            planted.append(Planted(row["family"], row["recipe"], row["problem"], row["dose"], row["strength"], 0, (), row["start"] + row["days"],
                                   Times(**scored["times"][row["family"]]), Answers.read(out / name / f"{row['family']}.npz"), quiet[company].said, company))
    return planted, list(quiet.values())


# What must come out for the registered program as it is stored, version by version. What concerns teams is not computed again.
OUTCOME = ("alarm", "by_end", "by_end_as_said", "delay", "early", "first", "from_start", "identified", "lucky", "timely", "timely_as_said")


def as_stored(planted: Sequence[Planted], quiet: Sequence[Quiet], scored: dict, level: float) -> None:
    kept = scored["investigators"][REGISTERED]["at_budget"]
    ours = {p.family: judge(p, level) for p in planted}
    stored = {o["family"]: o for o in kept["families"]}
    if ours.keys() != stored.keys() or any(getattr(o, k) != stored[f][k] for f, o in ours.items() for k in OUTCOME):
        raise ValueError("the registered program does not give the outcomes that are stored for it")
    twins = [q for q in quiet if q.kind == "twin"]
    if (sum(first_alarm(q.said, level) is not None for q in twins), len(twins)) != (kept["false_alarms"]["count"], kept["false_alarms"]["of"]):
        raise ValueError("the registered program does not ring on the quiet companies as it is stored")


def _middle(found: list[float]) -> int | None:
    """The middle delay, one never named coming last."""
    half = sorted(found)[(len(found) - 1) // 2] if found else np.inf
    return int(half) if half < np.inf else None


def side_by_side(cases: dict[str, tuple], at: dict[str, float | None], struck: set[str], calm: set[str], draws: int, name: str = NAME, against: str = REGISTERED) -> dict:
    """Each program's own row on some struck versions and quiet companies, and one of them, the informed one, less another, the registered one, both as said."""
    judged = {n: {p.family: (p, judge(p, at[n])) for p in planted if p.family in struck} for n, (planted, _) in cases.items()}

    def less(field: str, readable: bool) -> dict | None:
        gain: dict[str, list[float]] = {}
        for family, (p, theirs) in judged[against].items():
            if counted(p) or not readable:
                gain.setdefault(p.cluster, []).append(float(getattr(judged[name][family][1], field)) - float(getattr(theirs, field)))
        return {**family_interval(gain, draws), "versions": sum(map(len, gain.values()))} if gain else None
    return {"own": {n: {**on_companies(*cases[n], at[n], struck, calm, draws),
                        "middle_delay": _middle([np.inf if o.delay is None else o.delay for p, o in judged[n].values() if counted(p)])} for n in cases},
            f"{'informed' if name == NAME else name}_less_{'registered' if against == REGISTERED else 'informed' if against == NAME else against}": {"timely": less("timely_as_said", True), "by_end": less("by_end_as_said", False)}}


def develop(source: CompanySource, release: Release, scored: dict, frozen: dict, level: dict, out: Path, workers: int) -> dict:
    """The comparison that section 10 of the protocol specified for the evaluation half of the development companies."""
    learned, built = set(frozen["families"]), {f["family"] for f in scored["families"]}
    drawn = [f for f in families(release, "development", KEYS["development"], source.drawn and source.drawn.units) if f.id in built - learned]
    with ThreadPool(workers) as pool:
        pool.map(partial(_versions, source, release, out), companies(drawn), chunksize=1)
    cases = {n: evaluation(scored, learned, release, out, n) for n in PROGRAMS}
    at, steps = {REGISTERED: frozen["thresholds"][REGISTERED], NAME: level["level"]}, {REGISTERED: frozen["rival_levels"], NAME: level["levels"]}
    as_stored(*cases[REGISTERED], scored, at[REGISTERED])
    side = {f.id: f.shown for f in drawn}
    everyone = {p.family: p for p in cases[NAME][0]}, {q.cluster for q in cases[NAME][1] if q.kind == "twin"}
    shown = {f: p for f, p in everyone[0].items() if side[f] == "planted"}, {f.company for f in drawn if f.shown == "twin"} & everyone[1]
    draws, out_ = release.resamples, {}
    for what, (struck, calm) in (("all versions", everyone), ("as a model is shown them", shown)):
        read = partial(side_by_side, cases, struck=set(struck), calm=calm, draws=draws)
        out_[what] = {
            "own_level": read(at),
            "by_problem": {p: side_by_side(cases, at, {f for f, c in struck.items() if c.problem == p}, calm, draws) for p in sorted({c.problem for c in struck.values()})},
            "matched": {where: {m: {"rate": k / n, **read({name: level_for(k / n, steps[name]) for name in PROGRAMS})} for m, (k, n) in rates.items()} for where, rates in RATES.items()}}
    return {"status": "exploratory, after the first sealed reading; open development companies, the half on which no level was chosen", "levels": at, **out_}


class Beside(Split):
    """A run, with the answers of the exploratory program kept in a folder of their own."""

    def __init__(self, directory: Path, answers: Path) -> None:
        super().__init__(directory)
        self._answers = answers

    def says(self, investigator: str, family: str, side: str) -> Answers | None:
        if investigator != NAME:
            return super().says(investigator, family, side)
        path = self._answers / NAME / f"{self.episodes(family)[side]}.npz"
        return Answers.read(path) if path.exists() else None


def _met(source: CompanySource, release: Release, out: Path, need: tuple[Family, str, str], programs: Mapping[str, Callable] = PROGRAMS) -> None:
    family, side, episode = need
    files = {name: out / name / f"{episode}.npz" for name in programs}
    if not all(p.exists() for p in files.values()):
        built = untouched(source, family, release) if side == "twin" else Built.open(source, family, release)
        _keep(built, side, files, programs)


def needed(split: Split, *folders: Path) -> list[tuple[Family, str, str]]:
    """Every quiet company of a run and every changed one that a language model met in one of these folders: its family, its side and its episode."""
    met = {(of["family"], of["side"]) for folder in folders for p in (folder / "episodes").glob("*/*.json") for of in [split.key[p.stem]]}
    needs = []
    for company in split.siblings.values():
        for family, side in [(company[0], "twin"), *((f, "planted") for f in company if (f, "planted") in met)]:
            told = split.families[family]["family"]
            needs.append((Family(**{**told, "plant": Plant(**told["plant"])}), side, split.episodes(family)[side]))
    return needs


def answer(source: CompanySource, run: Path, out: Path, workers: int, *others: Path) -> None:
    """Both programs on every quiet company of a run and on every changed one that a language model met. The registered one must say what is
    stored for it, in the run and in any `others` that met the same companies."""
    split = Split(run)
    needs = needed(split, run, *others)
    with ThreadPool(workers) as pool:
        pool.map(partial(_met, source, split.release, out), needs, chunksize=1)
    for folder in (run, *others):
        for *_, episode in needs:
            ours, stored = (Answers.read(of / REGISTERED / f"{episode}.npz") for of in (out, folder / "programs"))
            if not all(np.array_equal(getattr(ours, k), getattr(stored, k)) for k in ("level", "what", "since", "teams", "alarm", "chances")):
                raise ValueError(f"the registered program does not say of {episode} what was stored: this is not the company that was met")


def compare(run: Path, out: Path, level: dict, frozen: dict) -> dict:
    """The tables of the registered comparison with both programs, on the companies that the language models met.

    Both programs are at levels set on the same development companies. What is readable is as the rehearsal was scored."""
    split = Beside(run, out)
    times = split.times(_json(run / "results.json")["frozen"]["levels"])
    models = [n for n in ("opus-graded", "sonnet-graded", "haiku-graded") if n in split.investigators()]
    cases = {n: split.cases(n, times, "evaluation") for n in (*models, REGISTERED, NAME)}
    struck, calm = {p.family for p in cases[models[0]][0]}, {q.cluster for q in cases[models[0]][1] if q.kind == "twin"}
    at = {**dict.fromkeys(models), REGISTERED: frozen["thresholds"][REGISTERED], NAME: level["level"]}
    steps = {REGISTERED: frozen["rival_levels"], NAME: level["levels"]}
    draws = split.release.resamples
    problems = {p.family: p.problem for p in cases[NAME][0]}
    by = lambda name: {what: on_companies(*cases[name], at[name], {f for f in struck if problems[f] == what}, calm, draws)["timely"] for what in sorted({problems[f] for f in struck})}  # noqa: E731
    return {"status": "exploratory, after the first sealed reading; open companies of the rehearsal", "level": {n: at[n] for n in PROGRAMS},
            "own_rate": {n: on_companies(*cases[n], at[n], struck, calm, draws) for n in at}, "timely_by_problem": {n: by(n) for n in at},
            "against": {name: {score: {m: primary(*cases[m], name, cases[name], steps[name], draws, second=second) for m in models}
                               for score, second in (("timely", False), ("by_end", True))} for name in PROGRAMS}}


def beside(run: Path, models: Sequence[str], out: Path, level: dict) -> dict[str, dict]:
    """Each model of a scored run against both programs: at the model's rate of false alarms, on both headlines, and at the programs' own levels on the
    companies that it met. Totals only. The registered program's half must be what the run's `results.json` holds."""
    split, scored = Beside(run, out), _json(run / "results.json")
    frozen, times, draws = scored["frozen"], split.times(scored["frozen"]["levels"]), split.release.resamples
    programs = {n: split.cases(n, times, "evaluation") for n in PROGRAMS}
    at, steps = {REGISTERED: frozen["thresholds"][REGISTERED], NAME: level["level"]}, {REGISTERED: frozen["rival_levels"], NAME: level["levels"]}
    found = {}
    for model in models:
        mine = split.cases(model, times, "evaluation")
        struck, calm = {p.family for p in mine[0]}, {q.cluster for q in mine[1] if q.kind == "twin"}
        own = {n: json.loads(json.dumps(on_companies(*programs[n], at[n], struck, calm, draws))) for n in PROGRAMS}
        rows: dict = {}
        for score, second in (("in_time", False), ("before_the_end", True)):
            rows[score] = {}
            for n in PROGRAMS:
                scorers = primary(*mine, n, programs[n], steps[n], draws, second=second)
                counts = contrast(mine, programs[n], steps[n], at[n], second, draws)
                if n == REGISTERED and scorers != scored["primary_by_end" if second else "primary"][model] or counts["interval"] != {k: scorers[k] for k in ("low", "high")}:
                    raise ValueError(f"the registered comparison of {model} does not come out as it was read")
                rows[score][n] = {**{k: counts[k] for k in ("families", "model", "matched", "value", "interval", "joint", "model_only", "program_only")},
                                  "false_alarms": scorers["rival_false_alarms"]["same_companies"], "rate_on_development_twins": scorers["rival_calibration_rate"]}
            if rows[score][NAME]["families"] != rows[score][REGISTERED]["families"]:
                raise ValueError(f"the two programs did not meet the same companies as {model}")
        # The first run was read before the scorer wrote this row (section 10, 25 December, 05:59 UTC).
        if "same_companies" in scored and own[REGISTERED] != scored["same_companies"][model][REGISTERED]:
            raise ValueError(f"the registered program's own row beside {model} does not come out as it was read")
        rang = sum(first_alarm(q.said, None) is not None for q in mine[1] if q.kind == "twin")
        found[model] = {"struck": len(struck), "quiet": len(calm), "false_alarms": rang, **rows, "own_level": own}
    return found


def sealed(config: Path, first: Path, second: Path, frozen: Path, key: bytes, out: Path) -> None:
    """Refuse anything but the two sealed runs as they were read, and a second computation."""
    release = Release.read(config)
    for run, (digest, _) in zip((first, second), READ, strict=True):
        committed(config, release, run, frozen, key)
        if hashlib.sha256((run / "results.json").read_bytes()).hexdigest() != digest:
            raise ValueError(f"{run} does not hold the results that were read")
        if out.resolve().is_relative_to(run.resolve()):
            raise ValueError("nothing is written into a sealed run")
    if (out / "sealed.json").exists():
        raise ValueError("this was computed already, and is computed once")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("level", "development", "rehearsal", "sealed"))
    parser.add_argument("--scored", type=Path, help="results.json of the development companies")
    parser.add_argument("--frozen", type=Path, help="the levels frozen from them")
    parser.add_argument("--run", type=Path, help="the folder of the open rehearsal, or of the first sealed run")
    parser.add_argument("--second", type=Path, help="the folder of the second sealed run")
    parser.add_argument("--key-file", type=Path, help="the sealed split's secret, to show that these are its companies")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--stores", type=Path, default=Path("/tmp"))
    a = parser.parse_args()
    release = Release.read(ROOT / "releases" / "panel.json")
    if a.command == "rehearsal" and a.run.name != "rehearsal":
        parser.error("this command reads the open rehearsal and no other run")
    if a.command == "sealed":
        if a.second is None or a.key_file is None:
            parser.error("the sealed companies need both runs and the key")
        sealed(ROOT / "releases" / "panel.json", a.run, a.second, a.frozen, a.key_file.read_bytes().strip(), a.out)
    with Engine(binary(), builds=a.workers, stores=a.stores, checkout=a.checkout) as engine, drawn_from(engine, release.populations, a.checkout) as source:
        if a.command == "level":
            found = set_level(source, release, _json(a.scored), _json(a.frozen), a.out / "calibration", a.workers)
            write_json(LEVEL, found)
            print("level", found["level"], "SHA-256", hashlib.sha256(LEVEL.read_bytes()).hexdigest())
        elif a.command == "development":
            write_json(a.out / "development.json", develop(source, release, _json(a.scored), _json(a.frozen), _json(LEVEL), a.out / "development", a.workers))
        elif a.command == "sealed":
            answer(source, a.run, a.out / "sealed", a.workers, a.second)
            write_json(a.out / "sealed.json", {"status": "exploratory, after both sealed readings; totals only", "computed_from": [digest for digest, _ in READ],
                                               "level_sha256": hashlib.sha256(LEVEL.read_bytes()).hexdigest(),
                                               "models": {m: row for run, (_, models) in zip((a.run, a.second), READ, strict=True)
                                                          for m, row in beside(run, models, a.out / "sealed", _json(LEVEL)).items()}})
        else:
            answer(source, a.run, a.out / "rehearsal", a.workers)
            write_json(a.out / "rehearsal.json", compare(a.run, a.out / "rehearsal", _json(LEVEL), _json(a.frozen)))


if __name__ == "__main__":
    main()
