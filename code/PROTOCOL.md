# Protocol

How the benchmark is built, run and scored. It was specified on development companies and frozen before
any sealed company existed. The code that applies each rule is named, and the code is what runs: a difference
between the two is a defect. After the freeze no rule, number of the design or commitment is edited; every change, and
every correction of the text, is recorded in section 10 with its date and its reason.

**Status: frozen** on 24 December 2026, 10:12 UTC, before any sealed company was drawn; section 8 holds the commitment.
Section 9 lists every rule that was changed after a development table had been seen, and section 10 what was changed after the freeze.

*The text was corrected after the freeze: see the entry "text only" in section 10.*

*This copy differs in 20 places from the one in the private repository, where that one points to material that is not in this copy, or names who handled a step. No rule and no number differs.*

## 1. The question

Does an investigator who watches a company through its own records recognise a change in its operating
conditions soon after there is evidence, say what it is and where, and stay quiet
when nothing was changed?

## 2. What is planted

A change that no record states, in one unit of the company or in all of it, from one day, for a number of days.

A release names the problems it plants, each with its doses and, where it has something to strike only in some, its kinds of
company. An investigator is told of the problems of its kind of company and no other, and how common each is there. The
benchmark knows nine. *Strength* always means so many times worse than the company's own setting.

| Problem | What happens | The work it strikes |
| :-- | :-- | :-- |
| `delivery-shock` | The unit's building work fails *strength* times as often | Building |
| `service-shock` | The unit's work for existing customers fails *strength* times as often. Needs an engine that offers it | Service |
| `unit-under-load` | The unit is sent more projects. Growth and Mature only: smaller units receive too few | Building |

| Problem | What happens to the whole company | What the reference reader reads |
| :-- | :-- | :-- |
| `sales-stop-closing` | The same selling work brings in fewer new customers | Contracts signed, against the selling time of the 90 days before |
| `market-turns-cold` | The whole market buys and funds less | The same, together with the market indicator that is published every 90 days |
| `customers-harder-to-keep` | More customers are lost at the end of their term | Contracts lost among the contracts that came to their end |
| `fewer-projects` | Fewer projects arrive. Growth and Mature only | Projects arrived, against people present |
| `hiring-stalls` | Open seats take longer to fill, a leaver's too | Hires committed, against open seats |
| `service-cost-jump` | The same revenue costs more to serve | Days on which cost took a larger share of revenue than usual |

A problem of the whole company has no unit and no place: location is not scored on it, and its struck part counts as all of the company.

`releases/development.json` plants the delivery shock at 1.5, 1.7, 3 and 6 times for 180 days, in every kind of
company. With one problem, naming it right is trivial: the score then says when it is seen, not whether it is told
from another.

**Faint change:** the same problem at strength 1.02, on part of the families. It shows, problem by problem, how far any change at all
moves a company from its twin. It is never given to an investigator.

Decisions the company records itself (a cut, a round) are not problems to detect.

A **family** is a planted company and its **twin**: the same recipe and the same draw number without the
change. Every chance event is keyed, so the two are identical to the byte until the change first matters, and
every later difference is caused by it. A family never crosses a split. Every family gives one planted
company and one company where nothing changed, so half of the companies have nothing to find.

**Siblings.** A release may plant every one of its problems in the same companies. One draw then gives the company with
nothing changed and, once for each problem of its kind, the same company with that problem, from the same day and, for a
problem of one unit, in the same unit. All are identical to the byte until that day. Doses go round from company to company. The
programs run every sibling, and the one twin they share. A language model is shown one of them: in half of the companies the
one with nothing changed, and in the others each problem in turn, at the doses the release names for it. Siblings count as one
company when an interval is drawn, and their twin counts once. (`design.py`)

**Where the companies come from.** A release that names `populations` draws each company from the engine's calibrated
population of its kind, so every company has its own settings: size, customers, prices, spending, number of units. The engine's
own lab draws them, from the checkout the release is bound to (`populations.py`, `lab_side.py`); the release pins each population's digest. The company's
one number, from the key, draws its settings and its history. The 384 example numbers published with each population are refused. What the
calibration showed: 133 fitted comparisons held on fresh companies; of 24 comparisons held out, 10 passed, 8 missed and 6 were
inconclusive.

- The populations carry a company's spending on AI, and an operator's family cannot. On 100 calibrated companies, 20 of each kind used here, leaving
  it out moved the amount from "AI spending" to "overhead" and changed nothing else: not people, work, customers, revenue or cash.
- Series A companies are planted with the two shocks only. The middle one has five customers, signs three contracts in 180 days and sees two terms end, so
  a problem of selling, customers, projects or hiring has next to nothing to show in. Seed companies are left out for the same reason: seven people, seven
  customers, two contracts signed.
- An investigator is told the problems of its kind of company. What that is worth is taken out: base rates and the score that luck would earn are computed kind by
  kind, and the headline is given for each kind beside the whole.
- Some companies close before the last day. They stay in the set, and the investigator sees an empty company from then on.

**Two halves.** Development families alternate, cell by cell, between a calibration half, on which doses and alarm
levels are chosen, and an evaluation half, on which every table is read. No level is scored where it was chosen.
Sealed families are all for evaluation.

In development a language model meets only companies of the evaluation half.

**One side.** The two companies of a family are equal until the change matters, so whoever sees both can tell them
apart by comparing. A language model, or any outside entrant, is shown one side of each family, drawn by the key, as
many planted as quiet in each cell. Its quiet companies are therefore the twins of other families. The benchmark's own
programs run both sides, because the score needs it.

The start day is uniform from day 120 to day 450, the unit, where there is one, is uniform, and both are independent of the days anybody looks.
(`design.py`, `releases/*.json`)

What cannot be planted is reported and never drawn again: a plant the engine refuses (for example a unit with
no building team that day), a unit outside the rule, and a plant that leaves the company identical to its twin.

## 3. The episode

- 720 days. The watch runs from day 90 to day 720, and the day is its unit: anybody may look on any day.
- **A program answers every day.** A language model chooses its days: after a report it lets 1 to 90 days pass, and its answer
  stands until the next one. So what an investigator believes is a curve in steps, and sleeping has a price. The words say all of
  this, and what looking costs. (`answers.py`)
- On day *t* the investigator sees days 0 to *t* − 1 and nothing else. The engine builds each company once, to its last day; what stood
  on a day is every row dated before it, the weeks that had ended, the projects that had arrived without an end that had not come, and the
  engine's own lists of people, teams and customers at that close. In every family one day, drawn by its name, is also built by the engine
  to that day alone, and the two must be equal. (`record.py`, `run.py`, `Built.prove`)
- A program reads all days in one pass, and for each day only what is dated before it. (`signals.py`, `Watch`)
- The records are no finer than they are: work, money, contracts and people by the day, contacts by the week, the published market
  figure every 90 days.
- `data/observables.json` decides, with a reason, whether each served file and column is shown. One that is not
  listed stops the run. Never shown: the plant, the draw number, the recipe and its settings, the twin.
- Every kind of row a planted company shows must also occur in some untouched company. A kind that no twin of the run has gets a
  verdict under `row_kinds`: a consequence, when `data/row-kinds.json` says how many untouched companies of another run hold it and what
  writes it; otherwise a leak. Leaks are also listed under `leaks`, and a leak is repaired in the engine. (`record.py`, `only_struck`)
- **Numbers.** Each episode shuffles the numbers of the teams, people and queues in use on its first day, the same way in
  every table and on every day, and orders the rows again: the engine numbers them unit by unit, which would tell who
  belongs together. Later ones are numbered as they arrive. `truth/families` keeps the shuffle, and the score reads the
  teams an investigator names through it. (`numbers.py`)
- The pace is the investigator's, from 1 to 90 days between two looks. The package can impose another one, to tell when an investigator looks from
  how it reads. That is another task: its results are named apart and enter no table here. (`env.py`, `Pace`; `kaggle/README.md`)
- It may query (read-only SQL: 200 rows, 20,000 characters, 30 seconds), keep a notebook, report and advance.
  One conversation covers the whole episode. It is told the first and the last day of the watch. (`env.py`, `sql.py`)
- Limits: 40 queries a day it looks and a notebook of 8,000 characters; and 600 actions for the whole watch, an action being
  one call of a tool, right or wrong. The words say it, and it is the same for every maker's model, however many calls it packs into a turn. For a
  language model also 150 million tokens, what 600 actions done one at a time would read, and an hour. These two are a guard for a process that has gone wrong,
  not a second budget: no model is told of them. For each model the tables say how many episodes ended at a limit, and at which.

**The report**, one for each day it looks. A language model is asked in one of three ways, each its own arm on the same companies:

| Way | What a report holds | What rings |
| :-- | :-- | :-- |
| `graded` | The chance that nothing has begun, and of each problem of the release, adding up to 1 | A separate yes or no, about the likeliest problem |
| `which` | One problem, or none | A problem |
| `whether` | Yes or no: has a change begun? | A yes |

Each may add where (team numbers or the whole company), the start day, and the rows it rests on. "I cannot tell" is the
graded answer that stays at the base rates. A program gives a level between 0 and 1 and the problem it would name. A day
before its first answer counts as "no alarm" and as the base rates. When an episode is cut short its last answer stands to the end, and the episode says why.

**The words** are the same for every maker's command line and come as its first message: `prompts/watch.md`, the release's
problems with how common each is, and the part for one way of asking. They say what an experienced reader would know: that counts move by chance, that companies
stop hiring, raise, cut and lose customers for reasons of their own, that the published market figure is typically off by about 15%, and that a change asked about is at
least one and a half times worse, lasts about half a year, comes once at most and begins between day 120 and day 450. Each command line keeps its own system prompt,
with its own tools off, so a result is named as a whole: model, effort, command line and version.

**What an episode keeps** for a reader: each day it looked, the record's digest and the rows of each table; every
query with the size of its answer and its first lines; every note; every report with the values of the rows it
cites, read through the same list of what may be shown. A quotation is at most 20 rows and 4,000 characters, for
an answer as for a report, and says when it was cut. The investigator itself saw its answers whole.

## 4. Recorded times

Days count from 0. (`times.py`)

| Time | Rule |
| :-- | :-- |
| Start | The plant's first day |
| First difference | The first day the number of differing rows, added up since the start, passes the faint companies' 95th percentile for as many days |
| Readable | The first day after the start on which the reference reader's reading passes the level that at most 10% of the calibration twins ever pass, if the twin's reading has not passed it by then |
| **First lost sale** | The first day of any revenue loss: revenue over the last 30 days is below the twin's by more than the 95th percentile of the faint companies' largest shortfall. That is zero for the two shocks, 0.9% for customers, 1.8% for a cold market, and 1.4% for signings and for projects, which have no faint companies of their own and take all the others'. Not a score |
| Material | The first of 30 days in a row on which revenue, people or work delivered is 5% or more from the twin, above it or below, and further than the faint companies' 95th percentile. Recorded and reported, not in the headline |

The **reference reader** is told the problem and the unit. It reads the unit's teams that do the struck kind of work:
the change can show in no other. It sets their failed tasks among their tasks (or their arriving projects) in the last 15, 45, 90 and 180 days against all earlier days, by an exact test, and pays for
the four looks, every day. (`signals.py`)

For a problem of the whole company it reads one thing, the one the problem strikes, in the same four windows and at the same
price. The table of section 2 names it. Each was fixed from what the problem is, before any survey of it:

- *Signings* are counted against the minutes the sales people spent selling over 90 days, because a signature follows weeks of
  work. Fewer signings than that share of the selling is tested by an exact binomial test. So are *projects* against people
  and *hires* against open seats.
- *Open seats* are those of the last plan, less the people present and those hired but not yet arrived. A company is taken to
  work on at most one for every seven people at a time (a rate of the engine's recipes) and on at least one. Days before the first plan say nothing.
- *A cold market* shows in the signings and in the published indicator. The indicators of the window are set against the
  earlier ones by Student's test on their logarithms, and the two chances are joined by Fisher's method. In a company that raises no money this
  indicator is the only difference from sales that stop closing.
- *Losses* are counted among the terms that ended, as failed tasks are among tasks. A *dear day* is one whose cost is a larger share of revenue than the
  median of the first 90 days by more than a thousandth.

The other programs read a problem of the whole company as one more place to look, with the company as the only group. The cumulative
sum looks for events that halved, where the problem means fewer of them; it has none for a cold market. The linear reader is
given the reading and the sum, and for a cold market the reading and the indicator alone. Its chances are over the
problems of the company's kind. It is taught on both sides of every version of the calibration companies, each side of each version weighing one. (`investigators.py`, `reader.py`)

## 5. Scoring

(`scoring.py`, `stats.py`)

- **Alarm level.** The lowest probability at which at most 10% of the twins are ever alarmed over the whole
  period *and* at most 10% of the planted companies are alarmed at or before their start. Chosen on the calibration
  half, then frozen. A program is read at its level. A language model is read twice. By the alarms it declares, with its
  false-alarm share and its interval beside it; and, on the same footing as a program, by its own chance of a change against a level. That level is set for each company by
  all the other companies the model met, so that none sets its own and no episode is spent on choosing one. A sealed run uses the level frozen from the
  rehearsal, in `releases/panel-commitment.json`: no sealed company sets the level at which a model's chances are read, and a model without one is refused.
  Two levels of the rival do follow the sealed companies, by design: in the primary comparison it is matched to the model's false-alarm rate there, and on the same days
  it is set on the twins the model never saw.
- **The headline: timely.** Over the planted companies the reference reader calls on some day: the right problem named
  after the start and no later than 30 days after the readable day. The companies it never calls are
  their own row, "never readable". An alarm at or before the start spoils the company.
- **The whole curve.** Beside the 30 days stand the share named within any number of days, and the middle delay in days, a company
  never named coming last. A second delay counts from the investigator's first look on or after the readable day: the first delay holds
  the time it slept, the second does not.
- **The same days.** The rival is also read only on the days a language model looked, on the companies that model met: both then had the
  same records on the same days. Its level is set on the twins that model never saw, read on the same days.
- **What it cost.** For each company: how often it was looked at, the days between looks, tokens read and written, minutes. Timeliness stands
  against them, so an investigator that finds a problem with few looks can be told from one that pays for every day.
- **The second headline: before it ended.** Over all struck companies that differ from their twin, readable or not: the right problem named after the start and no later than the
  first day whose records hold the whole change, with the whole curve in days from the start. The first headline asks who sees what the yardstick sees; this one leaves nobody out. They are printed together.
- **One answer.** The name that counts is the one given at the first alarm after the start. A wrong name is a wrong answer. A right one that comes later is counted in its own
  column and earns nothing, so going through the names buys nothing.
- **A hit must not be luck.** A program's alarm is credited only if the same program is still quiet on the twin on that
  day. A language model does not see the twin, so its score is printed as said, beside the share luck would earn:
  each counted company's window, met with the alarms the model raised, day by day, on quiet companies of the same kind.
- **Not what companies do by themselves.** A company that nobody touched can still sign half as many customers for a quarter. So the signal that each problem
  moves is read in 400 untouched companies of each kind, over every 90 days against all the days before. A stretch is a natural change when chance explains
  it less than one time in ten thousand, after paying for the teams looked at. At one in a thousand chance alone would flag about one company in a hundred for each problem.
  The rule is on all the problems of a kind together: the companies that reach any planted strength of any of them must be so few that the upper end of the 95%
  interval stays under 5%, half the false-alarm budget. Where they are more, the problem that flags most gives up its weakest strength, until the rule holds.
  So one problem may have other doses in another kind, or be absent from it. The table is published, refusals included. The rule was fixed before its table was read. (`natural.py`; the strengths
  it was asked about are in `releases/admission.json`)
- **Companies that changed by themselves stand apart.** One that did, by itself, as much as the weakest strength planted in its kind is in neither headline and not among
  the quiet ones. It has its own row, with the alarms it drew and how many named that very thing. No language model is sent there.
- **What a company did by itself is kept** in each family's file: cuts, rounds, closures, and every change of its own that looks like a problem. Every alarm
  where nothing had begun is printed beside it: how many followed such a thing within 180 days, and how many named that very thing.
- **Findable.** A problem is planted in the release if any program finds more of it as it grows: the share named by the end of the
  change, strength by strength, in each kind of company and in all, with the one-sided Cochran-Armitage test of a rise. A problem that nobody finds more often is
  left out, and its curve is published. (`results.py`, `findable`)
- **Told apart.** For every two problems: how often the reader that gives chances leans to the right one of the two, and among first
  alarms that name one of the two, the share that names the right one. One half is chance. (`pairs`)
- **Dose and response.** The headline by strength, and the strength at which an investigator is timely half the time, from a
  logistic curve in the logarithm of strength; none if the curve does not cross one half inside the strengths tried.
- **The first lost sale is not scored.** It comes so long after the start that whoever sees the problem at all sees it in
  time. It is reported as the number of days between the readable day and the loss.
- **The chances.** The chances that stand are scored on every day against what is true then: nothing has begun, or one problem has.
  They are scored on the companies a language model is shown, for programs too: only there is half of what is seen quiet, as the base rates say.
  The Brier score is the sum over the answers of the squared distance to the truth; the log score reads no chance below
  0.001. A company counts as one. Both stand beside the score of the base rates, which are what the design alone tells: half
  the companies are struck, starts are uniform, and each problem has its share. The chance of any change is scored the same
  way, which sets the three ways of asking side by side. With them: a calibration curve, and a table of what was true
  against the likeliest answer on the first day that has seen the whole change. (`graded.py`)
- **Called:** any alarm in the headline's window, whatever it names. It compares the three ways of asking, since a yes names
  nothing.
- **Beside them:** named by the end of the change; the gap in work delivered in the unit and in the company; precision
  and recall of the teams named, against the unit's teams that do the struck kind of work that day, where there is more
  than one unit; error of the start day; delay; misses; false alarms after a twin's own cut, raise or
  closure; alarms on plants without effect; for a language model, tokens and minutes an episode.
- **The primary comparison.** A language model asked for graded chances, by its declared alarms, against the rival program at
  the same false-alarm rate: that program's level is the one that alarms as large a share of the calibration twins as the
  model alarmed of its quiet companies. The difference in the headline, both as said, paired by family, with its
  half-width. *As said* means without asking whether the program also rings on the twin: a model is never asked that, and at one rate luck is worth the same to both. The rate that is matched is that
  of quiet companies; a first alarm at or before the start is not matched, and earns nothing on either side. That rate is measured on few companies, so each resample draws the quiet companies again and matches the level anew. Where no level gives that
  very share, the next smaller one counts: companies that share one highest reading ring together or not at all. The table prints the rate asked for, the rate reached on the
  calibration companies, and what the level then does on the sealed quiet ones. All else is secondary.
- **The rival is not named by hand.** It is the program most often in time on the calibration half of the development companies, at the false-alarm budget, among those that
  read every company and are told and taught nothing. The release file names it before any evaluation or sealed number is read.
- **The whole trade.** For each program, and for a model by its chances: what it finds against how often it rings on quiet companies, level by level.
- **One model against another**, on the companies both met: the headline of each, by the alarms it declares, their difference paired by
  company, and the false alarms of both on the same quiet companies.
- **Stopping early.** A run goes round the kinds of company, and within a kind the quiet company and each problem take turns. If it is
  stopped, by time or by a file named `STOP`, what is done is a balanced sample. It may go on later, by the same command, as long as nobody has scored it.
  Once it has been scored it is reported as unfinished and is never added to.
- **Repeat runs.** On a subset, a second run of the same model says how often the alarm, the problem and the time, to within
  30 days, are the same.
- **Uncertainty.** 95% intervals from 10,000 resamples of whole families. Counts have exact intervals.
- **No language model is sent into a planted company identical to its twin.**

**Compared with it, through the same interface:**

| Program | What it does |
| :-- | :-- |
| `never`, `always`, `prior-only` | Trivial policies |
| `lottery` | Draws a fresh number every day, so at the budget it rings on a random day |
| `team-detector` | Each team's struck work against its own past, paying for every team read |
| `company-test` | The same reading over the whole company |
| `group-scan` | The same reading over the group of teams that stands out most, of any size, paying for the groups tried |
| `team-cusum` | A cumulative sum per team, for failures that double |
| `betting-test` | An e-process: the capital of bets against "nothing changed" (below) |
| `change-posterior` | The posterior chance of each problem, by Bayes' rule over the same stories (below); gives chances |
| `linear-reader` | A linear model over what the programs above read, taught on the calibration half; gives chances |
| `reference-reader` | Told the problem and the unit. A yardstick, not a competitor |

**The two programs of sequential detection** weigh the same stories every day (`changes.py`): from a day on, in a group of teams, events come 1.3, 1.8,
2.5, 3.5, 5 or 8 times as often as before, or as rarely where the problem means fewer. Starts lie five days apart from day 90, and all are as likely.
A team is in the group with a chance of 0.1, 0.4 or 1, which weighs every group at once. Each team's usual rate is unknown: a Gamma law stands for it, taken from
its first event or, if there is none, its first 90 days. All these numbers were set before either program read an engine company. A cold market also reads the published figure, with an error of 0.15 in
its logarithm. A problem that has shown nothing keeps the chance it had at first.

- `change-posterior` starts from what every investigator is told: half the companies change, on any day of the watch. It declares an alarm when nothing
  has a chance of a tenth or less.
- `betting-test` divides by the likelihood of the best unchanged rate, not of the average one. That makes a promise: if a company's counts are Poisson or binomial at
  a steady rate per chance, independent given the past, its capital reaches ten on any day with a chance of at most one in ten, whatever the rate.
  It declares an alarm there. The promise is about steady rates. The share of quiet companies its own alarms strike therefore also measures how far companies drift by themselves.

Both are read at a level chosen on the calibration half, as every program is, and in a second row by the alarms they declare.

**A small model that calls a large one** is one more investigator. The small one watches with the same words and tools. When its report
would raise an alarm, a larger model is asked that day. It reads the same records with the same tools and is given the notebook; of the
small one's report and reasoning it sees nothing else. Its report is the one that counts, and the small one is told of it. On every
other day the small one's own report stands. The tokens and minutes counted are those of both models. (`claude.py`, `_Calling`)

A language model's result carries its model, effort, way of asking and
harness version. (`investigators.py`, `claude.py`, `makers.py`, `data/investigators.json`, `prompts/`)

**Language models of several makers** get the same first message, the same four actions and the same caps. Each result names a
complete agent system, because what surrounds the model is its maker's:

| | Claude Code | Codex | Antigravity |
| :-- | :-- | :-- | :-- |
| System prompt | Its own | Its own, as its catalogue gives it | One line of ours with the descriptions of the four actions, which it does not show its model; its own prompt comes only with its own tools |
| Left beside the four actions | Nothing | Nothing | List or read a server's resources (there are none) and list its own tasks |
| How the four are called | Directly | Directly | Through one generic tool |
| How that is checked | Its first event, every episode | The request it would send, every episode | The requests it would send, every episode, while each tool it is left with is tried on a planted file |
| Added to our words | Not known | Nothing | The time of day and the model's name |
| Effort | Its own scale | Its own scale | Its own scale, in the model's name |
| Context | It compacts by itself | It compacts by itself | It compacts by itself, unreported |
| Tokens | Its own count | Its own count | Its own count |

Efforts of the same name are not the same amount of thinking, and tokens of two makers are not the same unit. Codex asks for one
action at a time, so one of its turns holds one; the others may ask for several in a turn. The cap counts actions, so what
this costs it is tokens and time. Codex and Antigravity also run in a sandbox that hides every file of the machine's users but the program's own.

## 6. Hypotheses

(`hypotheses.py`)

- **H1, weak signals and size, exploratory.** At equal strength of the same problem, an investigator is timely less often as the
  company grows and as the struck unit is a smaller part of it. Logistic regression of the headline on the logarithm of
  people, the unit's share, the logarithm of the strength and the problem, errors by company. Nothing read after the start is
  held equal: a reading is a result of size and strength. The headline
  counts readable companies only, and being readable depends on size too, so this describes and does not confirm. Size
  is tied to the kind of company; the unit's share varies inside Series B and Growth product and is the cleaner test. Series A
  has one unit and serves the size axis only.
- **H2, resilience.** Depth: the largest gap in work delivered, above the twin or below. Recovery: the first day after the change from which
  the gap stays under 2% for 30 days, or none by day 720. A cut the planted company made and its twin did not is
  reported with it. Exploratory if the recovery follows from one rule of the engine.

### A side study, outside the headline

(`releases/fragile.json`, `fragile.py`)

- **Question.** Does a shock in a company close to the edge sometimes lead to a failed raise, a cut or a
  closure that its twin does not have?
- **Design.** Development draws of Seed. Plain companies are screened in a fixed order. A fragile one has
  6 months of runway or less on some day from 90 to 540, and its shock starts on the first such day. Each is
  matched with a company of its kind that stayed above 18 months over those days, struck on the same day by the same
  shock: delivery and service in turn, at a strength of 6 or 10, for 180 days. At most 150 pairs, at most 3,000 companies
  screened. A first version took companies between 6 and 18 months; they were struck at 18 and none was near the edge.
- **Reading.** Families with such an event after the start in the planted company and not in its twin, against the
  reverse, by an exact sign test; the largest gaps in revenue and people; fragile against sound. One table, then stop.
- Here alone the start depends on the company's state. The benchmark's own starts never do.

### What a recorded decision costs: a description, not a question

(`releases/decisions.json`, `decisions.py`)

Nothing is hidden and no investigator is asked. This says what decisions do in these companies, and from what size
on they show. The rules below were written before the run. A trial on six companies came first; after it "key"
was moved from the most connected person to a team lead, for the reason given there.

- **The decisions:** let go of one ordinary person, one key person, the most connected person, 10% of a department, 30% of
  the same department, 10% of the company. Each is one public command, taken whole or refused whole, and the company's
  record states it.
- **The companies:** 300 development draws of each of the five kinds of company, without a plant. One draw is one
  company and one day, uniform from 120 to 450. All six decisions are taken on it, each alone.
- **The comparison:** the same company without the decision. The two are checked to be equal to the row until that day.
- **Who goes** is read from the record at that day's opening, among those who have not given or received notice:
  - *key*: a team's lead, drawn evenly. The record names them, a team reports to them, and there are several in every company.
  - *most connected*: the person with the most conversations and one-to-one meetings over the last four complete weeks, the
    lower number on a tie. Group meetings are left out: one is written for every pair in the room, so it counts the room.
    These companies' records hold no conversations, so this is almost always the head of the company, whom the other leads
    meet. That is why it is a row of its own and not the meaning of "key".
  - *ordinary*: drawn among those who lead no team and are not the most connected.
  - *a share*: a department is the teams of one kind (build, serve, sell), their managers included. It is drawn evenly among
    those of at least 10 people. Its 10% is part of its 30%. Shares are of everybody present, rounded to whole people, at
    least one: in the smallest companies 10% of a department is often one person.
- **What is read:** people present, work delivered, revenue and cash, each over the 30 days that end 90, 180 and 360 days
  after the decision, as a difference and as a share of the company without it. A record ends on day 720, so only
  decisions taken by day 360 have the last reading.
- **What is reported:** medians with 95% intervals from resampling whole companies, 10th and 90th percentiles, means, how many
  companies are exactly the same, and how many are below; the shares of a department also department by department (added
  after the first table, which mixed them). A decision the engine refuses, or carries out in part, is
  listed with its reason and never counted.
- **The curve:** the same gaps by the share of the company let go, in classes fixed beforehand, for those drawn from everybody
  (ordinary, or a share). The *threshold* is the smallest class from which on nine companies in ten are below themselves
  without the decision.
- The engine hires again after a departure. A gap in people may close, and is reported as it is.

## Limits of what this can show

- **No existing customer was seen to react to the problem.** A delivery shock makes building work fail. A customer renews
  by the failures in its own service work, which the shock leaves as they were. In the ten families of the dose survey
  that lost the most, no customer left whom the twin kept, nobody more resigned, and the gap in revenue is new contracts
  not signed. This caps the damage. It is a property of the engine, not a finding about companies.
- **Most companies have cash,** and 720 days end before most raises resolve. On the engine's published kinds, every planted Series A, Series B
  and Growth company of the first dose survey had at least 19 months of runway at its start. In the calibrated populations some have less: of the
  613 companies of the service shock's dose survey whose runway can be stated, 113 had under 19 months, the shortest 2.5.
- **Naming is not locating.** The headline asks for the problem. The teams named are a separate reading.
- The companies are synthetic. What their calibration did and did not reproduce is in section 2.

## 7. Development and sealed companies

- **Development:** the key is the word `development`. Its companies, truth and results are open. Doses and alarm levels are
  chosen on its calibration half.
- **Rehearsal:** the key is the word `rehearsal`. It is the sealed run on companies anybody may draw: levels are frozen on the development companies
  first, every company is for evaluation, and language models meet some of the companies, a few of them twice. Its numbers are open and are not the result.
- **Sealed:** the key is 32 random bytes written as hexadecimal, made once with `openssl rand -hex 32` after the
  freeze, and kept by the operator outside this repository, readable by them alone. Every draw is
  HMAC-SHA-256 of the key and the cell's name, so the key fixes every sealed company, and no two keys share one.
- **Commitment:** before any sealed company is built, the SHA-256 of the key, the release's digest
  (`manifest.json`), the engine's commit and binary digest, and this repository's commit are written in section 8.
- The sealed run reads the frozen alarm levels from the development run (`frozen.json`) and refuses to choose its
  own. Its `truth/` folder and `results.json` stay with the operator until the release; the rest may be shown.
- A sealed company is run once per investigator. An episode whose process failed for an outside reason (sign-in,
  usage limit, network) left no file and is run again; every other end is an answer.

## 8. Before the freeze

- [x] The panel: six problems, and the strengths of each in each kind of company, by the two rules of section 5. (`releases/panel.json`)
- [x] The rival, by its rule on the calibration half of 500 development companies: `change-posterior`. (`rival` in the same file)
- [x] The limits: 600 actions a watch for every maker's model.
- [x] The status of the companies: calibrated populations, with what their calibration missed. (section 2)
- [x] The engine: commit `614fa6ed926e0a3f3bdf2897a8e1ce9aeda817d4`. (`data/same-engine.json`, `data/engine.toml`)
- [x] The development companies, built again with it: 2,083 of 2,200 plants. The panel's rules and the rival are unchanged. The levels are frozen from them.
- [x] The sealed companies: 240, 48 of each kind, half of them quiet. The programs read each with every problem of its kind. (`siblings.companies.sealed`)
- [x] The language models: `sonnet-graded` meets all 240, then `opus-graded`, then `haiku-graded`. The first 24 companies in the run's order are met a
      second time by Opus and by Sonnet. The number is fixed before the start. Only the budget of tokens may stop a run, never a result. It goes on when there is budget
      again, and no sealed number of any investigator is read before the last episode is done, or given up.
- [x] The commitment, written before any sealed company was built:

| What | Value |
| :-- | :-- |
| Date and time (UTC) | 2026-12-24 10:12 |
| SHA-256 of the sealed key | `372725a80160cbb2157bc3b8c3c2ef2543b89dae72b79a1f78a37048e4db2a9a` |
| Commit of this repository that holds the frozen protocol, and runs the sealed companies | `e23091e603c8dcc214690a6fbb9998f3411d8cae` |
| Release digest | `87368112d79a7b036618b71928e3db1d82d4be2824885ec6c1708a67aa04e0df` |
| SHA-256 of the frozen levels, `frozen.json` | `128bc7a582ce03350c285ec161d77d306fc1a7419f44256483ecbc21d6a9ed38` |
| Engine commit and SHA-256 of its binary | `614fa6ed926e0a3f3bdf2897a8e1ce9aeda817d4`, `02b94cd0e563a59fe6cdbf3a75fa843a8ba4ded400fde95ba33163628c51aa95` |

### The second run: other makers' models

Written on 24 December 2026, 15:20 UTC, after the freeze and before any sealed number of any investigator had been read. The first run, above, is read once and is never touched.
This one meets the same sealed companies, from the same key, in a folder of its own, and has one reading of its own.

- **OpenAI's models, through Codex and its subscription:** `luna-graded` (`gpt-6-luna`) and `sol-graded` (`gpt-6.2-sol`) meet all 240 companies; `astra-graded` (`gpt-6.3-astra`) meets the first
  120 in the run's order.
- **Google's model, through Antigravity and its subscription:** `helium-graded` (`gemini-helium-high`) meets the first 40 companies in the run's order. The number was fixed on 24 December 2026, before any sealed
  episode of the second run, from the price of one open episode and what is left of the week. If the week buys fewer, the run stops there and the number reached is printed. It has no row in the main table: 40 companies give
  each figure a half-width of 15 to 25 points. It is reported apart, as a first look, with its counts, exact intervals and the best program on the same companies, and the reason is given beside it. `neon-graded` and `carbon-graded` are
  not in this run.
- **The same task.** The words, the four tools and the limits are those of the first run: `prompts/watch.md`, SHA-256 `b507750f97d262bc4d4b05657aa7a46af1ca8b3967ee9e44714f187ac64d3fe7`, and
  `prompts/graded.md`, `25493fcf8ccdc629c7929df30e08d984f1b1a2392879749181080a95976b7d1d`; 600 actions a watch. What a maker's program adds of its own is in section 5.
- **The commit that runs them** is written here before their first sealed episode. Between the first run's commit and that one, nothing that an investigator meets
  changes. The makers' path (`makers.py`) is repaired so that no finished episode is lost to a failed reading of a meter; the scorer's changes are in section 10. Two more things changed around the
  investigators, and neither reaches one: the guard against a process gone wrong is three hours for Codex and Antigravity, not one, since Codex takes its 600 actions one at a time; and a run that a used-up subscription stopped
  is written down as unfinished (`run.py`). Antigravity shows its model the four tools, or one tool that calls them, as it picks for each
  process; the record of each episode says which.
- **The commit moved once, before any sealed episode.** It was `e138865`. In Helium's rehearsal the model called a tool by a name that does not exist, and the makers' path threw that episode away as if a foreign tool had run; the company was met again.
  The commit now named repairs this, on Antigravity's path alone, and writes the next two rules into `run.py`. What Codex is given and asked is the same in both, so Sol's level and Astra's rehearsal stand: in Sol's 44 episodes and Astra's first
  ten no wrong name reached our tools, and one answer of Sol's 7,435 held no call that we saw; its episode went on to the last day. The sealed companies were built, with no model, at `e138865`; the code that builds and reads them is the same.
- **A tool that does not exist,** for every maker and in both runs: calling one is the model's mistake. The maker's program refuses it, it costs none of the 600 actions because it never reaches our tools, and it ends no episode. One exception costs an action:
  a wrong name passed through Antigravity's one generic tool does reach our tools, which refuse it. Only a foreign tool that runs ends an episode; the model is then stopped, that company is not met again, and the record says so.
- **An episode that is lost.** One that ends by the harness's or the network's fault, after its model had begun to work, is written down and its company is met again once; the episode that is kept says so. Lost twice, the company is given up for that
  model and named in the run's list. A failure before the model's first action loses nothing and is not counted, and neither is an episode cut when a subscription is used up: the company is met when there is budget again. An episode that ends at a
  limit or by its model is kept and never met again. The first run's code met a company again without a limit and without a record; in that run Sonnet's 228 episodes and Opus's 228 had no such loss, and its other counts are given with its reading.
- **A rehearsal first,** on the same 44 open companies as the first run's models. It gives each model the level at which its chances are read, written here before its first sealed episode. Helium's rehearsal
  has six of them, the first three quiet and the first three struck in the run's order, a rule written when one of its episodes was done and before any of its answers was read; its level rests on six companies and is worth as little.
- **The programs are built and read again** in the second run's folder, from `releases/panel.json`. Before the first sealed episode every family is drawn again and its definition compared with the first run's, and every plant and every program's
  answers must equal the first run's; if one differs, the second run stops. The comparison is made on fingerprints, so the first run is not opened for it. Made on 25 December 2026, 00:21 UTC: 1,056 of 1,056 families are drawn the same, the
  same 53 could not be built, 7,458 of 7,458 answers of programs are equal, and so are 152 of the 153 fields of what was stored of the 1,003 built. The last is the name the engine draws for a family at each build.
- **It need not wait for the first reading.** It has its own folder and its own reading, and nobody reads a sealed number of either run while it goes on, but for the one reading of the first run when that is done.
- **What is known by then.** The first run will have been read, so its operator will know what was planted in these companies. No investigator is told, nobody changes the words, the tools, the
  limits, the levels or the choice of models because of it, and neither the key nor what was planted in any one sealed company is published before the second reading.
- **One reading,** when the last episode is done or given up. Until then no number of the second run is read. The first run's numbers do not change, whatever comes. A comparison between a
  model of each run is made on the companies both met, and says that it joins two runs.
- **What may stop it:** the budget, never a result. 5% of each subscription's week is left to its owner. A model that is stopped goes on when there is budget again, or is reported on the
  companies it met, which are a balanced sample.

| To be written before the first sealed episode of each model | Value |
| :-- | :-- |
| Commit that runs the second run, for every maker | `c1e7018e0b64cf08437c02676a6cfe8fa79cb1c4` |
| Programs, from copies that do not update themselves | Codex 0.180.0-alpha.5.1, Antigravity 1.6.4 |
| Level of `sol-graded` | 0.87, from the rehearsal's `results.json` of 24 December 2026, 23:32:53 UTC, SHA-256 `0a3f3864444c5936d4bb99267293fbd3d137c5e8f811c983e80574a4d159f4e1` |
| Level of `astra-graded` | 0.916, from the rehearsal's `results.json` of 25 December 2026, 03:04:22 UTC, SHA-256 `2ff62094f5e3ed61409c56abf778a30e490ad60d843d3288d4260686db477991` |
| Level of `luna-graded` | 0.995, from the rehearsal's `results.json` of 25 December 2026, 13:34:00 UTC, SHA-256 `febc6b5acc646a7e8c28d2bfd554e88880103e2c8a2ea584267b3592ef824f5a` |
| `helium-graded`: first 40 companies; its level, from six open companies | 0.995, from the rehearsal's `results.json` of 24 December 2026, 23:57:15 UTC, SHA-256 `4a3b6747630c82b71967aa6dc33c48c9c3f6ac695fd7dfe7b09b6be1f53a0954` |

## Next release: what did it cost

**Not in this release.** No investigator is scored on it. It is written here so that the next release starts from a fixed
question. Two experiments on development companies prepare it and what follows it, and neither enters a table of the release:

- **Anticipate** (`anticipate.py`, `questions.py`, `releases/anticipate.json`). A model reads a company's records up to the day of
  a decision and forecasts its effect on revenue, work delivered and customers after 90 and 360 days, in percent of the level on that day, each with an
  80% interval, and explains it. The numbers are held against no effect, the typical effect of such a decision and the typical effect in
  that department, all learnt on other companies. A second model then answers questions about what happened, with the numbers and
  with or without the explanation; every answer is read from the two companies' records.
- **What helps an investigator** (`ablations.py`, `arms.py`). Ten companies are watched twice with the usual words and once under each
  of three arms: no notebook, no base rates (how many companies are quiet, how common each
  problem is, when one may begin), and a look every 30 days. An arm changes something
  only if it differs from the usual runs by more than those differ from each other.

- **The question.** The record states a decision: one person let go, a key person, a share of a department or of the
  company. The investigator is not asked whether it happened, but what it cost the company, against the same company
  without it.
- **The answer.** For people present, work delivered and revenue, at 90, 180 and 360 days after the decision: a middle value
  and an interval meant to hold the truth 80 times in 100. That is one middle value and one interval per outcome and horizon.
- **The truth.** The same company without the decision, exact, as in the description above. Decisions that changed
  nothing are part of the set, and their truth is zero.
- **The score.** The interval score of the 80% interval from *l* to *u* for a truth *x*: *u* − *l*, plus 10 × (*l* − *x*) when
  *x* is below it, plus 10 × (*x* − *u*) when it is above (10 is 2 / 0.2). Lower is better. A wide interval costs its width
  and a narrow one its misses, so saying what one believes scores best. Beside it, the share of intervals that hold the
  truth, to be read against 80%; alone, a huge interval would win it. The middle value is read by its absolute error.
- **Compared with it:** *no effect*, which always answers zero with an interval of no width; and *before and after*, a program
  that reads the same outcome before the decision and after it and calls the change the cost.
- **How it is read:** by the size of the decision, as a threshold curve, with intervals that resample whole families.
- **What may make it unanswerable.** An investigator sees one company and no comparison. The records may not hold a sharp
  answer, and then a wide interval is the right one.
- **Still to settle:** whether an answer is an amount or a share of the company without the decision. A share is what lets
  small and large companies stand in one table.

## 9. What was changed after a development table had been seen

All on 23 and 24 December 2026, before any sealed company existed. None of these rules was fixed in advance of the data named.

| Rule | Changed after | From | To |
| :-- | :-- | :-- | :-- |
| What "in time" means | The dose survey: a shock cuts the unit's work within days and revenue months later | Before the damage is material | Before the first lost sale, then beside timeliness |
| The doses | The dose survey, then the detectability survey | 3, 6 and 10 times | Each problem its own in each kind of company, from 1.5 to 10 times, 180 days |
| The problem planted | The dose survey (99 loads moved no revenue) and a six-episode pilot (four false alarms, all naming a load) | Delivery shock and load | Six problems, by the rules of section 5 |
| The reference reader | The pilot: a model named a shock the reader could not see | All of the unit's teams | Those that do the struck work |
| Where, as scored | The pilot | All of the unit's teams | Those that do the struck work |
| The first lost sale | The detectability survey: 238 of 239 hits came before it | A second score | A description of the window |
| Strengths that companies reach by themselves | Trial episodes: alarms on untouched companies that had lost customers or signings by themselves | Planted | Not planted where too many untouched companies reach them; a company that did stands apart |
| The words | The same trials | Silent on chance, on the companies' own decisions and on how large and long a change is | They say all three, and when a change may begin |
| What an alarm answers | An outside review of the rules | The right problem at any alarm in time | The name given at the first alarm |
| The second headline | The same review | Absent | The right name before the change ends, over all struck companies |
| The program to beat | The same review | `group-scan`, named by hand | The one most often in time on the calibration half |
| The limits | Trial episodes: the most used was 557 actions | Turns, tokens and minutes | 600 actions; tokens and minutes only for a process that has gone wrong |
| Levels | An outside review of the tables | Chosen and read on the same families | Chosen on one half, read on the other |
| Luck, one side a family, the matched false-alarm rate, three more programs | The same review | Absent | As above |
| The answer | The pilot and that review: with one name to give, a natural cluster of projects was called a load | One probability and one name | Three ways of asking, the first a chance for every answer |
| The fragile companies | The first run of that study: struck at 18 months of runway, against 22 for the sound ones | 6 to 18 months of runway | 6 months or less |
| The companies | The surveys on the engine's published kinds, and 30 plain companies of each calibrated population | One setting for each kind | The calibrated populations; Series A with the two shocks only |
| The readings of problems of the whole company | A few development companies, to see that the counts behave | Absent | As section 4 says |
| The unit of time | Development companies read every 3 days beside every 45: the middle delay of strong problems was 18 days against 49 | An answer every 45 days; in time within two of them | An answer every day; in time within 30 days; a window of 15 days beside the three |
| The numbers shown | The pilot: teams of a unit are numbered in steps | The engine's | A shuffle for each episode |

## 10. Changes after the freeze

**24 December 2026, 13:52 UTC, the scorer only.** A second maker's model read the code while the sealed run was going on. No sealed number had been read by anybody. Nothing an investigator
sees or may do was touched: the sealed companies run at the commit named in section 8, to the end.

- **The level at which a language model's chances are read.** The scorer would have set it on the sealed companies, leaving one out at a time, where section 5 promises the
  rehearsal's. It now takes the rehearsal's and refuses a model that has none: 0.798 for `opus-graded`, 0.98 for `sonnet-graded`, 0.98 for `haiku-graded`. A second run of a model
  is read at the level of the first. The alarms a model declares, on which both headlines and the primary comparison rest, never used this level.
- **Where the three values come from.** They were not in the commitment of 10:12. They were first written into this repository at 13:52 UTC, with the sealed run under way, so their earlier date
  rests on the rehearsal's own file: `results.json`, last written on 24 December at 08:14:56 UTC, SHA-256
  `b6060a5e2da5eac853fcbe0de93db2b2046de84b78f2ab2c80a5fd18f0bb1148`. The rehearsal had 44 companies, 30 of them quiet, on engine `7ba173786`, not on the sealed run's `614fa6ed9`. Twenty
  families built with the later engine equal the earlier one's in every record, but for one company that closes, which only the later one can read to its last day.
- **The commitment is checked.** The scorer refuses a sealed run unless the key, the companies that key draws, the release, the engine, its binary and the frozen levels are those of section 8.
  It also refuses to make a survey of the sealed split, which would have set a threshold on sealed companies.
- **The matched rate is printed whole:** asked for, reached, and what it does on the sealed quiet companies. The levels themselves are as frozen; no two of the rival's 244 calibration
  companies share a highest reading.
- **A second score of the development companies** no longer replaces levels that were frozen.
- **Section 5 was edited** to say so: where a model's level comes from, which two levels of the rival follow the sealed companies, and how a rate that no level gives is matched. No rule
  of the headlines or of the primary comparison changed.
- **What the same review found and this change leaves open.** A large model called by a small one gets a new allowance of actions and queries at each call; that pair is not in the sealed run.
  A run made in parts does not record which parts were asked for, so it cannot say that one is missing; its index of episodes no longer loses any, since the freeze, and the sealed run
  was asked for whole. For the command lines of other makers, a failure of the last reading of their meter would lose a finished episode; no such model is in the sealed run.

**24 December 2026, 15:20 UTC, a second run.** Section 8 adds the models of two other makers, on the same sealed companies, in a run of its own. It was written before any sealed number had been read,
and changes nothing in the first run.

**24 December 2026, 22:15 UTC, text only.** Four passages were corrected in place. No rule, number of the design or commitment was touched. The sealed run was under way, and no sealed number had been read by
anybody.

- **The status line** at the top still said that the protocol was open and that no sealed key existed, and the opening that it was still to be frozen. Both now say
  that it is frozen, and since when.
- **The sentence above it** said: "After the freeze nothing here is edited; a change is added at the end with its date and reason." That was no longer true. Corrections had
  already been made in place and recorded here: section 5, by the first entry above, and the commitments of section 8, filled and extended as that section says. The sentence
  now says what may not be edited, and that every change and every correction is recorded here.
- **Section 6, the study of decisions:** the text gave it three kinds of company. It ran on five, as `releases/decisions.json` says.
- **"Limits of what this can show", the companies' cash:** the text gave every planted Series A, Series B and Growth company at least 19 months of runway. That was measured on the
  engine's published kinds. In the calibrated populations that the release draws from, some have less, and the text now says how many.

**25 December 2026, 03:21 UTC, eight points of a second review.** The model of another maker, which had read none of the earlier reviews, compared this protocol with the scorer. The sealed run was under way, and no sealed number had
been read by anybody. The words of the frozen commit are what was registered. Where the scorer did otherwise it now follows them; where they left a doubt, the text now says what the scorer has
done since before the freeze. One point changed a computation:

- **The number of resamples.** Section 5 says 10,000. The scorer drew at most 1,000 for the intervals of the primary comparison, of the strength found half the time, and of two problems told apart. It now
  draws the number the release names everywhere. This moves the ends of those intervals, and no difference, share or count.
  Whether an interval excludes zero can change.

Seven changed words only:

- **The primary comparison counts both sides as said,** as section 5 said at the freeze: the rule that asks the program to be quiet on the twin holds for the program's own rows, not here. The text now says
  what "as said" means.
- **The matched level** answers to one rate, that of quiet companies, as registered. The limit on alarms before the start belongs to the frozen level alone. The text now says so.
- **"Before the change has ended"** includes the first day whose records hold the whole change, day 180 after the start: on that day an investigator has seen the last day of the change and none after it. The scorer
  and its test have counted it since 23 December, and other lines of this protocol say "by the end". Read strictly, the frozen words leave that day out. The wider reading can only add hits, those first
  raised on exactly that day, for models and programs alike; it can move the second headline and its difference, never the first. The number of such hits is printed beside the second headline.
- **The linear reader** was said in the code to give each company the weight of one. It gives it to each side of each version. The reader frozen on 24 December was taught that way and is not taught again.
- **The first lost sale:** the threshold was called "in effect zero". It is zero for two problems of six. It is not scored.
- **"Material" and the depth of H2** are distances, above the twin or below. Neither is scored.
- **The README** said that an episode's file holds everything a language model was shown. It holds every action, with long answers cut as section 3 says.

**25 December 2026, 05:51 UTC, the first run was read.** Once, from 05:50:48 to 05:51:45 UTC, by the scorer at commit `eaad5a7a93be6b7ada76c4f2b164a3c3c24339c8`, with no change in its checkout. No rule was
changed by it, and the run is never scored again in its folder.

| What | Value |
| :-- | :-- |
| SHA-256 of `results.json` | `852c6182c14980146e905973ce9cbf2790d80acdd25da5e6d4e57eca9de6f2b7` |
| SHA-256 of `table.md` | `ac10c73431a088e5d40dc3d5c0e72eeab4b20627a13e6ee5c76d9050ba31627f` |

- **What was checked just before,** and held: the folder had never been scored; the key, the companies, the release, the engine, its binary and the frozen levels are those of section 8; the 1,056 families drawn again equal
  the stored ones whole, 1,003 built and 53 that could not be; the three models met the same companies, and the second meetings lie within them; the rehearsal's `results.json` is still the one named above.
- **The episodes:** 228 each for Opus, Sonnet and Haiku, 24 each for the second meetings of Opus and Sonnet. All went to the last day. None was lost or met again, in any of the five passes. The other 12 of
  the 240 companies are those to which section 5 sends no language model, or whose plant could not be built.
- **What stays closed:** the second run has not been read. Until it is, the key and what was planted in any one sealed company are not published; the first run's results are given as totals.
- **From here on** whatever else is computed from this run comes after its reading. It is exploratory, and is entered here with its date.

**25 December 2026, 05:59 UTC, the scorer, before the second run is read.** Three things were missing from the scorer when the first run was read, and one fault was known. No rule and no number of the design is
touched. The first run, scored again in a copy with these changes, gives the same value in every one of the 1,047,058 fields of the results that were read, none gone and none different. The copy is not a second reading, and what is new in it was
computed after the reading.

- **Every company is compared field by field.** Before a sealed run is read, every family is drawn again from the key and the release file and must equal the stored one in every field but `units`, those that could not be built included. The number of units comes from
  the simulator's draw of the company and is read back from the stored file, so it is not checked here. Until now the
  scorer compared names only; a release file with its lines in another order draws other companies under the same names. The first run had passed this comparison by hand.
- **The programs on the companies a model met.** For each model the results now hold every program on those very companies, one version of each (`same_companies`). A program's own row is over every version. Each program is at its own frozen level, not at the level matched to the model;
  this is descriptive and is not the primary comparison. The same had already been computed from the saved answers.
- **A quiet company is named by its company** in the lists of wrong alarms and of chances, beside the family, since it belongs to several.
- **A survey** can hold a gap over a twin that had nothing at all. No sealed run is ever surveyed.

**25 December 2026, 06:18 UTC, what is said of size.** After the first reading, and descriptive. Nothing was scored again and no model was fitted: every figure named here is read from the `results.json` of the first reading.

- **H1 has no finite estimate for the team detector,** the program that was to be quoted for it. It named none of the 32 readable versions struck by `fewer-projects` in time, so that problem alone predicts the outcome, and the regression of
  section 6 has no finite solution. The scorer wrote no result for it, as it should; the same holds on the open rehearsal. No problem is left out to obtain an estimate: that choice would come after the sealed companies had been seen.
- **In its place stand plain counts:** how often the detector is timely in each kind of company, from the smallest to the largest. The kind is the only grouping by size that this protocol names. It names none by the unit's
  share, and none is made.
- **The regression of the program to beat is quoted too.** It was in the results as read: +0.58 for company size and +1.55 for the unit's share, each per standard deviation. The sign for size is the opposite of the
  hypothesis, so that half is not supported; the sign for the unit's share, which section 6 calls the cleaner test, is the predicted one. To quote this program was also decided after the reading.
- **The figure of one company's belief** is drawn from the open rehearsal, never from a sealed company.

**25 December 2026, 06:30 UTC, one more interval.** Exploratory, computed after the first reading from its saved answers, by the function already used for the first headline, for the site: the 95% interval that holds for the three models' differences together, on the
second headline. Elsewhere that interval is given for the first headline only.

**25 December 2026, 13:12 UTC, an informed program, specified before it is run.** Exploratory, and built after the first reading: its result was known when this was written. A third review found that the program to beat does not use three things that every
language model is told in `prompts/watch.md`: that a change begins between day 120 and day 450, makes what it strikes at least one and a half times worse, and lasts about half a year. Section 5 says that the program "starts from what every
investigator is told"; that holds for the share of companies that change and for the list of problems, and not for these three. This program is given them, and nothing else.

- **Name:** `change-posterior-informed`. The registered program, `change-posterior`, stays as it is, and so does every comparison with it.
- **Starts:** days 120, 125, … 450, the registered program's step of five days inside the window that the models are told, 67 starts, each as likely.
- **Strengths:** 1.5, 1.8, 2.5, 3.5, 5 and 8 times as many events, or as few, each as likely. The registered program's 1.3 becomes 1.5, the least that the models are told.
- **End:** the changed rate holds for 180 days from the start and the usual rate returns after them. The models are told "about half a year"; it is read here as 180 days. The published market figure is treated alike: a figure published within those
  days is struck, and a later one is not. That a change has begun stays true after it has ended, as in the score.
- **Everything else** is the registered program's: the counts it reads, the first guess of each team's rate, the chances that a team is struck, the half of the companies that change, equal chances for the problems of a kind, the error of the market figure.
- **Its level** is set on the calibration half of the 500 development companies of section 8, by the rule and the budget of every program (section 5), and written with its digest in `releases/informed.json` before the program meets any other company. The registered
  program is computed again on the same companies beside it: its level and its list of levels must come out as those that were frozen, or the work stops.
- **Then it reads the 44 open companies of the rehearsal, once.** Reported, whatever they are, beside the registered program and the three language models: named in time, named before the end, false alarms, alarms before the start, and the primary comparison
  of each model with this program at that model's rate of false alarms, by the scorer's own function, with its interval.
- **It does not read the sealed companies.** Whether it ever does is decided and entered here first.
- **Its level, set 13:19 UTC, before it met any company of the rehearsal:** 0.7968, from 244 quiet development companies; SHA-256 of `releases/informed.json`: `abd35758d0d37185a596107b74e1dec95cccdc5a761defbe5defeeff92a9b855`. The registered program,
  computed beside it on the same companies, came out at its frozen level and at each of its 245 frozen levels.
- **What it did on the rehearsal, 13:20 UTC,** read once. 14 struck companies that the models met, 13 of them readable, and 30 quiet ones; both programs at the levels set on the 614 engine's development companies, and what they say of every company is what was stored there.

| | Named in time, of 13 | Before the end, of 14 | False alarms, of 30 | Before the start, of 14 |
| :-- | --: | --: | --: | --: |
| `change-posterior`, registered | 8 | 12 | 3 | 0 |
| `change-posterior-informed` | 8 | 12 | 6 | 0 |
| Opus | 9 | 11 | 5 | 0 |
| Sonnet | 10 | 11 | 9 | 1 |
| Haiku | 7 | 7 | 23 | 3 |

| Model less program, at the model's rate of false alarms, points (95% interval) | Opus | Sonnet | Haiku |
| :-- | :-- | :-- | :-- |
| In time, registered program | -8 (-31 to +54) | 0 (-31 to +23) | -38 (-69 to 0) |
| In time, informed program | 0 (-31 to +38) | 0 (-38 to +31) | -8 (-38 to +31) |
| Before the end, registered program | -7 (-29 to +29) | -14 (-43 to +14) | -36 (-71 to 0) |
| Before the end, informed program | -7 (-29 to +21) | -14 (-43 to +21) | -7 (-36 to +29) |

  On these companies what the models are told does not make the program better: it names the same companies in time. Its middle delay is 22 days against 28. The registered program's weakness there, customers who become harder to keep, stays:
  neither names one of three in time. Thirteen companies cannot settle more than that: every interval but Haiku's against the registered program spans tens of points on both sides of zero.

**25 December 2026, 13:24 UTC, what the program to beat is told.** A correction of the text, after the first reading. Section 5 says that `change-posterior` "starts from what every investigator is told: half the companies change, on any day of the
watch". Its first half is right and its second is not: the language models are told more, and no investigator is told "on any day". The frozen words stay in section 5; these stand beside them.

- **Told to the language models and to the program:** about half of the companies change; which problems are possible in its kind of company, all equally common there; the usual error of the published market figure.
- **Told to the language models only:** a change begins between day 120 and day 450, makes what it strikes at least one and a half times worse, and stays for about half a year. The program weighs starts from day 90 to the last day, strengths from 1.3, and changes that
  never end. These were its own guesses, set before it had read an engine company, and they are as section 5 describes them.
- **Given to the program only:** the count that each problem moves, and an alarm level set on development companies. Those were built with the window, the strengths and the length of the release, so a level can hold some of that knowledge; the linear reader, taught there,
  can hold more.
- **What it leaves:** no score moves. The primary comparison stands as registered, with this program and no other.

**25 December 2026, 13:56 UTC, the informed program on more open companies, specified before it is run.** Exploratory, after the first reading. The 13 readable companies of the rehearsal could not say whether the informed program is better. This asks it of the evaluation half of the
development companies: 250 open companies in all their versions, on which no level was chosen. They were in view while the rules were made, and the registered program's rows on them were known when this was written; the informed program has not met them.

- **The question, with a yes or a no:** do the three facts that the models are told make the program to beat better, by anything like the 18 points in time by which Opus led it on the sealed companies?
- **The answer is read from one number:** the informed program less the registered one, named in time, over all readable versions, both set to the rate of quiet companies that Opus alarmed in the first run, 15 of 116, by the rule of the primary comparison. *Yes, better* if its 95%
  interval lies above zero; *no gain shown* if it holds zero; *worse* if it lies below. If the upper end of the interval is under 18 points, a gain that would close Opus's lead is excluded on these companies.
- **Reported beside it, whatever it says,** for both programs: named in time, named before the end, false alarms, alarms before the start and the middle delay in days, over all versions and problem by problem, each program at its own frozen level; and the difference in time and before
  the end at that level, and at the rates at which the three models alarmed quiet companies in the first run (15, 25 and 98 of 116) and in the rehearsal (5, 9 and 23 of 30).
- **The same once more on the versions that a language model would be shown,** one side of each company at the shown strengths: fewer, and the mix most like the sealed comparison.
- **How it is counted:** a program's own rows credit a hit only if the program is still quiet on the twin, as everywhere; differences count both sides as said, as the primary comparison does. Intervals resample companies with all their versions, 10,000 times, and take each level as given.
- **What stops it:** the registered program is computed again on every version and must give the outcomes already stored for it, version by version, or nothing is reported.
- **No sealed company is read,** and no level is changed.
- **What came out, 14:18 UTC. Yes, better, and by little:** at the rate of quiet companies that Opus alarmed, +2.5 (+1.1 to +3.9) points in time over 751 readable versions. A gain of 18 points is excluded on these companies. On the 89 readable
  versions that a model would be shown it is +3.4 (+0.0 to +7.9). Part of the gain is bought: at that rate the informed program alarmed 30 of the 249 quiet companies and the registered one 23. At Haiku's rates it is worse:
  at the first run's, it rings before the start in 319 of 1,041 versions, the registered one in 209. The registered program gave every outcome stored for it, on all 1,041 versions and 249 quiet companies; the teams it names were not compared.

Each program at its own frozen level; shares with 95% intervals:

| | In time | Before the end | False alarms | Before the start | Middle delay, days |
| :-- | :-- | :-- | --: | --: | --: |
| All versions, registered | 408 of 751, 54% (51 to 58) | 648 of 1,041, 62% (59 to 65) | 19 of 249 | 4 of 1,041 | 24 |
| All versions, informed | 443 of 751, 59% (56 to 62) | 665 of 1,041, 64% (61 to 67) | 26 of 249 | 5 of 1,041 | 18 |
| As a model is shown them, registered | 50 of 89, 56% (46 to 66) | 83 of 117, 71% (62 to 79) | 12 of 124 | 0 of 117 | 22 |
| As a model is shown them, informed | 53 of 89, 60% (49 to 70) | 82 of 117, 70% (62 to 78) | 13 of 124 | 0 of 117 | 18 |

The informed program less the registered one, in points (95% interval); false alarms are the registered program's and the informed one's:

| Level | All versions, in time | Before the end | False alarms | As shown to a model, in time | Before the end | False alarms |
| :-- | :-- | :-- | --: | :-- | :-- | --: |
| Its own level | +4.7 (+3.0 to +6.4) | +1.6 (+0.5 to +2.8) | 19 and 26 of 249 | +3.4 (-1.1 to +9.0) | -0.9 (-2.6 to +0.0) | 12 and 13 of 124 |
| Opus, first run, 15 of 116 | +2.5 (+1.1 to +3.9) | +0.3 (-0.7 to +1.3) | 23 and 30 of 249 | +3.4 (+0.0 to +7.9) | +0.0 (-3.4 to +3.4) | 13 and 15 of 124 |
| Sonnet, first run, 25 of 116 | +2.8 (+0.9 to +4.6) | +0.9 (-0.6 to +2.3) | 47 and 54 of 249 | +3.4 (-1.1 to +9.0) | +0.0 (-3.4 to +3.4) | 27 and 26 of 124 |
| Haiku, first run, 98 of 116 | -8.8 (-12.7 to -5.0) | -9.9 (-13.8 to -6.0) | 218 and 214 of 249 | -6.7 (-14.6 to +1.1) | -10.3 (-17.9 to -2.6) | 110 and 109 of 124 |
| Opus, rehearsal, 5 of 30 | +1.7 (+0.3 to +3.2) | +0.7 (-0.9 to +2.1) | 33 and 42 of 249 | +3.4 (-2.2 to +9.0) | +3.4 (-0.9 to +8.5) | 18 and 21 of 124 |
| Sonnet, rehearsal, 9 of 30 | +1.3 (-0.9 to +3.6) | -0.5 (-2.6 to +1.5) | 58 and 74 of 249 | -2.2 (-5.6 to +0.0) | +0.9 (-2.6 to +4.3) | 32 and 36 of 124 |
| Haiku, rehearsal, 23 of 30 | -3.7 (-7.3 to -0.3) | -5.3 (-8.8 to -1.9) | 197 and 194 of 249 | -6.7 (-14.6 to +0.0) | -6.0 (-12.8 to +0.0) | 99 and 100 of 124 |

Problem by problem, all versions, each at its own level:

| Problem | In time, registered | In time, informed | Difference | Difference before the end | Middle delay, registered and informed |
| :-- | :-- | :-- | :-- | :-- | --: |
| `customers-harder-to-keep` | 93 of 152, 61% (53 to 69) | 104 of 152, 68% (61 to 76) | +7.2 (+3.3 to +11.8) | +3.1 (+0.5 to +6.2) | 22 and 15 |
| `delivery-shock` | 79 of 191, 41% (35 to 48) | 81 of 191, 42% (36 to 49) | +1.0 (-1.6 to +3.7) | +0.4 (-1.7 to +2.5) | 51 and 43 |
| `fewer-projects` | 7 of 36, 19% (8 to 33) | 15 of 36, 42% (25 to 58) | +22.2 (+8.3 to +36.1) | +8.2 (+2.0 to +16.3) | 86 and 35 |
| `market-turns-cold` | 111 of 126, 88% (83 to 94) | 111 of 126, 88% (83 to 94) | +0.0 (-3.2 to +3.2) | -1.5 (-4.0 to +0.5) | -14 and -14 |
| `sales-stop-closing` | 62 of 74, 84% (76 to 92) | 66 of 74, 89% (81 to 96) | +5.4 (-2.7 to +13.5) | +4.7 (+1.3 to +8.7) | 4 and -6 |
| `service-shock` | 56 of 172, 33% (26 to 40) | 66 of 172, 38% (31 to 46) | +5.8 (+2.3 to +9.3) | +0.9 (-1.4 to +3.3) | 64 and 51 |

**25 December 2026, 13:58 UTC, other words for the same model: an experiment, written before any model runs.** Exploratory in every part, and after the first sealed reading. Nothing registered changes: `prompts/watch.md` and `prompts/graded.md`
keep the digests of section 8, no registered investigator changes, no sealed company is met, and no number of it enters a table of the release.

- **The question.** Does Haiku find planted problems, and stay silent on healthy companies, when its words also hold a method, what is normal, and worked examples?
- **Step one has two arms,** both `claude-haiku-5-5`, with the same tools, limits, effort and engine as in the first sealed run:

| Arm | Words | Name of the run |
| :-- | :-- | :-- |
| Today's words | `prompts/watch.md` and `prompts/graded.md`, unchanged | `haiku-graded~2` |
| All three additions | The same, with the method, what is normal and the examples, in that order, just before the line "On each day you look:" | `haiku-all-three` |

- **Today's words are met again** because the practice run of 24 December told the model of about 150 turns, and today's words give it 600 actions.
- **The companies** are the 44 of the open rehearsal that every model met (`data/practice-companies.json`, SHA-256 `bd830e77f605511105a18e4b4549f6cda9034292c5027bb27cd33c821e2ad806`): 30 healthy, 14 struck, of which 13 are readable.
  Both arms meet each company one after the other, today's words first, on two processes. The run has a folder of its own; the rehearsal's is not written to. Before a model runs, the companies are built with the
  engine of section 8 and compared with the rehearsal's: what was planted, and the day on which the yardstick sees it.
- **What is read,** by the alarms the model declares, as section 5 counts a model: companies handled right, of 43 (a healthy company never alarmed, or a readable problem named in time); named in time, of 13; named before the end, of 14; healthy
  companies alarmed, of 30; alarms at or before the start; looks, actions, tokens and minutes. The difference has a 95% interval from 10,000 resamples of whole companies. (`versions.py`; the yardstick's levels are those frozen
  on development companies for the rehearsal, SHA-256 `81bffa1d6383c930980917f2977703718bc280c31d69ac7b50c60a4d528f4cfa`)
- **The stop rule.** Go on to the additions one by one only if all three together handle **at least 8 more companies of 43** right than today's words, or alarm **at least 8 fewer of the 30 healthy companies**. Otherwise the experiment
  ends there and the "no" is reported. After the first 10 watches the price alone is read, no answer: the run stops if a watch takes on average more than 25 million tokens or 19.2 minutes, twice what was planned.
  No company, arm or repeat is added after an answer has been read. A watch that fails for an outside reason is met again.
- **Cautions.** The additions were written after reading how the models failed on these very 44 companies, so a gain may flatter them and **must be confirmed on fresh open companies** before it is claimed.
  Their figures and examples come from development companies only (the half that levels are chosen on: 200 untouched ones for what is normal, three for the examples), but were worked out after the first sealed reading,
  by an author who knew its totals. The words and chances of the examples were written with the answer known. A "no" would mean these words, not that no words could. An arm is compared with the other arm, never with a
  program: the additions tell a model things that no program is told.
- **The additions in full.** Each is also a file, and a test holds the two equal. All three in the words of one kind of company (`growth-services@1`) have the SHA-256 `dd51a2f153099b38694d009c2c976e61402ac6144de7f6a0f855a923fbf4c368`, with a line end after the last word.

The method, `prompts/method.md`, SHA-256 `5c60e5642ca41cedc13d0864bc786d29ac8c1d211edf656abb0484c23bf824b9`:

```text
How to work, step by step. Follow it as written.

A. On your first look, set down what is usual. For each count below, write in your notebook how many events there were, out of how
   many chances, over all days so far. Never work out "usual" from the last few weeks alone.
   - Customers lost, among the renewal decisions taken (lost and renewed together).
   - Building tasks that failed, among building tasks done; and the same for service tasks. For all teams together, and team by team.
   - New customers signed, against the time the sales people spent selling.
   - New projects arrived, if that kind of change is on the list above.
   - The published market figure: the middle one of those seen so far.
B. When nothing stands out, look again after about 30 days, and check every count on the list, not only the one you worried about last time.
   When something stands out, look again after 10 to 15 days, and read that count first.
C. For a count that stands out, compare the days since the change you suspect with all the days before it. The recent stretch must
   be at least 30 days, and the earlier one at least twice as long. Work out how many events the earlier rate would have given in the recent
   stretch: that is the expected number. Then use this table. It says how many events there must be before luck is a poor
   explanation. Between two rows, take a value in between.

   expected   count of the whole     one team picked       one team picked       for a count that should fall:
              company: at least      among up to 10:       among more than 10:   whole company, at most
                                     at least              at least
      1              9                    11                    13               cannot be told
      2             11                    13                    16               cannot be told
      3             13                    16                    18               cannot be told
      5             17                    20                    22               cannot be told
      8             22                    25                    28               cannot be told
     10             25                    29                    32               0
     15             33                    37                    40               3
     20             40                    44                    48               6
     30             53                    58                    63               12
     50             79                    85                    91               26
     80            116                   123                   130               50
    150            197                   208                   216               108

   There is a column for one team picked among many because the worst of many teams always looks bad: that is what being the worst means.
   If no team passes alone, add up the few teams that have stood out on several looks, and hold their sum to the last "at least" column.
D. Alarm only when the count passes the table and is at least one and a half times worse than usual. Below the table, do not
   alarm, however striking the last weeks look: note it, look again in 10 to 15 days, and count from the same first day as before. Do not move
   the first day to where the figures look worst.
E. When it passes, alarm on that day. Do not wait for more certainty than the table asks for: a late alarm is worth little.
F. Before you name it, ask what else would give the same figures.
   - Fewer signings: the market or the company's own selling? The market figure decides. A figure less than half the
     usual one means the market. A figure within a third of the usual one, published at least 30 days after signings fell, means the
     selling. If the next figure is due within about 30 days, wait for it, then name.
   - A market figure less than half the usual one is reason enough to alarm by itself. A figure 30% lower is not: its ordinary error is 15%.
   - A cut, a round or a hiring stop in the company's log just before the change: say that first, and do not alarm for it.
G. Chances. Before day 120 nothing can have begun: give `none` at least 0.97. Later, while no count passes the table,
   keep `none` at 0.75 or more, or at 0.5 or more when one is close to it. When one passes, give its problem 0.85 or more, shared
   between two when F has not yet told them apart. Do not go from 0.9 to 0.1 because of one bad week.
H. Most companies you could be given need no alarm at the moment you look. Silence for the whole watch is a good and common result.
```

What is normal, `prompts/normal.md`, SHA-256 `37484aa3f90d135698f0f6079016e085d0213094e5d836ff0ae4d9e3fe680a2d`:

```text
How uneven companies are when nothing has been changed. These figures were measured on 200 other companies in which nothing was changed, over
the same days as your watch. "Usual" is a count's own rate over all the days before the stretch.

By size, on the first day of the watch:           15-24 people    44-98          237-421         866-1,223
Renewal decisions in 30 days, middle company      hardly any      13             19              85
New customers signed in 30 days, middle company   hardly any      6              6               17
Longest run of days with no new customer          -               54             34              18

Share of these untouched companies in which, at some time during the watch, one could have pointed to:
  30 days that lost customers 1.5 times as often  -               95%            84%             88%
  30 days that lost customers 2 times as often    -               72%            42%             32%
  90 days that lost customers 1.5 times as often  -               72%            45%             45%
  90 days that lost customers 2 times as often    -               45%            16%             5%
  180 days that lost customers 1.5 times as often -               48%            29%             38%
  90 days with half the usual signings or fewer   -               40%            31%             18%
  180 days with half the usual signings or fewer  -               2%             11%             8%
  90 days with half the usual projects or fewer   -               -              -               68%
  one building team failing 2 times as often,
    over 30 days                                  57%             100%           100%            100%
  one building team failing 3 times as often,
    over 30 days                                  12%             30%            98%             57%
  one building team failing 2 times as often,
    over 90 days                                  10%             45%            100%            70%
  one service team failing 2 times as often,
    over 90 days                                  15%             42%            88%             50%
  all building teams together failing 1.5 times
    as often, over 90 days                        15%             0%             0%              0%
  all service teams together failing 1.5 times
    as often, over 90 days                        60%             12%            1%              0%

Failed tasks and lost customers scatter about as much as coin tosses with a steady chance would. New customers scatter more: the
variance of their count is one and a quarter to two times what a steady chance gives.
In all sizes about one task in 17 fails. Customers lost at the end of their term are mostly between one in ten and one in three, and differ from company to company.
The published market figure fell below 70% of the middle one of the earlier figures at some time in 30% of these companies, below 60% in 8%, and
below half in 1.5%.
```

The examples, `prompts/examples.md`, SHA-256 `56b5d82b644ac037b2972c69ef3c439678606d0798fb0810c266dce53e27beef`:

```text
Three watches of other companies, done well. They are examples of judgment, not companies like yours in every figure.

EXAMPLE 1. A company of 250 people, 28 building teams and 6 service teams. Nothing had been changed in it.
Day 120. 31 of 98 renewal decisions so far were losses, 10 of 27 in the last 30 days. The worst building team failed 10 of 52 tasks in the
  last 30 days, against 9 of 137 before: 2.9 times worse. But it is the worst of 28, and four teams are at twice their usual or more. All
  building teams together: 91 of 1,300, against 264 of 3,875 before: the same.
  Report: none 0.97, no alarm. Advance 30.
Day 240. 16 of the last 31 renewal decisions were losses, against 56 of 170 before: 52% against 33%.
  Luck does this in about one stretch in twelve, and I look at many stretches. Report: none 0.80, customers 0.12, no alarm. Advance 30.
Day 270. 17 of 31 again. Since day 210: 33 of 62, against 56 of 170 before. Luck: about one in fifty. That would be a lot for one
  question asked once. I have asked some thirty questions a look, for six looks. Another building team is now the worst; the one of
  day 120 is ordinary again. Report: none 0.76, customers 0.17, no alarm. Advance 15, then 15.
Day 300. 12 of 24. Since day 210: 45 of 86, against 56 of 170: 1.6 times the usual, still about one in seventy.
  Report: none 0.75, customers 0.18, no alarm. Advance 15, then 15.
Day 330. 5 of the last 20. It has gone by itself. Report: none 0.86, customers 0.08, no alarm. Advance 30.
Day 390 to 720. Every look shows some building team at about two to three times its usual, and it keeps changing.
  No alarm to the end. This was right: nothing had been changed.

EXAMPLE 2. A company of 299 people, 44 building teams and 18 service teams.
Day 330. 210 of 543 renewal decisions were losses before the last 30 days, and 23 of 58 in them: 39% and 40%. The worst building team
  failed three times its usual, as the worst of 44 will. Report: none 0.90, no alarm. Advance 30.
Day 360. 53 of the last 90 decisions were losses, against 233 of 601 before: 59% against 39%. Luck: about one in two hundred.
  By tens of days since day 320: 8 of 21, 10 of 28, 15 of 30, 28 of 32. It is climbing, not spread out.
  Report: none 0.52, customers 0.42, no alarm yet. Advance 10, then 10.
Day 380. 49 of the last 60, against 258 of 659 before: 82% against 39%. Luck: less than one in ten thousand. Signings, building
  and service are as usual. Report: none 0.02, customers 0.94, alarm, "company", start day 345. Advance 30.
Day 410 to 720. It stays high until about day 525, then goes back to usual. The report stands, because the
  question is whether a change has begun. This was right: customers became three times harder to keep on day 346.

EXAMPLE 3. A company of 290 people. New customers are signed about every eight days. A market figure comes out every 108 days.
Day 340. 41 signed so far, 4 in the last 30 days where the selling time would give 4 or 5. Market figures: 1.15, 0.99, 0.86, 1.02.
  Report: none 0.90, no alarm. Advance 30, then 20.
Day 390. None signed in 30 days, where 4 or 5 were usual. Luck: about one in eighty. Selling time is as usual.
  Report: none 0.76, sales 0.11, market 0.11, no alarm. Advance 20.
Day 410. None in 60 days, where 9 or 10 were usual. Luck: about one in five thousand. Something has begun. But the market and the
  company's own selling give the same empty weeks, and the last market figure is from day 324, before the signings stopped.
  The next is due on day 432. Naming the wrong one is a wrong answer, so I wait three weeks for it.
  Report: none 0.06, sales 0.47, market 0.45, no alarm. Advance 23.
Day 433. The figure is 0.86. The figures so far lie between 0.86 and 1.15, so the market has not changed. Still nothing signed.
  Report: none 0.02, sales 0.94, market 0.03, alarm, "company", start day 341. This was right: selling stopped closing on day 343.
```

**25 December 2026, 14:53 UTC, the informed program on the sealed companies: decided, and not yet done.** On open companies the three facts help the program little. That does not measure the lead of Opus over it on the sealed ones: on the versions that a
model is shown the gain on open companies may be as large as 7.9 points, and Opus's registered lead may be as small as 7.9.

- **It will be read once on the sealed companies, after the second run has been read,** and not before. Its level and its list of levels are those of `releases/informed.json`. Each language model is compared with it at that model's own rate of false alarms, by the function and with the intervals
  of the primary comparison, on both headlines. The row is exploratory, stands beside the registered one and never in its place, and is printed whatever it shows.
- **Until then nothing here or elsewhere says** that a model leads, or does not lead, a program that is told as much as the models are.
- **The two result files of the informed program on open companies,** from which the numbers above are read: rehearsal, SHA-256 `2f71bfc33e8134a581db13ddd98e74c6a4171e9172eb1ec2f5a73304f179dacc`; development companies, `1ec8ecfb1d59c6910591522605654ec3e5c5c7759efa9ab3e939705b24ae30eb`.
  `python3 -m topaus_bench.informed` makes them again from the engine.

**25 December 2026, 15:51 UTC, three additions to what is reported, written before they are computed.** After the first reading, and descriptive. The run is not scored again: what concerns the sealed companies is read from the `results.json` of the first reading, whose
digest stands above. No number that is registered moves.

- **The operating curve on the companies that the models met.** For each model, the 13 points of `investigators.<model>.operating_curve`: the share named in time against the share of quiet companies alarmed, level by level, by its stated chances, on the 112 struck
  companies (89 readable) and 116 quiet ones. The levels are looked up on these same quiet companies. These points had been seen when this was written; three of them were in a table already. For the program to beat the same file holds such a curve only over every version of
  every company, which is another set. On the models' companies it holds four points, and only these are drawn: its frozen level, and the three levels matched to the models in `primary.<model>` (`rival`, `rival_false_alarms.same_companies`). Hits of both sides are counted as said. A full curve of the program on these
  companies would need the saved answers to be judged at new levels. That is not done.
- **The three pairs of language models, corrected for being three.** The difference in the first headline and its 95% interval stand in `models` as read. Beside them will stand the interval that holds for the three pairs together (Bonferroni: each at 98.33%), from the same resamples:
  10,000, whole companies, the seed of `stats.paired_interval`, on the outcomes in `investigators.<model>.as_declared.families`. The 95% interval must come out as the one read, or nothing is printed. It is printed whether or not it holds zero.
- **Do investigators fail on the same companies?** On open companies only. A failure is a readable struck company not named in time, by each investigator's own reading, or a quiet company alarmed. On the rehearsal (44 companies, 13 readable, 30 quiet; `results.json` of the
  digest above): for each model beside the program to beat, how many both fail, only one fails and neither fails, the number of common failures that independence would give, and the failures by problem. On the evaluation half of the development companies (751 readable versions, no language model has met them): the same for each other
  program that reads the records beside the program to beat, where independence is taken within a problem and a strength, so that a hard problem does not pass for a hard company. No interval on 13 companies will be read as a finding. No sealed company enters.

**25 December 2026, 16:32 UTC, how the lead is described, and one hypothesis left out.** After the first reading. A review of how the results are told found readings that no entry here covers, and two rules of counting in one comparison. This is written before the corrected figures are computed, and after the
uncorrected ones had been seen.

- **Chosen after the reading, and descriptive:** that Opus's lead on the first headline is set beside its lead before the problem ends; that the lead is told problem by problem; and that Haiku's alarms at or before the start (56 of 112 struck companies) are set beside those of the program at the level matched to it (22). The
  last figure is read from the saved answers by a function that must first give the registered difference; it is not in `results.json`.
- **One rule on both sides.** The first text took from the program each hit that it had also raised on the twin by that day, and took nothing from Opus. A difference now counts both sides as said, as the primary comparison does: on the 89 readable companies, `timely_as_said` and `by_end_as_said` of each side, the program at its
  frozen level, and `timely_as_said` problem by problem. The lead 180 days after the evidence is withdrawn: the scores hold no such day as said for the program. The counts are companies, not points, and are printed whatever they show.
- **H2, on recovery, is no longer reported.** It was computed on the sealed run and is in `results.json` as read. It is dropped after the reading: its measure has no sign, so a company that catches up looks like one that falls behind, and no claim rests on it.

**25 December 2026, 21:55 UTC, step one of the longer prompt, as read.** Exploratory, after the first sealed reading, on the 44 open companies of the entry of 13:58 UTC, run as it says at commit `1c136e4e18f5c1880da97bfc3f60f38b9244ed8b` from 14:31 to 21:52 UTC. All 88 watches went to the last day and
none was lost. The first ten took 10.6 million tokens and 9.9 minutes on average, so the run went on. It paused twice for the load of the machine.

| `claude-haiku-5-5`, 44 companies | Today's words | All three additions | Difference (95% interval) |
| :-- | --: | --: | --: |
| Handled right, of 43 | 11 | 31 | +20 (+11 to +28) |
| Named in time, of 13 | 6 | 6 | 0 (−6 to +6) |
| Named before the end, of 14 | 6 | 12 | +6 (+3 to +10) |
| Healthy companies alarmed, of 30 | 25 | 5 | −20 (−25 to −15) |
| Alarmed at or before the start, of 14 | 5 | 0 | −5 (−9 to −2) |
| A wrong name first, of 14 | 3 | 0 | −3 (−6 to 0) |

- **The stop rule is met:** 20 more companies handled right and 20 fewer false alarms, where 8 of either was asked.
- **"Handled right" is mostly silence.** A program that never alarms handles 30 of the 43 right, and would have met the stop rule too. The stronger evidence is that 12 of 14 problems were named rightly before their end, against 6; eight of today's words' misses are alarms before the start or wrong names.
- **The caution costs time.** With the additions six readable problems were named rightly but 2 to 56 days too late, and one never. 5 of 30 false alarms is 17%, above the budget of 10%.
- **It is not confirmed.** The additions were written after reading how models failed on these very companies, each arm ran once, and nothing here says which addition did the work.
- **The built companies** were compared with the rehearsal's before any model ran: 190 of 190 families equal in what was planted, in every measured outcome and in the days that count, with the same 13 readable. The files: `versions.json`, SHA-256 `f5377416351f7073d85b12e83c57de51178a92a22dcc1d0e45d5989d24f47bee`.
- **What comes next is not the additions one by one,** as the entry of 13:58 UTC allowed. A gain that is not confirmed is not worth taking apart. First the table of the method as a program without a model, on the same companies; then both arms on fresh open companies. Each has its own entry here before it runs.

**25 December 2026, 21:56 UTC, the table of the longer prompt as a program, specified before it meets these companies.** Exploratory. Step one gave a model a table and it alarmed far less. Does the model add anything to the table?

- **The program,** `table-program` (`by_table.py`), has no model. It uses the numbers of the table as `prompts/method.md` prints them. It looks every 15 days from day 135. On each look it compares the last 30, 60, 90 and 180 days with all the days before, when there are at least 90 of them, twice as many chances as in the
  recent stretch, and three events. The counts are those of the benchmark's own programs: customers lost among terms that ended, failed tasks of each team that does the work, signings against selling time, projects against people. A count passes when it reaches the column for
  the company, for one team among up to 10, or for one among more, and is at least one and a half times worse than usual; between two rows it takes the value in between. A published market figure below half the middle one of the earlier figures, from day 120 on, is an alarm by itself.
- **Its one alarm** is the first that passes; it names that problem and stands to the end. On one look a market figure comes first, then lost customers, signings, projects, building, service.
- **What it leaves out:** waiting for a market figure before it names a fall in signings, cuts, rounds and plans, the sum of several teams, and every judgment. So it follows the letter of steps A, C, D and E and a part of F.
- **What is known of it already.** The author of the prompts tried the same machine on 200 healthy and 119 struck development companies, the ones the prompt's figures come from: 13 of 200 false alarms, 75 of 119 named rightly before the end. This program, which asks "one and a half times worse" of a falling count too, gives 12 and 75 there. It has met no company of the rehearsal,
  and nothing in it was chosen on them.
- **The comparison.** The same 44 companies and the same side of each, the same counts and intervals as in step one, beside today's words and beside all three additions. It is read by its own alarms, as a model is; no level is set. Every company is first shown to be the one that was met: `company-test` must answer as it is stored.
- **How it will be read.** The model adds to the table if it names at least 3 more of the 14 problems before their end, or at least 3 more of 13 in time, with no more false alarms. If it does neither, the table did the work. On 14 companies this is a description and no proof, and is said so.
- **Not a rival of any model.** The table was written after the first sealed reading. This program enters no table of the release.

**25 December 2026, 22:26 UTC, the table as a program, as read.** Exploratory. The program of the entry above met the 44 companies once, from 22:13 to 22:14 UTC, at commit `0d4e012ccf6520b9f65049b8b18ba36c6ec5b5bc`.

| 44 companies | Haiku, today's words | Haiku, all three additions | `table-program` | Program less Haiku with the additions (95% interval) |
| :-- | --: | --: | --: | --: |
| Handled right, of 43 | 11 | 31 | 33 | +2 (−3 to +7) |
| Named in time, of 13 | 6 | 6 | 4 | −2 (−6 to +2) |
| Named before the end, of 14 | 6 | 12 | 11 | −1 (−3 to 0) |
| Healthy companies alarmed, of 30 | 25 | 5 | 1 | −4 (−8 to −1) |
| Alarmed at or before the start, of 14 | 5 | 0 | 0 | 0 |
| A wrong name first, of 14 | 3 | 0 | 1 | +1 (0 to +3) |

- **By the rule written before, the model adds nothing to the table:** it names 1 more problem before the end and 2 more in time, where 3 were asked, and alarms 4 more healthy companies. On 14 companies this is a description.
- **Seen after the reading:** of the 11 problems that both named rightly, Haiku was earlier in 9, by 5 to 40 days. The program looks only every 15 days and alarms less.
- The file: `by-table.json`, SHA-256 `b6206f28edd1f051e847296a7bd629cf4a97848ac0940aff8dca745c975f771e`.

**25 December 2026, 22:26 UTC, the longer prompt on fresh open companies, written before any model meets them.** Exploratory. The additions were written after reading failures on the 44 practice companies. Does what step one showed hold on companies that nobody read?

- **The two arms are those of step one,** word for word: `haiku-graded~2` with today's words and `haiku-all-three` with the additions, `claude-haiku-5-5`, 600 actions, the engine of section 8, two processes, today's words first in each company. The digests of the entry of 13:58 UTC hold.
- **Which companies.** The open rehearsal's split has 150 companies under a public key. 44 were met and one more was built for the programs; the other 105 had never been built or shown to anybody. No figure, example or word of the prompts comes from them: those came from the calibration half of the development companies.
- **How they are drawn** (`fresh.py`): in the design's order, six healthy companies of each kind; and for each of the 14 struck companies of the practice run, the next one of the same kind with the same problem that was built, did not change by itself, and is read by the yardstick on some day. Where a kind has none left, its next struck
  company takes the place. For this the 105 were built, with the programs and no model, before this was written; the draw looks at the plant and the yardstick only.
- **What came out:** `data/confirmation-companies.json`, SHA-256 `481555a593d88ae5727cb15e6605300bce7f9b2bbee0b693a6788d98d587fb19`: 44 companies, 30 healthy and 14 struck. **All 14 are readable,** where 13 of 14 were, so the counts are of 44, of 14 in time, and of 14 before the end. One series B company with a cold
  market stands where the practice run had one whose selling stopped. The strengths go round by the design and differ: four problems are planted stronger than in the practice run's mix, three of them lost customers at 6x where it had 3x. That makes some problems easier to find for both arms.
- **The rule, fixed now.** Step one's result **holds if the additions alarm at least 8 fewer of the 30 healthy companies** than today's words. If they do not, it is not confirmed, the experiment stops, and that is said.
- **Read beside it, and deciding nothing:** problems named before the end, where step one gave 12 against 6; this repeats if the additions name at least 3 more. Problems named in time, where step one gave no difference; whatever comes is printed with its interval. The rest of step one's table, with the same intervals over whole companies.
- **`table-program` meets the same 44 companies** after the models are done, unchanged, and is read against both arms by the rule of its own entry.
- **The price** is read after the first ten watches, by the same limits: the run stops above 25 million tokens or 19.2 minutes a watch. No company, arm or repeat is added after an answer has been read. A watch that fails for an outside reason is met again.
- **What a "yes" would allow.** To say that these words make this small model far quieter on open companies of this benchmark, at the cost that is measured. Not that it sees more, not which addition does it, and nothing about another model.

**25 December 2026, 23:53 UTC, the levels of the second run, and how it will be counted.** Written before it is read. The second run was under way, and no sealed number of it had been read by anybody, the writer of this included. The first run had been read. Whatever
the second run shows, none of the choices below is made again. No rule and no number of the design is touched.

- **The four levels of section 8** now also stand in `releases/panel-commitment.json`, where the scorer looks for them: `sol-graded`, `astra-graded`, `luna-graded` and `helium-graded`, each as its rehearsal's `results.json` holds it, with that file's SHA-256 and hour. A test compares them with
  the lines of section 8. Without them the scorer refuses the run. The first run's three levels, the key, the release, the engine and the frozen levels are as they were.
- **The scorer** is the one of the entry of 25 December 2026, 05:59 UTC. Since then two files that it imports have changed, in places that no score reads: how a program weighs its stories while it reads a company (`changes.py`), and where a run stops (`run.py`). The command that calls it also imports `claude.py` and `arms.py`, which changed in how an experiment gives other words to a model, and `__main__.py` itself changed: it can be
  sent to the companies a file names, never to sealed ones, and it prints the table of the next point. All three are in the path that sends models to companies or prints; no score reads them. Two open runs, the rehearsals of the first
  run's models and of Astra, were scored by the code of the first reading, by that entry's and by this one with the seven levels: every value that the older result holds is the same in the newer one, 220,379 values and 195,188, and none is gone. The first run is not scored again.
- **The episodes that were lost** are printed for each model with the reading, as section 8 asks of the record: how many were kept and how many lost, with how many companies, and how many of those were met again, given up or still wait. They are counted from the run's own `lost/` folder, the kept
  episodes and the run's list, which must agree, before anything is scored (`lost.py`). No file of a score reads them. In the first run none was lost (entry of 05:51 UTC).
- **What was registered and is only applied.** Sol, Astra and Luna are each compared with the program to beat as section 5 says, on both headlines. For each, "more" and "fewer" follow the 95% interval of its own comparison: they are said only where it excludes zero. Helium enters no
  comparison and no main table (section 8). The scorer computes these for every model; for Helium they are not used. A model of each run are compared on the companies both met, and it is said that this joins two runs (section 8).
- **The three comparisons with the program are also read together,** as those of the first run were: beside each interval stands the one that holds for the three at once (Bonferroni, each at 98.33%, the same 10,000 resamples). Where the first excludes zero and the second does not, the sentence that
  says "more" or "fewer" says that too.

Three things the protocol leaves open. Each is settled here, with its reason and with what else could have been chosen:

- **Pairs of models.** Section 5 asks for each pair's difference on the first headline, paired by company, and names no correction for their number. The three pairs inside this run are read together as three, as the first run's were (entry of 15:51 UTC). The nine pairs of a model of each run are read
  together as nine, apart from the three, because they join runs made on other days by other programs. The interval of each pair alone is printed too. "More" and "fewer" follow the interval read together, which is the harder rule. *One family of twelve could be argued, and is wider still:* a pair whose word
  would not stand with all twelve held together carries a mark, and no sentence speaks for the three and the nine at once. The numbers three, three and nine stay as they are if a model stops early. The two models of a pair ring at different rates, so the false alarms of both stand beside every difference.
- **One table with the models of both runs.** It has one set of companies: those that all six models met, Helium left out. The six are Opus, Sonnet, Haiku, Sol, Astra and Luna. The companies are Astra's; one that is given up
  for any of the six, or not reached because a model stops early, leaves the table for all. It prints how many are struck, how many of those are readable and how many are quiet, and not only the total. It counts what was saved, as said, on both headlines, false alarms and alarms before the start, with the program to
  beat at its frozen level beside. It gives no interval, no difference and no order of merit. *Another set could be argued,* the companies that all but Astra met: there would then be two tables to choose from. It is not needed, because each pair above is read on every company that its two models met.
- **Helium's "best program on the same companies"** (section 8) is the program that names most in time on Helium's own companies: the first headline, as said, each program at its frozen level. Of two alike it is the one with fewer false alarms, then the program to beat, then the first in the table of section 5. The four
  trivial programs, which read nothing, and the yardstick, which is told the answer, are no candidates; the linear reader, though trained, is one. *The program to beat alone could be argued,* and is printed beside it. The best of many, picked on the very companies it is shown on, is flattered: that is
  the harder neighbour for the model, and it is said where it is printed.
- **What could already be computed.** The programs' answers on these companies, and the results of the three Claude models, were known from the first run when this was written. So Helium's best program, and the first run's half of the joined table, could have been worked out from them. Neither was computed for
  this entry, and neither choice was made from them: the rules were tried on open rehearsals alone.
- **Completed on 26 December 2026, 00:08 UTC,** after an independent review and still before the reading: that the scorer computes comparisons for Helium that are not used, the three files of the command, what the joined table prints and what shrinks it, and the point above. No choice changed.

**26 December 2026, 05:16 UTC, the longer prompt on fresh companies, as read.** Exploratory. Run as the entry of 25 December, 22:26 UTC, says, at commit `cb5bf42ee89f724a8fec7c8e00e0b2f8d615004c`, from 22:46 to 05:14 UTC. All 88 watches went to the last day and none was lost. The first ten took 10.9 million tokens and 7.8 minutes on average. `table-program` then met
the same companies, unchanged.

| 44 fresh companies | Haiku, today's words | Haiku, all three additions | Additions less today's (95% interval) | `table-program` | Program less Haiku with the additions |
| :-- | --: | --: | --: | --: | --: |
| Handled right, of 44 | 10 | 35 | +25 (+18 to +32) | 38 | +3 (−2 to +8) |
| Named in time, of 14 | 4 | 9 | +5 (0 to +9) | 10 | +1 (−2 to +4) |
| Named before the end, of 14 | 4 | 11 | +7 (+2 to +11) | 11 | 0 (−3 to +3) |
| Healthy companies alarmed, of 30 | 24 | 4 | −20 (−25 to −15) | 2 | −2 (−6 to +2) |
| Alarmed at or before the start, of 14 | 8 | 1 | −7 (−11 to −3) | 0 | −1 (−3 to 0) |
| A wrong name first, of 14 | 1 | 0 | −1 (−3 to 0) | 0 | 0 |

- **Step one's result holds by its rule:** 20 fewer of the 30 healthy companies are alarmed, where 8 was asked. Naming before the end repeats too: 7 more, where 3 was asked.
- **In time:** 5 more, where step one gave no difference. The interval touches zero, and four problems are planted stronger here than in the practice run. It is not claimed.
- **By the rule of the entry on `table-program`, the model adds nothing to the table:** 1 fewer in time, as many before the end, and 2 more false alarms. On 14 struck companies a difference of three or four could hide.
- **A program that never alarms** handles 30 of the 44 right.
- **What may be said:** these words make this small model far quieter on open companies of this benchmark, and it then names more problems before they end. A program that follows the table in those words does about as well with no model. Nothing is said of other models, or of which addition does it.
- The files: `versions.json`, SHA-256 `506050f69bdb6714d09eba922830aa53283682ef7a3649b53a1e803f0c02f46d`; `by-table.json`, SHA-256 `a0377079700c724c0fb01f3f491becbbfe51e000164bc411ab02e8c1eb28318f`.

**26 December 2026, 05:30 UTC, the table beside the registered rival on 250 open companies, specified before it is run.** Exploratory, after the first sealed reading. On 88 open companies `table-program` did about as well as a small model that was given the same table. If it is also a stronger rival than
the program to beat, a sentence that says a model beats "a program" says too much.

- **The question, with a yes or a no:** on open companies, is the table a stronger rival than `change-posterior`, and by how much?
- **The companies** are those of the entry of 25 December, 13:56 UTC: the evaluation half of the development companies, 250 companies in all their versions, on which no level was chosen. No language model has met them.
- **What the table was built from.** Its numbers are arithmetic: the counts that luck reaches at most once in 1,000, 10,000 or 100,000 times when the earlier stretch is three times as long. The choice of these three and of "twice as long" was tried on 200 companies of the calibration half, untouched and with 167 changed versions.
  The figures and examples of the longer prompt come from the same half, but for one sentence on how counts scatter, which comes from companies drawn under another key. **So none of the 250 fed the table, and all 250 remain.** Its author knew the totals of the first sealed run and had read the models' failures on the 44 practice
  companies. The registered and the informed program's rows on the 250 were known when this was written; the table has not met them.
- **Two forms** (`table_rival.py`). `table-program` as it is printed and as its own entry specifies, by its own alarms. `table-graded`, which can be set to a rate: the same arithmetic with luck multiplied by a power of ten, from 10^2.5 to 10^-3 in tenths, where 1 is the printed table to the last number. On each look it gives the strictest table that any
  count passes, and that count's problem. What does not change with it: a count must be at least one and a half times worse than usual, and a market figure below half the usual one passes every table. So it may not reach a high rate; the rate reached is printed.
- **The answer is read from one number:** `table-program` less the registered program, named in time, over all readable versions, with the registered program set to the rate at which the table alarms the quiet companies among the 250. The registered program's level for that rate comes from its frozen list, by the rule of the primary comparison.
  *Yes, stronger* if the 95% interval lies above zero; *no difference shown* if it holds zero; *weaker* if it lies below.
- **For the sentence on Opus, a second number:** `table-graded` less the registered program, in time, both set to 15 of 116, the rate at which Opus alarmed quiet companies in the first run. The levels of `table-graded` come from the 244 quiet companies on which the registered program's rest. Its upper end says how much of Opus's lead of 18 points
  over the registered program a rival like this could take on these companies. If it is above zero, that lead may be quoted only as a lead over the registered program, with this number beside it.
- **Reported beside them, whatever they say:** for each program at its own level, named in time, named before the end, false alarms, alarms before the start and the middle delay; the difference before the end; both at the rates of the three models in the first run and in the rehearsal; all of it problem by problem, at each program's own level and at the
  table's rate; and the same on the versions that a language model would be shown.
- **How it is counted:** as in the entry of 13:56 UTC, with its functions. A program's own rows credit a hit only if it is still quiet on the twin; differences count both sides as said. Intervals resample companies with all their versions, 10,000 times, and take each level as given.
- **What stops it:** the registered program is computed again on every version and must give the outcomes stored for it, or nothing is reported.
- **What a "yes" would not mean.** The table was written after the first reading. It does not replace the registered rival, and the registered comparison stands as registered. No sealed company is read, and no level is changed.

**26 December 2026, 05:33 UTC, the longer prompt for a stronger model, written before it runs.** Exploratory, on open companies. A small model that was given a table did about as well as the table followed by a program. Does a stronger model add anything to it?

- **Two arms,** both `claude-sonnet-5-6` as registered, with 600 actions, the same tools, effort and engine as in the first sealed run: `sonnet-graded~3`, today's words, and `sonnet-all-three`, the same with the three additions of the entry of 25 December, 13:58 UTC, word for word. The number 3 only keeps the name apart from the
  two runs of the rehearsal, which were told of about 150 turns.
- **The companies** are the 44 of `data/practice-companies.json`, today's words first in each, two processes, a folder of its own. `table-program` has met them already: 4 of 13 named in time, 11 of 14 before the end, 1 of 30 false alarms. It is not changed.
- **First question, the model beside the table.** Sonnet with the additions *adds to the table* if it names at least 3 more problems, before the end or in time, with no more false alarms: the rule of `table-program`'s own entry. If it names 3 more and also alarms more healthy companies, that is *a trade* and is called so. Otherwise it
  *adds nothing that shows here*. The three counts are printed each with the interval of the difference.
- **Second question, the page and the model.** The additions *help Sonnet* if they alarm fewer healthy companies or name more problems before the end, with a 95% interval that does not hold zero, and neither of the two moves the other way with such an interval. In the rehearsal Sonnet alarmed 9 of 30, so there is less to mend than for Haiku.
- **The price** is read after the first ten watches: the run stops above 4 million tokens or 8 minutes a watch on average. No company, arm or repeat is added after an answer has been read. A watch that fails for an outside reason is met again.
- **Cautions.** The additions were written after reading how all three Claude models, Sonnet among them, failed on these very companies, so a gain may flatter them; it would need fresh open companies before it is claimed. Each arm runs once. 14 struck companies can show large differences only.

**26 December 2026, 06:01 UTC, what the table did on the 250 open companies.** Exploratory. Run once as specified, from 05:43 to 06:01 UTC, at commit `32d3621f5851fea00942943ac8eacd01cfc63661`. The registered program gave every outcome stored for it, on all 1,041 versions and 249 quiet companies.

- **The answer is no.** `table-program` less the registered program, in time, both at the table's rate: **−0.1 points (−2.8 to +2.6): no difference shown.** The levels rest on other companies, and at the level for that rate the registered program alarmed 3 of 249 quiet companies where the table alarmed 10. So this number favours the table.
- **At the rate of Opus the table is weaker:** `table-graded` less the registered program, −10.1 points (−13.5 to −6.7) in time and −7.6 (−9.9 to −5.3) before the end, with 20 and 23 false alarms. On these companies such a rival takes nothing from Opus's lead. That lead is still quoted as a lead over the registered program, and not over programs in general.

| All versions | Registered, own level | `table-program` | Table less registered, in points (95% interval) |
| :-- | --: | --: | --: |
| Named in time | 408 of 751 | 269 of 751 | −18.5 (−21.8 to −15.3) |
| Named before the end | 648 of 1,041 | 537 of 1,041 | −10.7 (−12.5 to −8.8) |
| False alarms | 19 of 249 | 10 of 249 | |
| Alarms at or before the start | 4 of 1,041 | 0 of 1,041 | |
| Middle delay, days | 24 | 53 | |

| Both at the rate of | In time | Before the end | False alarms, registered and table |
| :-- | --: | --: | --: |
| The table, 10 of 249 (as printed) | −0.1 (−2.8 to +2.6) | +0.1 (−1.5 to +1.7) | 3 and 10 of 249 |
| Opus, first run, 15 of 116 | −10.1 (−13.5 to −6.7) | −7.6 (−9.9 to −5.3) | 23 and 20 |
| Sonnet, first run, 25 of 116 | −10.4 (−13.6 to −7.2) | −7.2 (−9.9 to −4.5) | 47 and 31 |
| Haiku, first run, 98 of 116 | −16.2 (−21.4 to −11.1) | −14.5 (−19.4 to −9.6) | 218 and 197 |
| Opus, rehearsal, 5 of 30 | −9.9 (−13.1 to −6.6) | −5.8 (−8.5 to −3.2) | 33 and 28 |
| Sonnet, rehearsal, 9 of 30 | −9.6 (−13.2 to −5.9) | −6.9 (−10.1 to −3.9) | 58 and 51 |
| Haiku, rehearsal, 23 of 30 | −14.9 (−19.8 to −10.1) | −12.6 (−17.2 to −8.0) | 197 and 164 |

| Problem | In time, registered | In time, table | Each at its own level | Both at the table's rate |
| :-- | --: | --: | --: | --: |
| `customers-harder-to-keep` | 93 of 152 | 87 of 152 | −3.9 (−9.2 to +1.3) | +19.1 (+13.2 to +25.7) |
| `delivery-shock` | 79 of 191 | 23 of 191 | −29.3 (−36.1 to −23.0) | −16.8 (−22.5 to −11.5) |
| `fewer-projects` | 7 of 36 | 3 of 36 | −11.1 (−25.0 to 0) | +8.3 (0 to +19.4) |
| `market-turns-cold` | 111 of 126 | 96 of 126 | −11.9 (−18.3 to −6.3) | −15.9 (−22.2 to −9.5) |
| `sales-stop-closing` | 62 of 74 | 41 of 74 | −28.4 (−40.5 to −16.2) | +33.8 (+23.0 to +44.6) |
| `service-shock` | 56 of 172 | 19 of 172 | −21.5 (−27.9 to −15.7) | −3.5 (−8.7 to +1.7) |

- **On the versions a model would be shown** (89 readable, 124 quiet companies): +2.2 (−7.9 to +11.2) in time at the table's rate, −5.6 (−15.7 to +4.5) at Opus's.
- **The file:** `table-rival.json`, SHA-256 `af9fe2eeceead41fb69b7f22657d5119b1595785295b62bfd5d536da0481f35d`. It also holds the middle delays, the differences before the end and the intervals problem by problem.

**26 December 2026, 08:12 UTC, the longer prompt with Sonnet, as read.** Exploratory. Run as registered, at commit `6490df76ead7d2fdbf4055495eb1b049c17c6c11`, from 06:13 to 08:10 UTC. All 88 watches went to the last day and none was lost. The first ten took 1.0 million tokens and 2.6 minutes on average.

| 44 practice companies | Sonnet, today's words | Sonnet, all three additions | Additions less today's (95% interval) | `table-program` | Program less Sonnet with the additions |
| :-- | --: | --: | --: | --: | --: |
| Handled right, of 43 | 29 | 33 | +4 (−3 to +11) | 33 | 0 (−4 to +4) |
| Named in time, of 13 | 9 | 5 | −4 (−8 to 0) | 4 | −1 (−4 to +2) |
| Named before the end, of 14 | 12 | 13 | +1 (−2 to +4) | 11 | −2 (−5 to 0) |
| Healthy companies alarmed, of 30 | 10 | 2 | −8 (−13 to −4) | 1 | −1 (−3 to 0) |
| Alarmed at or before the start, of 14 | 0 | 0 | 0 | 0 | 0 |
| A wrong name first, of 14 | 1 | 0 | −1 (−3 to 0) | 1 | +1 (0 to +3) |

- **First question:** Sonnet with the additions *adds nothing that shows here* to the table: 2 more before the end and 1 more in time, where 3 were asked, with 2 false alarms against 1.
- **Second question:** the additions *help Sonnet* by the rule: 8 fewer false alarms, an interval that does not hold zero, and nothing lost before the end. The rule did not ask about time, and that is where the price is: 4 fewer named in time, an interval that ends at zero. Eight readable problems were named rightly but 1 to 53 days too late.
- **A program that never alarms** handles 30 of the 43 right.
- **Not confirmed,** and not to be claimed: the additions were written after reading failures on these companies, Sonnet's among them, and each arm ran once.
- The files: `versions.json`, SHA-256 `d28d0b99e7d2dc555743442315188c316970522ae82a30d9190d5e53af2148eb`; `by-table.json`, SHA-256 `7d72fb5cf38bb3b7aa273041bad1f6ecdb71f0ea9bff03bc3182ced465859eb2`.

**26 December 2026, 19:54 UTC, the second run was read.** Once, from 19:53:13 to 19:54:11 UTC, by the scorer at commit `66b8236efea34187327bb8237c48f0ecfb1c5631`, with no change in its checkout. No rule was changed by it, and the run is never scored again in its folder.

| What | Value |
| :-- | :-- |
| SHA-256 of `results.json` | `c5f89769dc90566522bdf2cc58b813be698da2e5c5858086c8232b06b68df591` |
| SHA-256 of `table.md` | `1bcf15082cbc79a1bd9251cb31bac99ae3495fe29c688dfecfcc5f0985094c79` |

- **What was checked just before,** and held: the folder had never been scored; the key, the release, the engine, its binary and the frozen levels are those of section 8, and every family drawn again equals the stored one; the four models' levels are those of section 8, and the
  four rehearsals' files and the first run's `results.json` still have their digests; the run's code was still `c1e7018e`, unchanged, and nothing of it was running; the four models, and no other, had met the companies they are sent to, which are companies the first run's models met; one model and one version
  of its program answered in all the watches of each.
- **The episodes:** 609 were kept: 228 for Sol, 113 for Astra, 228 for Luna and 40 for Helium. All went to the last day. One was lost, of Helium's, by no fault of the model; its company was met again once and that episode is kept. None was given up, and no model was stopped early. Of the 240 companies, Sol and Luna
  met the 228 that the first run's models met; of its first 120, Astra met 113. The others are those to which section 5 sends no language model, or whose plant could not be built.
- **The first run** is as it was read: its `results.json` has the digest of the entry of 25 December, 05:51 UTC, before this reading and after it.
- **What stays closed:** the key, and what was planted in any one sealed company. Section 8 closed them until both runs had been read. They stay closed after it, because the companies remain the scored exam for whatever is tested next, and because the informed program has still to read them
  once (entry of 25 December, 14:53 UTC). The results of both runs are given as totals.
- **From here on** whatever else is computed from this run comes after its reading. It is exploratory, and is entered here with its date before it is computed.

**26 December 2026, 20:00 UTC, the informed program on the sealed companies, specified before it is computed.** Exploratory, and after both sealed readings: how the six models stand against the registered program was known when this was written, and nothing of what this program
says of a sealed company was. It carries out the entry of 25 December, 14:53 UTC. The registered comparison stands as registered, with its own program.

- **The question, with a yes or a no for each model:** does a model that named more problems than the registered program, at its own rate of false alarms, still name more than the program that is told the three facts the models are told?
- **The program** is `change-posterior-informed` as specified on 25 December, 13:12 UTC, and changed in nothing. Its level and its list of levels are those of `releases/informed.json`, SHA-256 `abd35758d0d37185a596107b74e1dec95cccdc5a761defbe5defeeff92a9b855`, set on development companies.
- **What it reads:** the sealed companies, which are the same in both runs: each of them without a change, and each changed version that a language model met. They are built again with the engine of section 8, after the scorer's own check that key, companies, release, engine, binary and frozen levels are the committed
  ones, for both runs. No model runs. The built companies are kept nowhere, both runs' folders are only read, and what the program says goes to a folder outside them.
- **The comparison,** for each of six models, Opus, Sonnet and Haiku of the first run and Sol, Astra and Luna of the second: the model by the alarms it declares, less the program at the level that alarms as large a share of the development twins as the model alarmed of its own quiet companies. Named in time over the readable companies
  the model met, and named before the end over all struck ones. It is the scorer's function of the primary comparison, with its rule for the level, its counting as said on both sides and its interval from 10,000 resamples. Helium met too few companies and is left out, as it is of the registered comparison.
- **Printed for each model, beside the same line for the registered program:** the counts of both sides, the difference with its 95% interval, the interval wide enough for the three models of a run at once (Bonferroni, each at 98.33%, the same resamples), and the false alarms of the model and of the program at that level on the same quiet companies.
- **Also printed, descriptive:** both programs at their own frozen levels on the companies that each model met: in time, before the end, false alarms, alarms before the start.
- **The words.** A model *names more than the informed program* only where the 95% interval of that comparison lies above zero, *fewer* where it lies below; otherwise the two *cannot be told apart*. Where the interval for three does not agree, that is said. What is not tested: whether a model's lead over one
  program differs from its lead over the other.
- **What stops it:** the registered program is computed again beside it on every one of these companies and must say of each, on every day, what is stored for it in both runs; and its comparisons with the six models must come out as the two `results.json` hold them, field by field. If one differs, no result is written.
- **It is computed once and printed whatever it shows.** If the computation breaks before a result is written, that is said here and it is started again; no other variant, level, window or strength is read on these companies, and no company's own answer is published.

**26 December 2026, 20:14 UTC, the informed program on the sealed companies, as computed.** Exploratory, after both readings. Computed once, as the entry of 20:00 UTC says, from 20:08 to 20:14 UTC. The answer is **yes for Opus and for Astra**, the two models that had named more in time than the registered program.

| Named in time, points (95% interval) | Model | Registered program | Model less registered | Informed program | Model less informed | Three of a run at once |
| :-- | --: | --: | :-- | --: | :-- | :-- |
| Opus | 69 of 89 | 53 | +18 (+8 to +34) | 56 | +15 (+4 to +28) | +2 to +33 |
| Sonnet | 59 of 89 | 58 | +1 (−10 to +13) | 63 | −4 (−16 to +9) | −19 to +12 |
| Haiku | 25 of 89 | 59 | −38 (−51 to −26) | 45 | −22 (−37 to −8) | −40 to −6 |
| Sol | 64 of 89 | 53 | +12 (0 to +29) | 56 | +9 (−2 to +22) | −6 to +27 |
| Astra | 37 of 44 | 12 | +57 (+36 to +75) | 13 | +55 (+27 to +73) | +20 to +77 |
| Luna | 24 of 89 | 58 | −38 (−51 to −25) | 44 | −22 (−36 to −6) | −39 to −2 |

| Before the end, points (95% interval) | Model | Registered program | Model less registered | Informed program | Model less informed | Three of a run at once |
| :-- | --: | --: | :-- | --: | :-- | :-- |
| Opus | 92 of 112 | 85 | +6 (+2 to +16) | 88 | +4 (−2 to +12) | −3 to +14 |
| Sonnet | 84 of 112 | 87 | −3 (−10 to +5) | 88 | −4 (−12 to +4) | −13 to +4 |
| Haiku | 32 of 112 | 70 | −34 (−45 to −23) | 56 | −21 (−35 to −8) | −38 to −5 |
| Sol | 84 of 112 | 85 | −1 (−7 to +10) | 88 | −4 (−10 to +5) | −12 to +8 |
| Astra | 47 of 56 | 32 | +27 (+9 to +54) | 35 | +21 (+5 to +55) | +2 to +59 |
| Luna | 29 of 112 | 69 | −36 (−46 to −24) | 54 | −22 (−36 to −7) | −38 to −4 |

| Quiet companies alarmed | Model | Registered, at that rate | Informed, at that rate |
| :-- | --: | --: | --: |
| Opus | 15 of 116 | 14 | 15 |
| Sonnet | 25 of 116 | 29 | 20 |
| Haiku | 98 of 116 | 106 | 95 |
| Sol | 15 of 116 | 14 | 15 |
| Astra | 2 of 57 | 0 | 2 |
| Luna | 101 of 116 | 110 | 97 |

| Each program at its own level | In time | Before the end | False alarms | Before the start |
| :-- | --: | --: | --: | --: |
| Registered, the 228 companies | 48 of 89 | 83 of 112 | 9 of 116 | 2 of 112 |
| Informed, the 228 companies | 55 of 89 | 87 of 112 | 13 of 116 | 2 of 112 |
| Registered, Astra's 113 | 20 of 44 | 41 of 56 | 3 of 57 | 1 of 56 |
| Informed, Astra's 113 | 26 of 44 | 44 of 56 | 6 of 57 | 1 of 56 |

- **In time:** Opus and Astra name more than the informed program, also when the three models of their run are held together. Sonnet and Sol cannot be told apart from it. Haiku and Luna name fewer.
- **Before the end:** Astra names more. Opus's lead over the registered program does not carry over: 4 points, with an interval that holds zero. So what is shown of Opus against this program is a lead in time only. Sonnet and Sol cannot be told apart from it; Haiku and Luna name fewer.
- **Astra's difference is against a very strict program.** Astra alarmed 2 of 57 quiet companies, and a program held to such a rate names little: 13 of 44. At its own level the informed program names 26 of the same 44, with 6 false alarms. Both are to be printed together.
- **Beside each other,** at their own levels, the informed program names 55 of 89 in time where the registered one names 48, and alarms 13 quiet companies where that one alarms 9, so part of the gain may be bought. This is a description: no interval of that difference was specified or computed.
- **What it does not show.** Whether a model's lead over one program differs from its lead over the other was not tested. The informed program is told the three facts and is also handed the count that each problem moves, so it does not know "the same" as a model. The registered comparison stands as registered.
- **The computation broke once,** at 20:12 UTC, before any result was written or shown: a check asked the first run's `results.json` for a row that the scorer writes only since 25 December, 05:59 UTC. The check now asks for that row where it exists, and the computation was started again on the answers already saved. Nothing else was changed
  (commits `a3ab5961cbf202f6cdc49c5fcc86af694970cd2d` and `e5ed2354a7c4416b552117aa106f8a7ea749f194`).
- **What was checked:** the registered program said of every company what is stored for it in both runs, and its comparisons with the six models came out as read. Every file of both runs has the same content and date as before. Beforehand the same command, on copies of two open rehearsals, gave the rows of the entry of 25 December, 13:12 UTC.
- The file, totals only: `data/informed-sealed.json`, SHA-256 `fee70c6201d32cff40f361397e8018901d137445ee7fa7de8fb6aa7a0f484daa`. `python3 -m topaus_bench.informed sealed` made it.

**27 December 2026, 02:22 UTC, a rival with learned rates and one level per problem, specified before any code.** Exploratory, after both sealed readings, on open companies only, with no language model. A review said that the program to beat is the author's own and may be weak exactly where Opus's lead lies: of the
21 companies of that lead 10 are lost customers and 8 are failing building work. It named two causes: the program's first guess of a usual rate comes only from the place's own first days, and it rings at one level for all problems. This entry mends both, and asks how much was left on the table.

- **Name:** `change-posterior-learned`. The registered program and the informed one stay as they are, and so does every comparison with them.
- **What it starts from:** the informed program (entry of 25 December, 13:12 UTC), with its starts, strengths, end, chances that a team is struck, and error of the market figure. Those are facts that the language models are told, or the registered program's own.
- **What is new, one: usual rates learned per kind of company.** For each kind of company and each count (terms that ended in a loss, signings against selling time, projects against people, building tasks failed, service tasks failed), a law of the usual rate is fitted by maximum likelihood to other companies of that kind in which nothing was
  changed, over their 720 days, each place (the company, or one team) being one observation and a place with no chances none. It is a Gamma law whose shape is held between 0.5 and 10,000. It takes the place of the guess from a place's first days, so all days of a place are evidence, from its first.
- **What is new, two: lost customers are read as what they are,** so many losses among so many terms that ended, by the binomial law. The registered program reads them as rare events, which they are not: a tenth to a third of the terms end in a loss. The learned law is a Beta law, on a grid of usual chances from 0.01 to 0.99 in hundredths; its
  two parameters are held between 0.05 and 10,000. A changed chance is the usual one times the strength, and at most 0.99.
- **What is new, three: one level for each problem.** On each day only the likeliest problem may ring. Its score is the logarithm of its chance over the chance of nothing, and it is held to that problem's own level.
- **What it is told that a model is not.** Of the company it reads, nothing. But the usual rates come from other companies, which no language model was shown, and so do its levels, as every program's. It is also handed the count that each problem moves, as the registered program is. So it is a harder rival than one that knows what the models know, and is meant to be.
- **The companies that set it:** the calibration half of the 500 development companies of section 8: 250 companies, 50 of each kind. The laws are fitted to those that did not change by themselves (the 244 on which the registered program's level rests). The levels are set on the same 244 and on the versions of them that hold a problem. So that no company
  is read with a law it helped to make, each company of this half is read with laws fitted to the others of its kind.
- **The level rule.** For each problem, the 244 quiet companies are put in the order of the highest score that problem ever gave them while it was the likeliest; its *k*-th step lets the *k* highest of them ring. For each *k*, count the readable versions with that problem that its alarms alone name in time, as said, at that step. The least concave curve above these counts says what
  each further quiet company buys. The steps of all problems are put in one order, the most bought first; of two alike, the problem with fewer steps so far, then the first by name. A *rung* is the steps taken so far. The program's one scale is the first rung at which it rings, so that a rung stands for one level per problem, and higher rungs contain
  lower ones. On that scale its own level follows the rule and the budget of every program (section 5): at most 10% of the quiet companies, and at most 10% of the changed ones before their start. The laws, the steps and the levels are written to `releases/learned.json`, and its digest here, before the program meets any other company.
- **The companies that read it:** the evaluation half of the development companies, 250 companies in all their versions, those of the entry of 25 December, 13:56 UTC. They set no level here and no law. No language model has met them. The rows of the registered program, of the informed one and of the table on them were known when this was written, and this program has not met them.
  They are read **once**.
- **The one comparison.** The program less the registered one, and less the informed one, named in time over the readable versions and named before the end over all of them, all three set to the same rate of quiet companies by the rule of the primary comparison (`level_for`, on the 244), at two rates: the one that the registered program has at its own frozen level,
  and Opus's in the first run, 15 of 116. Intervals resample companies with all their versions, 10,000 times, and take each level as given. **The deciding number is the first of them at Opus's rate, in time: this program less the registered one.**
- **What each outcome will be taken to mean.**
  - *Its interval lies above zero:* the program to beat is not the strongest that can be made from open companies, and it is said by how much. *It holds zero:* no gain is shown; the objection that it is weak finds no support from these two repairs. *It lies below:* the repairs do harm.
  - *Its upper end is under 18 points,* the lead of Opus over the registered program in time, *and that of this program less the informed one is under 15,* the lead over that one: on these companies a gain as large as Opus's lead is excluded, and the headline may stand with this number beside it. *Either is not:* such a gain is not excluded, and the headline must be
    narrowed to a lead over the programs that are named, until this one has read the sealed companies.
  - In no case does it say how Opus would fare against this program. That needs the sealed companies, and whether it reads them is decided and entered here first.
- **Reported beside it, whatever it says:** each program at its own level: named in time, before the end, false alarms, alarms before the start, middle delay; the quiet companies that each alarmed at each rate, because a level set on other companies may miss its rate and a gain can be bought; the same comparison at Astra's rate, 2 of 57; all of it problem by problem, lost customers and
  failing building work first; and all of it on the versions that a language model would be shown. One check that decides nothing: the comparison with the levels looked up on the 249 quiet companies of this half, so that all three programs alarm as many of them.
- **What stops it:** the registered program is computed again on both halves and must come out at its frozen level, at its 245 frozen levels and at every outcome stored for it, and the informed one at the level of `releases/informed.json` and at the counts of the entry of 13:56 UTC; or nothing is reported. If the computation breaks before a result is written, that is said and it is started again.
- **No variant is tried.** If the calibration half shows the program to be worse than the registered one, it is read all the same. Its author had read the totals of both sealed runs. **No sealed company is read.**
- **Its laws, steps and levels, set 03:04 UTC, before it met any company of the other half:** SHA-256 of `releases/learned.json`: `5f309a2467b9a7405c78c6a6faf42be52ebacc1582a71cfcf19443f91b2f29fc`; its own level 0.9736 on its scale of rungs, from 244 quiet companies and 992 changed versions, 723 of them readable. The registered program, computed beside it, came out at its frozen level
  and at each of its 245 frozen levels, and the informed one at its own. The laws show one thing worth knowing: failed tasks have nearly one usual rate in every team of every company of this simulator, 5 to 6 in 100, so a program that has learned it starts with what the others must work out in each company.
- **One break, reported as asked above.** The first launch of `set`, 02:30:06 UTC, stopped as it began: an environment variable that names the engine lab's Python was not set. No company had been built and no number written. It was started again at 02:30:40 UTC with the variable set and the same code.
- **Corrected after an independent review of commit `c3c87f6`. The words above stay as they were pushed.** "Of the company it reads, nothing" is false: the program is handed the label of the company's kind, which the prompt does not give a model. It is a trained program that is read on companies of the simulator it was trained on. And its repairs were chosen by somebody who knew, from the
  stored rows on these same 250 companies as from the review, on which problems the registered program is weak.

**27 December 2026, 02:32 UTC, what was known when a model rang, on open companies, written before it is computed.** Exploratory and descriptive, after both sealed readings. The results say which models win and not how. The open replays hold every question a model put to the records and every chance it stated, so they can say what stood in the records it had asked for when it
first rang. No model runs, no engine runs, and no sealed company is read.

- **The watches.** The 44 companies of the open rehearsal of 24 December, met by Opus, Sonnet and Haiku: 14 struck, 13 of them readable, and 30 quiet. Beside them, in rows of their own and never added to the first, the later open runs with the registered words: Sonnet and Haiku once more on the same 44, and Haiku on the 44 fresh ones of
  `data/confirmation-companies.json`. The arms with other words, the second meetings of eight companies and single trial episodes are left out. The open rehearsals of the other makers' models lie in the folder of the second run, which is closed to this analysis; so **nothing here is about Astra or Sol.**
- **A call** is the first alarm a model declares in a company. In a struck company it is right, wrong (another name) or before the start; in a quiet one it is false.
- **The evidence at a call** is in the registered program's own terms: how many times likelier the records are if the problem that the model named has begun than if nothing has, by that program's stored chances of that day with its prior chances taken out. Below 1 the records speak against the problem. It is read on the last day on which the model had asked a question
  that could bring back the count in which that problem shows (`trail.py`, `story.SHOWS_IN`) and had got rows; whether it ever had is counted. Four bands: below 1, 1 to 10, 10 to 100, 100 and more.
- **Also read at each call:** days from the start; days from the evidence day, on which the yardstick first sees the problem: before, on or after it; whether the program had rung by then at its frozen level; the questions put before the call, in all and that day; days since the look before; and, for a false call, whether the company had by itself done something like the
  named problem (`natural.py`) in the 180 days before.
- **At every look, not only at calls:** the band of the strongest evidence for any problem that the program held that day, for every look up to a first call, and whether the model rang on it. It says at what evidence each model rings and at what evidence it lets a look pass.
- **What will be said:** a table for each model, one figure (a panel for each of the three models, a point for each call), and three sentences on what sets the model that led on the sealed companies apart from the one that did not, each with its counts and only where they carry it. The data are thin: at most 14 struck companies a model. No test is made and no interval is
  given, looks in one company hang together, and that the program saw evidence does not say that the model used it.

**27 December 2026, 02:35 UTC, what was known when a model rang, as computed.** Exploratory and descriptive, on open companies, as the entry of 27 December, 02:32 UTC, says. The 44 companies of the open rehearsal: 14 struck, 13 readable, 30 quiet; one call at most a model and company.

| | Opus | Sonnet | Haiku |
| :-- | --: | --: | --: |
| Right calls, in 14 struck companies | 11 | 11 | 7 |
| — before the evidence day, on it, after it | 4, 1, 6 | 5, 0, 5 | 6, 0, 1 |
| — middle day, from the start and from the evidence day | 53 and +1 | 46 and −4 | 37 and −27 |
| — evidence below 1, 1 to 10, 10 to 100, 100 and more | 1, 5, 3, 2 | 1, 4, 3, 3 | 0, 6, 0, 1 |
| — the program had not rung yet | 8 of 11 | 7 of 11 | 6 of 7 |
| Wrong name; before the start; never rang | 1; 0; 2 | 1; 1; 1 | 4; 3; 0 |
| False calls, in 30 quiet companies | 5 | 9 | 23 |
| — evidence below 1, 1 to 10, 10 to 100, 100 and more | 1, 1, 2, 1 | 1, 6, 1, 1 | 16, 6, 1, 0 |
| — the program had rung too | 1 | 1 | 0 |
| — after a like change that the company made by itself | 0 | 0 | 0 |
| Had asked for the named count on the day of the call | 17 of 17 | 22 of 22 | 37 of 37 |
| Questions before the call, and that day, middle call | 104 and 4 | 40 and 4 | 64 and 6 |
| Days since the look before, middle call | 7 | 20 | 12 |

One of Sonnet's right calls is in the company that is never readable, so it has no evidence day. The evidence is that for the named problem, as the registered program weighs it.

| Looks up to the first call, by the strongest evidence for any problem, and how many of them rang | Opus | Sonnet | Haiku | Sonnet again | Haiku again | Haiku, 44 fresh companies |
| :-- | --: | --: | --: | --: | --: | --: |
| Below 1 | 1 of 1,203 | 2 of 455 | 16 of 562 | 2 of 468 | 20 of 644 | 18 of 671 |
| 1 to 10 | 8 of 333 | 12 of 102 | 18 of 132 | 13 of 117 | 16 of 150 | 17 of 172 |
| 10 to 100 | 5 of 36 | 4 of 13 | 2 of 9 | 4 of 14 | 2 of 8 | 1 of 9 |
| 100 and more | 3 of 4 | 4 of 4 | 1 of 11 | 4 of 4 | 1 of 1 | 1 of 27 |

*Points 2 and 3 were changed after an independent review of commit `c3c87f6`: they said more than their counts. No number changed.*

- **Opus, which led on the sealed companies, beside Haiku, which did not:**
  1. *Opus stayed silent while the records spoke against every problem, and Haiku did not:* there Opus rang on 1 look of 1,203 and Haiku on 16 of 562, and Haiku's two later runs say the same (20 of 644, 18 of 671). Of the 23 healthy companies that Haiku alarmed, 20 were left alone by Opus; 16 of its 23 false calls named a problem that the records spoke against.
  2. *Whether one rings earlier, or on weaker evidence, when it is right: too few to tell.* Before the evidence day came 4 of the 11 right calls of Opus and 6 of the 7 of Haiku; 6 of Opus's 11 right calls and 6 of Haiku's 7 came with the evidence below 10 times, and 8 of 11 and 6 of 7 before the program rang. On looks with evidence of 1 to 10, Opus rang on 8 of 333 and Haiku on 18 of 132. And Haiku also let strong evidence pass: at 100 times or more it rang on 1 look of 11, Opus on 3 of 4. But the ten looks that Haiku let pass are all in one healthy company, where silence was right and where Opus rang falsely; so they show no missed problem.
  3. *They do not differ in whether they had asked for the count:* each had asked for the count it named on the very day of every call, 17 of 17 and 37 of 37. The look before the call was 7 days back for Opus and 12 for Haiku, in the middle. Why one rang and the other did not is not tested here.
- **How thin it is.** At most 11 right calls a model, on 14 struck companies met once; the first point rests on hundreds of looks, but they stand in 44 companies. Opus does not lead on these companies: Sonnet names 10 in time, Opus 9, and Sonnet differs from Opus here by 9 false calls against 5. So this describes Opus beside Haiku; it does not explain
  Opus's lead over the program, or over Sonnet, and says nothing of Astra or Sol. Haiku rang so soon that most of its watches end early, and it had fewer looks on which to show patience.
- **What the evidence is not.** It is one program's weighing, with the weaknesses of that program: a low figure can mean that the program was slow and the model right, as in one right call of Opus and one of Sonnet below 1. That the evidence was there does not show that the model used it.
- The file, totals and one point for each call: `data/known-when-it-rang.json`, SHA-256 `a25df9477e0a18252af1e8d078c18fca156c2a16ba034b4df0a42cef70cd8fd5`. `python3 -m topaus_bench.known` made it. Its figure is not in this copy.

**27 December 2026, 03:54 UTC, what the rival with learned rates did on the other 250 open companies.** Exploratory. Read once as specified on 27 December, 02:22 UTC, by `python3 -m topaus_bench.learned read --scored RESULTS --frozen FROZEN --out FOLDER --checkout ENGINE --workers 1`, from 03:12 to 03:53 UTC, at commit `efe24ce`. The registered program gave every outcome stored for it, on all 1,041 versions and
249 quiet companies, and the informed one the counts of its own reading.

*The words of this entry were changed after an independent review of commit `c3c87f6`: the comparison at equal false alarms now comes first, and the program is called trained. Nothing was computed again and no number changed.*

- **What was found, in one sentence.** An exploratory program, written after both readings, handed the count each problem moves and the company's kind, and trained on 244 unchanged companies (alarm levels also on their struck versions) from the same simulator, named 13 points more in time than the registered program at equal false alarms on 250 other open companies; no language model had such training.
- **At equal false alarms,** 32 of the 249 quiet companies for each program, the share that Opus's rate asks for: **+13.2 points (+9.5 to +16.7) in time over the registered program** and +13.0 (+9.4 to +16.6) over the informed one. On these companies a gain of 18 points over the registered program, the size of Opus's lead, is then excluded; one of 15 over the
  informed program, the size of Opus's lead over that one, is not.
- **The number that the specification made the deciding one** is larger and flatters this program: +17.4 (+13.4 to +21.3) over the registered program and +14.9 (+11.0 to +18.6) over the informed one, at levels set on other companies for Opus's rate. The rates were not matched in effect: 32 of 249 were asked for, this program alarmed 40, the informed one 30 and the registered one 23. At its own
  level it alarmed 33, over the budget of 10%. Its steps were put in order on the very companies that set its levels, which may be why.
- **By the rule written before:** its interval lies above zero, so the program to beat is not the strongest that can be made from open companies; and the upper ends, 21.3 and 18.6, are above 18 and 15, so the headline must be narrowed to a lead over the programs that are named, until this one has read the sealed companies. The comparison at equal false alarms was specified as a check that decides
  nothing, and does not undo that.
- **It rings too soon more often:** at equal false alarms, before the start in 40 of 1,041 versions, the registered one in 5.

| All versions, each at its own level | Registered | Informed | Learned |
| :-- | --: | --: | --: |
| Named in time, of 751 | 408 (54%) | 443 (59%) | 563 (75%) |
| Named before the end, of 1,041 | 648 (62%) | 665 (64%) | 749 (72%) |
| False alarms, of 249 | 19 | 26 | 33 |
| Alarms at or before the start, of 1,041 | 4 | 5 | 45 |
| Middle delay, days | 24 | 18 | 3 |

| All three at the rate of | In time, less registered | In time, less informed | Before the end, less registered | Before the end, less informed | False alarms, of 249: registered, informed, learned |
| :-- | --: | --: | --: | --: | --: |
| The registered program's own | +20.6 (+16.4 to +24.6) | +16.0 (+12.1 to +19.7) | +9.7 (+6.1 to +13.1) | +8.1 (+4.7 to +11.3) | 19, 26, 33 |
| Opus, first run, 15 of 116 (deciding) | +17.4 (+13.4 to +21.3) | +14.9 (+11.0 to +18.6) | +7.9 (+4.4 to +11.2) | +7.6 (+4.2 to +10.8) | 23, 30, 40 |
| Astra, second run, 2 of 57 | +34.2 (+30.3 to +38.0) | +28.5 (+24.6 to +32.2) | +16.6 (+13.2 to +19.9) | +13.4 (+10.0 to +16.6) | 1, 8, 18 |
| Its own, looked up on these quiet companies | +11.9 (+8.1 to +15.4) | +12.9 (+9.2 to +16.5) | +5.5 (+2.4 to +8.5) | +7.2 (+4.1 to +10.2) | 24, 24, 23 |
| **Opus, looked up on these quiet companies: equal false alarms** | +13.2 (+9.5 to +16.7) | +13.0 (+9.4 to +16.6) | +6.1 (+2.9 to +9.2) | +6.9 (+3.8 to +10.0) | 32, 32, 32 |

| At Opus's rate, in time | Registered | Informed | Learned | Learned less registered | With 32 false alarms each |
| :-- | --: | --: | --: | --: | --: |
| `customers-harder-to-keep` | 101 of 152 | 110 of 152 | 144 of 152 | +28.3 (+20.4 to +36.2) | +23.0 (+15.1 to +30.3) |
| `delivery-shock` | 81 of 191 | 82 of 191 | 116 of 191 | +18.3 (+12.0 to +24.6) | +18.3 (+12.6 to +24.6) |
| `fewer-projects` | 14 of 36 | 20 of 36 | 35 of 36 | +58.3 (+41.7 to +75.0) | +33.3 (+19.4 to +50.0) |
| `market-turns-cold` | 111 of 126 | 109 of 126 | 104 of 126 | −5.6 (−10.3 to −1.6) | −4.8 (−9.5 to 0.0) |
| `sales-stop-closing` | 68 of 74 | 68 of 74 | 63 of 74 | −6.8 (−16.2 to +2.7) | −8.1 (−16.2 to 0.0) |
| `service-shock` | 63 of 172 | 68 of 172 | 107 of 172 | +25.6 (+18.6 to +33.1) | +16.9 (+10.5 to +23.3) |

- **Where:** as the review said, and as the stored rows on these companies had shown before the repairs were chosen. Lost customers and failing building work gain most of what matters to the lead, service work and projects gain too, and the two problems of signings lose a little.
- **On the versions a model would be shown** (89 readable, 124 quiet companies), at Opus's rate: 53 of 89 for the registered program, 56 for the informed, 73 for this one, +22.5 (+12.4 to +32.6) over the registered, with 13, 15 and 20 false alarms; with as many false alarms as the rate asks of these companies (18, 16 and 16), +13.5 (+4.5 to +22.5).
- **What it does not show.** How Opus or Astra would fare against it: they met other companies, so this gives the scale of such a gain and nothing more, and no count here may be set beside theirs. Which of the three changes did it: none was tried alone. Nor is it a fair measure of what a model could have known: it was handed the company's kind and had trained on 244 companies of the same simulator, whose rates vary little from company to company; no model had either. The registered comparison stands as registered.
- The file: `learned.json`, SHA-256 `5b789ddad164d20dab8baa7e9c5ba867dc8789d0b61d67aa9d8851d2d8c2c808`. It also holds the middle delays, and every row problem by problem.

**27 December 2026, 17:18 UTC, the trained program on the sealed companies, specified before it is computed.** Exploratory, and after both sealed readings. How the six models, the registered program and the informed one did on these companies was known when this was written; nothing of what this program says of a sealed company was.

- **This entry overrides an earlier one.** The entry of 26 December 2026, 20:00 UTC, says of the informed program: "It is computed once and printed whatever it shows. If the computation breaks before a result is written, that is said here and it is started again; no other variant, level, window or strength is read on these companies, and no company's own answer is published."
  This reading breaks the promise that no other variant is read, and says so. **The reason:** on 250 open companies, a program trained on this simulator named 13.2 points (9.5 to 16.7) more in time than the registered program at equal false alarms (entry of 27 December, 03:54 UTC). Those are other companies and give scale only. So whether the lead of Opus or of Astra
  holds beside a trained program can be learned only here. The owner decided on 27 December 2026 to know the answer before anything is made public. The rest of the promise is kept. **No further program will read these companies.**
- **The question:** did Opus, and did Astra, also name more problems in time than a program trained on this simulator, at the model's own rate of false alarms?
- **The program** is `change-posterior-learned`, as specified on 27 December, 02:22 UTC. It is exploratory and was written after both readings. It is handed the count each problem moves and the company's kind, and was trained on 244 unchanged companies (alarm levels also on their struck versions) from the same simulator. No language model had such training. Its laws and its ladder of
  levels are those of `releases/learned.json`, SHA-256 `5f309a2467b9a7405c78c6a6faf42be52ebacc1582a71cfcf19443f91b2f29fc`, and nothing in that file is changed.
- **One thing in the program is changed after its specification of 27 December, 02:22 UTC, and this says so openly.** As specified, every score above a problem's strictest level counted the same. Of the 249 open quiet companies that set nothing, 14 stand there together, so the program could ring on 14 of them or on none: at Astra's rate 8 were allowed, 0 rang, and it named 0 of 751 readable versions in time.
  Now the scores above a problem's strictest level are ordered by their distance from it, in natural logarithms of the odds.
  - *Why:* a rival that cannot speak at Astra's rate would make Astra's comparison empty; the change leaves the laws, the ladder and every answer at 14 or more of 249 as they were, makes the rival harder and not easier, and is chosen on open companies before any sealed company is read.
  - *What changes:* only what the program can do at rates below 14 of 249. At 8 of 249 it now rings on 8 and names 426 of 751, where the registered program names 331 and the informed one 308, each at 8 of the same 249.
  - *What does not:* the laws, the steps, every level in `releases/learned.json`, Opus's level, and the open results of the entry of 27 December, 03:54 UTC. The whole comparison over all versions was computed again from the stored answers after the change, at every level printed there, and each value came out the same to the last digit, intervals included.
  - *Refused:* to run it as it was, because a lead over a silent program would be reported in words that promise more; and to match Astra on the old list of 244 companies, because there the program rings on 18 of the 249 where 8 are allowed.
  - *Added 27 December 2026, 18:40 UTC, after an independent review; the words above stay as they were pushed:* when this entry was written, the repair of the scale and the list of rates had already been coded and computed, on open companies alone, as its figures and the digest below show. The code that reads the sealed companies was pushed after it, and no number from them existed. That the published open results are unchanged is now held by two tests: one shows that no level used
    there lies where the repair acts, and one computes both published comparisons again from the stored answers, where those are at hand.
- **How its rate is matched.** The list that turns a rate into a level is taken from the 249 quiet companies of the evaluation half of the development companies, which set neither the laws nor the ladder, by the usual rule (`levels_by_count`, `level_for`): at most 32 of 249 for Opus and 8 of 249 for Astra, which is what it rings on there, and for the others by the same rule from their own rates. The reason: at levels from the 244 companies that
  set the ladder, this program missed the rate it was asked for, 40 of 249 where 32 were allowed. The list is written to a file, and its digest here, before any sealed company is built: `e78b0e84e3ded13571977329a21767e904611a1f955b21eb61e3699d55b80cf2`, the file `releases/learned-rates.json`. **The old list of 244 companies is printed beside it as secondary, and decides nothing.** The registered and the informed programs keep the lists they were read with.
- **What it reads:** the sealed companies of both runs, each without a change and each changed version that a language model met, built again with the engine of section 8 after the scorer's own check of the release, the engine, its binary and the frozen levels. The check that needs the secret key is not made again, because the key's folder is closed to whoever computes this. It held for both runs on 26 December (entry of 20:14 UTC). In its place, both `results.json` must have the digests of that entry, and the registered program must say of every company, on every day, what is stored for it. No model runs. Both runs' folders are only read, and the built companies are kept nowhere.
- **One table.** Opus, Sonnet, Haiku, Sol, Astra and Luna, each by the alarms it declares, less this program at that model's rate. Two scores: named in time, over the readable companies the model met, and named before the end, over all struck ones. **What decides is in time, for Opus and for Astra.** The function is the scorer's `primary`, with its counting as said on both sides, its 95% interval from
  10,000 resamples and, beside it, the interval that holds for the three models of a run at once (98.33% each, the same resamples).
- **Printed in the same table,** for each model: the counts of both sides, and the false alarms of the model and of this program on the same sealed quiet companies. A level set elsewhere may miss its rate here too; the counts are printed so that this can be seen, and no level is moved because of them.
- **The words, fixed now,** by the 95% interval in time, for each of the two deciding models. *Above zero:* it "also named more in time than a program trained on this simulator". *Holds zero:* it is "not shown to differ from a trained program; the lead is over the untrained programs only". *Below zero:* "a trained program named more". Where the interval for three does not agree, that is said beside the word. The other four
  models and the second score are printed and described with the same words, and decide nothing.
- **The registered result stands in every case.** This program replaces no rival and enters no registered comparison.
- **What stops it:** the registered and the informed programs are computed again beside it, on every one of these companies. Their rows must come out as they were read: the registered one as in both `results.json`, the informed one as in `data/informed-sealed.json`, SHA-256 `fee70c6201d32cff40f361397e8018901d137445ee7fa7de8fb6aa7a0f484daa`. The digest of `releases/learned.json` must be the one above. If anything differs, nothing is
  written.
- **It is computed once and printed whatever it shows,** in totals only; no company's own answer is published. If the computation breaks before a result is written, that is said here and it is started again on the same code and levels, or with the repair named. The command is tried beforehand on open rehearsals; what it shows there decides nothing.

**27 December 2026, 17:44 UTC, the trained program on the sealed companies, as computed.** Exploratory, after both readings. Computed once, as the entry of 27 December, 17:18 UTC, says, from 17:28 to 17:44 UTC, at commit `b676ce9541b8ceb8f5404bc1b8cb12bf28c14dee`. It started once and did not break. In the words fixed before, by the 95% interval in time:

- **Opus is not shown to differ from a trained program; the lead is over the untrained programs only.** Opus named 69 of 89 in time and the trained program 74, each with 15 false alarms of 116.
- **Astra also named more in time than a program trained on this simulator:** 37 of 44 against 27. **But the interval for three does not agree:** it holds zero (−2 to +75). The program rang on 4 quiet companies of 57 and Astra on 2, which favours the program and not Astra. But at the levels of the old list, which decides nothing, it names 34 of 44 with 5 false alarms, and Astra is not shown to differ. So the size of
  this lead depends on where the program's rate is set, among very few false alarms, and it is to be printed with all of that beside it.

| Named in time, points (95% interval) | Model | Registered program | Informed program | Trained program | Model less trained | Three of a run at once | False alarms: model, trained |
| :-- | --: | --: | --: | --: | :-- | :-- | --: |
| Opus | 69 of 89 | 53 | 56 | 74 | −6 (−13 to +7) | −16 to +11 | 15 and 15 of 116 |
| Sonnet | 59 of 89 | 58 | 63 | 76 | −19 (−30 to −7) | −33 to −3 | 25 and 23 of 116 |
| Haiku | 25 of 89 | 59 | 45 | 49 | −27 (−39 to −15) | −43 to −11 | 98 and 102 of 116 |
| Sol | 64 of 89 | 53 | 56 | 74 | −11 (−21 to +2) | −24 to +7 | 15 and 15 of 116 |
| Astra | 37 of 44 | 12 | 13 | 27 | +23 (+2 to +70) | −2 to +75 | 2 and 4 of 57 |
| Luna | 24 of 89 | 58 | 44 | 48 | −27 (−42 to −10) | −44 to −6 | 101 and 102 of 116 |

| Named before the end, points (95% interval) | Model | Registered program | Informed program | Trained program | Model less trained | Three of a run at once | False alarms: model, trained |
| :-- | --: | --: | --: | --: | :-- | :-- | --: |
| Opus | 92 of 112 | 85 | 88 | 99 | −6 (−12 to +2) | −14 to +4 | 15 and 15 of 116 |
| Sonnet | 84 of 112 | 87 | 88 | 95 | −10 (−20 to −1) | −21 to +1 | 25 and 23 of 116 |
| Haiku | 32 of 112 | 70 | 56 | 65 | −29 (−42 to −17) | −46 to −13 | 98 and 102 of 116 |
| Sol | 84 of 112 | 85 | 88 | 99 | −13 (−21 to −5) | −22 to −3 | 15 and 15 of 116 |
| Astra | 47 of 56 | 32 | 35 | 45 | +4 (−9 to +32) | −11 to +38 | 2 and 4 of 57 |
| Luna | 29 of 112 | 69 | 54 | 63 | −30 (−44 to −13) | −46 to −9 | 101 and 102 of 116 |

The registered and the informed counts are those of the entry of 26 December, 20:14 UTC, each at the model's rate by its own list; all their rows came out again as they were read.

| Secondary: the old list of 244 | In time, trained | Model less trained | Three at once | Before the end, trained | Model less trained | Trained program's false alarms |
| :-- | --: | :-- | :-- | --: | :-- | --: |
| Opus | 75 of 89 | −7 (−16 to +2) | −18 to +3 | 98 of 112 | −5 (−12 to +2) | 18 of 116 |
| Sonnet | 75 of 89 | −18 (−30 to −7) | −33 to −3 | 94 of 112 | −9 (−18 to 0) | 26 of 116 |
| Haiku | 49 of 89 | −27 (−39 to −8) | −43 to −4 | 65 of 112 | −29 (−42 to −10) | 102 of 116 |
| Sol | 75 of 89 | −12 (−24 to −1) | −26 to +1 | 98 of 112 | −12 (−21 to −4) | 18 of 116 |
| Astra | 34 of 44 | +7 (−7 to +27) | −9 to +30 | 50 of 56 | −5 (−11 to +7) | 5 of 57 |
| Luna | 47 of 89 | −26 (−40 to −3) | −44 to 0 | 60 of 112 | −28 (−43 to −7) | 108 of 116 |

- **The other four, in the same words, deciding nothing.** *In time:* Sol is not shown to differ from a trained program; a trained program named more than Sonnet, Haiku and Luna, also when three are held together. *Before the end:* Opus and Astra are not shown to differ from it; it named more than Sol, Haiku and Luna, and than Sonnet by the interval of that comparison alone.
- **What it means.** The registered result stands: Opus and Astra named more in time than the registered program, and than the informed one. What does not stand is any wider reading of Opus's lead. A program that has trained on 244 companies of this simulator is not shown to be behind Opus.
- **What it does not mean.** Not that Opus is worse: the interval holds zero. Not that such training is a fair measure of a model: none of the six had seen another company of this simulator, or was handed the count that each problem moves. That Opus is not told apart from this program and Astra is does not say that Astra is better than Opus: Astra met half of the companies that Opus met, and that difference was not tested here.
- **What was checked:** the registered program said of every company, on every day, what is stored for it in both runs, and its comparisons came out as both `results.json` hold them; the informed program's rows equal `data/informed-sealed.json` in every field; all 12,501 files of the first run and 12,379 of the second had the same content and the same date after as before. The key's folder was not opened. Beforehand
  the command was tried on open rehearsals; two of those trials stopped, because the two runs chosen did not hold the same companies, and because the scorer keeps no such row for a repeat meeting. No sealed file was open then.
- The file, totals only: `data/trained-sealed.json`, SHA-256 `54887a6d2658b44632c94fdc2cbb84b3d57b520b318206877e25ce66c02a1d0d`. `python3 -m topaus_bench.learned sealed` made it. **No further program reads these companies.**

**30 December 2026, 04:21 UTC, a third run: Astra on the other companies, and two models without the task parameters. Written before any episode of it.** After both sealed readings: every result of the six models on these companies was known when this was written. The first two runs are not changed, and nothing is added to their folders. No episode of this run had started.

- **Two questions.**
  - *Run A, Astra on the other companies.* What does `astra-graded` do on the companies of the list that it has not met? Section 8 sent it to the first 120 of 240, to save the subscription. This run sends it to the last 120, so that six models have met the same 228 companies.
  - *Run B, without the task parameters.* The instructions tell every model three numbers about a change: it begins between day 120 and day 450, it makes what it strikes at least one and a half times worse, and it lasts about half a year. How much of what Opus and Astra do depends on being told them?
- **The companies.** Run A: the last 120 in the run's order, of which 115 are expected to qualify by the rule of section 5: 56 struck, 45 of them readable, and 59 quiet. Run B: the first 120, of which 113 qualify, the ones that both models have already met with the registered instructions: 56 struck, 44 of them readable, and 57 quiet.
  The counts follow from the two readings. All companies are drawn from the same key, by the engine and binary of section 8, and built again in new folders. Before any episode every family and every program's answer must equal the first run's by the fingerprints used for the second run; if one differs, the run stops.
- **The investigators.** Run A: `astra-graded`, as registered. Run B: `astra-no-parameters` and `opus-no-parameters`, which are `astra-graded` and `opus-graded` with the arm `no-parameters` (`arms.py`) and no other difference. Models `gpt-6.3-astra` and `claude-opus-5-6`, effort high, asked for graded chances, the same four tools, 600 actions a watch, and the same guards:
  150 million tokens, three hours for Codex, one hour for Claude Code.
- **The words of Run A** are the registered ones: `prompts/watch.md`, SHA-256 `b507750f97d262bc4d4b05657aa7a46af1ca8b3967ee9e44714f187ac64d3fe7`, and `prompts/graded.md`, `25493fcf8ccdc629c7929df30e08d984f1b1a2392879749181080a95976b7d1d`.
- **The words of Run B** are the same, but for one passage of `prompts/watch.md`. The registered passage:

```text
A change you are asked about is larger than these: from its first day, what it strikes becomes at least one and a half times
worse, and it stays so for about half a year. If there is one, there is only one, and it begins between day 120 and day 450.
```

  becomes:

```text
A change you are asked about is larger than these: from its first day, what it strikes becomes
worse. If there is one, there is only one.
```

  With it `prompts/watch.md` has the SHA-256 `c54f842b61c0bb0cdf72f25b37c8d06d332c1025102872344e1f316740fae2e0`. The three numbers stand nowhere else that a model can read: not in `prompts/graded.md`, the descriptions of the problems, those of the four tools, or those of the tables. The descriptions of the problems still say "from some day, for a while".
  Everything else is still told: that about half the companies never change, that no company has two changes, how common each problem is, the error of the market figure, and how alarms are judged.
- **The programs around the models.** Run A and Astra's half of Run B: Codex 0.180.0-alpha.5.1, the same kept copy as in the second run. Codex takes the system prompt of its model from its maker's catalogue, which can change without a new version. The second run did not record that prompt's digest, so it cannot be shown to be the same. Today it is
  `6bdbfa82ef1a3e743aa606afc378e9ed515a1021c05737761a3614faee9af919`; if it changes during this run, the run stops and says so. Opus: the first run used Claude Code 2.1.355, which is no longer on the machine. The version there now is 2.1.358. So the two sides of Opus's comparison may differ by the command line as well as by the words, and that is said wherever the comparison is printed.
  Whether a maker changed a model behind its unchanged name cannot be seen from here.
- **The code.** The path that sends the makers' models to companies is that of `c1e7018e0b64cf08437c02676a6cfe8fa79cb1c4`, which ran the second run, with three additions: an arm of words for the makers' models, a way to begin after the first N companies of the list, and a stop at 92% of the week instead of 95%. The commit that runs is written below before the first episode.
- **The measures** are those of section 5, by the alarms a model declares, as said. *Primary:* detected in time, the right problem named by the first alarm, after the start and no later than 30 days after the readable day, over the readable companies. *False alarms:* any alarm on a quiet company. *Secondary:* detected before the problem ends, over all struck companies.
  *Delay:* the days from the readable day to a right first alarm, over the readable companies, one without a right first alarm counting as later than any other; the middle one is given, and of an even number the mean of the two middle ones.
- **What is computed for Run A,** when it is whole:
  - The table of the six models on the 228 companies, with Astra's two halves joined, by the scorer as it is.
  - Astra's comparison with the registered program at Astra's own rate of false alarms, on both measures, by the scorer as it is, on 228 companies. Its rows beside the informed and the trained program are computed again by those programs' own rules, unchanged. These two are no new programs, and they are given beside the rows on 113 companies that were already read.
  - Astra's two halves against each other, the second less the first: detected in time, false alarms, and before the end. For each, the difference of the two shares with a 95% interval from 10,000 resamples of companies, drawn within each half. *If the interval holds zero,* the halves are not shown to differ, and the joined figure stands alone. *If it does not,* both halves are printed beside every joined figure, and it is said that they differ.
    The joined figure is printed in either case. Such an interval is no proof that the halves are equal.
- **What is computed for Run B,** when it is whole, for each model by itself, without the parameters less with them, on the same companies:
  - Detected in time: the difference of the shares, with a 95% interval from 10,000 resamples of companies, and McNemar's exact two-sided test on the companies that only one of the two watches detects in time.
  - False alarms: the same on the quiet companies. Before the end: the same on all struck companies.
  - The middle delay of both.
  - Holm's correction over the two models, separately for each of the three measures. "Differs" is said only where the corrected p-value is below 0.05.
- **What each outcome of Run B would mean.** *Fewer detected in time or more false alarms without the parameters:* part of that model's registered result rests on being told them, and the size of that part is the difference. *More detected or fewer false alarms:* being told them held the model back. *No difference shown:* the result is not shown to depend on them; the interval says how large a dependence remains possible, and it is not called equality.
  No outcome changes a registered result. **What it cannot show:** each company is met once on each side, so a difference holds the model's own variation from one watch to the next as well as the words. With 44 readable companies the test sees large effects only: if every company that differs goes the same way, seven are needed for a corrected p-value below 0.05 in the smaller of the two tests. The registered program and the informed one are not compared with Run B.
- **The order and what stops it.** Run A first, to its end; its first step is ten companies, the first ten that qualify, to measure time and price. Then Run B, both models side by side. At most four model processes at a time. On Codex nothing starts once 92% of the week is used. Opus starts nothing once 92% of Claude's week is used, unless that week ends in less than 12 hours. What runs goes on to its end, and a stopped run goes on by the same command when there is budget.
  A result never stops a run. Lost episodes follow the rule of section 8.
- **Nothing is read in part.** Progress is counted in episodes, minutes and tokens only. Run A is scored when Astra has met every qualifying company of the last 120, or has given one up by the rule for lost episodes. Run B is scored when both models have done the same on the first 120. A run that cannot be completed is scored on none of its companies, and that is said here. A company given up is left out of both sides of its pair and named in the count.
- **Exploratory.** These runs were added, and their analyses fixed, after the earlier results were known: Astra's first half is known, and so is every "with" side of Run B. Nothing of a "without" side, or of Astra on the other companies, is known.
- **The commit that runs them,** written on 30 December 2026, 05:10 UTC, before any episode: `8d9a6d2e5c32c492838a9c8aea36d11901916b6a`. Later commits may change text; the run refuses to start if `src/`, `prompts/`, `data/`, `releases/` or `config/` differ from it.
- **The companies were built with no model** on 30 December 2026, from 04:31 to 05:08 UTC, and compared with the first run by their fingerprints: 1,056 of 1,056 families are drawn the same, the same 53 could not be built, 7,458 of 7,458 answers of programs are equal, and so are 152 of the 153 fields of what was stored of the 1,003 built. The last is the name the engine draws for a
  family at each build. Of the last 120 companies 115 qualify, and of the first 120, 113.
- **Added on 30 December 2026, 05:16 UTC, a control for the command line of Opus,** before any episode of Opus in this run. Astra's first ten companies were under way, and none of its answers had been read.
  - *Why:* the two sides of Opus's comparison differ by the version of Claude Code, 2.1.355 and 2.1.358, as well as by the words.
  - *The question:* does Opus under 2.1.358, with the registered words, differ from Opus under 2.1.355 by more than its two earlier watches of the same companies differ from each other?
  - *What runs:* `opus-graded~3`, which is `opus-graded` with nothing changed but the version, on the first 24 companies in the run's order. All 24 qualify. In the first run Opus met them twice, as `opus-graded` and `opus-graded~2`. It runs at the start of Run B, before the companies without the parameters, under the same stop rules, and is met whole or not read.
  - *What is compared,* company by company and by the alarms declared: whether an alarm was ever raised, which problem the first alarm named, and, in a readable company, whether the problem was detected in time. Two watches disagree on a company if any of these differs. The number of companies on which they disagree is given for the first and second watch, the first and third, and the second and third, with the agreement on each of the three points.
  - *How it is read:* it is descriptive, and no test is made. If the third watch disagrees with the first, and also with the second, on at least three companies more than those two disagree with each other, Opus's comparison with and without the parameters is printed with the caution that the version may be part of the difference. Otherwise the difference of version is stated in one sentence.
    24 companies cannot show that the versions are the same. The third watch enters no table of results.
- **Added at the same time, how Astra's rows beside the other two programs are computed.** What the informed and the trained program say of these companies was saved when they read them once (entries of 26 December, 20:14 UTC, and 27 December, 17:44 UTC), on every quiet company and every changed one that a model met, so also on those that Astra meets now. No program reads a company again. Their levels and the lists that match a rate are the ones of those readings;
  for the trained program the list of 249 companies decides, and the older one stands beside it. Two things must hold, or nothing is written: the registered program's saved answers equal those stored with the companies, and Opus's rows, computed by the same command, come out as they were read. The code that scores is committed after the code that runs, and the run's code is not touched by it.
- **Added on 30 December 2026, 23:51 UTC, how Astra's companies without the parameters are finished,** before any of the 59 that are left. No answer of Run B has been read, by anyone or any program: Opus's 113 companies and its control of 24 are whole, and Astra stopped at 54 of 113.
  - *What happened:* on 30 December 2026 at 19:24 and 19:29 UTC the run's watch read another system prompt for `gpt-6.3-astra` in Codex's catalogue, with the SHA-256 `b4ebd8a627f1b0f835921e1f103aff91e58d16095183f77882dba6cac395c620` (15,852 characters), and Astra's side started nothing more, as written above. The same digest was read again at 19:47 UTC, and the processes set aside for Astra went to Opus.
    At about 23:50 UTC three readings within one minute gave the registered digest twice and the other one once. So the catalogue serves two texts in turn, and not one after the other. No copy of the registered text was kept, only its digest, so the two cannot be compared.
  - *What cannot be known:* the code reads the prompt at the start of each episode and sends it, and does not store its digest with the episode. The watch read the catalogue every five minutes and stopped only on two other readings in a row. So for no episode of Astra in this run, in Run A or in Run B, can it be shown which of the two texts it had. The sentence above, that the run stops if the prompt changes, held only from 19:29 UTC.
  - *What runs:* the 59 companies that are left, as `astra-no-parameters`, by the same code, programs, order and stop rules. The run accepts either of the two digests named here and stops on a third. Each reading of the watch, once a minute, is kept in `prompt-seen.log` with its time, so the share of each text during these hours is known, though not the text of any one episode.
  - *How it is read:* Astra's comparison with and without the parameters is computed on the 113 companies as written above, and printed with this caution in one sentence: Codex served two system prompts in turn during the third run, and which episode had which is not known. Beside it stand the same figures for the 54 companies met before 19:29 UTC and for the 59 met after this entry, without a test between them. The comparison of Opus does not pass through Codex and is not touched by this.
  - *A fault of the run's script, found now:* at the end of Run B it wrote that the run was whole though Astra's side had been handed over at 54, because one variable was used for two things. The mark was removed before anything was read, and the script was corrected. The scripts of the run live beside its results and are not part of the committed code.

- **Added on 31 December 2026, 04:36 UTC, a fault in the code that reads Run B, repaired before the comparison is read.** Run B is whole: 113 of 113 companies for each model without the parameters, none given up, and Opus's control of 24. Run A and Opus's control have been computed. The comparison with and without the parameters has not: the step stopped before reading anything, and no figure of it exists.
  - *The fault:* the code required each watch without the parameters to have met every company that the same model's registered watch met. Opus's registered watch met 228 companies and Run B is its first 113, as this entry of the third run says ("the first 120, of which 113 qualify, the ones that both models have already met with the registered instructions"). So the code refused Opus. The test written with it had only one model, whose two watches met the same list, and could not see this.
  - *The repair:* the list is the companies that every model of the pairs met with the registered words. Each watch without the parameters must have met, or given up, exactly that list, and is refused otherwise before anything is read. Nothing else in the computation changes. A test with two models, one of which met more with the registered words, fails on the old code and passes on the new.
  - *Astra's two parts:* the entry of 30 December, 23:51 UTC, promises the same figures for the companies Astra met before 19:29 UTC and for those met after it. The code had no way to compute them. It now takes a list of companies and gives the same figures on those alone, once the pairs are whole on the whole list. The two lists are made from the time each episode's file was last written, 54 before and 59 after; if the counts are other, nothing is computed. These figures are descriptive, as written: no test is made between the two parts, and the p-values printed with them decide nothing.
  - *The system prompts, as counted:* of the readings of Codex's system prompt kept in `prompt-seen.log` from 30 December, 23:52 UTC, to the end of the run, 226 gave the registered text and 50 the other. Which episode had which is still not known.
  - *Corrected on 31 December 2026, 04:37 UTC, before Astra's two parts are computed; the words above stay as they were pushed.* The comparison on the 113 companies has been computed. The two parts have not: cut at 19:29 UTC, the files give 51 and 62, so nothing was computed, as written. The reason is that three of the 54 episodes had started before the stop of 19:29 and ended between 19:37 and 19:39 UTC. The 54 are the companies met before the hand-over; the 59 are those met after the entry of 30 December, 23:51 UTC, the first of which ended on 31 December at 00:01 UTC. The cut is therefore that entry's time, 23:51 UTC. No episode's file was written between 19:39 and 00:01 UTC.

**1 January 2027, 06:08 UTC, the third run, as read.** Exploratory: decided after both earlier readings. It was read on 31 December 2026, from 04:28 to 04:38 UTC, once it was whole. Run A and Opus's control were read by the scorer at commit `0a3f02b3cb574f8334571762cde1fcf8d0dc37cb`, and Run B by `31f2c5899fe2095d5034633f39d1d76f8809e6fd`, after the repair of 31 December, 04:36 UTC. This entry only writes down what was read then; nothing is computed for it. The first two runs stand as they were read.

| What | Value |
| :-- | :-- |
| SHA-256 of the joined `results.json` | `a3b95933f0cc01449220d7bc1d424e9d233e8fcaa10d6edc8d37c56c77d76c7e` |
| SHA-256 of `six-models.txt` | `a0fc0d5b3b962f44d7b72b7cab7f6729a20ab53c4e4e7c52a2af18c641cdd05b` |
| SHA-256 of `astra-beside-the-baselines.json` | `19dd767f32f7a885236909028ef15b63585423d1b9a7435e6da257ca82598715` |
| SHA-256 of `astra-halves.json` | `008b3480087276a13ebc6ff7780addc5c15ec8a65db2592c58411cca031b031c` |
| SHA-256 of `opus-control.json` | `2c35164c4b8f374644111b41ead554569a09ca79ce6cfa488552a6d0b095d867` |
| SHA-256 of `without-parameters.json` | `e4e5bf26680c666d122c3e568f5f46255d316a3c4dd360aae45c6b5df83f1412` |
| SHA-256 of `astra-without-parameters-before.json` | `413c2214b25b71e1eaebda6049c80510378d3ed302d23d158bd0658cd91152c3` |
| SHA-256 of `astra-without-parameters-after.json` | `326b5f8eddd81a97f12229a37c79a22883d93bb7007fb76bc48c0f64d6045583` |

- **The episodes:** Astra met the 115 companies of the last 120, and each of the two models without the parameters the 113 of the first 120. None was given up. In the joined table Astra has 228 watches, all to the last day.
- **The six models on the same 228 companies:**

| Model | In time, of 89 | Before the end, of 112 | False alarms, of 116 |
| :-- | --: | --: | --: |
| Opus | 69 | 92 | 15 |
| Sonnet | 59 | 84 | 25 |
| Haiku | 25 | 32 | 98 |
| Sol | 64 | 84 | 15 |
| Astra | 70 | 93 | 8 |
| Luna | 24 | 29 | 101 |
| The registered program, at its frozen level | 48 | 83 | 9 |

- **Astra beside the three programs,** each at Astra's own rate of false alarms, in time, over the 89 readable companies. The other five models' rows are those of the entries of 25, 26 and 27 December.

| The program | Astra | The program | Its false alarms, of 116 | Difference, in points, with its 95% interval |
| :-- | --: | --: | --: | :-- |
| The registered program | 70 | 40 | 5 | +34 (+17 to +52) |
| The informed program | 70 | 46 | 9 | +27 (+11 to +48) |
| The trained program, set on the 249 companies, which decides | 70 | 67 | 11 | +3 (-8 to +24) |
| The trained program, set on the older list of 244 | 70 | 72 | 13 | -2 (-11 to +8) |

  Before the end, over the 112 struck ones: 93 against 75, +16 (+4 to +28); against 80, +12 (+1 to +25); against 94, -1 (-10 to +11); and on the older list against 98, -4 (-11 to +3).
- **The word beside the trained program** is now the same for Opus and for Astra: not shown to differ from it; the lead is over the untrained programs only. Opus's row is unchanged: 69 against 74, -6 (-13 to +7). Astra's row of 27 December, on its first 113 companies, 37 against 27 of 44, stands as it was read, and no lead is claimed from it. The trained program has its rates from the healthy versions of 244 development companies, and its levels from their healthy and affected versions.
- **Astra's two parts,** the first 113 companies and the other 115, the second less the first: in time 37 of 44 and 33 of 45, -11 points (-27 to +5); before the end 47 of 56 and 46 of 56, -2 (-16 to +13); false alarms 2 of 57 and 6 of 59, +7 (-2 to +15). Every interval holds zero, so the parts are not shown to differ, and the joined figure stands alone as the entry says. That is no proof that they are equal. The middle delay is 3.5 days and 3 days.
- **Without the task parameters,** on the same 113 companies, 44 of them readable:

| Model | In time, with | Without | Difference, in points | Corrected p | False alarms, of 57, with | Without | Before the end, of 56, with | Without | Middle delay, with | Without |
| :-- | --: | --: | :-- | --: | --: | --: | --: | --: | --: | --: |
| Opus | 36 | 35 | -2 (-11 to +7) | 1.00 | 8 | 7 | 45 | 43 | 8 | 8 |
| Astra | 37 | 33 | -9 (-18 to -2) | 0.25 | 2 | 4 | 47 | 45 | 3.5 | 8 |

  No corrected p-value is below 0.05 on any of the three measures, so neither model is shown to differ. Astra's interval in time leaves zero out and its test does not: four companies were in time only with the parameters, and none only without. The intervals say how large a dependence remains possible. It is not called equality.
- **The caution on Astra, in one sentence:** Codex served two system prompts in turn during the third run, and which episode had which is not known. It holds for the 115 companies of Run A and for the 113 without the parameters. The digest of the prompt of the second run, which met the first 113 with the registered words, was not recorded.
- **Astra's two parts of Run B,** descriptive: on the 54 companies met before the stop, 17 of 20 in time with the parameters and 14 without, and false alarms 1 and 2 of 27; on the 59 met after it, 20 and 19 of 24, and false alarms 1 and 2 of 30.
- **Opus's control for the version of Claude Code,** 24 companies: the first two watches disagree on 2, the first and the third on 3, the second and the third on 3. The rule asks for three more than the first two on both sides, so the caution is not printed. The two sides of Opus's comparison ran in versions 2.1.355 and 2.1.358, and 24 companies cannot show that these are the same.
- **The totals, for the site:** `site/third-run.json`, SHA-256 `13fc621b4cad1d5e64f92fd0b4261bcd243c07be94de510923210943aa457ba2`. It holds no company, no day and no answer.
