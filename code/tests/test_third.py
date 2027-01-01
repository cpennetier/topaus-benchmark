"""The third run: the words without the three task parameters, the other companies of the list, and the analyses fixed before it."""
import hashlib
import json
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fake import FakeCompanies
from test_claude import play as play_claude
from test_claude import STUB
from test_makers import CODEX, boxed, limit, play  # noqa: F401  (limit is a fixture)
from test_run import COST, SIBLINGS, acting, run

from topaus_bench import __main__ as command
from topaus_bench import arms, informed, learned, makers, mcp, results, third
from topaus_bench.claude import Model, Refused, instructions
from topaus_bench.design import PROBLEMS, Release, families, in_turn
from topaus_bench.results import Split
from topaus_bench.run import Spent

ROOT = Path(__file__).parents[1]
DAYS = range(90, 721)
PANEL = Release.read(ROOT / "releases" / "panel.json")
PROTOCOL = (ROOT / "PROTOCOL.md").read_text(encoding="utf-8")
USUAL = """from its first day, what it strikes becomes at least one and a half times
worse, and it stays so for about half a year. If there is one, there is only one, and it begins between day 120 and day 450."""
BARE = """from its first day, what it strikes becomes
worse. If there is one, there is only one."""
TOLD = ("120", "450", "half times", "half a year", "1.5", "six months", "180")


# ── The words ──

def test_only_the_three_parameters_leave_the_words_in_every_kind_of_company():
    for recipe in PANEL.recipes:
        usual, bare = (instructions("graded", PANEL.shares("sealed", recipe), DAYS, arm) for arm in (None, "no-parameters"))
        assert usual.count(USUAL) == 1 and bare == usual.replace(USUAL, BARE)
        assert "In about half\nof the companies" in bare and "of the changes)" in bare and "more than one in ten is too many" in bare
        assert not [t for t in TOLD if t in bare]
    watch = arms.reworded((ROOT / "prompts" / "watch.md").read_text(encoding="utf-8"), "no-parameters")
    assert f"`{hashlib.sha256(watch.encode()).hexdigest()}`" in PROTOCOL and f"these: {USUAL}\n```" in PROTOCOL and f"these: {BARE}\n```" in PROTOCOL


def test_nothing_else_that_a_model_reads_tells_a_parameter():
    told = json.dumps(mcp.described(tuple(PROBLEMS), "graded")) + "".join(p.told for p in PROBLEMS.values())
    told += (ROOT / "prompts" / "graded.md").read_text(encoding="utf-8") + mcp.arrival(_first_day())
    assert "What was usual" not in told and not [t for t in TOLD if t in told.replace("{", " ")]


def _first_day():
    from topaus_bench.env import Episode
    source = FakeCompanies()
    return Episode("company-1", (91, 95), lambda d: source.record("x", 1, d, None, "twin"), ("delivery-shock",)).reset()[0]


def test_the_two_investigators_are_the_registered_ones_with_other_words_and_nothing_else():
    opus, astra = Model.named("opus-no-parameters"), makers.named("astra-no-parameters").keywords["maker"]
    assert replace(opus, name="opus-graded", arm=None) == Model.named("opus-graded") and opus.arm == "no-parameters"
    assert replace(astra, name="astra-graded", arm=None) == makers.named("astra-graded").keywords["maker"] and astra.arm == "no-parameters"
    arm = arms.EVERY["no-parameters"]
    assert arm.tools == arms.TOOLS and arm.pace.free and arm.shares and not arm.adds
    assert not arms.WITHHELD.keys() & (arms.ARMS | arms.VERSIONS).keys()


@boxed
def test_codex_is_told_the_words_of_the_arm_and_the_record_says_which(monkeypatch):
    heard, converse = [], makers._converse
    monkeypatch.setattr(makers, "_converse", lambda p, e, h, c, opening, f: heard.append(opening) or converse(p, e, h, c, opening, f))
    _, usual = play(monkeypatch, CODEX, "plain")
    _, bare = play(monkeypatch, replace(CODEX, arm="no-parameters"), "plain")
    assert heard[0].count(USUAL) == 1 and heard[1] == heard[0].replace(USUAL, BARE)
    assert "arm" not in usual and bare["arm"] == "no-parameters" and bare["ended"] == "finished"
    with pytest.raises(Refused, match="only given other words"):
        play(monkeypatch, replace(CODEX, arm="fixed-pace"), "plain")


def test_claude_watches_with_the_words_of_the_arm(monkeypatch):
    _, _, session = play_claude(monkeypatch, "plain", model=replace(STUB, arm="no-parameters"))
    assert session["ended"] == "finished" and session["arm"] == "no-parameters"


def test_nothing_starts_once_ninety_two_percent_of_the_week_is_used():
    makers._spare(91.9)
    with pytest.raises(Spent, match="92% of the subscription's week"):
        makers._spare(92)


# ── The other companies ──

def test_the_later_companies_are_the_rest_of_the_list_in_its_order():
    everyone = list(families(SIBLINGS, "sealed", b"k"))
    turn, five = in_turn(everyone), command.spread(everyone, 5)
    rest = command.later(everyone, 5)
    assert in_turn(rest) == turn[5:] and in_turn(five) == turn[:5] and command.later(everyone, 0) == everyone
    assert in_turn(command.spread(rest, 3)) == turn[5:8]


def test_a_first_step_meets_the_first_that_qualify_and_a_count_says_only_how_many(tmp_path, monkeypatch, capsys):
    release = replace(SIBLINGS, name="small")
    (tmp_path / "small.json").write_text(json.dumps(release.plain()))
    (tmp_path / "key").write_text("secret")

    @contextmanager
    def engine(*_, **__):
        yield SimpleNamespace(commit="fake", digest=lambda: "fake")

    @contextmanager
    def source(*_):
        made = FakeCompanies()
        made.drawn = None
        yield made
    for name, stand_in in (("Engine", engine), ("drawn_from", source), ("binary", lambda: None)):
        monkeypatch.setattr(command, name, stand_in)
    monkeypatch.setattr(command.makers, "named", lambda name: acting("never"))
    out = tmp_path / "runs" / "small" / "sealed"

    def go(*more):
        monkeypatch.setattr("sys.argv", ["reproduce", "--config", str(tmp_path / "small.json"), "--split", "sealed", "--key-file", str(tmp_path / "key"), "--out", str(tmp_path / "runs"), *more])
        command.main()
        return capsys.readouterr().out
    with pytest.raises(SystemExit, match="only 0 companies are built"):
        go("--after", "4", "--meets", "3", "--investigate", "calm")
    go()
    # One of the later companies did by itself what a problem does, so no model is sent there.
    turn = in_turn(families(release, "sealed", b"secret"))
    for f in turn[4]:
        path = out / "truth" / "families" / f"{f.id}.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | {"natural": {"delivery-shock": {"strength": 99.0, "day": 100, "since": 90}}}))
    monkeypatch.setattr(command.Plan, "pointless", lambda self, family, measured: bool(measured["natural"].get("delivery-shock", {}).get("strength") == 99.0))
    assert go("--after", "4", "--count") == "8 companies, 7 of them met by a language model\n" and not (out / "episodes").exists()
    met = lambda: {p.stem for p in (out / "episodes" / "calm").iterdir()}  # noqa: E731
    ids = lambda some: {command.episode_id(b"secret", f, f.shown) for t in some for f in t if f.shown != "neither"}  # noqa: E731
    go("--after", "4", "--meets", "3", "--investigate", "calm")
    assert met() == ids(turn[5:8])
    go("--after", "4", "--investigate", "calm")
    assert met() == ids(turn[5:])


# ── The analyses ──

def test_mcnemar_and_holm_by_hand():
    assert third.mcnemar(0, 0) == third.mcnemar(3, 3) == 1.0
    assert third.mcnemar(7, 0) == pytest.approx(2 / 2**7) and third.mcnemar(1, 5) == pytest.approx(2 * (1 + 6) / 2**6) == third.mcnemar(5, 1)
    assert third.holm({"a": 0.04, "b": 0.02}) == {"a": 0.04, "b": 0.04} and third.holm({"a": 0.03, "b": 0.03}) == {"a": 0.06, "b": 0.06}
    # As the entry says: seven that all go one way are needed.
    assert 2 * third.mcnemar(6, 0) > 0.05 > 2 * third.mcnemar(7, 0)


def test_the_middle_delay_counts_a_company_never_named_as_the_latest():
    inf = float("inf")
    assert third.middle([5, 1, inf]) == 5 and third.middle([1, 4]) == 2.5 and third.middle([1, inf]) is None and third.middle([]) is None


def test_two_groups_are_set_apart_by_their_shares():
    found = third.apart([True] * 20 + [False] * 20, [True] * 30 + [False] * 10, 10_000)
    se = np.sqrt(0.25 / 40 + 0.1875 / 40)          # of the difference of two shares, by its formula
    assert found["value"] == 0.25 and found["low"] == pytest.approx(0.25 - 1.96 * se, abs=0.02) and found["high"] == pytest.approx(0.25 + 1.96 * se, abs=0.02)
    assert third.apart([True] * 3, [True] * 4, 100) == {"value": 0.0, "low": 0.0, "high": 0.0}


def oracle(release, right, false=()):
    """One that knows the truth of the fake companies and is told in which it is to be right, and in which quiet ones it rings."""
    where = {command.episode_id(b"secret", f, f.shown): f for f in families(release, "sealed", b"secret") if f.shown != "neither"}

    def go(episode, shares):
        episode.reset()
        f = where[episode.id]
        while not episode.over:
            rings = episode.today > f.plant.start and episode.id in right if f.shown == "planted" else episode.id in false
            chance = {"none": 0.1 if rings else 1.0, **{p: (0.9 * (p == f.plant.problem)) if rings else 0.0 for p in shares}}
            episode.step({"type": "report", "report": {"chances": chance, "alarm": rings}})
            episode.step({"type": "advance", "days": 90})
        return dict(COST)

    def asked(episode, shares):
        episode.ask = "graded"
        return go(episode, shares)
    return asked


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """A list of companies, met whole by one model with and without the parameters, and in two parts by another."""
    root = tmp_path_factory.mktemp("third")
    levels = results.score(run(root / "development", release=SIBLINGS))["frozen"]
    turn = in_turn(families(SIBLINGS, "sealed", b"secret"))
    shown = {command.episode_id(b"secret", f, f.shown): f for t in turn for f in t if f.shown != "neither"}
    struck, quiet = ([n for n, f in shown.items() if f.shown == side] for side in ("planted", "twin"))
    usual, bare = oracle(SIBLINGS, struck, quiet[:1]), oracle(SIBLINGS, struck[2:], quiet[:3])
    paths = {}
    for name, models in (("one", {"opus-graded": usual}), ("two", {"opus-no-parameters": bare})):
        paths[name] = run(root / name / "sealed", split="sealed", key=b"secret", release=SIBLINGS, models=models)
    return SimpleNamespace(root=root, levels=levels, turn=turn, struck=struck, quiet=quiet, usual=usual, bare=bare, **paths)


def test_the_two_sides_of_a_pair_are_counted_by_hand(made):
    found = third.words([("opus-graded", Split(made.one), "opus-no-parameters", Split(made.two))], made.levels["levels"])["pairs"]["opus-no-parameters"]
    end, rang = found["measures"]["before_the_end"], found["measures"]["false_alarms"]
    assert (found["companies"], found["left_out"]) == (len(made.struck) + len(made.quiet), 0)
    assert rang["with"] == {"count": 1, "of": len(made.quiet)} and rang["without"]["count"] == 3 and (rang["only_with"], rang["only_without"]) == (0, 2) and rang["p"] == 0.5
    assert end["with"]["of"] == len(made.struck) and end["with"]["count"] - end["without"]["count"] == end["only_with"] > 0 == end["only_without"]
    assert end["without_less_with"]["value"] == pytest.approx(-end["only_with"] / len(made.struck)) and end["p_holm"] == end["p"]
    # What is counted here is what the scorer counts.
    scored = results.score(made.one, {**made.levels, "model_levels": {"opus-graded": 0.5}})["investigators"]["opus-graded"]["as_declared"]
    assert end["with"]["count"] == sum(f["by_end_as_said"] for f in scored["families"]) and rang["with"]["count"] == scored["false_alarms"]["count"]
    assert found["measures"]["in_time"]["with"] == {"count": sum(f["timely_as_said"] for f in scored["families"]), "of": scored["timely"]["families"]}


def test_a_pair_that_is_not_whole_is_refused_before_it_is_read(made, tmp_path, monkeypatch):
    short = tmp_path / "sealed"
    __import__("shutil").copytree(made.two, short)
    next((short / "episodes" / "opus-no-parameters").iterdir()).unlink()
    monkeypatch.setattr(third, "read", lambda *_: pytest.fail("it was read"))
    with pytest.raises(ValueError, match="opus-no-parameters: "):
        third.words([("opus-graded", Split(made.one), "opus-no-parameters", Split(short))], made.levels["levels"])


def test_a_pair_is_read_on_the_companies_that_every_model_met_with_the_registered_words(monkeypatch):
    """The usual watch of one model met the whole list, that of the other only its first part; the watches without the parameters met that part."""
    part, rest = {"c1", "c2", "c3", "c4"}, {"c5", "c6"}
    met = {"opus-graded": part | rest, "astra-graded": part, "opus-no-parameters": set(part), "astra-no-parameters": part - {"c4"}}
    lost = {"astra-no-parameters": {"c4"}}
    monkeypatch.setattr(third, "same", lambda a, b: None)
    monkeypatch.setattr(third, "met", lambda split, name: met[name])
    monkeypatch.setattr(third, "given_up", lambda split, name: lost.get(name, set()))
    monkeypatch.setattr(third, "read", lambda split, name, levels, only: {m: {c: c == "c1" for c in sorted(only)} for m in third.MEASURES} | {"delay": {c: 1.0 for c in only}})
    folder = SimpleNamespace(release=SimpleNamespace(resamples=100))
    pairs = [("opus-graded", folder, "opus-no-parameters", folder), ("astra-graded", folder, "astra-no-parameters", folder)]
    found = third.words(pairs, {})["pairs"]
    assert (found["opus-no-parameters"]["companies"], found["opus-no-parameters"]["left_out"]) == (4, 0)
    assert (found["astra-no-parameters"]["companies"], found["astra-no-parameters"]["left_out"]) == (3, 1)
    some = third.words(pairs, {}, {"c1", "c2", "c4", "c9"})["pairs"]
    assert (some["opus-no-parameters"]["companies"], some["astra-no-parameters"]["companies"], some["astra-no-parameters"]["left_out"]) == (3, 2, 1)
    assert some["opus-no-parameters"]["measures"]["in_time"]["with"] == {"count": 1, "of": 3}
    # A watch that missed a company of the list without giving it up, or met one outside it, is refused before anything is read.
    monkeypatch.setattr(third, "read", lambda *_: pytest.fail("it was read"))
    for name, some in (("opus-no-parameters", part - {"c2"}), ("opus-no-parameters", part | {"c5"})):
        monkeypatch.setitem(met, name, some)
        with pytest.raises(ValueError, match="opus-no-parameters: "):
            third.words(pairs, {})


@pytest.fixture(scope="module")
def parts(made):
    """The same list, its first five companies in one folder and the others in another."""
    cut = [f for t in made.turn for f in t]
    out = []
    for name, some in (("first", command.spread(cut, 5)), ("second", command.later(cut, 5))):
        folder = run(made.root / name / "sealed", split="sealed", key=b"secret", release=SIBLINGS)
        from topaus_bench.run import Plan, run_split
        assert run_split(FakeCompanies(), Plan(SIBLINGS, "sealed", b"secret", True, {"astra-graded": made.usual}, folder), some, {"engine": "fake"})
        (folder.parent / "frozen.json").write_text(json.dumps(made.levels))
        out.append(folder)
    return out


def test_two_halves_must_be_the_whole_list_and_joined_they_are_scored_as_one_run(made, parts, tmp_path):
    first, second = parts
    found = third.halves("astra-graded", Split(first), Split(second), made.levels["levels"])
    assert found["companies"] == [5, len(made.turn) - 5]
    whole = third.read(Split(made.one), "opus-graded", made.levels["levels"], third.met(Split(made.one), "opus-graded"))
    for m in third.MEASURES:
        assert {k: found["measures"][m]["first"][k] + found["measures"][m]["second"][k] for k in ("count", "of")} == third._count(whole[m])
    with pytest.raises(ValueError, match="not the whole list, once each"):
        third.halves("astra-graded", Split(first), Split(first), made.levels["levels"])
    joined = tmp_path / "joined" / "sealed"
    third.join(second, [(first, ["astra-graded"]), (second, ["astra-graded"]), (made.one, ["opus-graded"])], joined)
    r = results.score(joined, {**made.levels, "model_levels": {"opus-graded": 0.5, "astra-graded": 0.5}})
    a, b = (r["investigators"][n]["as_declared"] for n in ("astra-graded", "opus-graded"))
    assert a == b and "unfinished" not in json.loads((joined / "manifest.json").read_text())
    with pytest.raises(ValueError, match="there already"):
        third.join(second, [], joined)
    with pytest.raises(ValueError, match="not whole: astra-graded"):
        third.join(second, [(second, ["astra-graded"])], tmp_path / "half" / "sealed")


def test_a_folder_of_another_engine_or_other_levels_is_refused(parts, tmp_path):
    folder, bound = parts[0], tmp_path / "bound.json"
    manifest = json.loads((folder / "manifest.json").read_text())
    (folder / "manifest.json").write_text(json.dumps(manifest | {"engine_sha256": "fake"}))
    said = {"release": manifest["release"], "engine": "fake", "engine_sha256": "fake", "frozen_sha256": hashlib.sha256((folder.parent / "frozen.json").read_bytes()).hexdigest()}
    bound.write_text(json.dumps(said))
    assert third.bound(folder, bound)[1]
    for part, named in (("engine", "engine"), ("frozen_sha256", "frozen levels"), ("release", "release")):
        bound.write_text(json.dumps(said | {part: "other"}))
        with pytest.raises(ValueError, match=f"not the committed {named}"):
            third.bound(folder, bound)


# ── The control for the version of Claude Code ──

def watch_of(made, name, right, false):
    from topaus_bench.run import Plan, run_split
    folder = made.root / name / "sealed"
    if not folder.exists():
        run(folder, split="sealed", key=b"secret", release=SIBLINGS)
        some = command.spread([f for t in made.turn for f in t], 8)
        assert run_split(FakeCompanies(), Plan(SIBLINGS, "sealed", b"secret", True, {f"opus-graded~{name}": oracle(SIBLINGS, right, false)}, folder), some, {"engine": "fake"})
    return f"opus-graded~{name}", Split(folder)


def test_three_watches_are_read_from_their_answers(made):
    some = {command.episode_id(b"secret", f, f.shown) for t in made.turn[:8] for f in t if f.shown != "neither"}
    struck, quiet = ([n for n in of if n in some] for of in (made.struck, made.quiet))
    assert len(struck) == len(quiet) == 4
    rang = [n for n in quiet if n in made.quiet[:1]]                 # the quiet ones in which the first watch rings
    calm = [n for n in quiet if n not in rang]
    one, two, three = ("opus-graded", Split(made.one)), watch_of(made, "2", struck[1:], rang), watch_of(made, "3", struck, [*rang, calm[0]])
    found = third.again([one, two, three], made.levels["levels"])
    # The second misses one struck company; the third rings in one more quiet one.
    assert {k: v["disagree"] for k, v in found["pairs"].items()} == {"first and second": 1, "first and third": 1, "second and third": 2}
    assert found["pairs"]["second and third"]["same"]["alarm"] == {"count": 6, "of": 8} and (found["companies"], found["left_out"], found["caution"]) == (8, 0, False)
    assert [w["false_alarms"] for w in found["watches"]] == [len(rang), len(rang), len(rang) + 1] and {w["quiet"] for w in found["watches"]} == {4}
    assert not some & set(json.dumps(found).split('"'))
    with pytest.raises(ValueError, match="8 companies met and 0 given up, of the 12"):
        third.again([one, one, two], made.levels["levels"])


@pytest.mark.parametrize("alone, disagree, caution", [
    ((0, 0, 3), (0, 3, 3), True), ((0, 0, 2), (0, 2, 2), False), ((1, 0, 4), (1, 5, 4), True), ((1, 2, 4), (3, 5, 6), False), ((4, 0, 3), (4, 7, 3), False)])
def test_the_caution_needs_three_companies_more_against_both_earlier_watches(monkeypatch, alone, disagree, caution):
    """`alone`: in how many companies only the first watch, only the second or only the third says another thing than the other two."""
    rows = [{f"company-{i}": {"struck": False, "alarm": True, "named": "a", "in_time": None} for i in range(24)} for _ in range(3)]
    companies = iter(list(rows[0]))
    for row, times in zip(rows, alone, strict=True):
        for _ in range(times):
            row[next(companies)]["named"] = "b"
    told = iter(rows)
    for name, stand_in in (("same", lambda *_: None), ("given_up", lambda *_: set()), ("met", lambda *_: set(rows[0])), ("watched", lambda *_: next(told))):
        monkeypatch.setattr(third, name, stand_in)
    found = third.again([("a", None), ("b", None), ("c", None)], {})
    assert tuple(p["disagree"] for p in found["pairs"].values()) == disagree and found["caution"] is caution


# ── A joined model beside the informed and the trained program ──

@pytest.fixture(scope="module")
def beside(tmp_path_factory):
    """One model that met the companies when the programs read them, and one that meets them later; the programs' answers are saved, and the first one's rows kept."""
    from test_learned import DESIGN
    root = tmp_path_factory.mktemp("beside")
    scored = results.score(run(root / "development", key=b"development", release=DESIGN))
    source = FakeCompanies()
    source.drawn = None
    levels = {"informed": informed.set_level(source, DESIGN, scored, scored["frozen"], root / "answers", 1)}
    levels["trained"] = learned.set_all(source, DESIGN, scored, scored["frozen"], levels["informed"], root / "calibration", 1)
    levels["rates"] = {"levels": levels["trained"]["levels"]}
    files = {k: root / f"{k}.json" for k in levels}
    for k, value in levels.items():
        files[k].write_text(json.dumps(value))
    out = run(root / "joined", split="rehearsal", key=b"rehearsal", release=replace(DESIGN, siblings={**DESIGN.siblings, "companies": {"development": 12, "rehearsal": {"fake": 6}}}), models={"opus-graded": acting("team-detector"), "astra-graded": acting("company-test")})
    results.score(out, scored["frozen"])
    answers = root / "said"
    informed.answer(source, out, answers, 1)
    learned.meet(source, out, out, answers, levels["trained"]["laws"], 1)
    at = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in files.items()}
    rows = {"informed": {"level_sha256": at["informed"], "models": informed.beside(out, ["opus-graded"], answers, levels["informed"])},
            "trained": {"level_sha256": at["trained"], "rates_sha256": at["rates"], "models": learned.beside(out, ["opus-graded"], answers, levels["trained"], levels["rates"])}}
    kept = {k: root / f"kept-{k}.json" for k in rows}
    for k, value in rows.items():
        kept[k].write_text(json.dumps(value))
    return SimpleNamespace(root=root, out=out, answers=answers, files=files, kept=kept, levels=levels)


def test_a_model_is_read_beside_both_programs_from_their_saved_answers(beside):
    found = third.baselines(beside.out, beside.answers, "astra-graded", beside.kept, levels=beside.files)
    assert found["informed"] == informed.beside(beside.out, ["astra-graded"], beside.answers, beside.levels["informed"])["astra-graded"]
    assert found["trained"]["in_time"]["deciding"]["model"] == found["informed"]["in_time"][informed.NAME]["model"]
    assert found["word_beside_the_trained"] == learned.word(found["trained"]["in_time"]["deciding"])


def test_it_stops_when_a_row_an_answer_or_a_level_is_not_what_was_read(beside, tmp_path):
    ask = lambda **other: third.baselines(beside.out, beside.answers, "astra-graded", **{"kept": beside.kept, "levels": beside.files, **other})  # noqa: E731
    for k, why in (("informed", "beside the informed program"), ("trained", "beside the trained program")):
        moved = json.loads(beside.kept[k].read_text())
        moved["models"]["opus-graded"]["false_alarms"] += 1
        (tmp_path / k).write_text(json.dumps(moved))
        with pytest.raises(ValueError, match=why):
            ask(kept=beside.kept | {k: tmp_path / k})
        (tmp_path / f"level-{k}").write_text(beside.files[k].read_text() + " ")
        with pytest.raises(ValueError, match="levels are not those"):
            ask(levels=beside.files | {k: tmp_path / f"level-{k}"})
    name = next(iter(third.met(Split(beside.out), "astra-graded")))
    path = beside.answers / learned.NAME / f"{name}.npz"
    was = path.read_bytes()
    path.unlink()
    with pytest.raises(ValueError, match="1 companies that a model met have no saved answer"):
        ask()
    path.write_bytes(was)
    path = beside.answers / informed.REGISTERED / f"{name}.npz"
    was, said = path.read_bytes(), results.Answers.read(path)
    replace(said, level=said.level + 0.01).keep(path)
    with pytest.raises(ValueError, match="not those stored with the companies"):
        ask()
    path.write_bytes(was)
