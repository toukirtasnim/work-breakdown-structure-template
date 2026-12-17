# Work breakdown structure workshop — 40 minutes from scope soup to a WBS that adds up

A facilitation script for building a work breakdown structure with
this template. You need the Excel workbook on a shared screen, the
scope statement (or a blank wall and sticky notes), and the people
who will own the work packages. The goal is not a prettier outline;
it is a tree where every leaf has an owner, an estimate, and a
done_when — and the totals are the sum of the leaves, not a number
someone typed at the top.

## Before the session (10 minutes, facilitator only)

- Open `work-breakdown-structure-template.xlsx` and read the
  Instructions sheet.
- Run `sh examples/demo.sh` once so you have seen a WBS with a
  double-counting summary, an orphan, and a work package with
  children fail: 23 errors and 12 warnings, each one named.
- Bring the scope statement and any exclusions list. The 100% rule
  conversation needs something to check completeness against.
- Set the ground rule in the invite: numbers go on leaves only.
  Anyone who wants a total at summary level gets a rollup formula,
  not a typed number.

## Minute 0–5 — Agree what a WBS is (and is not)

A WBS decomposes deliverables, not activities. Rows are nouns — the
things the project produces — arranged so each summary is exactly
the sum of its children (the 100% rule). Dates, dependencies, and
sequencing come later, in the schedule; if the room starts arguing
about order, park it.

The rules below are identical in the README, the validator
(`--help`), and the Excel Instructions sheet:

- The root is a single Summary row with wbs_code 1; children are 1.1,
  1.1.1, and so on. Codes are dot-separated positive integers with no
  leading zeros — 1.0, 01, 1..2, and non-numeric codes are errors, as
  are duplicate codes, a missing root, extra roots (any code not
  under 1), and orphans whose parent code is missing. Every row needs
  a deliverable and a valid type (Summary or Work package).
- Effort and cost live only on leaf work packages: a Summary row must
  have children and must leave estimate_hours, hourly_rate, cost,
  percent_complete, and status blank, because all five are computed
  from its leaves — a number typed on a summary double-counts. A Work
  package must have no children and needs an owner, a done_when,
  estimate_hours above zero, percent_complete from 0 to 100, and a
  valid status (Not started, In progress, Done, Deferred). Enum
  values are matched case-insensitively.
- hourly_rate and cost are optional but must be numbers at or above
  zero; when both are given, cost must equal estimate_hours ×
  hourly_rate within the larger of 1 or 0.5% (rounding). Leaf cost
  for rollups is cost when given, otherwise estimate_hours ×
  hourly_rate. Done means percent_complete 100, Not started means 0,
  and In progress means above 0 and below 100.
- Warnings: a numbering gap among siblings; a Summary with a single
  child; a leaf estimate under 8 or over 80 hours (the 8/80 rule of
  thumb); a vague owner (tbd, team, everyone, pmo, n/a, none,
  unassigned, or -); done_when under 20 characters; a leaf with
  neither hourly_rate nor cost, so the cost rollup is incomplete; a
  Deferred leaf with percent_complete above 0 (deferred scope still
  counts in the totals); depth over 4 levels; a duplicate deliverable
  name.
- Summary definitions: leaf hours and leaf cost sum Work package
  rows only; weighted percent complete is sum(estimate_hours ×
  percent_complete) / sum(estimate_hours) over work packages with
  valid hours and percent, so a big package moves the needle more
  than a small one; by type counts all rows with a valid value;
  by status counts work packages with a valid status;
  each Summary rollup sums its descendant work packages the same way.

## Minute 5–15 — Split the root, then split again

Start with the root row: code 1, the whole project, type Summary.
Then split it into its major deliverables — 1.1, 1.2, 1.3 — and ask
the 100% question out loud for the root: "If we deliver exactly
these branches, have we delivered the project? Is anything in here
that is not the project?" Fix the split before going deeper; a wrong
top level poisons every rollup under it.

Then decompose each branch until a row can be a work package: one
owner, one estimate, one done_when someone can accept against. Watch
for the two failure shapes the checker names: a Summary with a single
child (a level that splits nothing — find the missing sibling or
remove the level) and depth creeping past four levels (tasks have
crept in where deliverables belong).

## Minute 15–25 — Leaves: owner, done_when, estimate

Work leaf by leaf, out loud:

- **Owner:** one named person. `team`, `tbd`, and `unassigned` are
  flagged because they mean nobody owns it. If the owner is not in
  the room, the estimate is a guess — mark it and confirm after.
- **done_when:** the evidence that proves it finished, in 20+
  characters. "Patients book and reschedule in under two minutes" can
  be accepted; "booking done" cannot.
- **Estimate:** hours on the leaf, sanity-checked against the 8/80
  rule. Under 8 hours usually belongs inside a bigger package; over
  80 usually hides several deliverables — split it in the room while
  the knowledge is present, or keep it knowingly and say why.
- **Rate and cost:** give one or both. With both, cost must equal
  hours × rate; with neither, the cost rollup is silently incomplete
  and the checker warns. Decide in the room which leaves are costed.

Nobody types a number on a summary row. When someone says "this
branch is about 300 hours", write it on a sticky note and compare it
with the rollup at the end — a big gap means missing or double-counted
scope, which is exactly the conversation a WBS exists to force.

## Minute 25–33 — Status, percent, and honest deferrals

Set status and percent_complete per leaf: Done means 100, Not started
means 0, In progress means somewhere honest in between. Percent is
weighted by hours in the rollup, so a big package at 90% for three
weeks is visible — ask what the last 10% actually is.

Deferred leaves stay in the totals, because deferred scope is still
scope until a change request removes it. Give each deferred leaf a
reason and a revisit date in notes. A deferred leaf with progress
already booked is not deferred; the checker warns, and the room
decides which story is true.

## Minute 33–40 — Run the checker and baseline the argument

Export the WBS (click the **WBS** sheet first, then Save As CSV) and
run:

```sh
python3 wbs_check.py your-wbs.csv --strict
```

Fix every ERROR in the room. Read every WARNING out loud — a
numbering gap (deleted scope nobody re-baselined), a single-child
summary, an estimate outside 8–80, a vague owner — and decide
whether each is acceptable. Then read the Dashboard totals against
the sticky-note expectations from earlier: leaf hours, leaf cost,
weighted % complete. Where they disagree, the leaves win or the
leaves get fixed — never the summary. Agree the review rhythm:
revisit at every phase gate and whenever scope changes, update the
Dashboard as-of date (a manual cell), and chase needs-attention to
zero before the baseline is shared.

## What this workshop does not fix

The checker verifies the tree and the arithmetic, not completeness
or honesty. A branch nobody thought of passes every rule; an
estimate nobody believes still adds up. That judgement is the room's,
and it is why the 100% question is asked out loud, branch by branch,
with the scope statement open — the formula can only prove the WBS
adds up, not that it is the whole project.
