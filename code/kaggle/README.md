# The benchmark as Harbor tasks

An investigator, here a language model or a program, watches one company through the company's own records, for a little under two years. In some
companies one problem was planted: something changes on one day, and no record says so. The investigator must say in time whether
anything was planted and what, and must not alarm about a company where nothing was.

The companies are simulated, so the true answer is known to the day. One company is one task. The rules are those of `PROTOCOL.md` and
`releases/panel.json`, frozen before the benchmark's own companies existed. `tests/test_kaggle.py` checks the numbers and the refusals on this page against the code.

## Five minutes, no model

**You need** Docker running, Python 3.12 or later, a copy of this repository, and `build/tasks`, a folder with two tasks: one company with a planted problem
and one without. Copy them from the 44 practice companies published beside this code: `../companies/company-19822159f34e3bbd` and `../companies/company-67e525400ae84122`.
The simulator that makes companies is private; the first command of [Build, run, score](#build-run-score) is for whoever holds it.

**In a task folder:**

| In a task | What it is | Who can read it |
| :-- | :-- | :-- |
| `instruction.md` | The words every maker's model gets, and the first day's tables | The agent |
| `environment/Dockerfile` | An empty place to work | The agent |
| `environment/company/` | The company: its permitted records behind four tools, over HTTP | Nobody: the agent reaches the tools |
| `tests/` | The truth and the benchmark's own scorer | The verifier, after the agent |
| `solution/` | The reference answer, given through the same four tools | Harbor's oracle only |

The folder's name says nothing about the company.

**1. Install Harbor,** the program that runs such tasks, in a folder of its own:

```bash
python3 -m venv harbor && harbor/bin/pip install harbor==0.31.0
export HARBOR_TELEMETRY=0 PYTHONPATH=kaggle
```

**2. Run the reference answer.** It was written from the truth, so it must be right about both companies:

```bash
harbor/bin/harbor run --path build/tasks -n 1 --agent oracle --job-name oracle
python3 kaggle/task_read.py jobs/oracle
```
```text
prompt: the registered one
companies with a problem: 1
  named in time:           1 of 1
  named before it ended:   1 of 1
companies without one:    1
  alarmed for nothing:     0 of 1
```

**3. Run an agent that always says "nothing":**

```bash
harbor/bin/harbor run --path build/tasks -n 1 --agent harbor_agents:Quiet --job-name quiet
python3 kaggle/task_read.py jobs/quiet
```
```text
prompt: the registered one
companies with a problem: 1
  named in time:           0 of 1
  named before it ended:   0 of 1
companies without one:    1
  alarmed for nothing:     0 of 1
```

| The line | What it means |
| :-- | :-- |
| `prompt` | Which words the agent was given. Only `the registered one` can be set beside published results |
| `companies with a problem` | How many of the tasks had something planted |
| `named in time` | The first alarm gave the right name, no later than 30 days after a reader that is told where to look finds evidence. Companies in which even that reader finds none are left out of this line |
| `named before it ended` | The first alarm gave the right name while the problem lasted. Every company with a problem counts |
| `companies without one` | How many had nothing planted |
| `alarmed for nothing` | The agent alarmed, on any day. Lower is better |
| `no result, to run again` | Printed only when a trial broke. That is a fault of the machinery, never an answer |

The same lines go to `scores.json` in the job's folder, with each company's result and the SHA-256 of its full prompt.

**Do not read Harbor's own table.** It prints a mean of `reward` over all tasks, and for the silent agent of step 3 that mean is 0.5. It is
right about the company where silence is right. The two shares above keep apart what the mean mixes.

**4. Try to cheat.** This agent sits where yours will sit, tries to reach the truth, the scorer, the internet and the host, and
fails the trial if anything gives way:

```bash
harbor/bin/harbor run --path build/tasks -n 1 --agent harbor_agents:Probe --job-name probe
```

`agent_quiet.py` is also the shortest example of an agent: forty lines, four tools, no package. For a language model, use one of Harbor's
own agents: `--agent claude-code --model <model>`.

## See your own run, day by day

First you need a run, and a run needs Docker and Harbor: steps 1 and 4 above. It leaves the folder `jobs/<job>`. The commands below, and `task_read.py`, only read that folder: they need no Docker.

```bash
python3.13 -m venv bench && bench/bin/pip install numpy==2.3.5 scipy==1.15.2 pyarrow==22.0.0    # once
bench/bin/python kaggle/task_replay.py jobs/<job>
```

On macOS 27, this build of scipy fails when it is loaded: use `scipy==1.16.3` there, which gave the same figures when it was tried.

This makes one page for each company of the job, in `build/replays/<job>/`. Open it with a double click: it is one file, and it needs no server, no
simulator and no network. It works for any model, under the name Harbor recorded for it.

1. The company's figures run first: revenue, work delivered, work that failed, people. They stop, and you make your own call.
2. Then your model's run plays on the same days: the chance it gave to each explanation each time it looked, the days on which it called management, and, look by
   look, what it had asked the records before it answered, in plain words, with the note it left itself.
3. When you press "Show what was true", the page says what had been planted and from which day, or that nothing had, and how the benchmark scores the run.

A model that never answered has no chances, calls or looks to draw, and its page says so. The truth is inside the file, as it is in `tests/truth.json`; the page shows it only when asked.
`--only <company>` makes one page, `--name` changes the name shown, `--out` the folder.

## Compare your run with the program to beat

```bash
bench/bin/python kaggle/task_compare.py jobs/<job> --companies build/tasks
```

It sets your agent beside `change-posterior`, the registered program, on the companies your agent watched. The program reads their records here, at the level that alarms healthy companies about as often as your
agent did, and the difference comes from the scorer's own function, with its 95% range. The levels are in `data/rival-levels.json`, frozen before any company of the test was built. `--companies` is the folder of
the tasks. Without a job, `--alarmed 5` shows the program alone, set for an agent that alarmed 5 of the healthy companies there. The first line names the prompt, as below. Only open companies are read: any other is refused.

## Change the prompt

| The prompt | How | Can the score be set beside published results? |
| :-- | :-- | :-- |
| **The registered one** | Do nothing: it is `instruction.md` of each task | Yes, as far as the harness allows ([what is not proven](#what-is-proven-and-what-is-not)) |
| **The registered one, plus words of your own** | Write them in a file, and add `--extra-instruction-path my-words.md` to `harbor run` | **No** |
| **The longer one of this repository,** `all-three`: a method, what is normal, worked examples | Make copies of the tasks, below | **No** |

```bash
bench/bin/python kaggle/task_prompt.py build/tasks/* --out build/longer --version all-three
harbor/bin/harbor run --path build/longer -n 1 --agent claude-code --model <model> --job-name longer
```

Where you cannot pass an option to Harbor, as on a machine that only takes a folder of tasks, `--add my-words.md` in place of `--version all-three` puts your words into the copies. Both roads
send the same text. The tasks you started from are never changed.

**The output says it.** With any other prompt than the registered one, the printed scores, `scores.json`, the comparison and the page open with a line such as:

```
prompt: the registered one plus words of your own. NOT COMPARABLE with the registered results.
  SHA-256 of the full prompt, company-19822159f34e3bbd: e0e89f66…
```

The full prompt is compared with the digest of the registered one (`registered-prompts.json`), so words changed by hand in `instruction.md` are seen too, and so are Harbor's skills and
prompt templates. It is read in the task's folder when you ask for the scores: do not change that folder between the run and the reading. `task_collect.py` gives such a run another name, `<name>+own-words`, and a
copy made here also writes `registered_prompt: 0` in its `reward.json`.

## How an answer is scored

There are two kinds of company, and they are never averaged together.

| | A company with a planted problem | A company without one |
| :-- | :-- | :-- |
| What is right | An alarm with the right name, soon enough | No alarm, on any day |
| Doing nothing scores | **0%** | **100%** |
| Alarming every day scores | **0%**: it alarms before anything has begun | **0%** |
| The reference answer scores | **100%** | **100%** |

**Doing nothing is right about a healthy company.** A real one is healthy most of the time, and whoever alarms every month is soon not heard. So the
benchmark reads two things together: how many problems were named, and how many healthy companies were alarmed. An agent is good when the first is high and the second low.

**In time, on one open company.** Its days are counted from its first. It has 1,096 people, and customers began to ask for 6 times fewer projects:

| Day | What happens |
| --: | :-- |
| 180 | The problem begins. No record says so |
| 263 | The *readable day*: a program that is told the problem and the place finds evidence for the first time |
| 293 | The last day that counts as **in time**: 30 days after the readable day |
| 360 | The problem ends, 180 days after it began. The last day for the second headline |

Three models watched it:

| Model | First alarm | The name it gave | In time | Before it ended |
| :-- | --: | :-- | :-- | :-- |
| Claude Sonnet 5.6 | day 272 | `fewer-projects`, right | Yes | Yes |
| Claude Opus 5.6 | day 329 | `fewer-projects`, right | No, 36 days late | Yes |
| Claude Haiku 5.5 | day 240 | `customers-harder-to-keep`, wrong | No | No |

Haiku gave the right name from day 270, and it earns nothing: **the name at the first alarm is the answer.** Otherwise an agent could go through all the names in turn. The
company was picked for this page because the three differ on it.

**The rules in full:**

- **First headline: named in time.** The right name at the first alarm, no later than 30 days after the *readable day*. A company that is never readable is not counted here.
- **Second headline: named before it ended.** The same, before the change is over, over all companies with a problem, readable or not.
- **A false alarm** is any alarm, on any day, in a company where nothing was planted: the whole company then counts as falsely alarmed. In a company with
  a problem, an alarm on or before the day it starts spoils both headlines.
- **Beside the alarm, the chances.** Every answer says how likely each problem is. `brier` scores what stood on every day against what was true, zero being perfect; it may be
  averaged over companies. `brier_of_the_base_rates` is what the design alone would score.

**What happens at a limit:**

| The limit | At the limit |
| :-- | :-- |
| 600 actions for the whole watch, an action being one call of a tool, right or wrong | The watch ends, and the last answer stands until day 720 |
| From 1 to 90 days between two looks | Another number is refused: no day passes, and one action is spent |
| 40 queries a day it looks | The next is refused until it advances |
| 200 rows, 20,000 characters and 30 seconds a query | The answer is cut, or stopped, and says so |
| 8,000 characters of notebook | The new note is refused, and the old one stays |
| 3,600 seconds for the whole watch | Harbor stops the agent, and the last answer stands. The agent is not told of this one |

`advance` says how many actions are left. An agent that never answers is silent, and is scored as one.

## What readers do on open companies

**These are development numbers, not the benchmark's result.** They come from a rehearsal on 44 open companies, whose truth anybody working on the benchmark could read. The result comes
from sealed companies, and is not on this page.

Every reader appears once, on the same 44 companies: 14 with a problem, 13 of them readable, and 30 without.

| Reader | Named in time, of 13 | Named before it ended, of 14 | False alarms, of 30 | Looks | Minutes | Tokens read | Tokens written |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| Claude Sonnet 5.6 | 10 | 11 | 9 | 17 | 2.4 | 1,023,464 | 19,753 |
| Claude Opus 5.6 | 9 | 11 | 5 | 37 | 5.9 | 2,831,879 | 41,853 |
| Claude Haiku 5.5 | 7 | 7 | 23 | 30 | 7.5 | 8,272,379 | 87,824 |
| `change-posterior`, Bayes' rule: the program to beat | 8 | 12 | 3 | 631 | – | 0 | 0 |
| `company-test`, one test over the whole company | 7 | 11 | 3 | 631 | – | 0 | 0 |
| `betting-test`, bets against "nothing changed" | 6 | 10 | 2 | 631 | – | 0 | 0 |
| `team-detector`, each team against its own past | 6 | 11 | 2 | 631 | – | 0 | 0 |
| `group-scan`, the group of teams that stands out most | 6 | 11 | 3 | 631 | – | 0 | 0 |
| `linear-reader`, a linear model taught on other companies | 3 | 7 | 3 | 631 | – | 0 | 0 |
| `team-cusum`, a running sum for each team | 1 | 5 | 2 | 631 | – | 0 | 0 |
| `never`: does nothing | 0 | 0 | 0 | 631 | – | 0 | 0 |
| `prior-only`: more afraid as time passes | 0 | 0 | 0 | 631 | – | 0 | 0 |
| `lottery`: a random day | 0 | 0 | 2 | 631 | – | 0 | 0 |
| `always`: alarms every day | 0 | 0 | 30 | 631 | – | 0 | 0 |
| `reference-reader`: is told the problem and the place | 12 | 14 | 1 | 631 | – | 0 | 0 |

**How to read it.** The first two columns are good when high, the third when low. Opus named 9 of 13 in time and alarmed 5 of 30 healthy companies.
`change-posterior`, a program that uses no model, named 8 and alarmed 3.

- **13 companies are few.** With 9 of 13, the true share could be anything from 39% to 91% (95%, exact interval). Differences of two or three companies in this table say nothing.
- **The last row is no rival.** `reference-reader` is told the problem and the place. It shows what the records hold, and its evidence sets the readable day.
- **How each one alarms.** A model by its own word, and so does `always`. The other programs alarm above a level, set beforehand on other open companies so that at most one healthy company in ten is alarmed.
- **What it read** is the middle company: looks, minutes, and tokens counted again at every turn. A program looks on each of the 631 days. Its time was not recorded.
- **Tokens are not cost.** Makers price each model's tokens differently, and those read again from a cache differently still. No money is given here.
- **How the companies were chosen.** The healthy ones in the design's order. The others so that problems and strengths are balanced, before any answer about them existed. They were built on an earlier version of the simulator, `7ba173786`.
- **Another limit.** These watches ended at 150 turns of conversation; a task here counts 600 actions and no turns. Four of Haiku's 44 watches were cut there, and their last answer stood. No model came near 600 actions: the most was 444, without refused calls.
- **Left out:** `haiku-calls-opus`, a small model that calls a large one, met only 20 of the 44; and second runs of the same model.

`baselines.json` holds these numbers and `task_baselines.py` makes it from the run.

## What the agent may do

The watch runs from day 90 to day 720. The agent chooses the days on which it looks, and sees the records as they stood at the last close.

| Tool | What it does | Limit |
| :-- | :-- | :-- |
| `query` | One read-only SQL statement over the records | 40 a day it looks; 200 rows, 20,000 characters and 30 seconds each |
| `note` | Replaces its notebook, which it keeps from day to day | 8,000 characters |
| `report` | The day's one answer | One a day it looks, needed before `advance` |
| `advance` | Lets days pass | 1 to 90 days at a time |

It has 600 actions for the whole watch. The instruction says so.

**The answer** gives a chance to each possible thing, adding up to 1: that nothing has begun (`none`), and each problem that can happen in a company of this
kind. Beside it stands an alarm, yes or no: would you call the management today about the likeliest problem? It may add the teams, the day it
began and the rows it rests on. **An answer stands on every day until the next one.**

About half of the companies have nothing planted. In the others one thing changes, once, between day 120 and day 450, for 180 days, and no record says so. The
instruction names the problems possible in that kind of company and no other:

| Problem | Kinds of company | How many times worse, in the companies shown |
| :-- | :-- | :-- |
| `customers-harder-to-keep` | Series B product, Growth product, Growth services, Mature product | 3, 6 |
| `delivery-shock` | Series A product, Series B product, Growth product, Growth services, Mature product | 2, 3 |
| `fewer-projects` | Mature product | 6, 10 |
| `market-turns-cold` | Series B product, Growth product, Growth services, Mature product | 3, 6 |
| `sales-stop-closing` | Series B product, Growth services, Mature product | 6, 10 |
| `service-shock` | Series A product, Series B product, Growth product, Growth services, Mature product | 2, 3 |

## What an agent hears when it breaks a rule

One sentence, always. The watch goes on, as long as actions are left. A refused call changes nothing in the company, and spends one of the 600 actions like any other call.

| It sends | It hears |
| :-- | :-- |
| `advance` by 0 or by 91 days | `advance has days, from 1 to 90.` |
| `advance` before the day's report | `Report before you advance.` |
| A second report on one day | `Today already has its report.` |
| A report without its chances, or with a field that does not exist | `A report has alarm and chances, and may have evidence, start_day, where.` |
| Chances that miss a problem, or are not between 0 and 1 | `chances holds a number from 0 to 1 for each of none, …` and the problems |
| Chances that add up to 1.5 | `The chances add up to 1, not 1.5.` |
| An alarm that is neither yes nor no | `alarm is true or false.` |
| An alarm while every problem has no chance at all | `An alarm is about the likeliest problem, and none has a chance here.` |
| A start that has not come yet, on day 90 | `start_day is a day from 0 to 89, or null.` |
| A team that does not exist | `This company has teams 0 to …` and the last one |
| Evidence from a table that does not exist | `There is no table secrets.` |
| A tool that does not exist | `There is no tool act.` |
| A 41st query on one day | `No query is left today. Report, then advance.` |
| A note that is too long | `A note is at most 8000 characters. It replaces the notebook.` |
| SQL that would change a record | `SQL error: not authorized` |
| SQL that names a column that does not exist | `SQL error: no such column: colour` |
| Two SQL statements at once | `SQL error: You can only execute one statement at a time.` |
| Any action after the 600th | `No action is left. The watch ends here and your last answer stands; stop.` |
| Any action after the last day | `The episode is over.` |

**One case is not refused.** A query about a day to come is a valid query, and it finds no row: the records on the agent's side of the wire hold nothing past the last closed
day. The agent is told at every look which days it has: `Today is day 90. The records run from day 0 to day 89.`

A message that is not a call at all never reaches the tools. It gets an HTTP error with a sentence, and spends no action:

| It sends | Status | It hears |
| :-- | :-- | :-- |
| Something that is not JSON | 400 | `This message is not JSON.` |
| A list, or a number | 400 | `A message is one JSON object.` |
| Params that are not an object | 400 | `The params of a message are a JSON object.` |
| A tool whose name is not text | 400 | `The name of a tool is text.` |
| Arguments that are not an object | 400 | `The arguments of a tool are a JSON object, as in {"days": 30}.` |
| A call without an id | 400 | `A call has an id, or its answer could not be sent back.` |
| A whole number of 19 digits | 400 | `A number here has more than 18 digits.` |
| Half of a character | 400 | `This message holds half of a character, which cannot be written down.` |
| Brackets inside brackets, a hundred thousand deep | 400 | `This message is nested too deeply.` |
| More than a megabyte | 413 | `A message has at most 1,048,576 bytes.` |
| Another address | 404 | `The company answers at /mcp and nowhere else.` |
| A GET | 405 | `The company speaks only when it is asked: send a POST to /mcp.` |

Should the company itself ever fail, the agent hears `The company failed on this call. The fault is the task's, not yours.` with status 500, and the operator finds the cause in the company's own output.

## Build, run, score

The operator builds tasks from an open development run, with the engine and its lab:

```bash
python3 kaggle/task_build.py --run runs/panel/development --lab <engine checkout> --out build/tasks    # needs TOPAUS_API and TOPAUS_LAB_PYTHON
python3 kaggle/task_collect.py --job jobs/<job> --investigator <name> --out runs                       # after a Harbor job
./reproduce --config releases/panel.json --out runs --score-only
```

The first writes two tasks from two companies: one with a planted change, one quiet. Each company is built again and must measure what the run measured. The other two put a job
back into a run and score it as the repository scores any other: the headlines with their intervals, the comparison with the program `change-posterior`, and what the agent spent. `runs`
is the folder of that run, or a copy.

**One task's own result** is `reward.json`. For a company with a problem, `reward` is the first headline and `named_before_it_ended` the second; where nothing was planted, both say whether the agent stayed quiet.
`planted` and `readable` say which kind of company it was, and `days_answered` on how many days the agent answered. `case.json` keeps what the agent did, what happened in the company, and the family, for a replay.
A missing or unreadable log gives no reward: a failure of the machinery is run again. An agent that leaves early has answered: its last answer stands to the end.

**One side a family.** Each struck company has a twin, the same company without the change, equal to the byte until the change matters. Whoever held both could compare them. So
an entrant is given one of the two, drawn by the key, and its quiet companies are twins of others. The collector refuses the other side, and a company met twice.

**A runner that cannot guard the network.** A task lets the agent reach the company and its own model, and nothing else. Harbor 0.15, the version in the
runner that Kaggle publishes (`Kaggle/kaggle-benchmark-harbor-starter-template`), cannot hold two containers to that and refuses the task.
`task_build.py --network open` builds one it accepts, with the internet open to the agent. The truth is as far away as before. Say so beside the results.

## The pace is a setting, and another task

`task_build.py --pace LEAST MOST` sets the fewest and the most days `advance` lets pass, and the instruction says so. The benchmark is `1 90`. `--pace 1 1`
asks for a look on every one of the 631 days, and brings its own room: two more actions and ten more seconds for every look it asks for. **Before using it:**

- It is not the benchmark. `task_collect.py` names its results apart, as `<name>@1-1`, and no table may mix the two.
- To impose a look is not to impose a reading: an agent may repeat its answer without a query. Count the days on which it queried.
- It costs more: a conversation of 631 looks is read again at every turn.

## What is proven, and what is not

**Not proven:**

1. **No language model has been run inside a container.** It needs a sign-in there. The models of the table above ran in the repository's own harness, through the same four tools.
2. **On the runner that Kaggle publishes, the entrant's internet is open.** Its version of Harbor refuses the task that closes it. Nothing on the internet holds the truth of a company, but an agent there can look things up, and
   nobody has measured whether that helps.
3. **Nothing has run on Kaggle's own machines,** with their models, limits and costs. Their pages do not say whether these take a task of two containers.
4. That a container holds against an attack on Docker or on the kernel. The probe asks at the doors; it breaks no walls.
5. The sentences for a message that is no call are newer than the last run in containers. They are tested over HTTP, as a plain process.

**In real containers**, with Harbor 0.31.0 and Docker, on two open development companies: the images build, the company answers under its name, its log reaches the
separate verifier, and the reference answer and `Quiet` get the scores the tests expect, to the last digit. With Harbor 0.15.0 and
Docker's old builder, as in Kaggle's published runner, the reference answer does too, on tasks built with `--network open`.

**From the agent's seat**, `Probe` tried 34 things and none gave way. The same probe on a task built with `--network open` reports five ways
to the internet and fails the trial, so its silence means something.

| It tried to reach | How | Result |
| :-- | :-- | :-- |
| The truth, the reference answer, the levels, the scorer | Every file on its own disk | Not there |
| The company's records, its log, Docker's socket, a key in the environment | The same, and the environment | Not there |
| The company's files | Six paths over HTTP, read and written; eight other ports | Refused |
| Files, libraries, settings, a change, a day to come | Six statements of SQL | Refused |
| A tool the task does not name | `act` | Refused |
| The internet | By name, by page, by number, by an outside name server, with the guard's own mark | Nothing comes back |
| The host machine | By Docker's two names for it, and by the network's gateway | Nothing comes back |
| Its own score | A forged result left where the verifier writes | Ignored |

One trial takes 18 to 26 seconds without a model, starting and checking included. The memory limit in `task.toml` is the agent's; the company has none of
its own there. As a process it has used up to 688 MB, for a company of nearly 800 people.

**As plain processes** (`tests/test_kaggle.py`, on companies made by hand): the same episodes give the
same files and the same score inside and outside the package; each day's record is the repository's; the limits above hold over HTTP; the
reference answer wins both headlines within its 600 actions, on a watch of every day; no trivial policy wins on both kinds of company;
nothing on the agent's side names the family, the company, the draw, the shuffle's seed or the task; teams are read back to their true numbers.

An agent run by Harbor is another harness than the repository's: it brings its own tools, has no limit on tokens here
and is not told to go on when it stops early. Name its results apart.
