"""A made-up file of totals of the other makers' run: its shape, and nobody's numbers. For the tests, and to look at the page as it
will stand once that run is read:

    python3 tests/made_up_second_run.py <folder> [seed | won | lost]        # then: python -m topaus_bench.replay show <folder>
    python3 tests/made_up_second_run.py <folder> words        # <folder>/1, <folder>/2 …: pages that together print every wording

`words` is what the browser check looks at: no seed is trusted to print a wording. The names say that it is made up, and it is never written into `site/`."""
from __future__ import annotations

import json
import random
import sys
import tempfile
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"sol-graded": "Made-up Sol", "astra-graded": "Made-up Astra", "luna-graded": "Made-up Luna", "helium-graded": "Made-up Helium"}
RIVAL = "change-posterior"
BEST = (RIVAL, "team-detector", "linear-reader")        # the program that may stand as the best of the first look: the rival itself, or another
KINDS = {"delivery-shock": 9, "service-shock": 7, "customers-harder-to-keep": 6, "market-turns-cold": 5, "sales-stop-closing": 3, "fewer-projects": 1}


# How one comparison can come out: which side is ahead, and whether that stands alone and with the others of its table read together.
OUTCOMES = ((0, False), (1, True), (1, False), (-1, True), (-1, False))


def every_wording(first: dict) -> list[dict]:
    """Runs that together bring every outcome to every table that has a word for it, and every program to the place of the best. The outcomes
    go round, so no wording waits for a seed."""
    return [made_up(first, seed, turn=seed) for seed in range(len(BEST))]


def made_up(first: dict, seed: int = 0, lean: float = 0.0, turn: int | None = None) -> dict:
    """Totals with the shape of the real file. `lean` moves every comparison one way: +1 all for the first named, -1 all against.
    With `turn` the outcome of each comparison is set, one after the other in each table, beginning at that one."""
    from topaus_bench import story

    draw = random.Random(seed)
    outcome = lambda place: None if turn is None else OUTCOMES[(turn * 3 + place) % len(OUTCOMES)]  # noqa: E731
    sizes = {"sol-graded": (112, 89, 116), "astra-graded": (40, 31, 38), "luna-graded": (110, 87, 115)}
    size = lambda s, r, q: {"companies": s + q, "struck": s, "quiet": q, "struck_and_readable": r}  # noqa: E731
    count = lambda of: {"count": draw.randint(0, of), "of": of}  # noqa: E731
    share = lambda c: c | {"share": c["count"] / c["of"], "low": max(0.0, c["count"] / c["of"] - 0.1), "high": min(1.0, c["count"] / c["of"] + 0.1)}  # noqa: E731

    def two(of: int, wanted: tuple[int, bool] | None = None) -> tuple[dict, dict, float, list, list]:
        a, b = count(of), count(of)
        if wanted:
            (ahead, together), few = wanted, draw.randint(0, of // 3)
            a, b = ({"count": n, "of": of} for n in {0: (few + 1, few), 1: (of, few), -1: (few, of)}[ahead])
            gap = 100 * (a["count"] - b["count"]) / of
            half = abs(gap) * (2 if not ahead else 0.5 if together else 0.8)      # the wider range is half as wide again
            return a, b, gap, [gap - half, gap + half], [gap - 1.5 * half, gap + 1.5 * half]
        if lean:
            a, b = ({"count": n, "of": of} for n in ((of, 0) if lean > 0 else (0, of)))
        gap, half = 100 * (a["count"] - b["count"]) / of, draw.uniform(1, 25)
        if not lean and draw.random() < 0.4:
            half = abs(gap) / 1.2           # its own range leaves zero out, and the wider one does not
        return a, b, gap, [gap - half, gap + half], [gap - 1.5 * half, gap + 1.5 * half]

    clear = lambda low, high: low > 0 or high < 0  # noqa: E731

    def against(of: int, quiet: int, place: int) -> dict:
        a, b, gap, alone, wide = two(of, outcome(place))
        return {"model": a, "program": b, "difference_points": gap, "interval_95_points": alone, "interval_95_three_together_points": wide, "excludes_zero": clear(*alone),
                "excludes_zero_three_together": clear(*wide), "program_false_alarms_same_companies": count(quiet), "only_the_model": 1, "only_the_program": 1}

    def pair(x: str, y: str, of: int, quiet: int, place: int) -> dict:
        a, b, gap, alone, wide = two(of, outcome(place))
        return {"first": x, "second": y, "primary": {"first": a, "second": b, "difference_points": gap, "interval_95_points": alone, "excludes_zero": clear(*alone)},
                "false_alarms": {"first": draw.randint(0, quiet), "second": draw.randint(0, quiet), "of": quiet}, "together": {"low": wide[0], "high": wide[1], "excludes_zero": clear(*wide), "computed": "made up"},
                "say": "cannot be told apart" if not clear(*wide) else "first named more" if gap > 0 else "second named more", "would_stand_with_all_twelve": draw.random() < 0.5 if turn is None else (turn + place) % 2 == 0}

    four = lambda s, r, q, mark=lambda c: c: {"primary": mark(count(r)), "second": mark(count(s)), "false_alarms": mark(count(q)), "alarms_before_the_start": mark(count(s))}  # noqa: E731
    three = [m for m in NAMES if m != "helium-graded"]
    models = {}
    for place, m in enumerate(three):
        s, r, q = sizes[m]
        models[m] = {"name": NAMES[m], "primary": {"own": share(count(r)), "against_the_program": against(r, q, place)}, "second": {"own": share(count(s)), "first_named_on_the_last_day": 0, "against_the_program": against(s, q, place)},
                     "false_alarms": share(count(q)), "alarms_before_the_start": share(count(s)), "middle_company": {"looks": draw.randint(5, 90), "tokens_read": draw.randint(10**5, 10**7), "tokens_written": draw.randint(10**4, 10**5), "minutes": draw.uniform(2, 40)},
                     "episodes": s + q, "ended_at_the_last_day": s + q, "met": size(s, r, q), "program_at_its_frozen_level_as_said": four(s, r, q)}
    kinds = [{"problem": p, "name": story.SHORT[p], "of": n, "model": draw.randint(0, n), "program": draw.randint(0, n), "other_models": {m: draw.randint(0, n) for m in three[1:]}} for p, n in KINDS.items()]
    named = {**{m: v["name"] for m, v in first["models"].items()}, **{m: NAMES[m] for m in three}}
    best = draw.choice(BEST) if turn is None else BEST[turn]
    program = first["program"]["name"]
    exact = lambda c: c | {k: v for k, v in share(c).items() if k in ("low", "high")}  # noqa: E731
    return {
        "what": "Second sealed run of the benchmark, read once on 1 January 2000: other makers' models on the companies of the first. Totals only: nothing here is about one company. MADE UP.",
        "read_at_commit": "0" * 40, "results_sha256": "0" * 64, "counts": {"companies_met_by_each_model": 77, "struck": 40, "quiet": 37, "struck_and_readable": 31}, "models": models,
        "model_against_model": [pair(a, b, 31, 37, place) for place, (a, b) in enumerate(combinations(three, 2))],
        "program": {"name": program, "at_its_frozen_level": {k: share(v) for k, v in four(40, 31, 37).items()}},
        "sooner": {"model": three[0], "status": "made up", "same_companies": [], "by_problem": kinds},
        "across_runs": {"note": "made up", "pairs": [pair(a, b, 31, 37, place) for place, (a, b) in enumerate((a, b) for a in three for b in first["models"])]},
        "both_runs": {"note": "made up", "counts": size(40, 31, 37), "rows": {m: {"name": n} | four(40, 31, 37) for m, n in {**named, RIVAL: program}.items()}},
        "first_look": {"note": "made up", "model": "helium-graded", "best_program_there": best, "counts": size(18, 13, 22),
                       "rows": {k: {"name": n} | four(18, 13, 22, exact) for k, n in {"helium-graded": NAMES["helium-graded"], best: program if best == RIVAL else best.replace("-", " ").capitalize(), RIVAL: program}.items()}},
        "episodes": {m: losses(draw) for m in NAMES},
    }


def losses(draw: random.Random) -> dict[str, int]:
    """What one model's record of lost watches can say: each company given up was lost twice, every other one once."""
    again, gone, waiting = draw.randint(0, 5), draw.randint(0, 3), draw.randint(0, 1)
    return {"kept": draw.randint(20, 228), "lost": again + 2 * gone + waiting, "companies": again + gone + waiting, "met_again": again, "given_up": gone, "waiting": waiting, "foreign_tool": 0}


def main() -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from topaus_bench import replay

    out, asked = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "0"
    first = json.loads(replay.FIRST.read_text(encoding="utf-8"))
    if asked == "words":
        runs = {out / str(n): run for n, run in enumerate(every_wording(first), 1)}
    else:
        runs = {out: made_up(first, lean={"won": 1.0, "lost": -1.0}[asked]) if asked in ("won", "lost") else made_up(first, int(asked))}
    with tempfile.TemporaryDirectory() as folder:
        replay.SECOND, replay.THIRD = Path(folder) / "second-run.json", Path(folder) / "no-third-run.json"
        for where, run in runs.items():
            replay.SECOND.write_text(json.dumps(run), encoding="utf-8")
            replay.build(replay.RECORDINGS, where)
            print(where / "index.html")


if __name__ == "__main__":
    main()
