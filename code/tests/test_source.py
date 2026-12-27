import hashlib
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pyarrow as pa
import pytest
from fake import ints
from pyarrow import ipc

from topaus_bench.__main__ import spread
from topaus_bench.design import Plant, Release, families
from topaus_bench.source import DecisionRefused, Engine, EngineError, EngineFamilies, PlantRefused, Unreadable

SHOCK = Plant("delivery-shock", 1, 200, 90, strength=3.0)
FRAME = {"day": 9, "people": [{"id": 7, "team": 0, "function": 0, "band": 2, "arrival": 3}],
         "teams": [{"id": 0, "kind": 0, "status": 1, "lead": 7, "members": [7]}, {"id": 1, "kind": 1, "status": 2, "members": []}],
         "customers": [{"id": 4, "status": 1}]}
STALL = {"problem": "hiring-stalls", "unit": None}
TRUTH = {"familyId": "f", "engine": "abc", "identical": False,
         "plant": {"problem": "delivery-shock", "unit": 1, "start": 200, "duration": 90, "end": 290, "strength": 3.0, "state": "ended"},
         "unit": {"teams": [{"team": 1, "from": 0, "to": None}, {"team": 4, "from": 0, "to": 250}],
                  "atStart": {"unitPeople": 20, "companyPeople": 60, "unitTeams": 2, "companyTeams": 6}},
         "events": {"planted": [], "twin": [{"day": 30, "kind": "cut-decided"}]}}


def arrow(table: pa.Table) -> bytes:
    out = io.BytesIO()
    with ipc.new_file(out, table.schema) as writer:
        writer.write_table(table)
    return out.getvalue()


class Routes(BaseHTTPRequestHandler):
    posts: list = []
    gets: list = []
    evictions = 0
    broken = False           # the last close of a closed company

    def log_message(self, *_):
        pass

    def reply(self, code, body):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.posts.append(body)
        if self.path.endswith("/whatif"):
            person = body["script"][0]["act"]["Dismiss"]["person"]
            if person == 99:
                return self.reply(400, {"error": {"code": "commandRefused", "message": "person 99 does not exist"}})
            if person == 98:
                return self.reply(422, {"error": {"code": "whatIfOutsideHistory", "message": "day 0 to day 719"}})
            return self.reply(200, {"companyId": "branch", "manifest": {"members": [{"name": "series.arrow"}]}})
        if body["recipe"] == "refused":
            return self.reply(422, {"error": {"code": "plantRefused", "message": "day 210: no builder"}})
        if body["recipe"] == "broken":
            return self.reply(500, b"oops")
        side = lambda value: {"companyId": "x", "manifest": {"members": [  # noqa: E731
            {"name": "series.arrow"}, {"name": "customer_retention.arrow"}]}} if value else None
        self.reply(200, {"familyId": "f", "engine": "abc", "days": body["days"], "identical": None,
                         "planted": side(body["plant"] and body["days"] > body["plant"]["start"]), "twin": side(True)})

    def do_GET(self):
        self.gets.append(self.path)
        if Routes.evictions:
            Routes.evictions -= 1
            return self.reply(404, {"error": {"code": "familyEvicted", "message": "repeat its request"}})
        if self.path.endswith("/truth"):
            return self.reply(200, TRUTH if "unit" in self.posts[-1]["plant"] else {**TRUTH, "plant": TRUTH["plant"] | STALL, "unit": None})
        if "keyframe" in self.path and self.broken:
            return self.reply(500, {"error": {"code": "internalError", "message": "could not be read"}})
        if "keyframe" in self.path:
            return self.reply(200, FRAME)
        present = 1 if "/planted/" in self.path else 2
        self.reply(200, arrow(ints(day=[0], present=[present])))


@pytest.fixture
def source():
    server = HTTPServer(("127.0.0.1", 0), Routes)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    engine = Engine(Path("unused"))
    engine.base = f"http://127.0.0.1:{server.server_port}"
    Routes.posts, Routes.gets, Routes.evictions, Routes.broken = [], [], 0, False
    yield EngineFamilies(engine)
    server.shutdown()
    server.server_close()


def test_a_side_is_read_as_the_engine_built_it(source):
    r = source.record("series-b-product@1", 2**63 + 1, 405, SHOCK, "planted")
    assert Routes.posts == [{"recipe": "series-b-product@1", "draw": "9223372036854775809", "days": 405,
                             "plant": {"problem": "delivery-shock", "unit": 1, "start": 200, "duration": 90, "strength": 3.0}}]
    assert r.days == 405 and r.column("headcount", "present").tolist() == [1]
    assert "/model3/families/f/planted/keyframe?day=404" in Routes.gets
    # A file that is not shown is not even fetched.
    assert not any("retention" in path for path in Routes.gets)
    assert r.tables["roster"].to_pylist() == [{"person": 7, "team": 0, "function": 0, "band": 2, "arrival": 3}]
    assert r.tables["teams"].to_pylist()[1] == {"team": 1, "kind": 1, "status": 2, "lead": None, "size": 0}


def test_before_the_start_both_sides_are_the_twin(source):
    assert source.record("r", 1, 90, SHOCK, "planted").column("headcount", "present").tolist() == [2]


def test_the_truth(source):
    t = source.truth("r", 1, 720, SHOCK)
    assert t.plant == SHOCK and (t.unit_people, t.company_people, t.identical) == (20, 60, False)
    assert [s.team for s in t.teams if s.on(249)] == [1, 4] and [s.team for s in t.teams if s.on(250)] == [1]
    assert t.natural_event


def test_a_problem_of_the_whole_company_sends_no_unit_and_has_none(source):
    stall = Plant("hiring-stalls", None, 200, 90, strength=3.0)
    t = source.truth("r", 1, 720, stall)
    assert Routes.posts[0]["plant"] == {"problem": "hiring-stalls", "start": 200, "duration": 90, "strength": 3.0}
    assert (t.plant, t.teams, t.unit_people, t.company_people) == (stall, (), None, None)


def test_refusals_and_failures_are_not_the_same(source):
    with pytest.raises(PlantRefused, match="day 210"):
        source.truth("refused", 1, 720, SHOCK)
    with pytest.raises(EngineError, match="oops"):
        source.truth("broken", 1, 720, SHOCK)
    with pytest.raises(ValueError, match="size"):
        source.truth("r", 1, 720, Plant("unit-under-load", 0, 1, 9, extra_projects=2))


def test_a_company_without_a_last_close_is_unreadable_and_not_a_failure(source):
    Routes.broken = True
    with pytest.raises(Unreadable, match="day 719"):
        source.record("r", 1, 720, SHOCK, "twin")


def test_a_decision_is_added_to_the_company_without_a_plant(source):
    order = lambda person: [{"submitted_day": 5, "day": 5, "act": {"Dismiss": {"person": person}}}]  # noqa: E731
    r = source.decided("r", 1, 720, order(7))
    assert Routes.posts == [{"recipe": "r", "draw": "1", "days": 720, "plant": None}, {"script": order(7)}]
    assert r.days == 720 and {"/model3/families/f/branch/series.arrow", "/model3/families/f/branch/keyframe?day=719"} == set(Routes.gets)
    with pytest.raises(DecisionRefused, match="person 99"):
        source.decided("r", 1, 720, order(99))
    with pytest.raises(EngineError, match="whatIfOutsideHistory"):        # a wrong request of ours is no refusal
        source.decided("r", 1, 720, order(98))


def test_a_dropped_family_is_asked_for_again_but_not_for_ever(source):
    Routes.evictions = 1
    assert source.truth("r", 1, 720, SHOCK).plant == SHOCK and len(Routes.posts) == 2
    Routes.evictions = 99
    with pytest.raises(EngineError, match="familyEvicted"):
        source.record("r", 1, 405, SHOCK, "twin")


def test_an_engine_gets_private_stores_outside_any_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "Library" / "Caches"))
    program = tmp_path / "engine"
    program.write_text('#!/bin/sh\necho "$@"\nfor d in "$4" "$8"; do ls -ld "$d"; done; exit 3\n')
    program.chmod(0o755)
    with pytest.raises(RuntimeError) as said, Engine(program, builds=4, checkout=Path("/source")):
        pass
    text = str(said.value)
    assert "Caches" not in text and "--verify-checkout /source" in text and text.count("drwx------") == 2 and "--max-concurrent-generations 4" in text


def test_the_engines_folder_goes_where_it_is_told_and_leaves(tmp_path):
    program = tmp_path / "engine"
    program.write_text('#!/bin/sh\necho "$4"; exit 3\n')
    program.chmod(0o755)
    with pytest.raises(RuntimeError, match=str(tmp_path.resolve() / "topaus-bench-")), Engine(program, stores=tmp_path):
        pass
    assert [p.name for p in tmp_path.iterdir()] == ["engine"]
    assert Engine(program).digest() == hashlib.sha256(program.read_bytes()).hexdigest()


def test_an_engine_that_does_not_start_says_why(tmp_path):
    program = tmp_path / "engine"
    program.write_text("#!/bin/sh\necho no room; exit 3\n")
    program.chmod(0o755)
    with pytest.raises(RuntimeError, match="no room"), Engine(program):
        pass


def test_a_pilot_meets_every_recipe():
    release = Release.read(Path(__file__).parents[1] / "releases" / "development.json")
    everyone = list(families(release, "development", b"k"))
    few = spread(everyone, 6)
    assert len(few) == 6 and {f.recipe for f in few} == set(release.recipes)
    assert {f.plant.problem for f in few} == set(release.problems)
    assert spread(everyone, None) == everyone
