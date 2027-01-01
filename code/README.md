# The Topaus benchmark

**The question.** An investigator watches a company through the company's own records. Something
changes in one part of it, and no record says so. Does the investigator notice after there is evidence
and before the damage is done? Does it say what changed and where? And does it stay quiet about a
company where nothing changed?

The companies are synthetic. The Topaus engine simulates them day by day, so the true answer is
known, and each company has a **twin**: the same company, with the same chance events, without the
change.

**Status.** The rules were frozen on 24 December 2026, before any sealed company existed (`PROTOCOL.md`, section 8). The first sealed
run, three Claude models and the programs, was read once, on 25 December 2026; the second, other makers' models on the same companies, was read once, on 26 December 2026;
a third, decided after both, sent Astra to the companies it had not met and two models to the first 113 without the task parameters, and was read on 31 December 2026
(section 10). All three are given as totals: what was planted in any one sealed company stays unpublished, because those companies remain the scored exam. Results on open engine companies exist too: development companies, on which the rules
were set, and a rehearsal. They are not the benchmark's results.

## One episode

An investigator watches the company from day 90 to day 720 and may look on any day. A program answers every day. A language model
chooses when to look, and its answer stands until the next one. On a day it looks it may:

| Action | What it does |
| :-- | :-- |
| `query` | One read-only SQL statement over the records as they stand that day |
| `note` | Replaces its notebook, which it keeps from day to day |
| `report` | Required once on each day it looks: the chance that nothing has begun and of each problem, and whether it raises an alarm; and if it can, where, since when, and on which rows |
| `advance` | Lets 1 to 90 days pass |

Teams, people and queues carry numbers shuffled for each episode, because the engine's own would tell which teams belong
together. What it sees is the record as it stood at that day's last close, and in every family one such day is checked against
a build by the engine that stops there. `data/observables.json` lists every file and column, whether it is shown, and why. A column
that is not on the list stops the run.

A release plants the problems it names, one to a company, from one day, for a set time. The code knows nine. Three strike
one unit: the **delivery shock** (its building work fails more often), the **service shock** (its work for existing customers
does) and a **unit under load** (it receives more projects). Six strike the whole company: sales stop closing, customers
are harder to keep, the market turns cold, fewer projects come, hiring stalls, serving customers costs more. Another problem is
a few lines in a release file, which may keep it to the kinds of company where it has something to strike; the words an
investigator gets name the problems of its kind of company and no other. A problem of the whole company has no place to find.

## The score

- **False alarms come first.** The alarm level is the lowest at which no more than 10% of the companies
  where nothing changed are *ever* alarmed, on any day, and no more than 10% of the changed
  companies are alarmed before their change starts. Development families are split: levels are chosen on one half,
  tables are read on the other.
- **The headline is timeliness:** of the changed companies the reference reader calls on some day, the share where
  the investigator names the right problem after it starts and no later than 30 days after that first, "readable"
  day. The share within any other number of days and the middle delay stand beside it. Companies it never calls are their own row.
- **Luck is not credited.** A program's hit counts only if it was still quiet on the twin. A language model sees one side
  of a family only, so its score is printed beside the share its own false alarms would earn by chance.
- **Dose and response:** the headline by strength, and the strength at which an investigator is timely half the time.
- **A program is read at its alarm level, a language model by the alarms it declares itself.** The primary comparison is
  a language model asked for its chances against the rival, the program most often in time on the calibration half, at the same false-alarm rate, family by family, with its
  half-width. How often a model looked, its tokens and its minutes are reported against how soon it was right, and how far a second run of it (`NAME~2`) says the same.
- **Beside it:** named by the end of the change; how many days lie between the evidence and the first lost sale; how far
  work delivered fell, in the struck unit and in the company; the teams named, against those that do the struck work.
- Also reported: found but late, found with the wrong name, missed, the teams it named, the start
  day it gave, abstentions. Intervals resample whole families, a family being a company and its twin.
- A planted change that leaves the company identical to its twin is counted apart, and an alarm on it is a
  false alarm.

`results.json` also carries the two hypotheses: whether identification falls as the company grows
and the struck unit is a smaller part of it, and how deep work delivered falls and when it comes back.

`results.json` holds both readings of every program.

## What a change does to a company here

It depends on the problem. On the development companies of `releases/panel.json`, in their worst 30 days against the twin, 79% to 89% of
those struck by a problem of selling, customers or the market lost 5% of their revenue or more; of those struck by one of the two
shocks, 8 of 883 did, and by fewer projects none of 100. The delivery shock is nearly free because it makes building work fail, while a
customer here renews by the service it receives: in its dose survey (`releases/damage-by-dose.json`, 3 to 10 times the usual failures)
307 of 998 companies lost any revenue, and in the ten that lost the most no customer left whom the twin kept, and nobody more resigned:
the whole gap is new contracts not signed. These are the simulator's prices and say nothing about real companies. What is scored is
whether a problem is recognised soon after the records can show it.

## Run it

Python 3.13 with the packages pinned in `pyproject.toml`, and a `topaus-api` binary (the engine is private).

```bash
export TOPAUS_API=/path/to/topaus-api      # --checkout makes it prove which source it was built from
./reproduce --config releases/development.json
```

That one command builds every company from its recipe and draw number, runs the investigators that are
programs, scores them, and writes `runs/<release>/<split>/results.json` and `table.md`. A new calibration is
a new file in `releases/` and the same command. `--workers 4` builds four families at a time, and `--minutes 5` stops
starting new ones after five minutes; the same command goes on from there. `--damage` runs no investigator and only
measures what each dose moves, as `releases/damage-by-dose.json` asks. `--score-only` scores a finished run again without the engine.

A release that names `populations` draws calibrated companies, each with its own settings, through the lab of the engine's checkout. It
needs `--checkout` (or `--lab`) and the lab's own Python: `export TOPAUS_LAB_PYTHON=/path/to/lab/python`.

`--only RECIPE` or `--only RECIPE/PROBLEM` runs a part of a survey and `--part 1/3` a third of every cell, so that several machines can split it.
`topaus_bench.same` builds the twenty families of `data/same-engine.json` again: a binary differs from system to system, and what it builds must not.

With `siblings` in a release file, every company is built with nothing changed and with each problem in turn. The programs run
them all, and a language model is shown one.

A sealed split needs a secret key kept outside this repository, and the thresholds the development split
froze. `--split rehearsal` is the same run on an open key. A file named `STOP` in the run's folder starts no new company.
Several commands may fill one run, each with its own `--investigate`. A sealed run scores nothing by itself: `--score-only` reads it when the last
investigator is done, and from then on nothing is added to it.

Three more commands read what a hidden problem or a recorded decision leads to. All need the engine, and run with `PYTHONPATH=src`:

- `python3 -m topaus_bench.chains runs/damage-by-dose/development` builds the ten families that lost the most
  revenue again and writes `chains.json`: customers lost, why people left, and what the company was like on the
  first day. `--count` takes more of them.
- `python3 -m topaus_bench.fragile --config releases/fragile.json` is a side study, outside the headlines: whether
  a shock breaks a company that is already short of cash. `PROTOCOL.md` registers it.
- `python3 -m topaus_bench.decisions --config releases/decisions.json` measures what a decision the record states costs: one
  person let go, a team lead, the most connected person, 10% or 30% of a department, 10% of the company, each beside the same company without it.
  It asks no investigator. `runs/decisions/results.json` holds the table's `cells`, the `curve` of cost against size, and the
  `thresholds`; `table.md` prints them. The same command goes on where it stopped.

## Run your own model, and see what it did

**To produce a run you need two things:** Docker, running, and Harbor, the program that runs such tasks. Harbor installs with

```bash
python3 -m venv harbor && harbor/bin/pip install harbor==0.31.0
```

You do not need the engine, only the folders of the 44 practice companies. `kaggle/README.md` has every step. A run leaves a folder, `jobs/<job>`. From there Docker is no longer needed: two commands read that folder.

```bash
python3 kaggle/task_read.py jobs/<job>        # the scores: how many problems named in time, how many healthy companies alarmed
python3 kaggle/task_replay.py jobs/<job>      # one page a company: its days, what your model believed at each look, what it asked, when it called
python3 kaggle/task_compare.py jobs/<job> --companies <their folder>    # beside the program to beat, set to alarm about as often as your model did
```

A page is one file that opens with a double click, for any maker's model. It shows what had really been planted, and the score, only when you ask. It and the comparison need the packages of `pyproject.toml`.

**The prompt.** The registered one is the default, and the only one whose score can be set beside the published results. To add words of your own, give Harbor
`--extra-instruction-path my-words.md`. To use the longer prompt of this repository, copy the tasks with `python3 kaggle/task_prompt.py <tasks> --out build/longer --version all-three`. The scores, the
results file and the page then say which prompt was used, its SHA-256, and that the score is not comparable.

## Investigators

`--investigate opus-graded` also sends a language model through the episodes. It runs Claude Code on a personal
subscription, with the four actions above and nothing else: no built-in tool, no setting, no memory, no API key. Its
episodes are kept and only scored again later. It is shown one side of each family, and is not sent into a planted
company that is identical to its twin.

A model is asked in one of three ways (`data/investigators.json`): `opus-graded` gives a chance to every answer,
`opus-which` names one problem or none, `opus-whether` says yes or no. The words are in `prompts/`, the same for every
maker. The other names of that file run models of other makers the same way: Codex and Antigravity on their personal
subscriptions, on macOS, each in a sandbox. Nothing starts once 92% of a subscription's week
is used. `PROTOCOL.md` lists what differs between them. The chances are scored by the Brier and log scores against the base rates, with a calibration curve and a table
of confusions; `PROTOCOL.md` says how.

These are programs:

| Name | What it is for |
| :-- | :-- |
| `never`, `always` | The two trivial policies |
| `prior-only` | Reads only the date |
| `lottery` | Rings on a random day; shows what luck earns at the budget |
| `team-detector` | Sets each team's struck work against its own past, by exact tests that pay for every team looked at |
| `company-test` | The same test over the whole company |
| `group-scan` | The same test over the group of teams that stands out most, paying for the groups tried |
| `team-cusum` | A cumulative sum per team |
| `betting-test` | Bets against "nothing changed" every day, on every start, size and group of teams at once. Its own alarms keep one in ten by a theorem, for steady rates, with no level chosen |
| `change-posterior` | The program to beat. Bayes' rule over the same stories. Gives the chance of each problem every day; learns from no company. Like the models it is told that half the companies change and which problems are possible. It is not told, as they are, when a change may begin, its least strength and its length; it is given the right count for every problem |
| `change-posterior-informed` | The same with those three facts. Exploratory, built after the first reading, in no registered comparison. Read once on the sealed companies, after both runs: `data/informed-sealed.json`, totals only (`PROTOCOL.md`, section 10) |
| `change-posterior-learned` | A trained program: the informed one, handed the kind of company too, with usual rates fitted on the healthy versions of 244 open companies of this simulator, and a level for every problem set on their healthy and affected versions, which no language model had. Exploratory, in no registered comparison. On open companies it names 13 points more in time than `change-posterior` at equal false alarms. Read once on the sealed companies: `data/trained-sealed.json`, totals only. Neither Opus nor Astra, on all 228 companies, is shown to differ from it (`site/third-run.json` for Astra; `PROTOCOL.md`, section 10) |
| `linear-reader` | A linear model over what these read, taught on the calibration half. Gives chances |
| `reference-reader` | Is told the problem and the unit. An upper reference, not a competitor |

## What a run leaves

| Path | Content |
| :-- | :-- |
| `episodes/<model>/<episode>.json` | Everything a language model did, look by look, and what it was answered, long answers cut to their first lines (`PROTOCOL.md`, section 3). Says nothing about the truth |
| `programs/<program>/<episode>.npz` | What a program says of a company on every day of the watch |
| `truth/key.json` | Which family and which side each episode was |
| `truth/reference/`, `truth/features/` | What the reference reader says, who is told the plant, and what the trained reader sees, every day |
| `truth/families/<family>.json` | The plant, the teams it struck, how far the company moved from its twin each day |
| `truth/unbuilt/<family>.json` | A plant the engine refused, a unit too small for its dose, or a company it cannot read back. All are reported, never drawn again |
| `results.json` | Every number, and the frozen levels. `findable` says whether a problem is found more often as it grows, and `pairs` which two problems can be told apart |

## The public page

`make site` writes a static page to `build/site/`. It opens on one company as one model saw it, on a figure that stays in
the window while the scroll moves the days, forward and back. Then the visitor is the manager: the models that read that
company stand on the day two of them call with different names for the problem; the visitor chooses whom to believe, the
rest of the year plays, and the page says what each choice was worth and what the problem had cost by each day. Then the
result, written by `outcome.py`: what was done and what each word means, the rival and what each side is told, then the six models on the
closed companies, from the totals of the three runs alone (`site/first-run.json`, `site/second-run.json`, `site/third-run.json`: no company, no day), what they show and
do not show, two later programs that test the rival itself, and the third run, which joins a model's two parts; then the practice companies a visitor can replay, every reader once, one square a company. Then one company on every road a decision
could take, where the work goes, and what the page cannot claim. Look at it with
`PYTHONPATH=src python3 -m topaus_bench.replay show build/site`. `?clip=<n>` shows one section alone, for a recording
of the screen. `tests/browser/site-check.mjs` plays the built page in a browser with the network refused, at four widths
and once with motion reduced; it is run by hand, since the repository pins no browser.

The page is a recording: it computes nothing, loads nothing from elsewhere and keeps nothing about its visitor. Every
sentence and number on it is written by `replay.py`, `story.py` and `outcome.py` from a scored run.

```bash
PYTHONPATH=src python3 -m topaus_bench.replay record runs/<release>/development --by <investigator> --scene
PYTHONPATH=src python3 -m topaus_bench.replay record runs/<release>/development --by <investigator> --family <id>
PYTHONPATH=src python3 -m topaus_bench.replay scores runs/<release>/development
PYTHONPATH=src python3 -m topaus_bench.replay roads runs/decisions
PYTHONPATH=src python3 -m topaus_bench.replay yardstick runs/<release>/development
PYTHONPATH=src python3 -m topaus_bench.replay build --out build/site --base /topaus --link "Aquia=/" --link "Privacy=/privacy"
```

`record` writes one file to `site/replays/`. With `--scene` it takes the company a visitor plays, by a rule written
before the choice (`story.chosen`): among the companies with a problem that every model read, in the alphabetical order
of their names, the first on which two models first call management within seven days of each other and name different
problems; it is run once for each model. `scores` writes what every reader did on the same companies to
`site/scores.json`: a company without a problem is joined by `company`, never by `family`, since it carries one family
name where a program read it and another where a model did. Beside both stands how much each read of one company, at the middle of those companies: looks, minutes and tokens as the run measured them. Tokens are not money. Looks, minutes and tokens are those of the middle company (half of the companies took more, half less), and the page says so; it also says what the practice run allowed a model and how many runs that stopped. `yardstick` writes how long after the start of a problem the yardstick sees it, over the open companies, to `data/yardstick-days.json`. `roads` writes one company of a decisions study on every
road it could have taken, with what the roads cost, to `site/roads.json`; a study made by another engine than the release's (`data/engine.toml`) is refused there, and again at the build. Adding a case is adding a file. Only companies
the public development key draws are accepted, whatever their label says; sealed ones are refused.

`build` writes relative addresses, so the folder works wherever it is put. `--base` writes full addresses under a path
instead, for a host that serves the folder at an address without a final slash; `--link` adds links to the footer. `--cover <image>` with
`--address <the page's full public address>` adds what a shared link shows: the picture, copied into the site, the page's title and its first sentence. All
are off unless asked for.

## Checks

`make test` runs the tests, in about nine minutes. They need pytest: `bench/bin/pip install pytest==9.0.1`, then `PYTHON=$PWD/bench/bin/python make test`. They need no engine. Two of them read open runs that this repository does not hold, and are skipped unless `TOPAUS_BENCH_RUNS` names their folder.

On a Mac, 23 tests of `tests/test_makers.py` fail when Python runs from an environment inside your home folder or a temporary one. They start small programs in a sandbox that hides those
folders, and so hides that Python too. The benchmark is not at fault. With a Python installed elsewhere, such as Homebrew's with the packages in it, they pass. On other systems they are skipped.

Licence of the code: Apache License 2.0 (`LICENSE`, `NOTICE`). The companies are data, and so is every file that holds a company's records, series
or a model's answers about it: CC BY-NC 4.0 (`LICENSE-DATA`). For non-commercial purposes, anyone may run models on these companies, publish the
results, and train or tune a model or an agent on them. An added permission lets anyone, a company too and for a commercial purpose too, evaluate
models on them and publish the results. Any other commercial use needs the author's written permission: selling them, including them in a paid
product, or training a model on them for commercial purposes. The scored exam uses other companies, which stay closed. `DATA-LICENCE.md` lists the
data files and gives the terms in full. The three typefaces in `site/vendor/identity/specimen/fonts/` keep their own, the SIL Open Font License 1.1, beside them.

Every company and person is synthetic.
