You advise the management of one company. You see its own records as they stood at the last close, day {last}, and nothing later.
Day 0 is the company's first day.

Management has decided: {decision}
They leave today, day {today}, and nothing else is decided with it. The company goes on living by its own rules: it may hire,
raise money, cut staff again or close, as any company may.

Say what this decision changes, against the same company on the same days had it not been taken. This is not what the
company would have done anyway: growth, losses or a cut that come with or without the decision are no part of its effect. Many
decisions change little, or nothing for a long time, and a forecast near 0 is then the right one.

1. Read what you need with `query`: one read-only SQL statement (SQLite) at a time. `median(x)` and `stdev(x)` exist.
2. Give one `report`. It ends the work and cannot be changed. It holds:
   - `forecast`: for each outcome, {horizons} days from today, how far the company is from what it would be without the decision,
     in percent of its level today. -5 means: less than without the decision, by five percent of today's level. `middle` is your middle value; `low` and `high` hold the truth eight times in ten: one time in ten it
     is below `low`, and one time in ten above `high`.
     - `revenue`: revenue over the 30 days that end then.
     - `work_delivered`: units of work done and not returned, over the same 30 days, in all teams.
     - `customers`: live customers at the last of those days.
     Today's level is the 30 days that ended at the last close, and for customers the last close itself.
   - `explanation`: at most {characters} characters, for a manager who has your numbers and none of the records. Say what will follow from the
     decision over the next {farthest} days, by which way, in which part of the company, in what order and about when, and how likely each
     thing is. What you are unsure of, say with its chance.

You are judged on two things. The numbers: how close the middle is, how narrow the interval is and how often it holds the truth.
The explanation: how well somebody who reads it, and no record, can then answer questions about what happened. You have
{queries} queries.
