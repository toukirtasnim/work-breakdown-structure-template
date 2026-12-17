#!/bin/sh
# One-command demo: a WBS whose leaves add up passes, a WBS with a
# double-counting summary, an orphan, and a work package with children fails.
set -u
cd "$(dirname "$0")/.." || exit 2
echo "== Clean work breakdown structure (expect READY, exit 0) =="
python3 wbs_check.py examples/clean-work-breakdown-structure.csv || exit 1
echo
echo "== Broken work breakdown structure (expect NOT READY, exit 1) =="
python3 wbs_check.py examples/broken-work-breakdown-structure.csv
code=$?
echo "exit=$code (1 means problems found, as expected)"
[ "$code" -eq 1 ]
