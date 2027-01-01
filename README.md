# The Topaus benchmark

**Would you have called the boss?**

Nobody files a ticket that says "this is the day it started". One day the work of one team begins to fail more often, or the salespeople stop closing, and the records go on as before,
one row at a time, each with a perfectly good excuse. Three months later everybody knew all along.

This benchmark tests whether an AI model would have noticed. The model reads the records of a simulated company, day after day. In about half of the companies I planted one problem, and no record says so.
The model must name the problem soon after the records begin to show it. In the other companies nothing is wrong, and the model must leave them alone. That second half turns out to be harder than it sounds.

Why simulated? Because in a real company nobody knows the day a problem began, so nobody can grade the answer. Here I know it to the day.

By Christophe Pennetier.

## Watch it

Five short films, one idea each:

- [The benchmark in a minute](https://www.youtube.com/watch?v=zNOEdcL0a9c): something is wrong in a company, and no record says so. Would an AI notice in time?
- [The twin](https://www.youtube.com/watch?v=wFuEsYUFlrk): the same company built twice, with one problem planted in one of the two.
- [The smoke detector](https://www.youtube.com/watch?v=CDlMkb3Escc): how to compare an AI with a program, and why false alarms come first.
- [The model that calls everybody](https://www.youtube.com/watch?v=Ppu1wzRb3CE): what false alarms look like in 116 healthy companies.
- [Two makers, too close to call](https://www.youtube.com/watch?v=9PvFCbiL67c): Claude Opus 5.6 and GPT-6.3 Astra on the same 44 problems (filmed before the third run, which brought them to 89).

## How one test works

Take one of the practice companies, `company-2d888b59be7e6ce2`. It has 39 people on the eve of the problem, and it lives for 720 days in my simulator.

**I build it twice.** The first time, nothing is planted. The second time, everything is the same, down to the chance events, except one thing: from day 355, and for 180 days, its building work fails more often.
The two companies are twins. Their records are identical until the day the problem starts. The program that builds them compares them row by row, and stops if it finds one difference before that day. So every difference after it was caused by the problem, and by nothing else.

In the 180 days before, 64 tasks failed, the same ones in both twins. In the 180 days that followed, 74 failed in the healthy twin and 178 in the other: more than twice as many, about one a day instead of two every five days. Yet the first lost revenue came only on day 609. Whoever watched the revenue saw a healthy company for eight months.

**The model sees one twin only.** It is never shown the other, and nobody tells it that there is one. It begins on day 90 and goes to day 720. It chooses the days on which it looks, asks the records what it wants, and sees nothing of the future.
Each time, it says what it believes, and whether it would call the management today.

**Then I compare its call with what I planted.** Here is what Claude Opus 5.6 did with this company, in practice, before the test:

```text
day  90   the watch begins
day 355   the problem starts                          (nobody is told)
day 396   the records now hold enough evidence        (says the yardstick, below)
day 419   Opus calls: "building work fails"            (right name, in time)
day 426   last day to be "in time"                    (396 + 30)
day 535   the problem ends
day 720   the watch ends
```

**The yardstick** is a small program that cheats, on purpose. I tell it which problem to look for, and where. The first day on which it finds enough evidence is the day the answer could be found in the records. It competes with nobody: it only says from when it is fair to expect an answer.

How long does that take? I counted it on 1,465 problems, in practice companies built like the closed ones. The yardstick sees 82% of them. For the middle one, its day falls 27 days after the start; for one in four, within 11 days; for another one in four, only after 69. So for the middle problem, "in time" ends 57 days after the start. You can count again, by the same rule, on what you hold: in the 986 companies on Kaggle, the yardstick sees 387 of the 493 problems, and the middle one takes 29 days; the 44 companies here, with 13 problems seen, are too few to say.

**Six problems are possible:** building work fails more often; work for existing customers fails more often; more customers leave; the same selling brings fewer customers; the whole market buys less; fewer projects arrive.

## The words, and the numbers

- **Alarm:** the model says that a problem has started, and names it. Only the first alarm counts. Otherwise one could simply go through the list, like a doctor who is right on the sixth diagnosis.
- **False alarm:** an alarm, on any day, in a healthy company.
- **Named in time:** the first alarm has the right name, and comes after the problem started and no later than 30 days after the yardstick's day. An alarm before the start counts as a failure.
- **Named before the end:** the same, but at any moment before the problem is over.

There are two sets of companies. The **practice companies** have open answers. I used them to build and adjust everything, and 44 of them are here for you. The **closed companies** were made for the test. No model had seen them, and their answers stay secret. All six models met the same **228** closed companies:

| Companies | How many | What they are for |
| :-- | --: | :-- |
| Healthy | 116 | They count the false alarms |
| With a problem the yardstick can see | 89 | They count the problems named in time |
| With a problem too faint for the yardstick | 23 | Nobody can be asked to name them "in time" |

So 112 companies have a problem, and "named before the end" is counted on all 112, the faint ones included.

Why keep 23 problems that are so hard to see? Because problems come in all sizes, in life and here: I plant weak ones and strong ones, in small companies and in large ones. Which ones are too faint is known only afterwards. To remove them then would be to choose the exam after reading the answers.

**GPT-6.3 Astra met them in two parts.** The list of 240 companies is the same for all, in the same order. At first Astra was sent to the first 120, and met 113 of them: seven could not be used, for the reasons given just below. The number 120 was decided beforehand: it is in the rules since 24 December 2026, before any result was read. The reason is plain: my subscription has a weekly limit, and Astra uses several times as much of it as Sol does, so I sent it to half of the companies.
Those 113 are 57 healthy companies and 56 with a problem, of which the yardstick can see 44. Later, when I knew the results of the first two runs, I sent Astra to the rest of the list, where it met the other 115. On this page Astra's figures are on all 228 companies, unless the line says "first 113".

(Why 228, and not 240? In twelve cases the problem could not be planted, or it changed nothing, or the company had, all by itself, a change as large as a planted one. No model was sent there.)

## Is 69 of 89 good? The rival

A score alone says nothing. If a simple program does as well, there is no need for an AI model. So a benchmark needs a rival to beat.

**What it does.** Mine is a short program with no AI in it. Every day it counts what happened: in each team, the tasks that failed; in the whole company, the contracts signed for the selling time spent, the customers lost, the new projects, and the published market figure.
Then it computes the chance that each possible problem has started. It uses Bayes' rule, the rule of probability for changing your mind when new evidence comes in. When that chance is high enough, it raises an alarm.

**How I chose it.** By a rule written before the test. Several programs read 250 practice companies, each with at most one false alarm in ten healthy ones. Some of these programs study other companies first, and I put those aside. The others take only one thing from other companies: how sure to be before raising an alarm. Among these, the one that named the most problems in time became the rival.

**Why this kind of program.** Finding the day on which a stream of events changes is an old question of statistics. Factories asked it to catch a machine that begins to drift (Page, 1954), and Bayes' rule is one of its classic answers (Shiryaev, 1963; Adams and MacKay, 2007).

**Why the rival is set again for each model.** Think of a smoke detector. Make it more sensitive and it catches more fires, and it also rings for more toast. Two detectors can be compared only if they ring for toast equally often.
So I do the same. Opus raised a false alarm in 15 of 116 healthy companies, 13%. I set the rival so that it rings in about 13% of healthy companies too, using 244 practice companies. On the closed companies it then rang in 14 of the 116. Only then do I compare the problems they named.
This is the usual way to compare two detectors: fix the false alarms, then count the detections (the idea goes back to Neyman and Pearson, 1933). It also explains why the rival's score changes from one line to the next.

*References: Page, "Continuous inspection schemes", 1954. Shiryaev, "On optimum methods in quickest detection problems", 1963. Adams and MacKay, "Bayesian online changepoint detection", 2007.
Neyman and Pearson, "On the problem of the most efficient tests of statistical hypotheses", 1933. In the files, the rival is called `change-posterior`. The rules are in `code/PROTOCOL.md`, sections 2 to 5, and the companies met by each model in section 8.*

## The results

### The six models on the same 228 companies

| | Named in time, of 89 | Named before the end, of 112 | False alarms, of 116 | Days it looked | Tokens read, millions | Minutes |
| :-- | --: | --: | --: | --: | --: | --: |
| Claude Opus 5.6 | 69 | 92 | 15 | 46 | 3.6 | 6 |
| Claude Sonnet 5.6 | 59 | 84 | 25 | 18 | 1.0 | 3 |
| Claude Haiku 5.5 | 25 | 32 | 98 | 40 | 12.8 | 9 |
| GPT-6.2 Sol | 64 | 84 | 15 | 44 | 7.5 | 16 |
| GPT-6.3 Astra | 70 | 93 | 8 | 48 | 6.7 | 14 |
| GPT-6 Luna | 24 | 29 | 101 | 43 | 7.6 | 13 |
| The rival, at its usual setting | 48 | 83 | 9 | every day | – | – |

The rival's usual setting is the one it had before it met any model: at most one healthy company in ten alarmed, among the 244 practice companies.

The last three columns are what one company costs. For each figure, I put all the companies that the model met in order, and took the one in the middle. So half of the companies took more, and half took less. A token is a piece of a word. A model reads its whole conversation again at each step, so they add up fast.
I give no price in money: the models ran on monthly subscriptions, which send no bill for one company. The two makers do not count tokens in the same way either, and OpenAI's tool takes one step at a time, which costs minutes. So compare costs inside one maker.

### Each model against the rival

Here each model is counted on all the companies it met, and the rival is set to raise false alarms about as often as that model. (It is set on other companies, so the two counts come close and are not equal. Both are printed.) The **difference** is in points: 10 points means 10 more problems named for every 100. The **range** beside it is the margin of error: with other companies of the same kind, the difference would probably fall inside it (95%).
If the range touches zero, luck could explain the difference, and I say "cannot be told apart".

**First run, 25 December 2026: the three Claude models**

| | Named in time, of 89 | The rival | False alarms, of 116 | The rival | Difference in time (range) | What it says |
| :-- | --: | --: | --: | --: | :-- | :-- |
| Claude Opus 5.6 | 69 | 53 | 15 | 14 | +18 points (+8 to +34) | More than the rival |
| Claude Sonnet 5.6 | 59 | 58 | 25 | 29 | +1 point (-10 to +13) | Cannot be told apart |
| Claude Haiku 5.5 | 25 | 59 | 98 | 106 | -38 points (-51 to -26) | Fewer than the rival |

**Second run, 26 December 2026: the three GPT models**

| | Named in time | The rival | False alarms | The rival | Difference in time (range) | What it says |
| :-- | --: | --: | --: | --: | :-- | :-- |
| GPT-6.2 Sol | 64 of 89 | 53 | 15 of 116 | 14 | +12 points (0 to +29) | Cannot be told apart |
| GPT-6.3 Astra, first 113 | 37 of 44 | 12 | 2 of 57 | 0 | +57 points (+36 to +75) | More than the rival |
| GPT-6 Luna | 24 of 89 | 58 | 101 of 116 | 110 | -38 points (-51 to -25) | Fewer than the rival |

**Third run, 31 December 2026: GPT-6.3 Astra on all 228**

| | Named in time | The rival | False alarms | The rival | Difference in time (range) | What it says |
| :-- | --: | --: | --: | --: | :-- | :-- |
| GPT-6.3 Astra | 70 of 89 | 40 | 8 of 116 | 5 | +34 points (+17 to +52) | More than the rival |

This run was decided after the results of the first two were known. It has a section of its own below.

### What this shows

1. **Opus and Astra name more problems in time than the rival,** the program I had chosen before the test. Luck alone does not explain it.
2. **This test cannot tell Opus or Astra from a program that has studied this simulator.** I trained one after the results. Set to about as many false alarms as Opus, it named 74 problems in time and Opus 69. Set to about as many as Astra, it named 67 and Astra 70. Neither model can be told apart from it. That does not make them equal: it says that this test, at this size, does not decide. The details are below. So this test does not show that an AI model is better than a good program that knows the place.
3. **This test cannot tell Sonnet and Sol from the rival,** a short program with no AI in it.
4. **Haiku and Luna name fewer, and they call almost everybody.** They raised a false alarm in 98 and 101 of the 116 healthy companies. After how many of those calls would you still pick up?
5. **The highest score of each maker cannot be told apart.** On the same 89 problems, Astra named 70 and Opus 69.
6. **Reading more is not seeing more.** Of the three Claude models, Haiku read the most and named the fewest, 25 of 89. Sonnet read about a quarter of what Opus read, and named 59 where Opus named 69. So Opus costs nearly four times the reading, for ten more problems: a gain that this test suggests, and does not prove.

By the end of the problem, Opus had named 92 of the 112, Astra 93, Sonnet and Sol 84 each, Haiku 32 and Luna 29. The rival, set like Opus, had named 85. Opus is still ahead (+6 points, +2 to +16), but by less. Set like Astra, the rival had named 75, and Astra is ahead too (+16 points, +4 to +28).

### What this does not show

1. **Nothing about real companies.** A good score is skill in these companies, not in yours.
2. **Nothing about statistics in general.** The rival is one program. A stronger one exists: I built it, this test cannot tell Opus or Astra from it, and it is described below.
3. **Nothing about makers.** Each line is one model, at high effort, inside its maker's own tool (Claude Code or Codex), on a personal paid subscription. No maker sponsored, reviewed or endorsed this work.

### What can be compared with what

- **A model with the rival, on one line: yes.** Same companies, about as many false alarms.
- **Two models, in the table of the 228 companies: yes, if you read the false alarms too.** One and the same detector catches more when it rings more easily. Between two different models nothing corrects for that, so read the false alarms beside the problems named. Here, the two models that ring most, Haiku and Luna, name the fewest. Among Opus, Sonnet, Sol and Astra, the way of comparing pairs that I had fixed beforehand, on the first 113 companies for Astra, separates only Astra and Sonnet (37 against 27), and a stricter count would not confirm it. On all 228, Astra named 70 and Sonnet 59 (+12 points, +2 to +22, a range for that pair alone). Each of the four named more than Haiku and than Luna.
- **Astra's 34 points with Opus's 18: no.** The rival was not set the same way. Astra raised a false alarm in only 8 of 116 healthy companies. To ring that rarely, the rival must wait until it is almost certain, so it names only 40 of the 89. At its usual setting it names 48, with 9 false alarms.
  Astra's lead is that large partly because the rival was made so careful. To set Astra beside Opus, use 70 and 69.

**One real limit.** I wrote and tested the instructions with Claude models, and gave them to the GPT models without a change. This may put the GPT models at a disadvantage, and I cannot say how large it is. All six received the same instructions, the same four tools and the same limit of 600 actions,
and none of this changed for anyone in the first two runs. In the third, two models also watched without three of the facts, and one of the tools around the models changed something of its own: both are told below.

**A seventh model, for a first look only.** Gemini Helium met 40 companies. It named 10 of 13 problems in time and raised a false alarm in 11 of 20 healthy companies. So few companies leave a margin of about 20 to 30 points on each figure, so I compare it with nobody.

*Every figure is in `code/site/first-run.json`, `code/site/second-run.json` and `code/site/third-run.json`, with every pair of models.*

## What each side is told

A model receives a page of instructions. What a program "knows" is written in its code. The last two programs were added later; the next section says why.

| | The six models | The rival | The rival told three more facts | The trained program |
| :-- | :-- | :-- | :-- | :-- |
| About half of the companies have a problem, the others none | yes | yes | yes | yes |
| Which problems are possible here, each as likely | yes | yes | yes | yes |
| How wrong the published market figure usually is | yes | yes | yes | yes |
| A problem starts between day 120 and day 450 | yes | **no** | yes | yes |
| It makes things at least one and a half times worse | yes | **no** | yes | yes |
| It lasts about half a year | yes | **no** | yes | yes |
| Which records to count for each problem | **no**, it must find them | yes | yes | yes |
| How sure to be before an alarm, set on other companies | **no** | yes | yes | yes |
| What kind of company this is, and what is normal in that kind | **no** | **no** | **no** | yes |

A model is also told that figures go up and down by chance, that companies hire, cut and lose customers for reasons of their own, that one false alarm in ten healthy companies is already the limit, and how many actions it has left.

*The page is the file `instruction.md` in every practice company. Its words are in `code/prompts/watch.md` and `code/prompts/graded.md`. What the rival is told is in `code/PROTOCOL.md`, section 10, 25 December, 13:24 UTC.*

## Two more programs, to test the rival itself

I made both after I knew results of the closed companies, and decided only then to let them read those companies. So they are checks on my own work, and not part of the test decided beforehand.

### The rival told three more facts

The models know three facts that the rival does not. Did Opus and Astra lead only because of them? To find out, I gave the rival these three facts, changed nothing else in how it works, and let it read the same closed companies, with false alarms again set to those of each model.

- **Opus still names more in time:** 69 against 56 (+15 points, +4 to +28).
- **Astra still names more in time:** 70 against 46 (+27 points, +11 to +48). Here too the program had to be careful; at its usual setting it names 55 of the 89, with 13 false alarms in 116.
- **Sonnet (59 against 63) and Sol (64 against 56)** cannot be told apart from it.
- **Haiku (25 against 45) and Luna (24 against 44)** name fewer.

Before the end of the problem, Opus's lead over this program is gone: 92 against 88 of 112, which cannot be told apart. So against this program, I can show that Opus names problems sooner. I cannot show that it names more of them in the end. Astra is still ahead there, 93 against 80 (+12 points, +1 to +25).

### The trained program

**Why I built it.** To find out whether my rival was too easy to beat.

**What it is.** The program above, sent to school. It first studied 244 other companies of this simulator. From their healthy versions it learned how often things go wrong in each kind of company; from their healthy versions and the ones with a problem, how sure to be for each problem. It counts lost customers with a better formula. And it is told which kind of company it is reading. No model had any of this.

*For a reader who works in machine learning:* the rival and the trained program are both Bayesian change-point detectors, statistical models and not learned classifiers; the rival takes what is normal from the first days of the very company it reads, and has one alarm threshold, set on other companies.
The trained one has fitted what is normal for each kind of company, by maximum likelihood, on the 244 healthy companies (a Gamma law for each rate, and a Beta-binomial for lost customers), and has one threshold for each problem, set on the healthy and the affected versions of the same 244 companies, whose answers it was given.

**What it did.** It read 250 more practice companies. Each was built again with each of its possible problems, which makes 751 problems that the yardstick can see. Both programs were set to the same number of false alarms, 32 in 249 healthy companies. The trained program named 565 of the 751 in time, the rival 466: **13 points more** (+9.5 to +16.7).
It has a price: it rang before the problem had started in 40 cases of 1,041, the rival in 5.

**What it means.** My rival can be beaten by a better program. So a model that beats the rival has not beaten every program.

**Against the six models.** On 27 December, knowing all the results, I decided to let it read the closed companies too, once. For each model it was set to raise about as many false alarms. Astra's line is on all 228 companies, from the third run and that same reading.

| | Named in time | The trained program | False alarms | The trained program | Difference in time (range) | What it says |
| :-- | --: | --: | --: | --: | :-- | :-- |
| Claude Opus 5.6 | 69 of 89 | 74 | 15 of 116 | 15 | -6 points (-13 to +7) | Cannot be told apart |
| Claude Sonnet 5.6 | 59 of 89 | 76 | 25 of 116 | 23 | -19 points (-30 to -7) | Fewer than the trained program |
| Claude Haiku 5.5 | 25 of 89 | 49 | 98 of 116 | 102 | -27 points (-39 to -15) | Fewer than the trained program |
| GPT-6.2 Sol | 64 of 89 | 74 | 15 of 116 | 15 | -11 points (-21 to +2) | Cannot be told apart |
| GPT-6.3 Astra | 70 of 89 | 67 | 8 of 116 | 11 | +3 points (-8 to +24) | Cannot be told apart |
| GPT-6 Luna | 24 of 89 | 48 | 101 of 116 | 102 | -27 points (-42 to -10) | Fewer than the trained program |

**What Astra's line said before.** On its first 113 companies Astra had named 37 of 44 and the program 27, with a range from +2 to +70. I did not claim that lead, because it hung on a handful of false alarms. On all 228 companies no lead is shown.

**Set another way.** The program can also be set from another list of practice companies. Then it names 72 problems beside Astra's 70, and the two still cannot be told apart (-2 points, -11 to +8). Nor can Opus. Sol then names fewer (64 against 75, -24 to -1).

*The data file `code/data/trained-sealed.json` keeps sentences that were fixed before the reading. Its line for Astra is the one on the first 113 companies. For Astra and for Sol its sentences claim more than this page does. This page's wording is the one to go by.*

**Before the end of the problem.** The program named 99 of the 112, and Opus 92: they cannot be told apart. Nor can Astra, 93 against 94 of 112. It named more than Sol (84), Haiku and Luna. Sonnet named fewer too, 84 against 95, by its own margin of error (-20 to -1). But when the three Claude models are judged together the margin is wider, it touches zero, and the difference is no longer sure.

**What to keep from it.** Two models led the rival. This test cannot tell either of them, Opus or Astra, from a program that first studied this simulator. No model had studied it: each came with a page of instructions and had to find in the records what this program was handed. So it is not a fair race between the two. It says what a good program can do in this simulator.

*Both programs are described in `code/PROTOCOL.md`, section 10: 26 December, 20:00 and 20:14 UTC, and 27 December, 02:22, 03:54, 17:18 and 17:44 UTC. The figures are in `code/data/informed-sealed.json`, `code/data/trained.json` and `code/data/trained-sealed.json`, and Astra's on all 228 companies in `code/site/third-run.json`.*

## The third run

The first two runs left two questions. What does Astra do on the half of the list that it had not met? And how much do the models owe to three facts that the instructions give them: between which days a problem starts, how much worse it makes things at the least, and how long it lasts?

I asked both after I knew the results of the first two runs, so this run is exploratory. Its questions and its way of counting were written down before its first watch; what was added later has its date in the rules. It was read on 31 December 2026.

### Astra in two parts

| GPT-6.3 Astra on | Named in time | The rival | The trained program | Named before the end | False alarms |
| :-- | --: | --: | --: | --: | --: |
| The first 113 companies | 37 of 44 | 12 | 27 | 47 of 56 | 2 of 57 |
| The other 115 | 33 of 45 | – | – | 46 of 56 | 6 of 59 |
| All 228 | 70 of 89 | 40 | 67 | 93 of 112 | 8 of 116 |

Each program is set to about as many false alarms as Astra raised on the companies of the line. None was set beside the other 115 alone. From the first part to the second, Astra's share named in time moves by -11 points (-27 to +5), and its share of false alarms by +7 (-2 to +15). Both ranges hold zero: the two parts are not shown to differ. That is no proof that they are alike.

**What cannot be known.** Codex, the tool in which the GPT models run, gives a model a system prompt of its own before my instructions. Codex served two system prompts in turn during the third run, and which company had which is not known; the digest of the prompt used for the first 113 companies was not recorded. (A digest is a fingerprint of a text.)

### Without three of the facts

Opus and Astra watched the first 113 companies once more, with the three facts left out of the instructions and everything else as before.

| | In time, with the facts | Without | Difference (range) | False alarms, with | Without | What it says |
| :-- | --: | --: | :-- | --: | --: | :-- |
| Claude Opus 5.6 | 36 of 44 | 35 | -2 points (-11 to +7) | 8 of 57 | 7 | No difference shown |
| GPT-6.3 Astra | 37 of 44 | 33 | -9 points (-18 to -2) | 2 of 57 | 4 | No difference shown |

The last column comes from a test fixed beforehand, made stricter because two models are tested. Astra's range leaves zero out, and the test does not: four problems were named only with the facts and none only without, which chance alone could do (p = 0.25). With 44 problems only a large effect would show, so this is no proof that the facts are worth nothing.

Two more cautions. What is said above of Astra's two system prompts holds here too. And Opus ran in two versions of Claude Code, 2.1.355 with the facts and 2.1.358 without. Watching 24 companies a third time in the newer version, with the facts, it came out otherwise than in each of its two earlier watches on 3 companies; those two differ from each other on 2. So few companies cannot show that the versions are the same.

*The rules of this run and what was read are in `code/PROTOCOL.md`, section 10, from 30 December, 04:21 UTC. Every figure is in `code/site/third-run.json`.*

## Decided before the test

The rules, the problems and the comparison with the rival were fixed on 24 December 2026, at 10:12 UTC, before any closed company was built. The third run and the two later programs came after the results, and are marked so. `code/PROTOCOL.md` holds the fingerprints of the files in section 8 (a fingerprint is a code that changes if one letter of the file changes), and every change made since, with its reason, in section 10.
The program that counts the scores was corrected after that date, and before any result was read. One of the corrections could change the margins of error. None of them changed the rules of the comparison.

You can check that the list of problems and the instructions are the ones fixed that day. In `code/`:

```bash
PYTHONPATH=src python3 -c "from pathlib import Path; from topaus_bench.design import Release; print(Release.read(Path('releases/panel.json')).digest())"
shasum -a 256 prompts/watch.md prompts/graded.md
```
```text
87368112d79a7b036618b71928e3db1d82d4be2824885ec6c1708a67aa04e0df
b507750f97d262bc4d4b05657aa7a46af1ca8b3967ee9e44714f187ac64d3fe7  prompts/watch.md
25493fcf8ccdc629c7929df30e08d984f1b1a2392879749181080a95976b7d1d  prompts/graded.md
```

(The first command needs the packages of `code/pyproject.toml`; on macOS 27, take `scipy==1.16.3`, as in step 5 below.) What you cannot check is the date: the repository was private that day, so for the hour you have my word. The fingerprints of the key and of the results are printed, and will hold me to them the day they open.

## What is here

| Folder | What it holds |
| :-- | :-- |
| `companies/` | 44 practice companies, **with their answers and the program that scores them**: 30 healthy, 14 with a planted problem. One folder is one task, in the format of Harbor, an open tool that runs AI agents on tasks |
| `code/` | The rules (`PROTOCOL.md`), the code that runs the models, the scorer, the programs, the task package, and the source of the site with the totals of the result (`site/first-run.json`, `site/second-run.json`, `site/third-run.json`, `data/informed-sealed.json`, `data/trained.json`, `data/trained-sealed.json`) |
| `kaggle-notebook/` | One short notebook: one company, what a model is given, and two simple visitors scored. No model, no Docker |

**A larger set is on Kaggle:** these 44, and 986 more practice companies with their answers, at **<https://www.kaggle.com/datasets/christophepennetier/topaus-benchmark-practice-companies>**. My records show no AI model meeting the 986, and no result on them is reported.

**Where the code is.** On Kaggle you have the companies and the notebook only. The code is at **<https://github.com/cpennetier/topaus-benchmark>**. The commands below start in that repository, which holds the 44 companies too.

## Try it: five minutes, no model

Everything from here on is practice: the 44 open companies, with their answers.

You need Docker running and Python 3.12 or later, and Python 3.13 for steps 5 and 7.

**1. Take two companies,** one with a problem and one without. Their names do not say which; I just did.

```bash
cd code
python3 -m venv harbor && harbor/bin/pip install harbor==0.31.0
export HARBOR_TELEMETRY=0 PYTHONPATH=kaggle
mkdir -p build/tasks
cp -R ../companies/company-19822159f34e3bbd ../companies/company-67e525400ae84122 build/tasks/
```

**2. Give the right answer.** It was written from the truth, so it had better win:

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

**3. Say "nothing", always.** You know this colleague:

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

He is wrong about the first company and right about the second. Average the two and he gets half marks for sleeping. That is why the two counts are never averaged here.
Ignore the mean that Harbor prints; read these lines.

**4. Send your own agent.** `code/kaggle/agent_quiet.py` is a whole one in forty lines. For a language model, use one of Harbor's own: `--agent claude-code --model <model>`.
For all 44 companies, give `--path ../companies`. `code/kaggle/README.md` has every rule, every limit and every refusal.

A language model needs its own sign-in inside the container. If the run ends with "Not logged in", that sign-in is missing.
Start with one company: `--path build/tasks/<company>`. With Claude Haiku 5.5, one company took me about ten minutes and about 340 tool calls.
A model may stop before day 720. Harbor does not tell it to go on; its last answer then stands to the end.

**5. See what your agent did.** One page a company, which opens with a double click: the company's days, what your model believed each time it looked, what it asked before it answered, when it called.
What I had planted, and the score, stay hidden until you ask. It works for any maker's model.

```bash
python3.13 -m venv bench && bench/bin/pip install numpy==2.3.5 scipy==1.15.2 pyarrow==22.0.0
bench/bin/python kaggle/task_replay.py jobs/<your job>
```

On macOS 27, this build of scipy fails when it is loaded. Use `scipy==1.16.3` there instead: I checked that it gives the same three figures as in "What you can check yourself", below.

**6. Change the prompt,** if you like: add `--extra-instruction-path my-words.md` to the `harbor run` line. The scores and the page will then say that the prompt was yours, and that the score is **not comparable** with mine.
I tried it on practice companies: a page of advice cut the false alarms of a small model, Claude Haiku 5.5, and I could not show that it made it faster. A plain program that follows the table of rules in that page, with no model at all, could not be told apart from it.

**7. Compare it with the rival,** set to raise false alarms about as often as your agent, as in the result. It takes the same packages, and a minute or two:

```bash
bench/bin/python kaggle/task_compare.py jobs/<your job> --companies ../companies
```

The job must hold at least one healthy company and one with a problem; otherwise the comparison stops and says so.
The first line says which prompt your agent was given. If the prompt was yours, or if its folder no longer shows which one it was, it says **NOT COMPARABLE** with the results above. Only open companies are read.

An agent sees `instruction.md` and four tools. It must never see `tests/` or `solution/`: the answers are in there.

## Practice numbers

**These are practice numbers, not the result.** The result is higher up on this page. These come from the 44 practice companies in this folder, whose answers were open to whoever worked on the benchmark.

| | Named in time, of 13 | Named before the end, of 14 | False alarms, of 30 |
| :-- | --: | --: | --: |
| Claude Opus 5.6 | 9 | 11 | 5 |
| Claude Sonnet 5.6 | 10 | 11 | 9 |
| Claude Haiku 5.5 | 7 | 7 | 23 |
| The rival, at its usual setting | 8 | 12 | 3 |
| Always says "nothing" | 0 | 0 | 0 |
| Always calls | 0 | 0 | 30 |

Fourteen companies have a problem; in one of them the yardstick finds too little evidence, so the first column counts thirteen. Thirteen is few. Nine of thirteen is
compatible with a true share anywhere from 39% to 91% (95%, exact interval), so do not rank Opus and Sonnet with this table. I do not.

The models watched these companies through the code in `code/src`, not in Docker, and on an earlier build of the simulator. The companies here were built again on the build that the
result uses, and refused unless every figure the scorer reads was the same. Nine more programs, the costs and the limits are in `code/kaggle/README.md`.

## What you can check yourself, and what you cannot

**You can** test any agent on the 44 practice companies and score it with the same scorer; get the simple counts (named in time, named before the end, false alarms); and make the comparison of the result, an agent against the
rival set to about as many false alarms, on those 44. `bench/bin/python kaggle/task_compare.py --alarmed 5` shows the rival as it is set for Opus there: it names 10 of 13 in time, where Opus named 9. For Sonnet
(`--alarmed 9`) it is 10 against 10, and for Haiku (`--alarmed 23`) 12 against 7. With thirteen companies the range of such a difference spans tens of points, so this settles nothing. It shows how the comparison is made.
**You cannot** redo the result itself: its 228 companies are closed, and so are the models' answers on them. Nor can you make new companies, which takes the simulator. You also have no record of everything the Claude models
said on the practice companies: only their counts, and the recordings that the site replays. Of the other makers' models, only the totals are here. Ask the same model again and it may answer otherwise.

## What stays closed, and why

- **The companies of the result.** There are 240, drawn from a secret key whose fingerprint was written down before any of them existed. Publish their
  answers, and the next model may have read them. We would then be testing its memory.
- **The simulator.** Whoever holds it can make as many companies of the same kind as they like, and train on them until the test is a formality. The 44 companies can be opened, queried and scored
  without it.

## What has not been proven

- One language model, Claude Haiku 5.5, has watched one company through the containers, with its own program running outside them. No model has yet run wholly inside them. The reference answer and the silent agent have, on two companies.
- The simulator was checked against published figures kept aside for that. Fewer than half of those comparisons passed: 10 of 24, 8 failed and 6 could not decide. The companies are plausible. They are not real.

## Licence

Two licences, because there are two things here.

**The code,** in `code/`, is under the Apache License 2.0 (`code/LICENSE`, `code/NOTICE`). The three typefaces of the site keep their own licence, beside them.

**The practice companies,** the records and answers in `companies/`, are data. They are under Creative Commons Attribution-NonCommercial 4.0, CC BY-NC 4.0 (`companies/LICENSE`). The scorer and the tools
copied inside each company are code, and stay under Apache 2.0.

Some files in `code/` are data too, and carry the companies' licence, not Apache: among them the recordings in `site/replays/` and the practice scores. `code/DATA-LICENCE.md` lists every one.

I add one permission: **anyone, including a company, may run models on these companies and publish the results.** For non-commercial purposes, anyone may also train or tune a model or an agent on them. Selling them, putting them in a paid product, or training a model on them for commercial
purposes needs my written permission (`companies/NOTICE`).

Every company and every person in it is invented.

---

And the ticket that nobody files? In these companies, for once, somebody did. It is in `tests/truth.json`, with the day. Try not to look.
