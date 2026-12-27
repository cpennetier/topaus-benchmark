"""The table of the longer prompt as a program: it uses the numbers that the model is given, sees only the past, and raises one alarm."""
import json
import re
from pathlib import Path

import numpy as np
import pytest
from fake import FakeCompanies
from test_ablations import SIBLINGS, acting
from test_versions import replace

from topaus_bench import by_table as program
from topaus_bench.by_table import CHECK, NAME, Beside, answer, by_table, first, passes, printed
from topaus_bench.design import KEYS, families
from topaus_bench.results import Split
from topaus_bench.run import Plan, run_split
from topaus_bench.signals import Watch
from topaus_bench.versions import compare, table, watched


def steady(rate, chance, days=720, places=1):
    """One event every `rate` days, among `chance` chances a day."""
    events = np.zeros((places, days))
    events[:, ::rate] = 1
    return events, np.full((places, days), float(chance))


def test_its_table_is_the_one_the_model_reads():
    text = (Path(__file__).parents[1] / "prompts" / "method.md").read_text()
    expected, *columns = printed()
    assert len(expected) == 12 and expected.tolist() == sorted(expected) and [c[5] for c in columns] == [25, 29, 32, 0] and columns[3][:5].tolist() == [-1] * 5
    for row in zip(expected, *columns, strict=True):
        cells = [str(int(v)) for v in row if v >= 0]
        assert re.search(r"^ +" + r" +".join(cells) + (r" +cannot be told" if row[-1] < 0 else "") + "$", text, re.M), row


def test_a_count_must_pass_the_table_and_be_worse_by_half():
    events, chances = steady(3, 1)                          # ten events in thirty days
    assert passes("customers-harder-to-keep", events, chances, 330) is None
    events[0, 300:324] = 1                                  # 26 or more where 10 were expected: 25 are asked for
    assert passes("customers-harder-to-keep", events, chances, 330) == (300, (0,))
    # The same count of one team among many must reach 32, and it does not.
    many, among = steady(3, 1, places=11)
    many[4, 300:324] = 1
    assert passes("delivery-shock", many, among, 330) is None
    many[4, 300:330] = 2
    assert passes("delivery-shock", many, among, 330) == (300, (4,))
    # A count that should fall: none where ten were expected.
    empty, chance = steady(3, 1)
    empty[0, 300:] = 0
    assert passes("sales-stop-closing", empty, chance, 330) == (300, (0,)) and passes("sales-stop-closing", empty, chance, 315) is None


def test_a_market_figure_below_half_is_an_alarm_by_itself_and_not_before_day_120():
    figures = [(0, 1.0), (80, 0.4), (160, 0.9), (240, 0.44), (320, 0.1)]
    assert first({}, figures, True, 720) == program.Alarm(255, "market-turns-cold", 240, ())
    assert first({}, figures, False, 720) is None and first({}, figures[:3], True, 720) is None
    # On the day of a figure nobody has seen it yet.
    assert first({}, [(0, 1.0), (150, 0.1)], True, 720).day == 165


def test_it_uses_nothing_later_than_the_day():
    source = FakeCompanies()
    whole = Watch(source.record("x", 1, 360, None, "twin"), range(90, 361))
    for day in (200, 300):
        cut = by_table(Watch(source.record("x", 1, day, None, "twin"), range(90, day + 1)), ("delivery-shock",))
        said = by_table(whole, ("delivery-shock",))
        assert all(np.array_equal(getattr(cut, k), getattr(said, k)[:day - 89]) for k in ("alarm", "what", "since"))


def test_it_stands_beside_the_words_on_the_companies_they_met(tmp_path):
    out, names = tmp_path / "rehearsal", ("loud", "still")
    release = replace(SIBLINGS, recipes={"fake": 2}, siblings={**SIBLINGS.siblings, "companies": {"rehearsal": 8, "development": 8}})
    for split, where, models in (("development", tmp_path / "development", {}), ("rehearsal", out, {"loud": acting("always"), "still": acting("never")})):
        assert run_split(FakeCompanies(), Plan(release, split, KEYS[split], True, models, where), list(families(release, split, KEYS[split])), {"engine": "fake"})
    for path in (out / "episodes").glob("*/*.json"):
        episode = json.loads(path.read_text())
        path.write_text(json.dumps(episode | {"session": {**episode["session"], "turns": [], "ended": "finished"}}))
    levels = Split(tmp_path / "development").levels()
    split = Beside(out, tmp_path / NAME)
    answer(FakeCompanies(), split, "loud", tmp_path / NAME, 2)
    assert {p.stem for p in (tmp_path / NAME).glob("*.npz")} == {p.stem for p in (out / "episodes" / "loud").glob("*.json")}
    loud, ours = (watched(split, n, levels) for n in ("loud", NAME))
    result = compare(loud, ours, 100)
    assert loud.keys() == ours.keys() and result["middle"] == {} and "handled right" in table({"names": ["loud", NAME], **result})
    # Another company than the one the run met is refused.
    for path in (tmp_path / NAME).glob("*.npz"):
        path.unlink()
    for path in (out / "programs" / CHECK).glob("*.npz"):
        with np.load(path) as kept:
            np.savez(path, **{**kept, "since": kept["since"] + 1})
    with pytest.raises(ValueError, match="not the company"):
        answer(FakeCompanies(), Beside(out, tmp_path / NAME), "loud", tmp_path / NAME, 1)
