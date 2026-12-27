"""What a decision costs, on companies made by hand whose cost is known before anything is measured."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest
from fake import ints

from topaus_bench import decisions
from topaus_bench.decisions import Company, Gap, Nobody, Study, choose, later_cuts, measure, part, run, script, spared, summarise, summary, table, taken, threshold
from topaus_bench.record import Record
from topaus_bench.source import DecisionRefused
from topaus_bench.stats import family_quantile

STUDY = Study.read(Path(__file__).parents[1] / "releases" / "decisions.json")
SMALL = replace(STUDY, recipes=("by-hand",), draws=12, resamples=200)
PEOPLE = 100
LEADS = {0: 0, 1: 30, 2: 60, 3: 92}                  # each team's lead, and its first member
KINDS = {0: 0, 1: 0, 2: 1, 3: 3}                     # so people 0-59 build, 60-91 serve and 92-99 sell
BUSY, LEAVING = 77, 41           # who talks most, and who has given notice
WORK, PRICE = 10, 1000           # units a person delivers a day, and cents a unit earns
REFILLED = 200                   # days until the places are filled again


class ByHand:
    """Everybody delivers the same, so a decision costs its people's work until they are replaced."""

    def __init__(self, refuse: int | None = None, half: bool = False, early: bool = False) -> None:
        self.refuse, self.half, self.early, self.asked = refuse, half, early, []

    def record(self, recipe, draw, days, plant, side):
        assert plant is None and side == "twin"
        return self._record(days, [], days)

    def decided(self, recipe, draw, days, script):
        self.asked.append(script)
        gone = [e["act"]["Dismiss"]["person"] for e in script]
        if len(gone) == self.refuse:
            raise DecisionRefused("400 commandRefused: no such person")
        return self._record(days, gone[: len(gone) // 2] if self.half else gone, script[0]["day"], asked=gone)

    def _record(self, days, gone, day, asked=()):
        present = np.full(days, PEOPLE)
        present[day - (3 if self.early else 0):day + REFILLED] -= len(gone)
        every, done = range(days), present * WORK
        pairs = [(BUSY, p, 0, 5) for p in range(20)] + [(p, p + 1, 0, 2) for p in range(PEOPLE - 1)] + [(3, p, 2, 500) for p in range(4, 40)]
        weeks = days // 7 + 1
        left = [(day, p, 1, 0, 0, 2) for p in gone]
        moves = [(50, LEAVING, 0, None, 10_000, None), *left]
        return Record(days, {
            "activity": ints(day=every, what=[1] * days, owner=[2] * days, entity=[0] * days, n=[1] * days, done=done.tolist(), returned=[0] * days, failed=[0] * days),
            "headcount": ints(day=every, present=present.tolist()),
            "finances": ints(day=every, revenue=(done * PRICE).tolist(), cash=(10**9 - np.cumsum(present) * 100).tolist()),
            "queues": ints(day=[0], queue=[0], owner_family=[1], owner=[0], kind=[0]),
            "roster": ints(person=range(PEOPLE), team=[max(t for t, lead in LEADS.items() if lead <= p) for p in range(PEOPLE)]),
            "teams": ints(team=[*LEADS, 9], kind=[*KINDS.values(), 0], lead=[*LEADS.values(), 5], size=[30, 30, 32, 8, 0]),
            "people": ints(**{k: [m[i] for m in moves] for i, k in enumerate(("day", "person", "change", "team", "until", "cause"))}),
            "weekly_contacts": ints(**{k: [row[i] for _ in range(weeks) for row in pairs] for i, k in enumerate(("person_a", "person_b", "channel", "n"))},
                                    week=[w for w in range(weeks) for _ in pairs]),
            "decisions": ints(outcome_day=[day] * len(asked), source=[0] * len(asked), act=[0] * len(asked), target=list(asked),
                              outcome=[int(p not in gone) for p in asked]),
        })


@pytest.fixture
def company():
    return Company.drawn(SMALL, "by-hand", 0)


def chosen(rule, company, study=SMALL):
    return choose(rule, study, company, ByHand().record("by-hand", 0, company.day, None, "twin"))


def test_the_study_as_written_is_the_one_the_brief_asks_for():
    assert (STUDY.first_day, STUDY.last_day, STUDY.horizons) == (120, 450, (90, 180, 360)) and STUDY.draws >= 60
    # A record ends on day 720, so a late decision has no reading at 360 days. Enough early ones must be left.
    for recipe in STUDY.recipes:
        days = [Company.drawn(STUDY, recipe, i).day for i in range(STUDY.draws)]
        assert min(days) >= 120 and max(days) <= 450 and sum(d + 360 <= STUDY.days for d in days) >= 60


@pytest.mark.parametrize("wrong", [{"decisions": {"x": {"among": "somebody"}}}, {"decisions": {"x": {"among": "leads", "share": 0.1}}},
                                   {"decisions": {"x": {"among": "company"}}}, {"last_day": 700}, {"first_day": 20}, {"sizes": (0.0, 0.2, 0.1)}])
def test_a_study_that_cannot_be_run_is_refused(wrong):
    with pytest.raises(ValueError):
        replace(STUDY, **wrong)


def test_the_key_person_is_a_team_lead_drawn_evenly():
    said = [chosen({"among": "leads"}, Company("by-hand", i, i, 200)) for i in range(60)]
    assert {s["people"][0] for s in said} == set(LEADS.values()) and all(s["leads"] == 1 for s in said)


def test_the_most_connected_person_is_the_one_most_people_talk_with(company):
    said = chosen({"among": "connected"}, company)
    # 20 people spoke to them 5 times and two neighbours twice, in each of four weeks. Meetings do not count:
    # person 3 sat in far more of them.
    assert said["people"] == [BUSY] and said["contacts"] == 4 * (20 * 5 + 2 * 2) and said["leads"] == 0


def test_the_ordinary_person_leads_no_team_and_is_not_the_most_connected():
    picked = {chosen({"among": "ordinary"}, Company("by-hand", i, i, 200))["people"][0] for i in range(300)}
    assert not picked & {*LEADS.values(), BUSY, LEAVING} and len(picked) > 60
    assert 5 in picked                                   # the lead of an empty team leads nobody


def test_a_share_is_of_everybody_present_and_a_smaller_one_is_inside_the_larger(company):
    ten, thirty, whole = (chosen(r, company) for r in ({"among": "department", "share": 0.1}, {"among": "department", "share": 0.3}, {"among": "company", "share": 0.1}))
    assert ten["department"] == thirty["department"] and ten["group"] == {"build": 60, "serve": 32}[ten["department"]]
    assert len(ten["people"]) == part(0.1, ten["group"]) and len(thirty["people"]) == part(0.3, ten["group"])
    assert set(ten["people"]) < set(thirty["people"])
    assert len(whole["people"]) == 10 and whole["share"] == 0.1 and LEAVING not in whole["people"]
    drawn = {chosen({"among": "department", "share": 0.1}, Company("by-hand", i, i, 200))["department"] for i in range(40)}
    assert drawn == {"build", "serve"}                   # eight people are too few for a tenth of them


def test_shares_round_to_whole_people():
    assert [part(0.1, n) for n in (3, 10, 14, 15, 25)] == [1, 1, 1, 2, 3]


def test_a_company_without_anybody_to_let_go_says_so(company):
    with pytest.raises(Nobody):
        chosen({"among": "department", "share": 0.1}, company, replace(SMALL, least_department=61))


def test_the_cost_is_the_missing_peoples_work_until_they_are_replaced(company):
    company = replace(company, day=300)
    source = ByHand()
    said = measure(source, SMALL, company)
    whole = said["decisions"]["10% of the company"]
    assert source.asked[-1] == script(whole["people"], 300) and {e["group"] for e in source.asked[-1]} == {1}
    assert said["without"]["90"] == {"people": 100, "work_delivered": 30 * 1000, "revenue": 30 * 1000 * PRICE, "cash": pytest.approx(10**9 - 100 * 100 * (390 - 14.5))}
    assert whole["levels"]["90"]["people"] == 90 and whole["levels"]["90"]["work_delivered"] == 0.9 * 30_000
    # After 200 days the places are filled. The money saved stays.
    assert whole["levels"]["360"]["people"] == 100 and whole["levels"]["360"]["cash"] - said["without"]["360"]["cash"] == pytest.approx(200 * 10 * 100)


def test_equal_sums_reached_by_different_ways_read_equal():
    """A running sum of thirtieths keeps the error of what came before it."""
    mine, other = (ByHand().record("by-hand", 0, 700, None, "twin") for _ in range(2))
    present = np.full(700, 131)
    present[200:400] = np.arange(200) % 7 + 40
    mine, other = (Record(700, {**r.tables, "headcount": ints(day=range(700), present=v)}) for r, v in ((mine, present.tolist()), (other, [131] * 700)))
    raw = [decisions.outcomes(r, ())["people"][579] for r in (mine, other)]
    assert raw[0] != raw[1]
    assert decisions.levels(mine, 400, [180])["180"]["people"] == decisions.levels(other, 400, [180])["180"]["people"] == 131


def test_a_horizon_past_the_record_is_left_out(company):
    assert measure(ByHand(), SMALL, replace(company, day=360))["without"].keys() == {"90", "180", "360"}
    assert measure(ByHand(), SMALL, replace(company, day=361))["without"].keys() == {"90", "180"}


def test_a_refused_or_half_done_decision_is_reported_and_never_counted(company):
    said = measure(ByHand(refuse=10), SMALL, company)["decisions"]["10% of the company"]
    assert said["refused"].startswith("400 commandRefused") and "levels" not in said
    half = measure(ByHand(half=True), SMALL, company)["decisions"]
    assert half["10% of the company"]["refused"] == "the company carried out 5 of 10 dismissals" and "levels" not in half["10% of the company"]
    result = summarise(SMALL, [measure(ByHand(refuse=10), SMALL, company)])
    row = next(d for d in result["decisions"] if d["decision"] == "10% of the company")
    assert row["carried_out"] == 0 and sum(row["refused"].values()) == 1 and not any(c["decision"] == "10% of the company" for c in result["cells"])


def test_an_applied_order_whose_person_did_not_leave_is_not_a_decision_carried_out():
    record = ByHand().decided("by-hand", 0, 300, script([7, 8], 200))
    assert taken(record, [7, 8], 200) is None
    stayed = Record(300, {**record.tables, "people": record.tables["people"].filter(pa.compute.not_equal(record.tables["people"]["person"], 8))})
    assert taken(stayed, [7, 8], 200) == "the company carried out 1 of 2 dismissals"


def test_a_company_that_differs_before_the_decision_stops_the_run(company):
    with pytest.raises(ValueError, match="before the decision"):
        measure(ByHand(early=True), SMALL, company)


def test_gaps_are_read_by_company_with_their_spread():
    said = summary([Gap(f"c{i}", 100 - i, 100) for i in range(11)], 500)
    assert said["difference"]["median"]["value"] == -5 and said["relative"]["median"]["value"] == -0.05
    assert (said["difference"]["p10"], said["difference"]["p90"]) == (-9, -1) and said["difference"]["mean"]["value"] == -5
    assert (said["same"]["count"], said["below"]["count"], said["below"]["of"]) == (1, 10, 11)
    assert said["difference"]["median"]["low"] < -5 < said["difference"]["median"]["high"]
    # A share of nothing, or of a debt, is no number; the difference still is.
    broke = summary([Gap("a", -5, -10), Gap("b", 0, 0)], 50)
    assert broke["relative"] is None and broke["difference"]["values"] == 2 and summary([], 50) is None


def test_a_quantile_resamples_whole_families():
    alone = family_quantile({f"f{i}": [float(i)] for i in range(101)}, 0.5, 2000)
    assert alone["value"] == 50 and 38 <= alone["low"] <= 43 and 57 <= alone["high"] <= 62        # binomial: 50 ± 1.96 × 5.02
    # Ten copies of each value are no new companies: the interval must stay as wide.
    copied = family_quantile({f"f{i}": [float(i)] * 10 for i in range(101)}, 0.5, 2000)
    assert (copied["value"], copied["low"], copied["high"]) == (alone["value"], alone["low"], alone["high"])
    assert family_quantile({"a": [3.0, 1.0, 2.0, 4.0]}, 0.25, 10)["value"] == 1.0
    with pytest.raises(ValueError):
        family_quantile({}, 0.5, 10)


def test_the_threshold_is_the_size_from_which_every_larger_class_shows():
    point = lambda low, p90: {"from": low, "relative": {"p90": p90}}  # noqa: E731
    assert threshold([point(0, 0.1), point(1, -0.1), point(2, 0.0), point(4, -0.2), point(8, -0.3)]) == 4
    assert threshold([point(0, -0.1), point(1, 0.1)]) is None and threshold([]) is None


def test_the_run_writes_one_result_and_goes_on_where_it_stopped(tmp_path):
    source = ByHand()
    result = run(source, SMALL, tmp_path, workers=2)
    built = len(source.asked)
    assert built == 12 * 6 and json.loads((tmp_path / "results.json").read_text()) == json.loads(json.dumps(result))
    (tmp_path / "families" / "by-hand-003.json").unlink()
    assert run(source, SMALL, tmp_path) == result and len(source.asked) == built + 6
    with pytest.raises(ValueError, match="another study"):
        run(source, replace(SMALL, draws=13), tmp_path)
    # For a drawing: the first three companies that carried out every decision, day by day for a year.
    kept = result["followed"]
    assert len(kept) == 3 and [c["company"] for c in kept] == sorted(c["company"] for c in kept)
    for c in kept:
        assert all(len(series) == 365 for d in (c["without"], *c["decisions"].values()) for n, series in d.items() if n in ("work_delivered", "revenue"))
        whole = c["decisions"]["10% of the company"]
        assert whole["work_delivered"][30] == pytest.approx(0.9 * c["without"]["work_delivered"][30], rel=0.01) and whole["let_go"] == 10
    # These companies never cut by themselves, so nothing is spared and nothing brought.
    assert {(c["spared"], c["brought"], c["cut_without_it"]) for c in result["later_cuts"]} == {(0, 0, 0)} and all(c["companies"] for c in result["later_cuts"])
    # Work falls by the share let go while the places are empty, whatever the decision.
    for path in (tmp_path / "families").glob("*.json"):
        company = json.loads(path.read_text())
        for d in company["decisions"].values():
            assert d["levels"]["90"]["work_delivered"] == pytest.approx((1 - d["share"]) * company["without"]["90"]["work_delivered"])
    # Three tenths of the 60 who build are 18 people and of the 32 who serve 10: each department is read on its own.
    split = {c["department"]: c["relative"]["median"]["value"] for c in result["cells"]
             if (c["decision"], c["horizon"], c["outcome"]) == ("30% of a department", 90, "work_delivered") and c["department"]}
    assert split == {"build": pytest.approx(-0.18), "serve": pytest.approx(-0.10)}
    # One person is 1%; a tenth and three tenths of 60 or 32 people are 3, 6, 10 and 18%; a tenth of all is 10%.
    assert {p["from"] for p in result["curve"]} == {0.01, 0.02, 0.04, 0.08, 0.16}
    # Once the places are filled again the head count is the same to the last digit, on a sum of thirtieths too.
    again = [c for c in result["cells"] if (c["department"], c["horizon"], c["outcome"]) == (None, 360, "people")]
    assert len(again) == 6 and all(c["same"]["count"] == c["same"]["of"] for c in again)
    assert {t["from"] for t in result["thresholds"] if t["horizon"] == 90 and t["outcome"] == "people"} == {0.01}
    text = (tmp_path / "table.md").read_text()
    assert table(result) + "\n" == text and "| by-hand | 10% of the company | 12 of 12 | 10 (10 to 10) | 10.0% |" in text


def test_nothing_is_chosen_from_after_the_day(company):
    """The choice is made on the record built to the day, which cannot hold a later one."""
    seen = []

    class Watched(ByHand):
        def record(self, recipe, draw, days, plant, side):
            seen.append(days)
            return super().record(recipe, draw, days, plant, side)

    measure(Watched(), SMALL, company)
    assert seen == [company.day, SMALL.days] and decisions.KEY == b"development"


def test_a_decision_may_spare_a_later_cut_or_bring_one():
    log = Record(720, {"company_log": ints(day=[200, 230, 400, 700], kind=[6, 6, 5, 6], subject=[10, 5, 99, 7])})
    # The day of the decision itself does not count, nor a cut more than a year later.
    assert (later_cuts(log, 200), later_cuts(log, 199), later_cuts(log, 340), later_cuts(log, 400)) == (5, 15, 7, None) and later_cuts(Record(720, {}), 200) == 0

    def company(without, with_, department="build", refused=None):
        return {"recipe": "r", "later_cuts": without, "decisions": {"d": {"refused": refused, "department": department, "later_cuts": with_}}}
    whole, *split = spared([company(40, 0), company(0, 9, "sell"), company(12, 30), company(0, 0), company(None, None), company(50, 0, refused="nobody")], ["d"])
    assert whole == {"recipe": "r", "decision": "d", "department": None, "companies": 4, "cut_without_it": 2, "cut_with_it": 2, "spared": 1, "brought": 1, "people_cut_without_it": 52, "people_cut_with_it": 39}
    assert [(s["department"], s["spared"], s["brought"]) for s in split] == [("build", 1, 0), ("sell", 0, 1)]
