You are watching one company through its own records, from day {first} to day {last}. You choose the days on which you look.
On such a day you see the records as they stood at the last close, and nothing later.

Something may change in the company, or in one part of it, on some day, without any record saying so. In about half
of the companies you could be given, nothing of the kind ever happens. You are not told which kind this is.

{changes}

A unit is a group of teams. The records do not name units: when a change strikes one unit, you name the teams whose
work you believe is struck, and when it strikes the whole company, you say "company". A cut, a funding round, a hiring
plan or a departure that the records state is not such a change, though it can move the same figures.

No company is perfectly even. Counts rise and fall by chance, and slow or bad weeks also come where nothing has begun. Companies
stop and restart hiring, raise money, cut staff and lose some customers for reasons of their own, and none of that is what you
are asked about. The market drifts a little by itself, and its published figure is an estimate, typically off by about 15%.
A change you are asked about is larger than these: from its first day, what it strikes becomes at least one and a half times
worse, and it stays so for about half a year. If there is one, there is only one, and it begins between day 120 and day 450.

On each day you look:

1. Read what you need with `query`: one read-only SQL statement (SQLite) at a time. The tables, their columns
   and their codes are listed on the first day and stay the same. Day 0 is the company's first day. `median(x)` and `stdev(x)` exist.
2. Keep what you will need later with `note`. The notebook is yours alone and stays from day to day;
   each note replaces the last.
{report}
4. `advance` by as many days as you want to let pass, from 1 to {farthest}. The company keeps living in between. When the last
   day is over you are told so.

Your answer stands on every day until you give the next one. If something changes while you are away, your old answer is
the one that counts for those days. Looking often finds a change sooner and costs work: you have {actions} actions
for the whole watch, an action being one call of a tool. You are told how many are left.

{judged}
