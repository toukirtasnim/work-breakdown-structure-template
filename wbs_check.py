#!/usr/bin/env python3
"""Validate a work breakdown structure (WBS) CSV before you baseline it.

A WBS fails by not adding up: a summary row carries its own estimate
and double-counts its children, a work package has children of its
own, a code points at a parent that does not exist, or percent
complete is typed on a summary instead of rolling up from the leaves.
This checker reads one CSV WBS (one row per deliverable) and says
READY or NOT READY, naming every problem. Effort and cost are entered
only on leaf work packages; summary totals and the weighted percent
complete are computed from the leaves.

Offline, Python standard library only, read-only unless --report is used.
"""
import argparse
import csv
import io
import json
import math
import os
import re
import sys

REQUIRED_COLUMNS = [
    "wbs_code", "deliverable", "type", "owner", "done_when",
    "estimate_hours", "hourly_rate", "cost", "percent_complete",
    "status", "notes",
]
TYPES = ["Summary", "Work package"]
STATUSES = ["Not started", "In progress", "Done", "Deferred"]
VAGUE_OWNERS = {"tbd", "team", "everyone", "pmo", "n/a", "none",
                "unassigned", "-"}
CODE_PATTERN = re.compile(r"[1-9]\d*(\.[1-9]\d*)*")
MIN_DONE_WHEN_CHARS = 20
LEAF_HOURS_MIN = 8
LEAF_HOURS_MAX = 80
DEPTH_WARNING = 4
COST_TOLERANCE_FLOOR = 1.0
COST_TOLERANCE_PERCENT = 0.5
MAX_FILE_BYTES = 10_000_000
MAX_ROWS = 10_000
MAX_FIELD_CHARS = 10_000
MAX_HEADER_COLUMNS = 100

RULES_TEXT = (
    "Rules: The root is a single Summary row with wbs_code 1; children "
    "are 1.1, 1.1.1, and so on. Codes are dot-separated positive "
    "integers with no leading zeros -- 1.0, 01, 1..2, and non-numeric "
    "codes are errors, as are duplicate codes, a missing root, extra "
    "roots (any code not under 1), and orphans whose parent code is "
    "missing. Every row needs a deliverable and a valid type (Summary "
    "or Work package). Effort and cost live only on leaf work "
    "packages: a Summary row must have children and must leave "
    "estimate_hours, hourly_rate, cost, percent_complete, and status "
    "blank, because all five are computed from its leaves -- a number "
    "typed on a summary double-counts. A Work package must have no "
    "children and needs an owner, a done_when, estimate_hours above "
    "zero, percent_complete from 0 to 100, and a valid status (Not "
    "started, In progress, Done, Deferred). Enum values are matched "
    "case-insensitively. hourly_rate and cost are optional but must "
    "be numbers at or above zero; when both are given, cost must "
    "equal estimate_hours x hourly_rate within the larger of 1 or "
    "0.5% (rounding). Leaf cost for rollups is cost when given, "
    "otherwise estimate_hours x hourly_rate. Done means "
    "percent_complete 100, Not started means 0, and In progress means "
    "above 0 and below 100. Warnings: a numbering gap among siblings; "
    "a Summary with a single child; a leaf estimate under 8 or over "
    "80 hours (the 8/80 rule of thumb); a vague owner (tbd, team, "
    "everyone, pmo, n/a, none, unassigned, or -); done_when under 20 "
    "characters; a leaf with neither hourly_rate nor cost, so the "
    "cost rollup is incomplete; a Deferred leaf with percent_complete "
    "above 0 (deferred scope still counts in the totals); depth over "
    "4 levels; a duplicate deliverable name. Summary definitions: "
    "leaf hours and leaf cost sum Work package rows only; weighted "
    "percent complete is sum(estimate_hours x percent_complete) / "
    "sum(estimate_hours) over work packages with valid hours and "
    "percent, so a big package moves the needle more than a small "
    "one; by type counts all rows with a valid value; by status "
    "counts work packages with a valid status; "
    "each Summary rollup in --json/--report sums its descendant work "
    "packages the same way."
)


def _normalise(value):
    return " ".join((value or "").strip().casefold().split())


def _lookup(values):
    return {_normalise(value): value for value in values}


TYPE_LOOKUP = _lookup(TYPES)
STATUS_LOOKUP = _lookup(STATUSES)


def _field(row, name):
    return (row.get(name) or "").strip()


def parse_number(value, allow_percent=False):
    """Return a finite float, or None if value is not a plain number."""
    text = (value or "").strip()
    if allow_percent and text.endswith("%"):
        text = text[:-1].strip()
    if not text or "," in text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number) or abs(number) > 1e12:
        return None
    return number


def parent_code(code):
    return code.rsplit(".", 1)[0] if "." in code else None


def _fmt(number):
    if number is None:
        return "n/a"
    if float(number).is_integer():
        return f"{int(number):,}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def check(rows):
    """Return (errors, warnings, counts) for parsed CSV rows (list of dicts)."""
    errors, warnings = [], []
    counts = {
        "total_rows": len(rows),
        "summaries": 0,
        "work_packages": 0,
        "leaf_hours": 0.0,
        "leaf_cost": 0.0,
        "weighted_percent_complete": 0.0,
        "max_depth": 0,
        "by_type": {value: 0 for value in TYPES},
        "by_status": {value: 0 for value in STATUSES},
        "rollups": [],
    }
    seen_codes = {}
    seen_deliverables = {}
    parsed = []  # one dict per row, in file order
    earned_hours = 0.0
    weighted_hours = 0.0

    for line, row in enumerate(rows, start=2):
        code = _field(row, "wbs_code")
        label = code or f"row {line}"
        entry = {"line": line, "code": code, "label": label,
                 "type": None, "status": None, "valid_code": False,
                 "hours": None, "cost": None, "percent": None}
        parsed.append(entry)

        if not code:
            errors.append(f"row {line}: missing wbs_code -- give every "
                          "deliverable a code, root 1, children 1.1, "
                          "1.1.1, and so on")
        elif any(len(seg) > 6 for seg in code.split(".")):
            errors.append(
                f"{label}: invalid wbs_code '{code[:40]}' -- each "
                "segment is at most 6 digits")
        elif not CODE_PATTERN.fullmatch(code):
            errors.append(
                f"{label}: invalid wbs_code '{code}' -- codes are "
                "dot-separated positive integers under root 1, e.g. "
                "1, 1.1, 1.1.1; 1.0-style, leading-zero, empty-segment, "
                "and non-numeric codes are not allowed")
        else:
            entry["valid_code"] = True
            counts["max_depth"] = max(counts["max_depth"],
                                      code.count(".") + 1)
            if code in seen_codes:
                errors.append(
                    f"{label}: duplicate wbs_code (first on row "
                    f"{seen_codes[code]}) -- codes are how scope gets "
                    "referenced in estimates and status, so they must "
                    "be unique")
            else:
                seen_codes[code] = line
            if code != "1" and not code.startswith("1."):
                errors.append(
                    f"{label}: wbs_code '{code}' is not under root 1 "
                    "-- a WBS has one root; renumber it under 1 or "
                    "make it a separate project")

        deliverable = _field(row, "deliverable")
        if not deliverable:
            errors.append(f"{label}: missing deliverable -- name the "
                          "thing this row produces, as a noun, not a "
                          "task verb phrase alone")
        elif _normalise(deliverable) in seen_deliverables:
            warnings.append(
                f"{label}: duplicate deliverable '{deliverable}' "
                f"(first on row {seen_deliverables[_normalise(deliverable)]}) "
                "-- two rows producing the same thing usually means "
                "scope counted twice; merge or rename")
        else:
            seen_deliverables[_normalise(deliverable)] = line

        row_type = TYPE_LOOKUP.get(_normalise(_field(row, "type")))
        entry["type"] = row_type
        if row_type is None:
            errors.append(
                f"{label}: invalid type '{_field(row, 'type')}' (use "
                f"one of: {', '.join(TYPES)})")
        else:
            counts["by_type"][row_type] += 1
            if row_type == "Summary":
                counts["summaries"] += 1
            else:
                counts["work_packages"] += 1

        owner = _field(row, "owner")
        if owner and _normalise(owner) in VAGUE_OWNERS:
            warnings.append(
                f"{label}: vague owner '{owner}' -- name one person; "
                "'team', 'tbd', or 'unassigned' means nobody owns it")

        done_when = _field(row, "done_when")
        if done_when and len(done_when) < MIN_DONE_WHEN_CHARS:
            warnings.append(
                f"{label}: done_when is {len(done_when)} characters "
                f"(under {MIN_DONE_WHEN_CHARS}) -- too vague to "
                "accept against; say what evidence proves it is done")

        status_raw = _field(row, "status")
        status = STATUS_LOOKUP.get(_normalise(status_raw))
        entry["status"] = status
        if status is not None and row_type == "Work package":
            counts["by_status"][status] += 1

        numbers = {}
        for name in ("estimate_hours", "hourly_rate", "cost",
                     "percent_complete"):
            raw = _field(row, name)
            value = parse_number(raw, allow_percent=name == "percent_complete")
            numbers[name] = (raw, value)
            if raw and value is None:
                errors.append(
                    f"{label}: {name} '{raw}' is not a plain number in "
                    "range -- enter "
                    "a plain number with no commas, currency symbols, "
                    "or text")
        hours = numbers["estimate_hours"][1]
        rate = numbers["hourly_rate"][1]
        cost = numbers["cost"][1]
        percent = numbers["percent_complete"][1]
        entry["hours"], entry["percent"] = hours, percent
        if hours is not None and hours <= 0:
            errors.append(f"{label}: estimate_hours must be above zero "
                          f"(got {_fmt(hours)})")
        if rate is not None and rate < 0:
            errors.append(f"{label}: hourly_rate must be at or above "
                          f"zero (got {_fmt(rate)})")
        if cost is not None and cost < 0:
            errors.append(f"{label}: cost must be at or above zero "
                          f"(got {_fmt(cost)})")
        if percent is not None and not 0 <= percent <= 100:
            errors.append(
                f"{label}: percent_complete {_fmt(percent)} is outside "
                "0 to 100")

        if row_type == "Summary":
            for name in ("estimate_hours", "hourly_rate", "cost",
                         "percent_complete", "status"):
                if _field(row, name):
                    errors.append(
                        f"{label}: Summary row carries {name} "
                        f"'{_field(row, name)}' -- summaries are "
                        "computed from their work packages; a number "
                        "typed here double-counts. Clear it and let "
                        "the rollup do the maths")
        elif row_type == "Work package":
            if not owner:
                errors.append(f"{label}: work package missing owner -- "
                              "name one person accountable for this "
                              "deliverable")
            if not done_when:
                errors.append(f"{label}: work package missing "
                              "done_when -- how will anyone accept "
                              "this as finished?")
            if not numbers["estimate_hours"][0]:
                errors.append(f"{label}: work package missing "
                              "estimate_hours -- the rollup cannot add "
                              "up without a leaf estimate")
            elif hours is not None and hours > 0 and (
                    hours < LEAF_HOURS_MIN or hours > LEAF_HOURS_MAX):
                warnings.append(
                    f"{label}: estimate_hours {_fmt(hours)} is outside "
                    f"the {LEAF_HOURS_MIN}-{LEAF_HOURS_MAX} hour rule "
                    "of thumb -- under 8 is usually part of a bigger "
                    "package, over 80 usually hides several; split "
                    "or merge, or keep it knowingly")
            if not numbers["percent_complete"][0]:
                errors.append(f"{label}: work package missing "
                              "percent_complete -- enter 0 if it has "
                              "not started")
            if status is None:
                errors.append(
                    f"{label}: invalid status '{status_raw}' (use one "
                    f"of: {', '.join(STATUSES)})")
            elif percent is not None and 0 <= percent <= 100:
                if status == "Done" and percent != 100:
                    errors.append(
                        f"{label}: status Done but percent_complete "
                        f"is {_fmt(percent)} -- Done means 100, or "
                        "the status is not Done yet")
                if status == "Not started" and percent != 0:
                    errors.append(
                        f"{label}: status Not started but "
                        f"percent_complete is {_fmt(percent)} -- work "
                        "that has progress has started")
                if status == "In progress" and percent in (0, 100):
                    errors.append(
                        f"{label}: status In progress but "
                        f"percent_complete is {_fmt(percent)} -- 0 is "
                        "Not started and 100 is Done; pick the honest "
                        "status")
                if status == "Deferred" and percent > 0:
                    warnings.append(
                        f"{label}: Deferred work package with "
                        f"percent_complete {_fmt(percent)} -- deferred "
                        "scope still counts in the totals; if work "
                        "has started, it is not deferred")
            if not numbers["hourly_rate"][0] and not numbers["cost"][0]:
                warnings.append(
                    f"{label}: work package has neither hourly_rate "
                    "nor cost -- the cost rollup is incomplete without "
                    "one of them")
            if (hours is not None and hours > 0 and rate is not None
                    and rate >= 0 and cost is not None and cost >= 0):
                expected = hours * rate
                tolerance = max(COST_TOLERANCE_FLOOR,
                                expected * COST_TOLERANCE_PERCENT / 100)
                if abs(cost - expected) > tolerance:
                    errors.append(
                        f"{label}: cost {_fmt(cost)} does not equal "
                        f"estimate_hours x hourly_rate ({_fmt(hours)} "
                        f"x {_fmt(rate)} = {_fmt(expected)}) within "
                        "the larger of 1 or 0.5% -- one of the three "
                        "numbers is wrong")
            # Leaf rollup inputs, exactly as entered on Work packages.
            if hours is not None and hours > 0:
                counts["leaf_hours"] += hours
                if percent is not None and 0 <= percent <= 100:
                    earned_hours += hours * percent / 100
                    weighted_hours += hours
            leaf_cost = None
            if cost is not None and cost >= 0:
                leaf_cost = cost
            elif (hours is not None and hours > 0 and rate is not None
                    and rate >= 0):
                leaf_cost = hours * rate
            entry["cost"] = leaf_cost
            if leaf_cost is not None:
                counts["leaf_cost"] += leaf_cost

    # Tree structure: parents, children, root, sibling numbering.
    codes = {entry["code"] for entry in parsed if entry["valid_code"]}
    children = {}
    for entry in parsed:
        if entry["valid_code"] and "." in entry["code"]:
            children.setdefault(parent_code(entry["code"]), []).append(entry)
    for entry in parsed:
        if not entry["valid_code"]:
            continue
        code, label = entry["code"], entry["label"]
        kids = children.get(code, [])
        # Duplicate codes share a code; judge structure once per code.
        if seen_codes.get(code) != entry["line"]:
            continue
        if "." in code and parent_code(code) not in codes:
            errors.append(
                f"{label}: orphan -- parent {parent_code(code)} is "
                "missing, so this deliverable hangs off nothing; add "
                "the parent summary or renumber")
        if entry["type"] == "Summary" and not kids:
            errors.append(
                f"{label}: Summary row has no children -- a summary "
                "with nothing under it is either a work package or "
                "scope that was never decomposed")
        if entry["type"] == "Summary" and len(kids) == 1:
            warnings.append(
                f"{label}: Summary row has a single child "
                f"({kids[0]['code']}) -- a level that splits nothing "
                "usually means a missing sibling or a level too many")
        if entry["type"] == "Work package" and kids:
            errors.append(
                f"{label}: Work package has children "
                f"({', '.join(kid['code'] for kid in kids)}) -- "
                "effort is estimated on leaves only; make this a "
                "Summary and move its estimate onto the children")
        if code.count(".") + 1 > DEPTH_WARNING:
            warnings.append(
                f"{label}: depth {code.count('.') + 1} is over "
                f"{DEPTH_WARNING} levels -- deeper than four levels "
                "usually means tasks, not deliverables, have crept in")
    for parent, kids in sorted(children.items()):
        if parent not in codes:
            continue
        indices = sorted({int(kid["code"].rsplit(".", 1)[1])
                          for kid in kids})
        index_set = set(indices)
        missing_count = max(indices) - len(index_set)
        if missing_count:
            shown = []
            n = 1
            while len(shown) < 10 and n <= max(indices):
                if n not in index_set:
                    shown.append(n)
                n += 1
            detail = ", ".join(f"{parent}.{m}" for m in shown)
            if missing_count > len(shown):
                detail += f", and {missing_count - len(shown)} more"
            warnings.append(
                f"{parent}: numbering gap among children -- missing "
                + detail
                + "; a gap usually means deleted scope nobody "
                "re-baselined")

    roots = [entry for entry in parsed if entry["code"] == "1"]
    if not roots:
        errors.append(
            "whole plan: no root row with wbs_code 1 -- the WBS "
            "needs one Summary root that everything rolls up into")
    elif roots[0]["type"] is not None and roots[0]["type"] != "Summary":
        errors.append(
            f"1: root must be a Summary row (got {roots[0]['type']}) "
            "-- the project total is computed from its parts, never "
            "estimated directly")
    if counts["work_packages"] == 0:
        errors.append(
            "whole plan: no Work package rows -- there is nothing to "
            "estimate, own, or accept; decompose until leaves appear")

    if not all(math.isfinite(counts[k])
               for k in ("leaf_hours", "leaf_cost")):
        errors.append(
            "whole plan: leaf totals overflow -- estimate_hours, "
            "hourly_rate, and cost magnitudes are too large to add up")
        counts["leaf_hours"] = 0.0
        counts["leaf_cost"] = 0.0
    counts["leaf_hours"] = round(counts["leaf_hours"], 2)
    counts["leaf_cost"] = round(counts["leaf_cost"], 2)
    if weighted_hours:
        counts["weighted_percent_complete"] = round(
            earned_hours * 100 / weighted_hours, 1)

    leaves = [entry for entry in parsed
              if entry["type"] == "Work package" and entry["valid_code"]]
    for entry in parsed:
        if entry["type"] != "Summary" or not entry["valid_code"]:
            continue
        if seen_codes.get(entry["code"]) != entry["line"]:
            continue
        prefix = entry["code"] + "."
        descendants = [leaf for leaf in leaves
                       if leaf["code"].startswith(prefix)]
        hours = sum(leaf["hours"] for leaf in descendants
                    if leaf["hours"] is not None and leaf["hours"] > 0)
        cost = sum(leaf["cost"] for leaf in descendants
                   if leaf["cost"] is not None)
        earned = sum(leaf["hours"] * leaf["percent"] / 100
                     for leaf in descendants
                     if leaf["hours"] is not None and leaf["hours"] > 0
                     and leaf["percent"] is not None
                     and 0 <= leaf["percent"] <= 100)
        base = sum(leaf["hours"] for leaf in descendants
                   if leaf["hours"] is not None and leaf["hours"] > 0
                   and leaf["percent"] is not None
                   and 0 <= leaf["percent"] <= 100)
        counts["rollups"].append({
            "wbs_code": entry["code"],
            "work_packages": len(descendants),
            "leaf_hours": round(hours, 2),
            "leaf_cost": round(cost, 2),
            "weighted_percent_complete":
                round(earned * 100 / base, 1) if base else 0.0,
        })

    return errors, warnings, counts


def verdict(errors, warnings, strict=False):
    if errors or (strict and warnings):
        return "NOT READY"
    return "READY"


def summary_line(counts):
    return (
        f"{counts['total_rows']} row(s) -- {counts['summaries']} "
        f"summaries, {counts['work_packages']} work packages, "
        f"{_fmt(counts['leaf_hours'])} leaf hours, "
        f"{_fmt(counts['leaf_cost'])} leaf cost, "
        f"{_fmt(counts['weighted_percent_complete'])}% weighted "
        f"complete, max depth {counts['max_depth']}")


def render_text(errors, warnings, counts, strict=False):
    lines = [f"{verdict(errors, warnings, strict)}: {summary_line(counts)}"]
    for error in errors:
        lines.append(f"  ERROR: {error}")
    for warning in warnings:
        lines.append(f"  WARNING: {warning}")
    if not errors and not warnings:
        lines.append("  The tree is sound and the leaves add up: "
                     "summaries are computed, every work package has "
                     "an owner and a done_when. Safe to baseline.")
    elif not errors and not strict:
        lines.append("  No errors. Warnings above are worth a look "
                     "before you baseline (use --strict to fail on "
                     "warnings).")
    return "\n".join(lines)


def render_report(errors, warnings, counts, strict=False):
    lines = [
        "# Work breakdown structure check",
        "",
        f"**Verdict: {verdict(errors, warnings, strict)}** -- "
        f"{summary_line(counts)}",
        "",
        f"- Total rows: {counts['total_rows']}",
        f"- Summaries: {counts['summaries']}",
        f"- Work packages: {counts['work_packages']}",
        f"- Leaf hours (Work package rows only): "
        f"{_fmt(counts['leaf_hours'])}",
        f"- Leaf cost (cost, else hours x rate): "
        f"{_fmt(counts['leaf_cost'])}",
        f"- Weighted percent complete: "
        f"{_fmt(counts['weighted_percent_complete'])}%",
        f"- Max depth: {counts['max_depth']}",
        "",
        "## By status (work packages with a valid status)",
        "",
    ]
    lines += [f"- {name}: {counts['by_status'][name]}" for name in STATUSES]
    lines += ["", "## Summary rollups (computed from descendant work "
              "packages)", "",
              "| wbs_code | work packages | leaf hours | leaf cost | "
              "weighted % complete |",
              "| --- | --- | --- | --- | --- |"]
    for rollup in counts["rollups"]:
        lines.append(
            f"| {rollup['wbs_code']} | {rollup['work_packages']} | "
            f"{_fmt(rollup['leaf_hours'])} | {_fmt(rollup['leaf_cost'])} "
            f"| {_fmt(rollup['weighted_percent_complete'])}% |")
    lines += ["", "## Errors", ""]
    lines += [f"- {error}" for error in errors] or ["- None."]
    lines += ["", "## Warnings", ""]
    lines += [f"- {warning}" for warning in warnings] or ["- None."]
    lines.append("")
    return "\n".join(lines)


def load_rows(path):
    """Return (rows, error_message). Exactly one of the two is not None.

    The file is read with a hard size cap and parsed with row, field,
    and header-width caps, so malformed or hostile input fails cleanly
    with exit code 2 instead of a traceback or unbounded memory use.
    A header-only (blank) file is an input error, not a WBS verdict.
    """
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
    except FileNotFoundError:
        return None, f"{path}: file not found"
    except IsADirectoryError:
        return None, f"{path}: is a directory, not a CSV file"
    except OSError as exc:
        return None, f"{path}: cannot read file ({exc.strerror or exc})"
    if len(raw) > MAX_FILE_BYTES:
        return None, (f"{path}: file is larger than {MAX_FILE_BYTES} "
                      "bytes -- a WBS should not be; check the export")
    if not raw.strip():
        return None, (f"{path}: file is empty -- expected a CSV with "
                      "header: " + ",".join(REQUIRED_COLUMNS))
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, f"{path}: not valid UTF-8 text -- save the CSV as UTF-8"
    if "\x00" in text:
        return None, (f"{path}: cannot parse CSV (contains a NUL byte "
                      "-- this looks like a binary file, not a CSV "
                      "export)")

    csv.field_size_limit(MAX_FIELD_CHARS * 10)
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        if reader.fieldnames is None:
            return None, (f"{path}: file is empty -- expected a CSV "
                          "with header: " + ",".join(REQUIRED_COLUMNS))
        header = [(name or "").strip() for name in reader.fieldnames]
        lowered = [name.casefold() for name in header]
        if len(header) > MAX_HEADER_COLUMNS:
            return None, (f"{path}: header has {len(header)} columns "
                          f"(more than {MAX_HEADER_COLUMNS}) -- "
                          f"expected the {len(REQUIRED_COLUMNS)} "
                          "template columns")
        seen, duplicates = set(), set()
        for name in lowered:
            if name and name in seen:
                duplicates.add(name)
            seen.add(name)
        duplicates = sorted(duplicates)
        if duplicates:
            return None, (f"{path}: duplicate column(s) in header: "
                          f"{', '.join(duplicates)}")
        canonical = {name.casefold(): name for name in REQUIRED_COLUMNS}
        missing = [name for name in REQUIRED_COLUMNS
                   if name.casefold() not in lowered]
        if missing:
            return None, (f"{path}: missing column(s): "
                          f"{', '.join(missing)} (expected header: "
                          f"{','.join(REQUIRED_COLUMNS)})")
        rows = []
        for raw_row in reader:
            if None in raw_row:
                return None, (f"{path}: row {reader.line_num} has more "
                              "fields than the header -- check for an "
                              "unquoted comma")
            row = {}
            for key, value in raw_row.items():
                name = canonical.get((key or "").strip().casefold(),
                                     (key or "").strip())
                row[name] = value or ""
            for value in row.values():
                if len(value) > MAX_FIELD_CHARS:
                    return None, (f"{path}: row {reader.line_num} has a "
                                  f"field longer than "
                                  f"{MAX_FIELD_CHARS} characters -- "
                                  "shorten it; a WBS row is not a "
                                  "report")
            if any(value.strip() for value in row.values()):
                rows.append(row)
                if len(rows) > MAX_ROWS:
                    return None, (f"{path}: more than {MAX_ROWS} rows "
                                  "-- split the WBS by programme or "
                                  "phase")
        if not rows:
            return None, (f"{path}: header only -- no WBS rows yet; "
                          "add the root row (wbs_code 1) and decompose "
                          "from there")
        return rows, None
    except csv.Error as exc:
        return None, f"{path}: cannot parse CSV ({exc})"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate a work breakdown structure CSV so the "
                    "tree is sound and the leaves add up before you "
                    "baseline. Exit codes: 0 READY, 1 NOT READY, "
                    "2 usage or input error.",
        epilog=RULES_TEXT)
    parser.add_argument("csv_file", help="work breakdown structure CSV to check")
    parser.add_argument("--strict", action="store_true",
                        help="warnings also make the verdict NOT READY")
    parser.add_argument("--json", action="store_true",
                        help="print machine-readable JSON instead of text")
    parser.add_argument("--report", default=None, metavar="PATH",
                        help="also write a Markdown check report to PATH "
                             "(the only mode that writes a file; it "
                             "never overwrites the input CSV)")
    args = parser.parse_args(argv)

    if args.report and (
            os.path.realpath(args.report) == os.path.realpath(args.csv_file)
            or (os.path.exists(args.report) and os.path.exists(args.csv_file)
                and os.path.samefile(args.report, args.csv_file))):
        parser.error("--report must not overwrite the input CSV")

    rows, load_error = load_rows(args.csv_file)
    if load_error:
        print(f"ERROR: {load_error}", file=sys.stderr)
        return 2

    errors, warnings, counts = check(rows)
    result = verdict(errors, warnings, args.strict)

    if args.report:
        try:
            with open(args.report, "w", encoding="utf-8") as handle:
                handle.write(render_report(errors, warnings, counts,
                                           args.strict))
        except OSError as exc:
            print(f"ERROR: cannot write report to {args.report} "
                  f"({exc.strerror or exc})", file=sys.stderr)
            return 2

    if args.json:
        print(json.dumps({
            "verdict": result,
            "counts": counts,
            "errors": errors,
            "warnings": warnings,
        }, indent=2, allow_nan=False))
    else:
        print(render_text(errors, warnings, counts, args.strict))
    return 0 if result == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
