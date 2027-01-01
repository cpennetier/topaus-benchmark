# Which files here are data

The code in this repository is under the Apache License 2.0 (`LICENSE`). These paths are not code but data about simulated companies:

| Path | What it holds |
| :-- | :-- |
| `site/replays/` | what a model or a program did in one company, with the company's series and the truth |
| `site/scores.json` | what each reader did, company by company |
| `site/roads.json` | one company on every road a decision could take, and what each cost |
| `data/same-engine.json` | twenty companies: what was planted, what happened, and the digests of their records |
| `data/practice-companies.json` | the names of the 44 practice companies |
| `data/confirmation-companies.json` | the names of the 44 companies of the confirmation |
| `kaggle/registered-prompts.json` | the names of the 44 practice tasks, and a fingerprint of the words each gives |
| `kaggle/baselines.json` | every reader's score on the practice companies, and one company with its days and three models' answers |

They are under the Creative Commons Attribution-NonCommercial 4.0 International licence (CC BY-NC 4.0),
https://creativecommons.org/licenses/by-nc/4.0/. Its full text is in `LICENSE-DATA`. So are the records, instructions and answers of the
practice companies that `kaggle/task_build.py` writes, what `make site` writes from these files into `data/` of the built site,
and the pages `kaggle/task_replay.py` makes of a run. The scorer
and the tools copied inside each practice company are code, and stay under Apache 2.0.

**What you may do.** Under that licence, for non-commercial purposes, anyone may run models on these companies, publish the results, and train or
tune a model or an agent on them.

**One permission more.** On top of what CC BY-NC 4.0 allows, and without taking anything away from it, I grant this: anyone, including a company,
and for a commercial purpose too, may run models and other programs on these companies to evaluate them, and may publish the results. Please name
the benchmark when you do.

**What needs my written permission.** Any other commercial use. For example: selling these companies, including them in a paid product, or
training a model on them for commercial purposes.

**The scored exam is elsewhere.** The benchmark's own test uses other companies, which stay closed. None of them is here, so training here does not
show a model any of them.

The programs that read, score and draw them are code, and stay under Apache 2.0. So do the files of totals, `site/first-run.json`,
`site/second-run.json`, `site/third-run.json`, `site/forecasts.json`, `data/informed-sealed.json`, `data/trained.json`, `data/trained-sealed.json` and `data/yardstick-days.json`: they hold counts, shares and ranges over many companies, and no company's record, day or answer. Anyone may reuse them.

The recordings include outputs of AI models, at present Anthropic's Claude models. Their use may also be subject to the terms of the model's maker.

Every company and every person in these records is invented.

Copyright 2026 Christophe Pennetier
