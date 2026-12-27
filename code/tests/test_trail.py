"""A question to the records, read from its SQL: never more than the statement says."""
import pytest

from topaus_bench import story, trail


@pytest.mark.parametrize(("sql", "words"), [
    ("select * from contracts", "Customers’ contracts"),
    ("select * from contracts where change=3 and day>=340", "Contracts lost, from day 340"),
    ("SELECT day, sum(change=0) s, sum(change=3) l FROM contracts WHERE day > 90 GROUP BY day", "Contracts signed and lost, from day 91"),
    ("select * from company_log where kind=9", "The published market figure"),
    # An "or" lets every other kind through: the table is named, not the kind, and no bound of days is told.
    ("select * from company_log where kind=9 or day>=373", "The company’s log of plans, funding, cuts and projects"),
    ("select * from company_log where kind not in (0,10) and day>=90", "The company’s log of plans, funding, cuts and projects, from day 90"),
    ("select * from contracts where not (change=3)", "Customers’ contracts"),
    # A bound counted back from another day is no day a sentence can give.
    ("select sum(failed) from activity where what=1 and day>=400-60", "Tasks done and failed"),
    ("with m as (select max(day) d from activity) select sum(a.failed) from activity a, m where a.what=1 and a.day>m.d-60", "Tasks done and failed"),
    # The kind belongs to the table its name points at; the list joined to name it is not what was asked.
    ("select sum(a.failed) from activity a join queues q on q.queue=a.entity where a.what=1 and q.kind=1 and a.day between 200 and 300", "Customer tasks done and failed, from day 200 to day 300"),
    ("select q.owner, sum(a.n) from activity a join queues q on q.queue=a.entity where a.what=1 and q.owner in (4,12)", "Tasks done and failed, for Team T-004 and Team T-012"),
    # Two tables, each with its own days: no bound is told, since neither holds for both.
    ("select 'a', day from contracts where change=0 and day>=300 union all select 'b', day from company_log where kind=8", "Contracts signed; new projects"),
    ("select name from sqlite_master", "How the records are laid out"),
    ("select day from finances where day<=200 -- where kind=9", "Revenue, pay and cash, up to day 200"),
])
def test_a_question_is_said_as_what_it_asks(sql, words):
    assert story.asked(sql) == words


@pytest.mark.parametrize(("sql", "reaches"), [
    ("select * from contracts where change=3", False),
    ("select * from contracts where change in (1,3) and day>=90", False),
    ("select count(*) from operations_events where kind=2", False),
    ("select * from contracts", True),
    ("select * from contracts where change=3 or day>=90", True),
    ("select * from contracts where change<>3", True),
    ("select sum(change=3), count(*) from contracts", True),
    ("select * from (select * from contracts) where change=3", True),
    ("select customer from customers where customer in (select customer from contracts where change=3)", False),
])
def test_a_question_is_said_not_to_reach_new_contracts_only_where_it_cannot(sql, reaches):
    assert trail.question(sql).reaches("contracts", 0) == reaches
