# Work Breakdown Structure Template

![Work breakdown structure template: one root, summaries computed from leaf work packages, weighted percent complete, and a validator that proves the WBS adds up](assets/work-breakdown-structure.svg)

A free work breakdown structure template for project managers: an
automated Excel workbook with a live dashboard, plus CSV + Markdown
and a validator that proves the WBS adds up before you baseline it.
No sign-up.

[![tests](https://github.com/toukirtasnim/work-breakdown-structure-template/actions/workflows/test.yml/badge.svg)](https://github.com/toukirtasnim/work-breakdown-structure-template/actions/workflows/test.yml)

**Before:** the summary row carries its own estimate, the children
carry theirs, and the project total quietly counts the same work
twice — until the baseline meeting finds out.
**After:** effort and cost live only on leaf work packages, every
summary is computed from its leaves, and the checker names every
orphan, duplicate, and double-count before you share the plan.

## Excel workbook — start here

Open `work-breakdown-structure-template.xlsx`. It has three sheets:

| Sheet | What it does |
|---|---|
| **Dashboard** | Manual as-of date, live KPI tiles (total rows, summaries, work packages, leaf hours, leaf cost, weighted % complete, needs-attention count, max depth), needs-attention table, and charts of work packages and leaf hours by status — all formula-driven from the WBS sheet |
| **WBS** | The structure itself, pre-filled with the fictional worked example and formatted for 100 rows. Type and status are dropdowns; hours, rate, cost, and percent are validated; Flag, Depth, and the Rollup hours/cost/% complete columns calculate themselves |
| **Instructions** | Two-minute guide: what to type, what never to type over, the rules, and how to export for the checker |

Colour does the chasing: a summary carrying its own numbers flags the
whole row red, deferred rows go grey italic, a vague owner flags
amber, Done status cells turn green, and the Dashboard needs-attention tile
and counts turn red above zero. Deliverables indent by depth, filters
are on, headers are frozen, and the sheets print fit-to-width — print
the Dashboard for the steering meeting.

## Quickstart (one command)

```sh
sh examples/demo.sh
```

That runs the validator on a clean WBS whose leaves add up (READY)
and a broken WBS with a double-counting summary, an orphan, and a
work package with children (NOT READY, every problem named). To check
your own WBS:

```sh
cp work-breakdown-structure.csv my-wbs.csv   # edit it, then:
python3 wbs_check.py my-wbs.csv
```

Python 3 standard library only. No install, nothing uploaded, read-only
unless you pass `--report`. No `chmod` step — everything runs through
`python3` or `sh`.

Clean example output (exact output):

```text
READY: 14 row(s) -- 4 summaries, 10 work packages, 348 leaf hours, 20,700 leaf cost, 54.6% weighted complete, max depth 3
  The tree is sound and the leaves add up: summaries are computed, every work package has an owner and a done_when. Safe to baseline.
```

Broken example output (first lines; the full run names 23 errors and
12 warnings):

```text
NOT READY: 15 row(s) -- 6 summaries, 8 work packages, 244 leaf hours, 6,519 leaf cost, 32.3% weighted complete, max depth 3
  ERROR: 1: Summary row carries estimate_hours '100' -- summaries are computed from their work packages; a number typed here double-counts. Clear it and let the rollup do the maths
  ERROR: 1: Summary row carries hourly_rate '50' -- summaries are computed from their work packages; a number typed here double-counts. Clear it and let the rollup do the maths
  ...
  ERROR: 1.2: Work package has children (1.2.1) -- effort is estimated on leaves only; make this a Summary and move its estimate onto the children
  ERROR: 1.9.1: orphan -- parent 1.9 is missing, so this deliverable hangs off nothing; add the parent summary or renumber
```

## The rules

These rules are identical in the validator (`--help`), the Excel
Instructions sheet, and the
[workshop guide](docs/work-breakdown-structure-workshop.md):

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

## Make it yours

1. Open `work-breakdown-structure-template.xlsx` and replace the
   fictional example rows (or copy `work-breakdown-structure.csv` /
   `work-breakdown-structure.md` if your team lives in docs).
2. Start from the root (code 1, the whole project as a Summary), split
   it into deliverables (1.1, 1.2, …), and keep splitting until each
   leaf is a work package one person can own, estimate, and prove
   done. Numbers go on leaves only.
3. Review the WBS at every phase gate and whenever scope changes.
   Update the Dashboard as-of date (it is a manual cell) and chase
   the needs-attention counts to zero.
4. Run the validator before you baseline, or in CI with `--strict`.
   From Excel: click the **WBS** sheet first, then Save As CSV —
   Excel exports only the active sheet, and the checker needs the
   WBS, not the Dashboard. The formula columns can stay; the checker
   ignores extra columns.

## Field guide

| Column | What to write | Watch out for |
|---|---|---|
| `wbs_code` | Root `1`, children `1.1`, `1.1.1`, … | `1.0`, leading zeros, and second roots are errors |
| `deliverable` | The thing produced, as a noun phrase | Duplicate names usually mean scope counted twice |
| `type` | Summary or Work package | A Summary must have children; a Work package must not |
| `owner` | One named person (required on work packages) | `team`, `tbd`, or `unassigned` means nobody owns it |
| `done_when` | Evidence that proves the leaf is finished, 20+ characters | "done" is not an acceptance test |
| `estimate_hours` | Leaf estimate in hours (work packages only) | Under 8 or over 80 hours warns — split or merge |
| `hourly_rate` | Optional rate per hour | Leave blank on summaries, always |
| `cost` | Optional leaf cost | With a rate, must equal hours × rate (rounding allowed) |
| `percent_complete` | 0–100 on work packages only | Done = 100, Not started = 0; summaries compute theirs |
| `status` | Not started, In progress, Done, or Deferred | Deferred scope still counts in the totals |
| `notes` | Anything the numbers cannot say | Deferred reasons belong here, with a date to revisit |

## Checker options

```text
python3 wbs_check.py WBS.csv [options]

--strict             warnings also make the verdict NOT READY
--json               machine-readable JSON instead of text
--report PATH        also write a Markdown check report to PATH
                     (never overwrites the input CSV)
```

| Exit code | Meaning |
|---|---|
| 0 | READY — no errors (and no warnings under `--strict`) |
| 1 | NOT READY — errors found, each one named |
| 2 | Usage or input error — missing/blank/header-only/malformed file, duplicate header, oversized field |

## Files

| File | What it is |
|---|---|
| `work-breakdown-structure-template.xlsx` | Automated workbook: Dashboard, WBS, Instructions |
| `work-breakdown-structure.csv` / `.md` | The same worked example for CSV/Markdown teams |
| `wbs_check.py` | The validator (Python standard library only) |
| `examples/clean-work-breakdown-structure.csv` | Leaves add up — READY |
| `examples/broken-work-breakdown-structure.csv` | Double-counting summary, orphan, leaf with children — NOT READY, 23 errors |
| `examples/blank-work-breakdown-structure.csv` | Header only — your starting point |
| `examples/demo.sh` | One-command demo of both examples |
| `docs/work-breakdown-structure-workshop.md` | 40-minute team workshop to build this |
| `tests/test_wbs_check.py` | 126 tests: `python3 -m unittest discover -s tests -v` |

## FAQ

### Is there a free work breakdown structure template I can download?

Yes — this one. The Excel workbook, CSV, and Markdown versions are
all here under the MIT licence. No sign-up, no email gate, nothing
uploaded.

### What is the 100% rule in a WBS?

The children of any summary must together account for 100% of that
summary's scope — nothing missing, nothing extra. No formula can
prove completeness; that is a review question for the people who own
the scope. What the checker does prove is the arithmetic half: the
tree is sound, numbers live only on leaves, and the rollups are the
sum of the parts. The workshop guide runs the 100% conversation
branch by branch.

### What is the 8/80 rule?

A rule of thumb for leaf size: a work package should take between 8
and 80 hours of effort. Smaller, and tracking costs more than the
work; bigger, and the estimate is usually hiding several deliverables
and the percent complete becomes a guess. The checker warns outside
8–80 hours but never errors on it — though `--strict` turns any
warning into NOT READY — sometimes a 4-hour package is
genuinely a leaf, and you keep it knowingly.

### Why does the root have to be code 1, and why is 1.0 wrong?

One root means one project total that everything rolls up into; a
second root (2, or a stray 10) is a second project hiding in the
same baseline. The 1.0 style comes from outline numbering where 1.0
is a heading — in a WBS the root is 1 and its children are 1.1, 1.2,
so a code's parent is always the code with the last segment removed.
That is what makes orphan and rollup checks mechanical.

### How is percent complete rolled up?

Weighted by estimate_hours: sum(hours × percent) / sum(hours) over
work packages. A 64-hour package at 100% moves the project more than
a 12-hour package at 100%, which a plain average of percents would
hide. Summary percent is always this computation — typing a percent
on a summary row is an error, because a typed percent and a computed
one will eventually disagree in a steering meeting.

### Excel or CSV — which should I edit?

Edit the Excel workbook day to day: dropdowns, rollup formulas, and
the dashboard do the adding up live. Export the WBS sheet to CSV
(click the WBS sheet first, then Save As CSV — Excel exports only
the active sheet) and run the validator before baselining or sharing;
it checks the rules Excel cannot, like numbering gaps and exact code
syntax. Teams that live in git can skip Excel and edit the CSV or
Markdown twin directly — the checker reads the CSV either way.

### Can I use this in LibreOffice?

Yes. The workbook uses standard formulas, dropdowns, conditional
formatting, and charts, and is set to recalculate on open. Its
dashboard values were verified by recalculating the worked example
in LibreOffice Calc before release. Google Sheets has not been
verified.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ERROR: ... file not found` (exit 2) | The CSV path is wrong. Run from the repo root, or pass the full path |
| `ERROR: ... missing column(s)` (exit 2) | The header row was edited. Restore it to the 11 columns in the field guide above |
| `ERROR: ... header only` (exit 2) | The CSV has a header but no rows. Add the root row (wbs_code 1) and decompose from there |
| `ERROR: ... more fields than the header` (exit 2) | An unquoted comma in a text field. Quote fields containing commas, or export from Excel |
| Summary carries estimate_hours | A number was typed on a summary row. Clear it — the Rollup columns and the checker compute summaries from leaves |
| Orphan errors after renumbering | A parent code was renamed but its children were not. Renumber the whole branch, or add the missing parent summary |
| Dashboard numbers look frozen | A formula cell was typed over. Re-download the workbook and paste your rows into the WBS sheet's first 11 columns only |
| READY but the estimate still feels wrong | The checker verifies the tree and the arithmetic, not whether the decomposition is complete or the estimates are realistic — that is the 100% rule conversation in the workshop guide |

## What it does NOT do

- It does not judge whether the decomposition is complete (the 100%
  rule), whether an estimate is realistic, or whether percent
  complete is honest — only whether the tree is sound and the leaves
  add up.
- No dates, dependencies, sequencing, or critical path — that
  belongs in a schedule built from the work packages.
- No resource levelling or capacity check: one owner on every leaf
  passes, however impossible their month looks.
- One WBS per project. There is no portfolio roll-up across
  programmes.

## More from this series

- [raid-log-template](https://github.com/toukirtasnim/raid-log-template) —
  risks, assumptions, issues, and dependencies with owners and dates.
- [raci-matrix-template](https://github.com/toukirtasnim/raci-matrix-template) —
  who is responsible, accountable, consulted, and informed.
- [change-request-template](https://github.com/toukirtasnim/change-request-template) —
  scope changes against the baseline this WBS sets.
- [project-status-report-template](https://github.com/toukirtasnim/project-status-report-template) —
  the status report your weighted % complete will feed.
- [decision-log-template](https://github.com/toukirtasnim/decision-log-template) —
  every decision with an owner, a reason, and a review date.

## Licence

MIT — see [LICENSE](LICENSE). The worked example (Project Fernway, a
community clinic booking app, and its people) is fictional.
