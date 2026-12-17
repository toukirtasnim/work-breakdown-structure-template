# Contributing

Thanks for helping improve this work breakdown structure template.

## Before you open an issue

- Run the demo: `sh examples/demo.sh` — the clean WBS should say READY
  and the broken WBS should say NOT READY.
- Run the tests: `python3 -m unittest discover -s tests -v`
- Search existing issues for the same problem.

## Pull requests

- Keep the validator Python standard library only — no new dependencies.
- Keep the rules identical everywhere they are stated: README, `--help`,
  the Excel Instructions sheet, and
  `docs/work-breakdown-structure-workshop.md`. A rule changed in one
  place and not the others will be sent back.
- Add or update a test for every rule change; all tests must pass.
- Use fictional example data only. No real project, company, or person
  names, and no secrets of any kind.
- Keep the Excel workbook and the CSV example in sync: the WBS worked
  example must match `examples/clean-work-breakdown-structure.csv`
  row for row.

## What fits this repo

One job: a work breakdown structure whose tree is sound and whose
leaves add up before it is baselined. Dates, dependencies, resource
levelling, and portfolio roll-ups are out of scope — see "What it
does NOT do" in the README.
