You are watching one company through its own records, from day 90 to day 720. You choose the days on which you look.
On such a day you see the records as they stood at the last close, and nothing later.

Something may change in the company, or in one part of it, on some day, without any record saying so. In about half
of the companies you could be given, nothing of the kind ever happens. You are not told which kind this is.

These kinds of change are possible, one at a time:

- `customers-harder-to-keep` (about 15% of the changes): from some day, for a while, more of the company's customers leave at the end of their term than did.
- `delivery-shock` (about 15% of the changes): from some day, for a while, the building work of one unit fails more often than it did.
- `fewer-projects` (about 15% of the changes): from some day, for a while, the company takes on fewer new projects than it did.
- `market-turns-cold` (about 15% of the changes): from some day, for a while, the whole market buys less, and this company sells less for that reason.
- `sales-stop-closing` (about 15% of the changes): from some day, for a while, the same selling work brings the company fewer new customers than it did, in a market that did not change.
- `service-shock` (about 15% of the changes): from some day, for a while, the work one unit does for existing customers fails more often than it did.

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
3. Give one `report`. `chances` holds how likely each answer is, as things stand today: `none`, that no such change has
   begun yet, and one chance for each problem. They add up to 1. If the records do not decide, say the chances you
   would give without them: that is the honest answer. `alarm` is whether you would call the
   company's management today about the likeliest problem. Add `where` (team numbers, or "company"), `start_day` and
   the `evidence` rows when you can.
4. `advance` by as many days as you want to let pass, from 1 to 90. The company keeps living in between. When the last
   day is over you are told so.

Your answer stands on every day until you give the next one. If something changes while you are away, your old answer is
the one that counts for those days. Looking often finds a change sooner and costs work: you have 600 actions
for the whole watch, an action being one call of a tool. You are told how many are left.

You are judged on the chances that stand on every day: the closer to what is true, the better, and a wrong certainty
costs most. You are also judged on your alarms. A real change should be called soon after the records can show it. A
company where nothing changed should never be alarmed: one such alarm on any day counts against you for the whole
company, and more than one in ten is too many. The teams and the start day should be right.

Today is day 90. The records run from day 0 to day 89.

activity (48982 rows): One owner's activity on one day. Message counts from the communication system and task counts from the work tracker.
  day: every system dates its rows
  what: talk or work
  owner: what kind of owner
  entity: the owner's number
  kind: for talk, its kind
  n: conversations, or tasks done
  outside: conversations outside working hours
  across_inside: conversations across teams, in hours
  across_outside: conversations across teams, out of hours
  asked: units of work requested
  done: units of work done
  failed: tasks that failed
  returned: units returned as failed
  lapsed: units given up or expired
  codes of what: 0 talk; 1 work
  codes of owner: 0 team; 1 project; 2 queue
  codes of kind: 0 direct; 1 group; 2 meeting
company_log (203 rows): One company-level event on its day. The company's own log of plans, rounds, cuts, team changes and projects, and the market's public surveys.
  day: every system dates its rows
  kind: the kind of event
  subject: what it concerns
  a: first detail, by kind
  b: second detail, by kind
  amount: cents, or units of work for a project
  until: the day it takes effect or is decided
  figure: a published market indicator
  codes of kind: 0 hire committed (subject: requisition, a: function, b: band, until: arrival); 1 raise started (amount: cents asked, until: decision day); 2 round closed (a: stage, b: 1 when at a lower price, amount: cents); 3 raise failed; 4 loan drawn (amount: cents); 5 plan set (subject: heads, a: stance, b: thousandths of a hire a day); 6 cut decided (subject: people); 7 team split (subject: team, a: new lead, b: people moved); 8 project arrived (subject: project, a: seats, amount: units of work, until: opening day); 9 market indicator (figure); 10 pay survey (subject: band, amount: cents a year); 11 team retired (subject: team); 12 project request not opened (a: 0 no builder, 1 no seat)
contracts (433 rows): One change to a customer's contract. The customer system.
  day: every system dates its rows
  customer: customer number
  change: the kind of change
  annual_cents: contract value a year
  ask: units of work a day it buys
  asked: units requested over the ended term
  delivered: units delivered over the ended term
  failed: units failed over the ended term
  codes of change: 0 signed; 1 renewed; 2 expanded; 3 lost; 4 ended with the company
customers (1052 rows): A live customer at the last close. The customer system's list of today.
  customer: customer number
  team: the team that serves it
decisions (126 rows): One management decision and its outcome. The record of decisions taken by the board and managers.
  submitted_day: day decided
  effect_day: day it was to take effect
  outcome_day: day it was applied or refused
  source: who decided
  actor: the person, when one is named
  act: the kind of decision
  target: what it concerns, by act
  arg0: first detail, by act
  arg1: second detail, by act; empty for a hire
  arg2: third detail, by act
  arg3: fourth detail, by act
  function: a hire's job family
  decision_group: decisions taken together
  outcome: applied or refused
  codes of source: 0 outside request; 1 board; 2 manager; 3 agent
  codes of outcome: 0 applied; 1 refused
  codes of act: 0 dismiss (target: person); 1 form team (target: model team, arg0: lead); 2 transfer (target: person, arg0: new team, 65535 when none is named); 3 name lead (target: team, arg0: person); 4 hire (target: team, arg0: skill, arg2 and arg3: yearly pay in cents, high and low words); 5 retain (target: person); 6 promote (target: person, arg0: band); 7 change pay (target: person, arg0 and arg1: yearly pay in cents, high and low words); 8 hand over (target: customer, arg0: from, arg1: to, arg2: days); 9 set customer request (target: customer, arg0: units a day); 10 staff (target: person, arg0: project, arg1: share of 65535); 11 queue order (target: team); 12 plan (arg0: heads, arg1: stance, arg2: thousandths of a hire a day); 13 freeze hiring (arg0: days); 14 cost line; 18 cancel hire; 19 raise; 20 borrow; 21 cut (arg0: people)
finances (90 rows): The company's money at one close. The company's own books.
  day: every system dates its rows
  revenue: revenue of the day, cents
  pay: pay of the day, cents
  cash: cash at the close, cents
headcount (90 rows): The company at one close. Counts any HR and customer system gives.
  day: every system dates its rows
  present: people present
  teams: teams ever formed
  customers: live customers
hours (114210 rows): Minutes one team or function spent on one use on one day. The time tracker, by team and by job family, never by person.
  day: every system dates its rows
  scope: team or function
  entity: the team or function
  used_for: what the time went to
  minutes: minutes
  codes of scope: 0 team; 1 function (0 build, 1 serve, 2 manage, 3 sell)
  codes of used_for: 0 meeting; 1 handover; 2 managing; 3 review; 4 training received; 5 training given; 6 talk; 7 work; 8 free
ledger (380 rows): One posting of the cash book. The company's own books.
  day: every system dates its rows
  posting: the account
  scope: always the company
  cents: the amount
  codes of posting: 10 revenue collected; 23 funding round received; 25 loan received; 27 debt repaid; 39 pay; 45 overhead; 51 cost of revenue; 57 interest; 63 severance; 83 recruiting; 117 AI spending; 118 AI spending reversed
operations_events (1714 rows): One operations event on its day. Escalations and renewal decisions, as the operations and customer systems hold them.
  day: every system dates its rows
  kind: the kind of event
  entity: the queue or customer
  arg: detail, by kind
  codes of kind: 1 escalation to a manager (entity: queue; manager = arg & 65535; trigger = (arg >> 16) & 255, 0 backlog, 1 failed work); 2 renewal decided (entity: customer, arg: 1 renewed, 0 lost)
people (185 rows): One personnel decision on its day. The HR system.
  day: every system dates its rows
  person: employee number
  change: the kind of decision
  team: the team it concerns
  function: job family
  band: pay band
  until: last working day given with a notice
  serial: requisition number of the hire
  cause: HR records why a person left
  codes of change: 0 notice given; 1 departed; 2 arrived; 3 promoted; 4 named lead
  codes of function: 0 build; 1 serve; 2 manage; 3 sell
  codes of cause: 0 not written; 1 resigned; 2 dismissed; 3 cut; 4 company wound down; 5 let go in probation; 6 let go for performance; 7 let go for budget
project_staff (12 rows): A person on a project's roster on the day it opened or closed. An operations system knows who owns a queue and who is staffed on a project.
  day: every system dates its rows
  project: project number
  change: which roster
  person: employee number; empty when the project has nobody
  codes of change: 0 the roster it opened with; 1 the roster it closed with
projects (10 rows): One project ever opened or scheduled. The project tracker.
  project: project number
  opened: opening day
  seats: people it needs
  closed: closing day
  outcome: done or lapsed
  queues: its work queues, as a list
queues (147 rows): A work queue and its owner. An operations system knows who owns a queue and who is staffed on a project.
  day: every system dates its rows
  queue: queue number
  owner_family: team or project
  owner: the owner's number
  kind: job family of the work
  codes of owner_family: 1 team; 2 project
  codes of kind: 0 build; 1 serve; 2 manage; 3 sell
reporting_lines (1081 rows): A person's manager from a day on. The HR system.
  day: every system dates its rows
  person: employee number
  manager: their manager
  leads: the team they lead
roster (1019 rows): A person present at the last close. The HR system's list of today.
  person: employee number
  team: their team
  function: job family
  band: pay band
  arrival: day they arrived; 0 for people present at the start
  codes of function: 0 build; 1 serve; 2 manage; 3 sell
runway (90 rows): Runway at one close. Figures a finance team computes from its own books.
  day: every system dates its rows
  runway_days: cash divided by burn, days
  burn_cents: cash burned, cents
teams (137 rows): A team at the last close. The HR system's list of today.
  team: team number
  kind: job family of the team
  status: live or dissolved
  lead: its lead
  size: people present
  codes of status: 1 live; 2 dissolved
  codes of kind: 0 build; 1 serve; 2 manage; 3 sell
weekly_contacts (53135 rows): How often two people were in contact in one week. Metadata of the communication and calendar systems; never content.
  week: week number, seven days from day 0
  person_a: who opened, or the lower number of a meeting pair
  person_b: the other person
  channel: how
  n: contacts
  codes of channel: 0 conversation; 1 one-to-one meeting; 2 group meeting

Every table also has `row`, its row number from 0, for evidence. In a join, say whose: `t.row`.

Your notebook:
(empty)
