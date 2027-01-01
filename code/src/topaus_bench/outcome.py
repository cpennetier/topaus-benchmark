"""The result on the closed companies, as the page tells it: what was done, in words that a newcomer knows, then the numbers, then what they show.

Everything is written from files of totals, and no number is typed. `result` gives the parts in the order they stand; only names, figures and the words
"more", "fewer" and "cannot be told apart" follow the numbers. One vocabulary, each word explained before it is used: an alarm, a false alarm,
the yardstick, named in time, named before the end, the rival."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from topaus_bench.scoring import TIMELY_DAYS
from topaus_bench.story import (KIND_OF_WORK, NUMBERS, POINTS, RANGE, SHORT, SURE, TOGETHER, TOOLS, _capital, _companies, _days, _gap, _listed, amount, percent, points, rounded)
from topaus_bench.third import LEVEL

# The order in which models stand, everywhere: the order of the two runs. It was fixed before the second was read, and it ranks nobody.
FIXED = ("opus-graded", "sonnet-graded", "haiku-graded", "sol-graded", "astra-graded", "luna-graded")
RIVAL, INFORMED, TRAINED = "change-posterior", "change-posterior-informed", "change-posterior-learned"
HOLDS = f"{SURE} times in a hundred"
HALF = 0.5
TENTHS = 10
FEW = 0.1          # a share of false alarms under which their count is small enough to move by luck
NONE = "–"
LOUDEST = 2         # how many models are looked at to say what ringing often goes with
# The kinds of company, in the words of the page, by the release's own names for them.
KINDS = {"series-a-product@1": "start-ups at Series A (a first large round of funding)", "series-b-product@1": "start-ups at Series B (a second one)",
         "growth-product@1": "growing product companies", "growth-services@1": "growing service companies", "mature-product@1": "mature product companies"}
PAIRS_ALL = 12       # the pairs that hold a model of the second run: three inside it and nine that join the two
MARKED = "*"

# What each side is told. A row is a fact; the columns are the models, the rival, the rival told three facts more, the trained program.
SIDES = ("The models", "The rival", "The rival told three more facts", "The trained program")
TOLD = (
    ("About half of the companies have a problem, the others none", "yes", "yes", "yes", "yes"),
    ("Which problems are possible in this company, each as likely", "yes", "yes", "yes", "yes"),
    ("How far off the published market figure usually is", "yes", "yes", "yes", "yes"),
    ("Between which days a problem can start", "yes", "no", "yes", "yes"),
    ("How much worse it makes things, at the least", "yes", "no", "yes", "yes"),
    ("That it lasts about half a year", "yes", "no", "yes", "yes"),
    ("Which records to count for each problem", "no: it has to find them", "yes", "yes", "yes"),
    ("How sure to be before an alarm, set on other companies", "no", "yes", "yes", "yes"),
    ("What kind of company this is, and what is usual in that kind", "no", "no", "no", "yes"),
)


def count(number: int) -> str:
    return NUMBERS[number] if number in NUMBERS else f"{number:,}"


def _of(c: Mapping) -> str:
    return f"{c['count']} of {c['of']}"


def tenths(alarms: Sequence[Mapping]) -> str:
    """How often several models raised a false alarm, as a share that holds for each of them; nothing where that is not more than half."""
    least = min((a["share"] for a in alarms), default=0)
    if least <= HALF:
        return ""
    whole = int(TENTHS * least)
    return f"in {'more than' if TENTHS * least > whole else 'at least'} {count(whole)} in ten healthy companies"


def side(versus: Mapping) -> int:
    """1 where the model named more, -1 where it named fewer, 0 where its own range holds zero: the registered rule."""
    return 0 if not versus["excludes_zero"] else 1 if versus["difference_points"] > 0 else -1


def word(versus: Mapping, other: str = "the rival") -> str:
    """What one row says of a model beside a program. Every such wording comes from here."""
    said = {0: f"cannot be told apart from {other}", 1: f"more than {other}", -1: f"fewer than {other}"}[side(versus)]
    return said + ("; not on the wider range" if side(versus) and not versus["excludes_zero_three_together"] else "")


def pair_word(first: str, second: str, found: Mapping) -> str:
    """What a pair of models shows, by the range that holds for all the pairs it was read with, or its own where it was read alone. Every wording of a pair comes from here."""
    if not found.get("together", found["primary"])["excludes_zero"]:
        return "Cannot be told apart"
    return f"{first if found['primary']['difference_points'] > 0 else second} named more"


def compared(row: Mapping) -> dict:
    """One model beside one of the two later programs, from its row in a file of theirs, in the shape of the comparison with the rival."""
    clear = lambda of: not of["low"] <= 0 <= of["high"]  # noqa: E731
    return {"model": {"count": row["model"], "of": row["families"]}, "program": {"count": row["matched"], "of": row["families"]}, "program_false_alarms_same_companies": row["false_alarms"], "difference_points": POINTS * row["value"],
            RANGE: [POINTS * row["interval"][k] for k in ("low", "high")], TOGETHER: [POINTS * row["joint"][k] for k in ("low", "high")],
            "excludes_zero": clear(row["interval"]), "excludes_zero_three_together": clear(row["joint"])}


def groups(names: Mapping[str, str], sides: Mapping[str, int]) -> tuple[list[str], list[str], list[str]]:
    """The names of the models that named more, that cannot be told apart, and that named fewer."""
    return tuple([names[m] for m in names if sides[m] == wanted] for wanted in (1, 0, -1))


def _clauses(parts: Sequence[str]) -> str:
    return "; ".join(p for p in parts if p) + "."


def _versus(versus: Mapping, name: str, alarms: Mapping, other: str = "the rival") -> list[str]:
    return [name, _of(versus["model"]), _of(versus["program"]), _of(alarms), _of(versus["program_false_alarms_same_companies"]), _gap(versus["difference_points"]),
            " to ".join(points(end) for end in versus[RANGE]), _capital(word(versus, other))]


NOT_MET = "It has not met the closed companies, so nobody knows yet how a model compares with it."


def firm(found: Mapping) -> bool:
    """Whether a model's lead over the trained program, in time, holds however it is read: on its own range, on the range for the three models of its run,
    and with the program set on the companies that trained it instead of others."""
    held = [compared(found["in_time"][way]) for way in ("deciding", "secondary")]
    return all(side(way) > 0 and way["excludes_zero_three_together"] for way in held)


def _alone(name: str, versus: Mapping) -> str:
    """A model whose word stands on its own range, and not on the one for the three models of its run: said with both."""
    own, three = (" to ".join(points(end) for end in versus[way]) for way in (RANGE, TOGETHER))
    return f"{name} named {'more' if side(versus) > 0 else 'fewer'} by its own range ({own}); judged with the two others of its run, it cannot be told apart ({three})"


def _groups(name: Mapping[str, str], rows: Mapping[str, Mapping]) -> list[str]:
    """Which models cannot be told apart from the trained program, and which named fewer: one whose word its run's range does not bear says so."""
    same, sure = ([name[m] for m in name if side(rows[m]) == way and (way == 0 or rows[m]["excludes_zero_three_together"])] for way in (0, -1))
    return [f"{_listed(same)} cannot be told apart from the trained program" if same else "", f"{_listed(sure)} named fewer" if sure else "",
            *(_alone(name[m], rows[m]) for m in name if side(rows[m]) < 0 and not rows[m]["excludes_zero_three_together"])]


def _does(program: str, programs: Mapping[str, str]) -> str:
    """What a program does, where a table names it without having introduced it."""
    if program == RIVAL:
        return "It is the rival itself."
    return f"That program {programs[program][0].lower()}{programs[program][1:]}" if program in programs else ""


def _closed(found: Mapping, plan: Mapping, name: Mapping[str, str], alarms: Mapping[str, Mapping], ahead: Sequence[str]) -> list[tuple]:
    """The trained program on the closed companies: a section that stands once the file of that reading does. `ahead` names the models that beat the rival."""
    early, late = ({m: compared(found["models"][m][score]["deciding"]) for m in name} for score in ("in_time", "before_the_end"))
    longer = [name[m] for m in name if side(late[m]) > 0]
    holds = [name[m] for m in name if firm(found["models"][m])]
    loose = [m for m in name if side(early[m]) > 0 and name[m] not in holds]
    doubts = []
    for m in loose:
        row, other = found["models"][m]["in_time"]["deciding"], found["models"][m]["in_time"]["secondary"]
        doubts.append(f"{name[m]} named more, {row['model']} against {row['matched']} on its {row['families']} problems, but I do not claim that lead. "
                      + (f"It hangs on very few false alarms, {alarms[m]['count']} for {name[m]} and {row['false_alarms']['count']} for the program. " if alarms[m]["count"] <= FEW * alarms[m]["of"] else "")
                      + f"Held together with the two other models of its run, the range goes from {points(POINTS * row['joint']['low'])} to {points(POINTS * row['joint']['high'])}. And set the second way, the program names {other['matched']}: "
                      + ("then the two cannot be told apart." if side(compared(other)) == 0 else "the lead is still there, and less sure." if side(compared(other)) > 0 else "then the program names more."))
    ways = found["models"][next(iter(name))]["in_time"]["deciding"]["allowed"]
    # A model that the deciding way cannot tell from the program, and the other way can.
    turned = [f"{name[m]} too depends on it: set the second way, the program names {way['program']['count']} to its {way['model']['count']}, and {_alone(name[m], way) if not way['excludes_zero_three_together'] else f"{name[m]} named {'more' if side(way) > 0 else 'fewer'} (range {' to '.join(points(e) for e in way[RANGE])})"}."
              for m in name if side(early[m]) == 0 and side(way := compared(found["models"][m]["in_time"]["secondary"]))]
    winners = [n for n in ahead if n in holds]
    return [
        ("h4", None, "The trained program on the closed companies"),
        ("p", "trained-closed", "I then let the trained program read the closed companies, once, set each time to about as many false alarms as the model beside it. This was not planned beforehand. I decided it after I knew the results, and the written rules of the test say so openly."),
        ("figure", "with-trained", "Exploratory", {
            "title": "Each model against the trained program: problems named in time.",
            "shows": "What this shows: the comparison made with the rival, with the trained program in its place, on the same closed companies.",
            "head": ["Model", "Named in time", "This program", "False alarms", "The program’s", "Difference", "Range, in points", "What it says"],
            "rows": [_versus(early[m], name[m], alarms[m], "this program") for m in name],
            "caption": "Points, ranges and words as in the comparison with the rival.",
        }),
        ("p", "trained-words", _clauses([*_groups(name, early), f"{_listed(holds)} named more" if holds else ""])
         + f" The program can be set in two ways: on {ways[1]} practice companies that it had not studied, which is the way that counts and the one in the table, or on the {plan['taught']} that trained it."
         + "".join(f" {doubt}" for doubt in doubts) + "".join(f" {said}" for said in turned)),
        ("p", "trained-end", "Before the end of the problem: " + _clauses(["" if longer else "no model named more", f"{_listed(longer)} named more" if longer else "", *_groups(name, late)])),
        ("p", "trained-meaning", (f"What it means: of the models that beat the rival I had chosen beforehand, {_listed(winners)} also beat a program that was allowed to study this simulator first." if winners else
                                  f"What it means: the models that beat the rival I had chosen beforehand, {_listed(ahead)}, are not firmly ahead of a program that was allowed to study this simulator first." if ahead else
                                  "What it means: a program that was allowed to study this simulator first was not needed to match the models.")
         + " No model had studied it, and none was told which records to count. And where the two cannot be told apart, the test does not settle which is ahead."),
    ]


def gain(found: Mapping, name: str) -> str:
    """How the trained program did beside another, on open companies. Every wording of its two comparisons comes from here."""
    value, low, high = (POINTS * found[k] for k in ("value", "low", "high"))
    ranged = f"range {points(low, 1)} to {points(high, 1)}"
    if low <= 0 <= high:
        return f"no difference that can be told from luck beside {name} ({points(value, 1)} points, {ranged})"
    return f"{points(abs(value), 1).lstrip('+')} points {'more' if low > 0 else 'fewer'} than {name} ({ranged})"


def _trained(found: Mapping, plan: Mapping, last: str) -> list[tuple]:
    """The program trained on companies of the simulator, beside the two that are not, at equal false alarms."""
    at = found["rates"]["equal"]
    if len(set(at["quiet"].values())) != 1:
        raise ValueError("the three programs did not raise as many false alarms as each other: their counts are not to be set side by side")
    every = at["problems"]["every problem"]
    by = {k: at["problems"][k]["gain"]["registered"] for k in SHORT if k in at["problems"]}
    kinds = [(f"it named more than the rival on {_listed(better)}" if (better := [SHORT[k] for k, g in by.items() if g["low"] > 0]) else ""),
             (f"fewer on {_listed(worse)}" if (worse := [SHORT[k] for k, g in by.items() if g["high"] < 0]) else ""),
             (f"no difference is shown on {_listed(open_)}" if (open_ := [SHORT[k] for k, g in by.items() if g["low"] <= 0 <= g["high"]]) else "")]
    stronger = every["gain"]["registered"]["low"] > 0
    missing = plan["read_on"] - at["of"]
    return [
        ("h4", None, "The trained program"),
        ("p", "result-trained", f"I built it to find out whether the rival was too easy to beat. It is the program above, sent to school. From the healthy versions of {plan['taught']} other companies of this simulator it learned how often things go wrong "
                                "in each kind of company, and from those and their versions with a problem, how sure to be for each problem. It is told which kind it is reading. No model had any of this. In the words of the trade, all three programs are "
                                "Bayesian change detectors; only this one has its usual rates fitted to data."),
        ("p", None, f"It was tried on {plan['read_on']} practice companies that it had not studied, each built again with each of its possible problems. What could not be planted, or changed nothing, is left out"
                    + (f", and so is {count(missing)} that changed as much by itself" if missing else "") + f". That leaves {at['of']} healthy companies and {every['versions']:,} with a problem, of which the yardstick can see {every['of']}. "
                    f"Every program was set to raise the same number of false alarms, {at['quiet'][TRAINED]} in {at['of']}. The trained one named {every['named'][TRAINED]} of the {every['of']} in time, the rival {every['named'][RIVAL]} and the rival told three more facts {every['named'][INFORMED]}. That is "
                    f"{gain(every['gain']['registered'], 'the rival')} and {gain(every['gain']['informed'], 'the rival told three more facts')}. By kind of problem, {'; '.join(k for k in kinds if k)}."),
        ("p", None, f"It also makes one mistake more often. It raised the alarm before the problem had started in {every['early'][TRAINED]} of the {every['versions']:,}, the rival in {every['early'][RIVAL]} and the rival told three more facts in {every['early'][INFORMED]}."),
        ("p", "trained-closed", (("So the rival can be beaten by a better program, and a model that beats the rival has not beaten every program. " if stronger else
                                  "So this training did not make a better program than the rival. ") + last)),
    ]


def _kinds(kinds: Sequence[Mapping], lead: str, name: Mapping[str, str], seen: str, problems: Mapping[str, str], explain: bool) -> dict:
    of = lambda k, m: k["model"] if m == lead else k["other_models"][m]  # noqa: E731
    order = sorted(kinds, key=lambda k: list(SHORT).index(k["problem"]))
    said = [f"“{_capital(k['name'])}” is {problems[k['problem']]}." for k in order if k["problem"] in KIND_OF_WORK] if explain else []
    return {
        "shows": f"What this shows: for each kind of problem, how many each of them named in time, {seen}. The rival stands here at its usual setting." + "".join(f" {s}" for s in [*said, *(["A unit is a group of teams."] if said else [])]),
        "head": ["Kind of problem", *name.values(), "The rival, usual setting"],
        "rows": [*([_capital(k["name"]), *(f"{of(k, m)} of {k['of']}" for m in name), f"{k['program']} of {k['of']}"] for k in order),
                 ["All kinds", *(f"{sum(of(k, m) for k in kinds)} of {sum(k['of'] for k in kinds)}" for m in name), f"{sum(k['program'] for k in kinds)} of {sum(k['of'] for k in kinds)}"]],
        "caption": "Described after the reading, with no range: a kind holds too few companies to say who is better on it.",
    }


def _where(kinds: Sequence[Mapping], lead: str, name: str, alarms: Mapping, usual: Mapping) -> str:
    """The kinds that hold more than half of what one model names beyond the rival at its usual setting, the largest first."""
    ahead = lambda k: k["model"] - k["program"]  # noqa: E731
    gained, most, kept = sum(map(ahead, kinds)), [], 0
    if gained <= 0:
        return ""
    for k in sorted(kinds, key=ahead, reverse=True):
        if 2 * kept > gained:
            break
        most.append(f"{k['name']} ({k['model']} against {k['program']}, of {k['of']})")
        kept += ahead(k)
    return (f"{name} named {gained} more in time than the rival at its usual setting, where the rival raised a false alarm in {_of(usual)} healthy companies and {name} in {alarms['count']}. "
            f"More than half of them are in {_listed(most)}.")


def joined_up(first: Mapping, second: Mapping, told: Mapping, met_trained: Mapping | None, third: Mapping) -> tuple[dict, dict, dict | None]:
    """The second run's totals and those of the two later programs, once a third run has sent a model of it to the rest of the list: that model
    stands on every company everywhere, and the six are counted on the companies that all of them then met. Nothing else changes."""
    new = third["models"]
    models = {m: new.get(m, v) for m, v in second["models"].items()}
    rows = {m: {"name": v["name"], **{k: v[k]["own"] for k in ("primary", "second")}, "false_alarms": v["false_alarms"]} for m, v in (first["models"] | models).items()}
    counts = first["counts"]
    both = {"counts": {"companies": counts["companies_met_by_each_model"]} | {k: counts[k] for k in ("struck", "quiet", "struck_and_readable")}, "rows": rows | {RIVAL: first["program"]["at_its_frozen_level"]}}
    return ({**second, "models": models, "both_runs": both}, {**told, "models": told["models"] | dict.fromkeys(new, third["informed"])},
            {**met_trained, "models": met_trained["models"] | dict.fromkeys(new, third["trained"])} if met_trained else None)


def _ranged(found: Mapping) -> tuple[str, str]:
    """A difference of two shares and its range, in points."""
    return _gap(POINTS * found["value"]), f"{points(POINTS * found['low'])} to {points(POINTS * found['high'])}"


def _third(third: Mapping, before: Mapping, closed: Mapping | None, name: Mapping[str, str], date: str) -> list[tuple]:
    """The third run: a model's two parts beside the whole, and two models without three of the facts they are told. `before` is the second run as it was read."""
    (m, now), = third["models"].items()
    was, parts, made, who = before["models"][m], third["parts"], third["parts"]["measures"], name[m]
    one, other = parts["companies"]
    row = lambda said, which, rival, trained: [said, _of(made["in_time"][which]), rival, trained, _of(made["before_the_end"][which]), _of(made["false_alarms"][which])]  # noqa: E731
    beside = lambda model: _of(model["primary"]["against_the_program"]["program"])  # noqa: E731
    early, late = (None, None) if closed is None else (compared(closed["models"][m]["in_time"]["deciding"]), compared(third["trained"]["in_time"]["deciding"]))
    gaps = {k: _ranged(made[k]["second_less_first"]) for k in made}
    apart = [k for k in made if not made[k]["second_less_first"]["low"] <= 0 <= made[k]["second_less_first"]["high"]]
    trained = "" if early is None else (
        f" The trained program stands beside it too. On the first {one} companies alone it named {early['model']['count']} against {early['program']['count']}, with a range from {' to '.join(points(e) for e in early[RANGE])}"
        + (": a lead that I did not claim." if not firm(closed["models"][m]) else ".")
        + f" On all {one + other} it is {late['model']['count']} against {late['program']['count']}, with a range from {' to '.join(points(e) for e in late[RANGE])}: "
        + {0: "the two cannot be told apart.", 1: f"{who} named more.", -1: f"{who} named fewer."}[side(late)])
    bare, pieces = third["without"]["models"], third["without"][f"parts_of_{m}"]
    order = [n for n in name if n in bare]
    words = lambda n, k: bare[n]["measures"][k]  # noqa: E731
    told_apart = [n for n in order if words(n, "in_time")["differs"]]
    loose = [n for n in order if not words(n, "in_time")["differs"] and not words(n, "in_time")["without_less_with"]["low"] <= 0 <= words(n, "in_time")["without_less_with"]["high"]]
    again, pairs = third["again"], third["again"]["pairs"]
    first_piece, second_piece = pieces
    return [
        ("h3", "result-third", "The third run"),
        ("p", "third-why", f"The two runs left {who} on half of the list. So a third run sent it to the other {other} companies. It also sent {_listed([name[n] for n in order])} once more to the first {one}, without three of the facts that the instructions give. "
                           f"Its questions and its way of counting were written down after the results of the first two were known, and before its first watch; what was added later has its date in the written rules. It was read on {date}."),
        ("figure", "two-parts", "Exploratory", {
            "title": f"{who} in its two parts, and together.",
            "shows": "What this shows: what it named on the companies it met first, on those it met after the first results were known, and on all of them. The two programs are each set to about as many false alarms as the model raised on the companies of the row.",
            "head": ["Companies", "Named in time", "The rival", "The trained program", "Named before the end", "False alarms"],
            "rows": [row(f"The first {one}", "first", beside(was), _of(early["program"]) if early else NONE), row(f"The other {other}", "second", NONE, NONE),
                     [f"All {one + other}", _of(now["primary"]["own"]), beside(now), _of(late["program"]) if late else NONE, _of(now["second"]["own"]), _of(now["false_alarms"])]],
            "caption": f"No program was set beside the other {other} alone.",
        }),
        ("p", "third-parts", f"The second part, less the first: {gaps['in_time'][0]} in time (range {gaps['in_time'][1]}), {gaps['before_the_end'][0]} before the end ({gaps['before_the_end'][1]}) and {gaps['false_alarms'][0]} in false alarms ({gaps['false_alarms'][1]}). "
                             + ("The parts are not shown to differ, which is no proof that they are alike." if not apart else "The parts differ, so the whole is to be read with both beside it.") + trained),
        ("p", "third-prompt", f"One thing stays open. {who} ran inside Codex, its maker’s tool, which gives the model a system prompt of its own before my instructions. Codex served two system prompts in turn during the third run, and which company had which is not known; "
                              f"the digest of the prompt used for the first {one} companies was not recorded. A digest is a code that changes when the text does."),
        ("h4", None, "Without three of the facts"),
        ("p", None, "The instructions tell a model between which days a problem can start, how much worse it makes things at the least, and that it lasts about half a year. How much of a result rests on being told? Two models watched the same companies again with these three facts left out, and everything else as before."),
        ("figure", "without-facts", "Exploratory", {
            "title": "Two models, with the three facts and without them: problems named in time.",
            "shows": f"What this shows: the same model on the same {bare[order[0]]['companies']} companies, once with the facts and once without.",
            "head": ["Model", "With the facts", "Without", "Difference", "Range, in points", "What it says"],
            "rows": [[name[n], _of(words(n, "in_time")["with"]), _of(words(n, "in_time")["without"]), *_ranged(words(n, "in_time")["without_less_with"]), "Differs" if words(n, "in_time")["differs"] else "No difference shown"] for n in order],
            "caption": "The word comes from a test fixed beforehand, which looks only at the problems that one of the two watches named and the other did not, and is made stricter because two models are tested.",
        }),
        ("p", "without-words", " ".join(s for s in (
            *(f"{name[n]}’s range leaves zero out, and the test does not: {words(n, 'in_time')['only_with']} problems were named only with the facts and {words(n, 'in_time')['only_without'] or 'none'} only without, which chance alone could do (p = {words(n, 'in_time')['p_holm']:.2f}, where under {LEVEL:g} was asked)." for n in loose),
            *(f"{name[n]}: before the end, {_of(words(n, 'before_the_end')['with'])} with the facts and {_of(words(n, 'before_the_end')['without'])} without; false alarms, {_of(words(n, 'false_alarms')['with'])} and {_of(words(n, 'false_alarms')['without'])}. "
              f"The middle right alarm came {bare[n]['median_delay']['with']:g} days after the yardstick’s day with the facts, and {bare[n]['median_delay']['without']:g} without." for n in order),
            "" if told_apart else "No difference shown is no proof that the three facts are worth nothing: with so few problems, only a large one would show.") if s)),
        ("p", "without-tools", f"{who} met these companies in two parts. On the first {first_piece['companies']} it named {first_piece['measures']['in_time']['with']['count']} with the facts and {first_piece['measures']['in_time']['without']['count']} without, of {first_piece['measures']['in_time']['with']['of']}; "
                               f"on the last {second_piece['companies']}, {second_piece['measures']['in_time']['with']['count']} and {second_piece['measures']['in_time']['without']['count']}, of {second_piece['measures']['in_time']['with']['of']}. What is said above of its two system prompts holds here too. "
                               f"{name[again['model']]} ran in two versions of Claude Code, {again['tool_versions'][0]} with the facts and {again['tool_versions'][1]} without. To see whether that matters, it watched {again['companies']} companies a third time in the newer version, with the facts. "
                               f"That watch came out otherwise than the first on {_of({'count': pairs['first and third']['disagree'], 'of': pairs['first and third']['of']})} and than the second on {pairs['second and third']['disagree']}; those two differ from each other on {pairs['first and second']['disagree']}. "
                               + ("So the version may be a part of the difference." if again["caution"] else "So few companies cannot show that the versions are the same.")),
    ]


def result(first: Mapping, second: Mapping, asked_as: Mapping[str, Mapping], problems: Mapping[str, str], told: Mapping, trained: Mapping, plan: Mapping, met_trained: Mapping | None = None, programs: Mapping[str, str] = {}, third: Mapping | None = None) -> list[tuple]:
    """The parts of the result, in their order. `first` and `second` are the totals of the two runs, `told` those of the rival told three more facts,
    `trained` those of the trained program on open companies, `met_trained` its reading of the closed ones once there is one; `plan` holds what the
    protocol says of how many companies there are, of their kinds, and of who was sent where, and how long after the start the yardstick sees a
    problem; `programs` says what each other program does; `third` holds the totals of the third run, which joins a model's two parts."""
    before, closed = second, met_trained
    if third:
        second, told, met_trained = joined_up(first, second, told, met_trained, third)
    runs = {m: run for run in (first, second) for m in run["models"]}
    order = [m for m in FIXED if m in runs]
    model = {m: runs[m]["models"][m] for m in order}
    name = {m: model[m]["name"] for m in order}
    early, late = ({m: model[m][part]["against_the_program"] for m in order} for part in ("primary", "second"))
    whole = {m: early[m] | {"alarms": model[m]["false_alarms"]} for m in order}
    more, same, fewer = groups(name, {m: side(early[m]) for m in order})
    usual = {m: model[m].get("program_at_its_frozen_level_as_said") or first["program"]["at_its_frozen_level"] for m in order}
    date = {id(run): run["what"].split(" on ")[1].split(":")[0].split(".")[0] for run in (first, second)}
    c = first["counts"]
    everybody = {"companies": c["companies_met_by_each_model"], "struck": c["struck"], "struck_and_readable": c["struck_and_readable"], "quiet": c["quiet"]}
    met = {m: model[m].get("met") or everybody for m in order}
    sizes = {tuple(sorted(met[m].items())): [name[n] for n in order if met[n] == met[m]] for m in order}
    # The models that met fewer companies, each with what it met.
    part = [m for m in order if met[m]["companies"] < everybody["companies"]]
    shown, days = order[0], plan["yardstick"]
    noisy = [m for m in order if side(early[m]) < 0]
    often = tenths([model[m]["false_alarms"] for m in noisy])
    joined = second["both_runs"]
    both = joined["counts"]
    spent = {m: model[m]["middle_company"] for m in order}
    pairs = [(p, run) for run, found in (("first", first["model_against_model"]), ("second", second["model_against_model"]), ("across", second["across_runs"]["pairs"])) for p in found]
    everyone = name | {second["first_look"]["model"]: second["first_look"]["rows"][second["first_look"]["model"]]["name"]}
    ways = {"first named more": 1, "second named more": -1, "cannot be told apart": 0}
    alone = third["pairs"]["rows"] if third else []
    for p, _ in pairs:
        if "say" in p and ways[p["say"]] != (0 if not p["together"]["excludes_zero"] else 1 if p["primary"]["difference_points"] > 0 else -1):
            raise ValueError(f"{name[p['first']]} against {name[p['second']]}: the file says “{p['say']}”, and its ranges do not")

    versus_head = lambda what: ["Model", what, "The rival", "False alarms", "The rival’s", "Difference", "Range, in points", "What it says"]  # noqa: E731
    wider = "Each range is for one model alone. Judged together with the two other models of its run, a model gets a wider range. Where that changes the word, the row says so."

    # Beside a model that seldom rings, the rival has to be so sure that it names fewer than it usually does: that explains a wide difference.
    strict = [m for m in order if side(early[m]) > 0 and early[m]["program"]["count"] < usual[m]["primary"]["count"]]
    top = {run: max((m for m in order if runs[m] is of), key=lambda m: (joined["rows"][m]["primary"]["count"], m)) for run, of in (("first", first), ("second", second))}
    best = next(p for p in (*alone, *(p for p, run in pairs if run == "across")) if {p["first"], p["second"]} == set(top.values()))
    careful = [f"Why is the difference of {name[m]} so {'wide' if early[m]['difference_points'] > 0 else 'small'}? {name[m]} raised a false alarm in only {_of(model[m]['false_alarms'])} healthy companies. To ring that rarely, the rival has to wait until it is almost certain, "
               f"and it names {_of(early[m]['program'])}. At its usual setting it names {usual[m]['primary']['count']}, with {usual[m]['false_alarms']['count']} false alarms. So a part of the {_gap(early[m]['difference_points']).lstrip('+')} comes from how careful the rival had to be."
               for m in strict]

    beaten = met_trained is not None and not any(firm(met_trained["models"][m]) for m in order)
    shows = [
        f"{_listed(more)} named more problems in time than the rival, set to about as many false alarms. Luck alone does not explain it."
        + (" Beside a stronger program, trained on this simulator and described below, no such lead holds firm." if beaten else "") if more else "",
        f"{_listed(same)} cannot be told apart from the rival. That does not make them equal: the test cannot say which is ahead." if same else "",
        (f"{_listed(fewer)} named fewer" + (f", and raised the alarm {often}, {_listed([_of(model[m]['false_alarms']) for m in noisy])}. After how many of those would you still pick up?" if often else
                                            f". The false alarms: {_listed([_of(model[m]['false_alarms']) for m in noisy])} healthy companies.")) if fewer else "",
        (f"The model that named the most in each of the two runs: on the {best['primary']['first']['of']} problems that both met, {name[best['first']]} named {best['primary']['first']['count']} and {name[best['second']]} {best['primary']['second']['count']}. "
         + ("The two cannot be told apart." if not best.get("together", best["primary"])["excludes_zero"] else f"{pair_word(name[best['first']], name[best['second']], best)}, by more than luck explains.")),
        *(_reading(maker, [m for m in order if runs[m] is run], name, spent, joined["rows"]) for maker, run in (("the first run", first), ("the second run", second))),
        " ".join(f"Much of what {name[m]} gains is time. It is ahead of the rival by {_gap(early[m]['difference_points']).lstrip('+')} when the problem must be named in time, and by {_gap(late[m]['difference_points']).lstrip('+')} when any day before its end will do."
                 for m in order if side(early[m]) > 0 and m not in strict and 2 * late[m]["difference_points"] < early[m]["difference_points"] and late[m]["difference_points"] > 0),
    ]
    most = sorted(joined["rows"].keys() & set(order), key=lambda m: (-joined["rows"][m]["false_alarms"]["count"], order.index(m)))[:LOUDEST]
    least = {m for m in order if m in joined["rows"] and sum(joined["rows"][n]["primary"]["count"] < joined["rows"][m]["primary"]["count"] for n in order if n in joined["rows"]) < len(most)}
    ringers = ("One detector set to ring more easily catches more. Between two different models nothing makes that so, which is why the false alarms stand beside the catches: "
               + (f"here the {count(LOUDEST)} that raise the most false alarms, {_listed([name[m] for m in order if m in most])}, name the fewest problems. " if set(most) == least else "a model can raise many and still name few. "))
    three = {m: compared(told["models"][m]["in_time"][INFORMED]) for m in order}
    end = {m: compared(told["models"][m]["before_the_end"][INFORMED]) for m in order}
    still, level, less = groups(name, {m: side(three[m]) for m in order})
    kept, gone, lower = groups(name, {m: side(end[m]) for m in order})
    learned = [m for m in strict if side(three[m]) > 0]
    own = lambda m: told["models"][m]["own_level"][INFORMED]  # noqa: E731
    look, few = second["first_look"], second["first_look"]["rows"][second["first_look"]["model"]]
    ranged = lambda c: f"{_of(c)}, {percent(c['low'])} to {percent(c['high'])}"  # noqa: E731
    lost = second["episodes"]
    cut, given = sum(e["lost"] for e in lost.values()), sum(e["given_up"] for e in lost.values())
    tools = {TOOLS[asked_as[m].get("program")] for m in order}
    ahead = max((m for m in first["models"]), key=lambda m: model[m]["primary"]["own"]["count"])

    return [
        ("h2", "result-title", f"{_capital(count(len(more)))} of the {count(len(order))} AI models named more problems in time than one short program with no AI in it."),
        ("lead", "result-short", " ".join(s for s in (
            f"{_listed(more)} did." if more else "", f"This test cannot tell {_listed(same)} from the short program." if same else "",
            f"{_listed(fewer)} named fewer" + (f", and raised the alarm {often.replace('healthy companies', 'of the companies where nothing was wrong')}." if often else ".") if fewer else "",
            "Beside a stronger program, which had studied this simulator first, no model is firmly ahead." if beaten else "",
            "Here is what was counted, what each side knew, and how far this can be trusted.") if s)),
        ("h3", None, "How an answer can be graded"),
        ("p", None, "In a real company nobody knows the day a problem began, so nobody can grade the answer. Here I know it, because I build every company twice. The second time everything is the same, down to the chance events, except one thing: "
                    "a problem that I plant on a day I choose by lot. Until that day the two versions are identical, row for row. Whatever differs afterwards comes from the problem."),
        ("p", None, "A model reads one of the two versions, the healthy one or the one with the problem. It never sees the other, and nobody tells it that there is another. These companies were made for the test. No model had seen them, and they stay closed, so this part of the page gives totals and shows no company."),
        ("p", "result-runs", f"The test was held in two runs, on the same companies. The first had the {count(len(first['models']))} Claude models, {_listed([name[m] for m in order if runs[m] is first])}; it was read on {date[id(first)]}. "
                             f"The second had the {count(len(second['models']))} GPT models, {_listed([name[m] for m in order if runs[m] is second])}; it was read on {date[id(second)]}."
                             + (f" A third, decided once those results were known, sent {_listed([name[m] for m in third['models']])} to the companies that it had not met. Its figures below are on all of them, and the third run has a part of its own further down." if third else "")),
        ("h3", None, "The words"),
        ("dl", "result-words", [
            ("Alarm", "The model says that a problem has started, names it, and would call management. Only the first alarm counts: otherwise one could go through the list of problems until one fits."),
            ("False alarm", "An alarm, on any day, in a healthy company: one where I planted nothing."),
            ("The yardstick", "A small program that is told the answer: which problem to look for, and where. The first day on which it finds enough evidence is the day from which the records give the problem away. It competes with nobody. It only says from when an answer can be expected."),
            ("Named in time", f"The first alarm has the right name, and comes after the problem started and no later than {_days(TIMELY_DAYS)} after the yardstick’s day."),
            ("Named before the end", "The first alarm has the right name, and comes at any moment between the start of the problem and its end."),
            ("The rival", "A short program with no AI in it, which the models have to beat. It is described below."),
        ]),
        ("p", "result-days", f"How long after the start does the yardstick see a problem? On practice companies built like these, the yardstick sees {percent(days['seen'] / days['cases'])} of the problems. For the middle one of these its day falls {_days(days['middle'])} after the start. For one in four it falls within {_days(days['quarter'])}, and for another one in four only after {days['three_quarters']}. "
                             f"So in time means, for the middle problem, within {days['middle'] + TIMELY_DAYS} days of its start."),
        ("figure", "the-companies", "Counted", {
            "title": f"The {everybody['companies']} closed companies, and what each group is for.",
            "shows": f"What this shows: how many companies each model met. Named in time is counted on the problems that the yardstick can see, named before the end on all of them, the faint ones included.",
            "head": ["Companies met by", *(who[0] if len(who) == 1 else f"{_capital(count(len(who)))} models" for who in sizes.values()), "What they are for"],
            "rows": [["Healthy", *(f"{dict(s)['quiet']}" for s in sizes), "They count the false alarms"],
                     ["With a problem the yardstick can see", *(f"{dict(s)['struck_and_readable']}" for s in sizes), "They count the problems named in time"],
                     ["With a problem too faint for the yardstick", *(f"{dict(s)['struck'] - dict(s)['struck_and_readable']}" for s in sizes), "Nobody can be asked to name them in time"],
                     ["All", *(f"{dict(s)['companies']}" for s in sizes), ""]],
            "caption": f"The companies are of {count(len(plan['kinds']))} kinds: {_listed(plan['kinds'])}. Problems come in all sizes, so I plant weak ones and strong ones. Which are too faint is known only afterwards, and to take them out then would be to choose the exam after reading the answers. "
                       f"The list holds {plan['listed']} companies. In {plan['listed'] - everybody['companies']} of them the problem could not be planted, or changed nothing, or the company had by itself a change as large as a planted one: no model was sent there.",
        }),
        ("p", "result-astra", " ".join([*(
            f"{name[m]} met {met[m]['companies']} of the {everybody['companies']}, not others: its {met[m]['struck_and_readable']} problems are {met[m]['struck_and_readable']} of the {everybody['struck_and_readable']}. "
            for m in part), f"The list is the same for all, in the same order, and {name['astra-graded']} was sent to the first {plan['sent']}, to stay within the weekly limit of a subscription. It met {met['astra-graded']['companies']} of them; in the other {count(plan['sent'] - met['astra-graded']['companies'])}, as in the {plan['listed'] - everybody['companies']} above, there was nothing to test. The number was put in the written rules of the test on {plan['decided']}, before any result was read. "
            "Where two models are compared, both are counted on the companies that both met."]) if "astra-graded" in part else
            "".join(f"{name[m]} met them in two parts. The list is the same for all, in the same order, and the second run sent it to the first {plan['sent']}, to stay within the weekly limit of a subscription; that number was put in the written rules of the test on {plan['decided']}, before any result was read. "
                    f"It met {third['parts']['companies'][0]} of them. The third run sent it to the rest of the list, where it met {third['parts']['companies'][1]}, after the first results were known." for m in third["models"]) if third else "Where two models are compared, both are counted on the companies that both met."),
        ("h3", "result-rival", "The rival"),
        ("p", None, "A score alone says little: perhaps a simple program does as well. So a benchmark needs a rival to beat."),
        ("p", None, "Every day, mine counts what happened: in each team, the tasks that failed; in the whole company, the contracts signed for the selling time spent, the customers lost, the new projects, and the published market figure. "
                    "From these counts it works out the chance that each possible problem has started, by Bayes’ rule, the rule of probability for changing your mind when new evidence comes in. When that chance is high enough, it raises the alarm. "
                    "To find the day on which a stream of events changes is an old question of statistics, and this is one of its classic answers."),
        ("p", None, "I did not pick it by hand. A rule written before the closed companies existed did: several programs read practice companies, each with a false alarm in at most one healthy company in ten. Some of them had taken more from other companies than how sure to be before an alarm, and those were set aside. "
                    "Of the rest, the one that named the most problems in time became the rival."),
        ("p", "result-detector", f"The rival is set again for each model, and this is what makes the comparison fair. Think of a smoke detector. Make it more sensitive and it catches more fires, and it also rings for more toast. Two detectors can be compared only if they ring for toast equally often. "
                                 f"{name[shown]} raised a false alarm in {_of(model[shown]['false_alarms'])} healthy companies, {percent(model[shown]['false_alarms']['share'])}. So beside {name[shown]} the rival is set, on practice companies, to ring in about {percent(model[shown]['false_alarms']['share'])} of healthy companies too; "
                                 f"on the closed ones it then rang in {early[shown]['program_false_alarms_same_companies']['count']}. Only then are the problems counted. This is also why the rival’s score changes from one row to the next."),
        ("figure", "told-sides", "From the instructions", {
            "title": "What each side is told.",
            "shows": "What this shows: what a model reads in its instructions, and what is written in the code of each program. The last two programs were added later, and are described further down.",
            "head": ["The fact", *SIDES], "rows": [list(row) for row in TOLD],
            "caption": "A model gets a page of instructions, the same for all, and four tools. It is also told that figures go up and down by chance, that companies hire, cut and lose customers for reasons of their own, and that a false alarm in one healthy company out of ten is already the limit.",
        }),
        ("h3", None, "The results"),
        ("figure", "same-companies", "Measured, read once", {
            "title": f"The {count(len(joined['rows']) - 1)} models on the same {both['companies']} companies.",
            "shows": f"What this shows: what each named, and what it cost, on the companies that all of them met: {both['struck']} with a problem, of which the yardstick can see {both['struck_and_readable']}, and {both['quiet']} healthy. The last three columns are for one company, the middle one of all that the model met: half of them took more, half took less.",
            "head": ["Model", f"Named in time, of {both['struck_and_readable']}", f"Named before the end, of {both['struck']}", f"False alarms, of {both['quiet']}", "Days it looked", "Tokens read", "Minutes"],
            "rows": [*([name[m], *(f"{joined['rows'][m][k]['count']}" for k in ("primary", "second", "false_alarms")), f"{spent[m]['looks']:g}", amount(spent[m]["tokens_read"]), f"{rounded(spent[m]['minutes'] / POINTS)}"] for m in order if m in joined["rows"]),
                     ["The rival, usual setting", *(f"{joined['rows'][RIVAL][k]['count']}" for k in ("primary", "second", "false_alarms")), "every day", NONE, NONE]],
            "caption": "The rival’s usual setting is the one it had before it met any model: a false alarm in at most one healthy practice company in ten. A token is a piece of a word. A model reads its whole conversation again at each step, so tokens add up fast. "
                       "No cost in dollars is given: I reached the models through monthly subscriptions, which send no bill for one company. Each maker counts tokens in its own way, so a cost says something beside another of the same maker. "
                       f"{ringers}The rows always come in this order, whoever does better.",
        }),
        ("figure", "in-time", "Measured, read once", {
            "title": "Each model against the rival: problems named in time.",
            "shows": "What this shows: each model on all the companies it met, beside the rival set to about as many false alarms. It is set on other companies, so the two counts of false alarms come close and are not equal: both are printed.",
            "head": versus_head("Named in time"), "rows": [_versus(early[m], name[m], whole[m]["alarms"]) for m in order],
            "caption": f"The difference is in points: ten points are ten more problems named in every hundred. The range is its margin of error, made so that it holds the true difference {HOLDS}. Where it touches zero, luck could explain the difference, and the row says “cannot be told apart”. {wider}",
        }),
        *(("p", None, words) for words in careful),
        ("figure", "before-end", "Measured, read once", {
            "title": "Each model against the rival: problems named before the end.",
            "shows": "What this shows: the same comparison on every company with a problem, the faint ones included. The right name counts at any moment before the problem is over.",
            "head": versus_head("Named before the end"), "rows": [_versus(late[m], name[m], whole[m]["alarms"]) for m in order],
            "caption": "Points, ranges and words as in the figure above.",
        }),
        ("h3", None, "What this shows"),
        ("ol", "result-shows", [s for s in shows if s]),
        ("h3", None, "What this does not show"),
        ("ol", "result-limits", [
            "Nothing about real companies. They are simulated: a good score is skill in these companies, not in yours.",
            "Nothing about programs in general. The rival is one program, and a lead over it is a lead over that one. I built two others to test it, described below"
            + ("; no model is firmly ahead of the stronger one, which was trained on this simulator." if beaten else "."),
            f"Nothing about makers. Each row is one model, at {_listed(sorted({asked_as[m]['effort'] for m in order}))} effort, inside its maker’s own tool ({_listed(sorted(tools))}), on a personal paid subscription. No maker sponsored, reviewed or endorsed this work.",
            f"How far the instructions weigh. I wrote and tried them with Claude models, and gave them to {_listed([name[m] for m in order if runs[m] is second])} without a change. That may hold those models back, and I cannot say by how much.",
        ]),
        ("h3", "result-programs", "Two more programs, to test the rival itself"),
        ("p", None, "I made both after I knew the results on the closed companies. They check my own work, and are no part of what was fixed beforehand."),
        ("h4", None, "The rival told three more facts"),
        ("p", None, "The models know three facts that the rival does not: between which days a problem can start, how much worse it makes things at the least, and how long it lasts. Is that why some of them are ahead? I gave the rival the three facts, changed nothing else, "
                    "and let it read the same closed companies, set again to about as many false alarms as each model."),
        ("figure", "told-more", "Exploratory", {
            "title": "Each model against the rival told three more facts: problems named in time.",
            "shows": "What this shows: the comparison made above, with this program in the place of the rival.",
            "head": ["Model", "Named in time", "This program", "Difference", "Range, in points", "What it says"],
            "rows": [[name[m], _of(three[m]["model"]), _of(three[m]["program"]), _gap(three[m]["difference_points"]), " to ".join(points(e) for e in three[m][RANGE]), _capital(word(three[m], "this program"))] for m in order],
            "caption": "Points, ranges and words as in the comparison with the rival.",
        }),
        ("p", None, _clauses([f"{_listed(still)} still named more in time" if still else "", f"{_listed(level)} cannot be told apart from this program" if level else "", f"{_listed(less)} named fewer" if less else ""])
         + " Before the end of the problem: " + "; ".join([s for s in (f"{_listed(kept)} named more" if kept else "", f"{_listed(gone)} cannot be told apart from it" if gone else "", f"{_listed(lower)} named fewer" if lower else "") if s]) + "."
         + "".join(f" Beside {name[m]} this program too had to be very careful: at its own usual setting it named {round(own(m)['timely_as_said']['value'] * own(m)['timely_as_said']['families'])} of the {own(m)['timely_as_said']['families']}, with {own(m)['false_alarms']['count']} false alarms in {own(m)['false_alarms']['of']} healthy companies." for m in learned)),
        *_trained(trained, plan, "" if met_trained else NOT_MET),
        *(_closed(met_trained, plan, name, {m: model[m]["false_alarms"] for m in order}, more) if met_trained else ()),
        *(_third(third, before, closed, name, third["what"].split(" on ")[1].split(":")[0]) if third else ()),
        ("h3", "result-closer", "For whoever wants to look closer"),
        ("figure", "model-pairs", "Secondary reading", {
            "title": "The models two by two.",
            "shows": "What this shows: for each pair, how many problems each named in time on the companies that both met, and the false alarms of both there.",
            "head": ["Pair", "The first", "The second", "Difference", "Range, in points", "What it says", "False alarms of the two"],
            "rows": [[f"{name[p['first']]} against {name[p['second']]}", _of(p["primary"]["first"]), _of(p["primary"]["second"]), _gap(p["primary"]["difference_points"]), f"{points(p['together']['low'])} to {points(p['together']['high'])}",
                      pair_word(name[p["first"]], name[p["second"]], p) + ("" if p.get("would_stand_with_all_twelve", True) else MARKED), f"{p['false_alarms']['first']} and {p['false_alarms']['second']}, of {p['false_alarms']['of']}"] for p, _ in pairs],
            "caption": f"Nothing makes the false alarms of two models equal, so both counts stand beside each difference. The pairs were read in three groups, those inside each run and those that join the two, and each range is wide enough to hold for all the pairs of its group at once. "
                       f"A {MARKED} marks a word that would not stand if the {PAIRS_ALL} pairs that hold a model of the second run were held together."
                       + (f" {_listed([name[m] for m in third['models']])} stands here on the {third['parts']['companies'][0]} companies that it met first. On all {everybody['companies']}, each pair read by itself: "
                          + "; ".join(f"{_gap(p['primary']['difference_points'])} beside {name[p['second']]} ({' to '.join(points(e) for e in p['primary'][RANGE])})" for p in alone) + ". These ranges are not widened for being five." if third else ""),
        }),
        ("figure", "kinds-first", "Description", {"title": f"The same problems, by kind: the {everybody['struck_and_readable']} of the first run.", **_kinds(first["sooner"]["by_problem"], first["sooner"]["model"], {m: name[m] for m in order if runs[m] is first}, f"of the {everybody['struck_and_readable']} that the yardstick can see", problems, True)}),
        ("p", "kinds-lead", _where(first["sooner"]["by_problem"], first["sooner"]["model"], name[first["sooner"]["model"]], model[first["sooner"]["model"]]["false_alarms"], first["program"]["at_its_frozen_level"]["false_alarms"])),
        ("figure", "kinds-second", "Description", {"title": "The same problems, by kind: the second run.", **_kinds(second["sooner"]["by_problem"], second["sooner"]["model"], {m: name[m] for m in order if runs[m] is second}, "on the companies that the three of them met" + (" in the second run" if third else ""), problems, False)}),
        ("figure", "first-look", "First look", {
            "title": f"A seventh model, for a first look only: {few['name']}.",
            "shows": f"What this shows: what {few['name']} did on the {look['counts']['companies']} companies it met, {look['counts']['struck']} with a problem and {look['counts']['quiet']} healthy, beside two programs on the same ones. Each count stands with its margin of error.",
            "head": ["Reader", "Named in time", "Named before the end", "False alarms"],
            "rows": [[_capital(who), *(ranged(look["rows"][key][k]) for k in ("primary", "second", "false_alarms"))] for who, key in (
                (few["name"], look["model"]), ("the program that did best there", look["best_program_there"]), ("the rival, usual setting", RIVAL))],
            "caption": f"So few companies leave a wide margin on every figure, so {few['name']} is compared with nobody. The program that did best was picked on these very companies, which flatters it. {_does(look['best_program_there'], programs)}",
        }),
        ("p", "result-again", " ".join(f"{name[m]} watched {_companies(a['companies'])} a second time, and did the same, alarm or silence, in {a['same_alarm']}." for m in order if (a := model[m].get("second_meetings")))),
        ("p", "result-how", f"The exact versions: {_listed([f'{everyone[m]} is {asked_as[m]['model']}' for m in everyone])}. "
                            + (f"Of the {sum(e['kept'] for e in lost.values()) + cut} watches of the second run, {count(cut)} {'was' if cut == 1 else 'were'} cut by a failure of a tool or of the network; the model met {'that company' if cut == 1 else 'those companies'} again, from the first day"
                               + (f", and {_companies(given)} had to be given up." if given else ".") if cut else "No watch of the second run was cut by a failure.")),
    ]


def _reading(run: str, of: Sequence[str], name: Mapping[str, str], spent: Mapping[str, Mapping], joined: Mapping[str, Mapping]) -> str:
    """Said only where it is so: the model that read by far the most, twice as much as any other of its run, named the fewest."""
    most, fewest = max(of, key=lambda m: spent[m]["tokens_read"]), min(of, key=lambda m: joined[m]["primary"]["count"])
    if spent[most]["tokens_read"] < 2 * max(spent[m]["tokens_read"] for m in of if m != most) or most != fewest or sum(joined[m]["primary"]["count"] == joined[fewest]["primary"]["count"] for m in of) > 1:
        return ""
    total = joined[fewest]["primary"]["of"]
    return (f"Reading more is not seeing more. In {run} {name[most]} read the most, {amount(spent[most]['tokens_read'])} tokens a company, and named the fewest, {joined[most]['primary']['count']} of {total}. "
            + "; ".join(f"{name[m]} read {amount(spent[m]['tokens_read'])} and named {joined[m]['primary']['count']}" for m in of if m != most) + ".")


def _lower(words: str) -> str:
    """A program's name inside a sentence; a name that is somebody's keeps its capital."""
    return words if words.startswith("Bayesian") else words[0].lower() + words[1:]
