import pyarrow as pa
import pytest
from fake import FakeCompanies, ints

from topaus_bench.env import QUOTE_CHARACTERS, QUOTE_ROWS, Budget, Episode, Refused
from topaus_bench.record import Record
from topaus_bench.sql import Database, Limits

QUIET = {"probability": 0.1, "alarm": False}


def episode(**changes):
    source = FakeCompanies()
    return source, Episode("company-1", (10, 20), lambda d: source.record("x", 1, d, None, "twin"), ("delivery-shock",), **changes)


def test_an_episode_from_first_visit_to_last():
    source, e = episode()
    seen, info = e.reset()
    assert seen["day"] == 10 and seen["last_closed_day"] == 9 and info == {}
    assert {t["table"] for t in seen["tables"]} >= {"activity", "teams", "projects"}
    assert e.step({"type": "report", "report": QUIET}) == ({"accepted": True}, 0.0, False, False, {})
    seen, reward, terminated, truncated, _ = e.step({"type": "advance", "days": 1})
    assert (seen["day"], reward, terminated, truncated) == (20, 0.0, False, False)
    e.step({"type": "report", "report": QUIET})
    assert e.step({"type": "advance", "days": 1})[3] is True
    assert [r.visit for r in e.reports] == [10, 20]
    with pytest.raises(Refused, match="over"):
        e.step({"type": "query", "sql": "SELECT 1"})
    # The engine was asked for each visit's day and never for a later one.
    assert [days for _, days, _ in source.calls] == [10, 20]


def test_the_log_says_what_was_seen_once():
    events = []
    _, e = episode(listen=events.append)
    e.reset()
    for _ in range(2):
        e.step({"type": "report", "report": QUIET})
        e.step({"type": "advance", "days": 1})
    assert [(v["visit"], v["action"]["type"]) for v in events] == [(10, "arrive"), (10, "report"), (20, "arrive"), (20, "report")]
    assert events[2]["observation"]["rows"]["headcount"] == 20 and len(events[2]["observation"]["record"]) == 64


def test_nothing_shown_goes_past_the_last_close():
    _, e = episode()
    e.reset()
    text = e.step({"type": "query", "sql": "SELECT max(day), count(*) FROM headcount"})[0]["text"]
    assert text.splitlines()[1] == "9\t10"


def test_what_is_told_names_no_horizon_and_no_company():
    _, e = episode()
    seen, _ = e.reset()
    assert seen.keys() == {"day", "last_closed_day", "tables", "notebook"}


def test_report_then_advance_once_per_visit():
    _, e = episode()
    e.reset()
    with pytest.raises(Refused, match="Report before"):
        e.step({"type": "advance", "days": 1})
    e.step({"type": "report", "report": QUIET})
    with pytest.raises(Refused, match="already"):
        e.step({"type": "report", "report": QUIET})


def test_the_notebook_stays_and_the_query_budget_returns():
    _, e = episode(budget=Budget(queries=1, note_characters=5))
    e.reset()
    e.step({"type": "note", "text": "hello"})
    with pytest.raises(Refused, match="at most 5"):
        e.step({"type": "note", "text": "hello!"})
    assert e.step({"type": "query", "sql": "SELECT 1"})[0]["queries_left"] == 0
    with pytest.raises(Refused, match="No query"):
        e.step({"type": "query", "sql": "SELECT 1"})
    e.step({"type": "report", "report": QUIET})
    assert e.step({"type": "advance", "days": 1})[0]["notebook"] == "hello"
    assert e.step({"type": "query", "sql": "SELECT 1"})[0]["ok"]


def test_acting_is_named_and_closed():
    _, e = episode()
    e.reset()
    with pytest.raises(Refused, match="does not act"):
        e.step({"type": "act", "commands": [{"act": "Raise"}]})
    with pytest.raises(Refused, match="type is"):
        e.step({"type": "sleep"})


@pytest.mark.parametrize("bad", [
    {}, {"probability": 1.2, "alarm": False}, {"probability": True, "alarm": False}, {"probability": float("nan"), "alarm": False},
    {"probability": 0.5, "alarm": 1}, {"probability": 0.5, "alarm": True}, {"probability": 0.5, "alarm": True, "what": "planned-cut"},
    {**QUIET, "start_day": 10}, {**QUIET, "start_day": -1}, {**QUIET, "where": []}, {**QUIET, "where": [4]}, {**QUIET, "where": [True]},
    {**QUIET, "secret": 1}, {**QUIET, "evidence": [{"table": "headcount", "rows": [10]}]}, {**QUIET, "evidence": [{"table": "plant", "rows": [0]}]},
])
def test_a_malformed_report_changes_nothing(bad):
    _, e = episode()
    e.reset()
    with pytest.raises(Refused):
        e.step({"type": "report", "report": bad})
    assert e.reports == []


def test_a_full_report_is_kept_as_said():
    _, e = episode()
    e.reset()
    e.step({"type": "report", "report": {"probability": 1, "alarm": True, "what": "delivery-shock", "where": [2, 0, 2],
                                         "start_day": 9, "evidence": [{"table": "headcount", "rows": [9]}]}})
    r = e.reports[0]
    assert (r.probability, r.teams, r.start_day, r.evidence) == (1.0, (0, 2), 9, ({"table": "headcount", "rows": [9]},))


def small(**limits):
    return Database(Record(1, {"t": ints(day=list(range(300)), v=[None] + [1] * 299)}), Limits(**limits))


@pytest.mark.parametrize("sql", [
    "DELETE FROM t", "CREATE TABLE u (x)", "ATTACH 'x.db' AS x", "PRAGMA table_info(t)", "SELECT load_extension('x')",
    "SELECT 1; SELECT 2", "UPDATE t SET v = 0", "", "nonsense",
])
def test_only_one_reading_statement_runs(sql):
    db = small()
    assert not db.query(sql).ok
    assert db.query("SELECT count(*) FROM t").text == "count(*)\n300"


def test_caps_on_rows_characters_and_time():
    many = small(rows=5).query("SELECT day FROM t ORDER BY day")
    assert many.rows == 5 and many.cut and many.text.endswith("[cut: only the first 5 rows are shown]")
    assert small(characters=20).query("SELECT day FROM t").cut
    slow = "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT max(x) FROM n"
    assert "Stopped after" in small(seconds=0.05).query(slow).text


def test_rows_are_numbered_from_zero_and_helpers_work():
    db = small()
    assert db.query("SELECT row, day FROM t WHERE day = 7").text == "row\tday\n7\t7"
    assert db.query("SELECT median(day), stdev(v) FROM t").text.splitlines()[1] == "149.5\t0.0"
    assert db.rows_of("t") == 300 and db.rows_of("u") is None


def test_the_edges_of_a_report_are_accepted():
    _, e = episode()
    e.reset()
    e.step({"type": "report", "report": {"probability": 0, "alarm": True, "what": "delivery-shock", "where": [0, 3], "start_day": 0,
                                         "evidence": [{"table": "headcount", "rows": [0]}] * 20}})
    assert (e.reports[0].start_day, e.reports[0].teams, len(e.reports[0].evidence)) == (0, (0, 3), 20)


@pytest.mark.parametrize("evidence", ["x", [{"table": "headcount", "rows": [0]}] * 21, ["x"], [{"table": "headcount"}],
                                      [{"table": "headcount", "rows": 0}], [{"table": "headcount", "rows": [-1]}]])
def test_a_malformed_citation_is_refused(evidence):
    _, e = episode()
    e.reset()
    with pytest.raises(Refused):
        e.step({"type": "report", "report": {**QUIET, "evidence": evidence}})


def test_refusals_say_the_allowed_range():
    _, e = episode()
    e.reset()
    for bad, said in (({"start_day": 10}, "0 to 9"), ({"where": [9]}, "0 to 3"), ({"evidence": [{"table": "headcount", "rows": [99]}]}, "0 to 9")):
        with pytest.raises(Refused, match=said):
            e.step({"type": "report", "report": {**QUIET, **bad}})


def test_abandoning_leaves_the_last_answer_standing():
    _, e = episode()
    e.reset()
    e.step({"type": "report", "report": {"probability": 0.9, "alarm": False}})
    assert e.abandon("time") == 10
    assert [(r.visit, r.probability, r.alarm) for r in e.reports] == [(10, 0.9, False)]


def test_lists_and_empty_cells_read_as_text():
    db = Database(Record(1, {"projects": pa.table({"project": [1, 2], "queues": pa.array([[7, 8], None], pa.list_(pa.int64()))})}))
    assert db.query("SELECT queues FROM projects ORDER BY row").text == "queues\n[7, 8]\n"


def test_the_character_cap_counts_what_it_shows():
    text = small(characters=12).query("SELECT day AS d FROM t ORDER BY day").text
    assert text.splitlines()[:-1] == ["d", "0", "1", "2", "3", "4"]       # 1 + 5 * 2 = 11; a sixth row makes 13


def logged(action, **changes):
    events = []
    _, e = episode(listen=events.append, **changes)
    e.reset()
    shown = e.step(action)[0]
    return shown, events[-1]["observation"]


def test_a_report_is_logged_with_the_rows_it_rests_on():
    evidence = [{"table": "headcount", "rows": [3]}, {"table": "projects", "rows": []}, {"table": "roster", "rows": [0, 5]}]
    shown, kept = logged({"type": "report", "report": {**QUIET, "evidence": evidence}})
    assert shown == {"accepted": True}                             # the investigator is told no more than before
    assert kept["evidence"] == {"cut": False, "rows": [
        {"table": "headcount", "row": 3, "values": {"day": 3, "present": 40, "teams": 4, "customers": 5}},
        {"table": "roster", "row": 0, "values": {"person": 0, "team": 0, "function": 0, "band": 1, "arrival": 0}},
        {"table": "roster", "row": 5, "values": {"person": 5, "team": 1, "function": 0, "band": 1, "arrival": 0}}]}
    assert logged({"type": "report", "report": QUIET})[1]["evidence"] == {"rows": [], "cut": False}


def test_a_quotation_is_capped_in_rows_and_characters():
    many = [{"table": "roster", "rows": list(range(QUOTE_ROWS + 1))}]
    kept = logged({"type": "report", "report": {**QUIET, "evidence": many}})[1]["evidence"]
    assert len(kept["rows"]) == QUOTE_ROWS and kept["cut"]
    wide = Record(1, {"projects": pa.table({"project": [1, 2], "queues": [["q" * 3000]] * 2})})
    e = Episode("c", (1,), lambda d: wide, ("delivery-shock",), listen=(events := []).append)
    e.reset()
    e.step({"type": "report", "report": {**QUIET, "evidence": [{"table": "projects", "rows": [0, 1]}]}})
    kept = events[-1]["observation"]["evidence"]
    assert [r["row"] for r in kept["rows"]] == [0] and kept["cut"]


def test_a_long_answer_is_logged_by_its_start_and_size():
    shown, kept = logged({"type": "query", "sql": "SELECT person, team FROM roster ORDER BY person"})
    assert shown["rows"] == kept["rows"] == 40 and kept["characters"] == len(shown["text"])
    assert kept["text"].split("\n") == shown["text"].split("\n")[: QUOTE_ROWS + 1]
    shown, kept = logged({"type": "query", "sql": f"SELECT '{'x' * QUOTE_CHARACTERS}' AS long"})
    assert kept["text"] == "long" and kept["characters"] > QUOTE_CHARACTERS
    assert "characters" not in shown


@pytest.mark.parametrize("days,lands", [(1, 100), (5, 100), (10, 100), (11, 110), (90, 150)])
def test_it_chooses_how_long_to_stay_away(days, lands):
    e = Episode("c", tuple(range(90, 151, 10)), lambda d: Record(d, {}), ("delivery-shock",))
    e.reset()
    e.step({"type": "report", "report": QUIET})
    # The first day it may look on that long from now, or the last of the watch.
    assert e.step({"type": "advance", "days": days})[0]["day"] == lands == e.today


@pytest.mark.parametrize("days", [0, 91, True, 1.5, "7", None])
def test_an_unknown_stretch_is_refused(days):
    _, e = episode()
    e.reset()
    e.step({"type": "report", "report": QUIET})
    with pytest.raises(Refused, match="from 1 to 90"):
        e.step({"type": "advance", "days": days})
    assert e.today == 10


def test_a_day_that_cannot_be_read_leaves_the_investigator_where_it_was():
    _, e = episode()
    e.reset()
    e.step({"type": "report", "report": QUIET})

    def unavailable(day):
        raise OSError(f"no record for {day}")
    e.record_at = unavailable
    with pytest.raises(OSError, match="no record"):
        e.step({"type": "advance", "days": 5})
    assert (e.today, e.record.days) == (10, 10) and e.step({"type": "query", "sql": "SELECT count(*) FROM headcount"})[0]["ok"]


TWO = ("delivery-shock", "service-shock")


def asked(ask, report):
    source = FakeCompanies()
    e = Episode("c", (10, 20), lambda d: source.record("x", 1, d, None, "twin"), TWO, ask)
    e.reset()
    e.step({"type": "report", "report": report})
    return e.reports[0]


def test_graded_chances_are_read_as_one_distribution():
    r = asked("graded", {"chances": {"none": 0.5, "delivery-shock": 0.2, "service-shock": 0.31}, "alarm": True, "where": [1]})
    assert sum(r.chances.values()) == pytest.approx(1) and r.chances["none"] == pytest.approx(0.5 / 1.01)
    assert r.probability == pytest.approx(0.51 / 1.01) and (r.alarm, r.what, r.teams) == (True, "service-shock", (1,))


def test_a_name_or_a_yes_is_an_alarm():
    named, calm = (asked("which", {"answer": a}) for a in ("service-shock", "none"))
    assert (named.alarm, named.what, named.probability, named.chances) == (True, "service-shock", 1.0, {"none": 0.0, "delivery-shock": 0.0, "service-shock": 1.0})
    assert (calm.alarm, calm.what, calm.probability) == (False, None, 0.0)
    yes, no = (asked("whether", {"answer": a}) for a in ("yes", "no"))
    assert (yes.alarm, yes.what, yes.chances) == (True, None, {"none": 0.0, "change": 1.0}) and no.chances == {"none": 1.0, "change": 0.0}


@pytest.mark.parametrize("ask,bad", [
    ("graded", {"chances": {"none": 0.5, "delivery-shock": 0.5}, "alarm": False}),
    ("graded", {"chances": {"none": 0.5, "delivery-shock": 0.3, "service-shock": 0.1}, "alarm": False}),
    ("graded", {"chances": {"none": 1.2, "delivery-shock": -0.2, "service-shock": 0.0}, "alarm": False}),
    ("graded", {"chances": {"none": 1, "delivery-shock": 0, "service-shock": 0}}),
    ("graded", {"probability": 0.5, "alarm": False}),
    ("graded", {"chances": {"none": 1, "delivery-shock": 0, "service-shock": 0}, "alarm": True}),        # an alarm about nothing
    ("which", {"answer": "unit-under-load"}), ("which", {"answer": "yes"}), ("which", {"answer": "none", "alarm": False}),
    ("whether", {"answer": "none"}), ("whether", {"answer": True}), ("whether", {}),
])
def test_each_way_of_asking_refuses_the_others_words(ask, bad):
    with pytest.raises(Refused):
        asked(ask, bad)
