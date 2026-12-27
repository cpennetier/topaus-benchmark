"""The two programs that look every day: the formulas against sums done by hand, the promise about false alarms on streams
made for it, and that both find what is there."""
from dataclasses import replace

import numpy as np
import pytest
from fake import FakeCompanies
from scipy.integrate import quad
from scipy.stats import binom, gamma, poisson

from topaus_bench import changes, results
from topaus_bench.answers import Answers
from topaus_bench.design import Plant
from topaus_bench.record import Record
from topaus_bench.signals import Watch

DAYS = range(90, 721)


class Streams(Watch):
    """A watch over counts made by hand instead of a record."""

    def __init__(self, found, days=DAYS, figures=((), ())):
        super().__init__(Record(720, {}), days)
        self._found, self.figures = found, tuple(np.asarray(v, dtype=float) for v in figures)
        self.size = 1 + max(max(teams) for teams, *_ in found.values())

    def counts(self, problem):
        return self._found[problem]


def stream(events, chances, teams=(-1,), born=None):
    events = np.atleast_2d(events).astype(float)
    return list(teams), np.zeros(len(events), int) if born is None else np.asarray(born), events, np.broadcast_to(np.asarray(chances, float), events.shape).copy()


def test_the_evidence_is_the_ratio_of_two_averages_over_the_usual_rate():
    x = np.random.default_rng(0).poisson(0.4, 720)
    x[:3] = 0, 0, 2                                     # the first event comes on day 2: three days and two events make the guess
    counts = changes._Counts(Streams({"unit-under-load": stream(x, 1)}), "unit-under-load")
    day, start, times = np.array([140]), 120, 2.5
    guess = gamma(2, scale=1 / 3).pdf
    like = lambda rate, times: np.exp(poisson.logpmf(x[3:start], rate).sum() + poisson.logpmf(x[start:140], times * rate).sum())  # noqa: E731
    changed, same = (quad(lambda r, t=t: guess(r) * like(r, t), 0, 5, points=[0.4], epsabs=0, epsrel=1e-10)[0] for t in (times, 1))
    assert counts.changed(start, day, np.array([times]))[0, 0, 0] == pytest.approx(np.log(changed / same), rel=1e-6)
    assert counts.against_best(day)[0, 0] == pytest.approx(np.log(same / like(x[3:140].mean(), 1)), rel=1e-6)


def test_a_change_that_ends_is_the_same_ratio_with_the_usual_rate_after_it():
    x = np.random.default_rng(0).poisson(0.4, 720)
    x[:3] = 0, 0, 2
    counts = changes._Counts(Streams({"unit-under-load": stream(x, 1)}), "unit-under-load")
    guess, start = gamma(2, scale=1 / 3).pdf, 120
    for day in (140, 300, 301, 420):
        end = min(day, start + 180)
        like = lambda rate, times, end=end, day=day: np.exp(  # noqa: E731
            poisson.logpmf(np.concatenate([x[3:start], x[end:day]]), rate).sum() + poisson.logpmf(x[start:end], times * rate).sum() + 80)
        changed, same = (quad(lambda r, t=t: guess(r) * like(r, t), 0.05, 2, points=[0.3, 0.4, 0.5], epsabs=0, epsrel=1e-10, limit=200)[0] for t in (2.5, 1))
        assert counts.changed(start, np.array([day]), np.array([2.5]), 180)[0, 0, 0] == pytest.approx(np.log(changed / same), rel=1e-5)
    # Until it ends it is the change that stays.
    days = np.arange(121, 301)
    assert np.allclose(counts.changed(start, days, np.array([1.5, 8.0]), 180), counts.changed(start, days, np.array([1.5, 8.0])))


def test_the_published_figures_of_a_market_that_recovers():
    """Against the two likelihoods written out, the usual level at its best fit under each."""
    out, rng = np.arange(0, 720, 90), np.random.default_rng(5)
    y, day, start, drop = rng.normal(0, 0.15, len(out)), 700, 200, np.log(0.4)
    struck = (out >= start) & (out < start + 180) & (out < day)
    miss = lambda v: ((v - v.mean()) ** 2).sum() / (2 * 0.15**2)  # noqa: E731
    seen = y[out < day]
    expected = miss(seen) - miss(seen - drop * struck[out < day])
    watch = Streams({"market-turns-cold": stream(np.zeros(720), 1)}, figures=(out, y))
    assert struck.sum() == 2 and changes._indicator(watch, start, np.array([day]), np.array([0.4]), 180)[0, 0] == pytest.approx(expected)


def test_the_informed_program_is_what_the_protocol_specified():
    told = changes.TOLD
    assert (told.starts[0], told.starts[-1], len(told.starts), told.factors, told.lasts) == (120, 450, 67, (1.5, 1.8, 2.5, 3.5, 5.0, 8.0), 180) and told.among == 67 * changes.STEP
    assert "between day 120 and day 450" in (words := (results.Path(changes.__file__).parents[2] / "prompts" / "watch.md").read_text()) and "one and a half times" in words and "half a year" in words
    # With nothing to read: no change before the window, half the companies after it. The registered program spreads its guess over the whole watch.
    empty = Watch(Record(720, {}), [90, 120, 121, 451, 720])
    assert changes.informed(empty, ("delivery-shock",)).chances[:, 1] == pytest.approx([0, 0, 0.5 / 67, 0.5, 0.5])


def test_a_late_run_of_events_is_no_change_to_a_program_that_knows_the_window():
    x = np.random.default_rng(11).poisson(np.where(np.arange(720) >= 660, 1.2, 0.4))
    watch = Streams({"unit-under-load": stream(x, 1)})
    free, told = (program(watch, ("unit-under-load",)).chances[-1, 1] for program in (changes.posterior, changes.informed))
    assert free > 0.95 and told < 0.6
    # The same run inside the window is found by both.
    x = np.random.default_rng(11).poisson(np.where((np.arange(720) >= 300) & (np.arange(720) < 480), 1.2, 0.4))
    watch = Streams({"unit-under-load": stream(x, 1)})
    free, told = (program(watch, ("unit-under-load",)) for program in (changes.posterior, changes.informed))
    at = 480 - 90
    assert min(free.chances[at, 1], told.chances[at, 1]) > 0.99 and abs(told.since[at] - 300) <= 10 and told.chances[-1, 1] > 0.99


def test_the_groups_are_every_group_weighed_at_once():
    place = np.random.default_rng(1).normal(0, 2, (4, 1, 1))
    whole = [[i for i in range(4) if g >> i & 1] for g in range(16)]
    weight = [0.3 ** len(g) * 0.7 ** (4 - len(g)) for g in whole]
    each = [w * np.exp(place[g].sum()) for g, w in zip(whole, weight, strict=True)]
    assert changes._groups(place, 0.3, None)[0, 0] == pytest.approx(np.log(sum(each)))
    assert changes._groups(place, 0.3, np.array([4]))[0, 0] == pytest.approx(np.log(sum(each[1:]) / sum(weight[1:])))
    assert changes._groups(place, 1.0, None)[0, 0] == pytest.approx(place.sum())


@pytest.mark.parametrize("draw,chances", [
    (lambda rng, rate: rng.poisson(rate, 720), 1),
    (lambda rng, rate: rng.binomial(20, min(rate, 0.6), 720), 20)], ids=["poisson", "binomial"])
def test_the_bet_keeps_its_promise_whatever_the_usual_rate(draw, chances):
    """On companies that never change, watched every day, at most a tenth are ever alarmed. No level was chosen anywhere."""
    rang, rng, n = 0, np.random.default_rng(7), 150
    for _ in range(n):
        rate = np.exp(rng.uniform(np.log(0.005), np.log(2)))
        rang += changes.betting(Streams({"unit-under-load": stream(draw(rng, rate), chances), "fewer-projects": stream(draw(rng, rate), chances)}),
                                ("unit-under-load", "fewer-projects")).alarm.any()
    assert rang <= binom.ppf(0.999, n, 0.1)


def test_a_test_repeated_every_day_keeps_no_such_promise():
    """The control: an exact test at one in ten, asked every day of the same calm streams, rings in most of them."""
    rng, rang = np.random.default_rng(7), 0
    for _ in range(60):
        rang += (Streams({"unit-under-load": stream(rng.poisson(0.5, 720), 1)}).together("unit-under-load").reading > 1.2816).any()
    assert rang > 30


def test_the_bet_keeps_its_promise_over_teams_born_while_it_runs():
    rng, rang = np.random.default_rng(8), 0
    for _ in range(60):
        born = np.sort(rng.integers(0, 500, 6))
        events = rng.poisson(rng.uniform(0.02, 1, (6, 1)), (6, 720)) * (np.arange(720) >= born[:, None])
        found = stream(events, 1, range(6), born)
        found[3][:] = np.arange(720) >= born[:, None]
        rang += changes.betting(Streams({"unit-under-load": found}), ("unit-under-load",)).alarm.any()
    assert rang <= binom.ppf(0.999, 60, 0.1)


def test_the_chances_are_right_as_often_as_they_say_on_companies_drawn_from_their_own_story():
    rng, said, true = np.random.default_rng(9), [], []
    for i in range(160):
        x, day = np.full(720, 0.3), 720
        if i % 2:
            day = int(rng.integers(90, 720))
            x[day:] *= rng.choice(changes.FACTORS)
        found = changes.posterior(Streams({"unit-under-load": stream(rng.poisson(x), 1)}, range(120, 721, 60)), ("unit-under-load",))
        said.append(1 - found.chances[:, 0])
        true.append(day < found.days)
    said, true = np.concatenate(said), np.concatenate(true)
    for low, high in ((0, 0.15), (0.15, 0.6), (0.6, 1.01)):
        some = (said >= low) & (said < high)
        assert some.sum() > 60 and abs(said[some].mean() - true[some].mean()) < 0.12


def test_a_cold_market_is_told_from_sales_that_stop_closing_by_the_published_figure():
    rng, problems = np.random.default_rng(3), ("market-turns-cold", "sales-stop-closing")
    x = rng.poisson(np.where(np.arange(720) < 300, 1.0, 0.33))
    out = np.arange(0, 720, 30)
    for level, expected in ((np.where(out < 300, 0.0, -1.1), "market-turns-cold"), (np.zeros(len(out)), "sales-stop-closing")):
        watch = Streams({p: stream(x, 1) for p in problems}, figures=(out, level + rng.normal(0, 0.15, len(out))))
        for program in (changes.betting, changes.posterior):
            said = program(watch, problems)
            assert said.problems[said.what[-1]] == expected and said.alarm[-1] and not said.alarm[:200].any()


def test_a_figure_that_only_shifts_its_level_says_nothing_new():
    out, days = np.arange(0, 720, 30), np.arange(301, 721)
    y = np.random.default_rng(4).normal(0, 0.15, len(out))
    low, high = (changes._indicator(Streams({"market-turns-cold": stream(np.zeros(720), 1)}, figures=(out, y + up)), 300, days, np.array([0.5])) for up in (0, 7))
    assert np.allclose(low, high) and (low[:, -1] < 0).all()


def test_both_name_the_teams_and_the_day_and_never_read_ahead():
    record = FakeCompanies().record("fake", 5, 300, Plant("delivery-shock", 1, 200, 90, strength=2.5), "planted")
    for program in (changes.betting, changes.posterior):
        whole = program(Watch(record, range(90, 301)), ("delivery-shock", "unit-under-load"))
        assert whole.named(230) == (1, 3) and abs(whole.since[230 - 90] - 200) <= changes.STEP and whole.problems[whole.what[140]] == "delivery-shock"
        some = program(Watch(record, [90, 150, 230]), ("delivery-shock", "unit-under-load"))
        for field in ("level", "what", "since", "teams", "alarm"):
            assert np.allclose(getattr(some, field), getattr(whole, field)[[0, 60, 140]])


def test_the_chances_add_up_and_survive_the_file(tmp_path):
    said = changes.posterior(Watch(FakeCompanies().record("fake", 5, 270, None, "twin"), range(90, 271)), ("delivery-shock", "hiring-stalls"))
    assert said.columns == ("none", "delivery-shock", "hiring-stalls") and np.allclose(said.chances.sum(axis=1), 1) and said.chances[0].tolist() == [1, 0, 0]
    said = replace(said, alarm=np.arange(181) % 2 == 0)
    said.keep(tmp_path / "a.npz")
    back = Answers.read(tmp_path / "a.npz")
    assert back.columns == said.columns and np.allclose(back.chances, said.chances, atol=1e-6) and (back.alarm == said.alarm).all()


def test_a_record_that_shows_nothing_leaves_what_was_told_before_it():
    said = changes.posterior(Watch(Record(720, {}), [90, 405, 720]), ("delivery-shock",))
    assert said.chances[:, 1] == pytest.approx([0, 0.25, 0.5]) and not said.level.any()


def test_a_run_made_before_these_programs_is_still_read(tmp_path):
    (tmp_path / "programs" / "group-scan").mkdir(parents=True)
    split = results.Split.__new__(results.Split)
    split.directory = tmp_path
    assert "group-scan" in split.investigators() and not {"betting-test", "change-posterior"} & set(split.investigators())
