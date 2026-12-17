# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-16

### Added

- Automated Excel workbook (`work-breakdown-structure-template.xlsx`):
  Dashboard with manual as-of date, live KPI tiles, needs-attention
  table and charts by status; WBS sheet with dropdowns, number
  validation, conditional formatting, depth indentation, formula
  Flag column and computed summary rollups; Instructions sheet.
  Worked fictional example filled in.
- CSV and Markdown versions of the same work breakdown structure.
- `wbs_check.py` validator (Python standard library only): root-1
  numbering, orphan/duplicate detection, summaries computed from
  leaves (typed summary numbers are double-count errors), leaf
  owner/done_when/estimate rules, cost = hours x rate, status/percent
  consistency, weighted percent complete, `--strict`, `--json`,
  `--report`, exit codes 0/1/2.
- Clean, broken (double-counting summary, orphan, work package with
  children), and blank examples, one-command demo, 40-minute workshop
  guide, and a 126-test suite.
