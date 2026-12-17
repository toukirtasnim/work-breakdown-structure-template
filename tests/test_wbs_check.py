import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import wbs_check as checker  # noqa: E402

HEADER = checker.REQUIRED_COLUMNS


def row(**overrides):
    base = {
        "wbs_code": "1.1.1", "deliverable": "Patient booking flow",
        "type": "Work package", "owner": "Tom Alvarez",
        "done_when": "Patients book and reschedule in under two minutes",
        "estimate_hours": "40", "hourly_rate": "50", "cost": "2000",
        "percent_complete": "50", "status": "In progress", "notes": "",
    }
    base.update(overrides)
    return base


def summary(code="1.1", deliverable="Booking experience", **overrides):
    base = row(wbs_code=code, deliverable=deliverable, type="Summary",
               owner="Priya Shah", done_when="", estimate_hours="",
               hourly_rate="", cost="", percent_complete="", status="")
    base.update(overrides)
    return base


def valid_wbs():
    """Root + summary + two leaves + one root leaf: READY, no warnings."""
    return [
        summary("1", "Clinic booking app", owner="Maya Chen"),
        summary("1.1"),
        row(),
        row(wbs_code="1.1.2", deliverable="Reminder messages",
            owner="Sara Lindqvist",
            done_when="Reminders sent 48 and 2 hours before appointments",
            estimate_hours="20", cost="1000", percent_complete="100",
            status="Done"),
        row(wbs_code="1.2", deliverable="Staff training pack",
            owner="Ana Costa",
            done_when="Reception leads sign off guides and exercises",
            estimate_hours="10", hourly_rate="40", cost="400",
            percent_complete="0", status="Not started"),
    ]


def check(rows):
    return checker.check(rows)


def has(messages, fragment):
    return any(fragment in message for message in messages)


class ValidWbsTests(unittest.TestCase):
    def test_valid_is_ready_no_warnings(self):
        errors, warnings, _ = check(valid_wbs())
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(checker.verdict(errors, warnings), "READY")

    def test_counts(self):
        _, _, counts = check(valid_wbs())
        self.assertEqual(counts["total_rows"], 5)
        self.assertEqual(counts["summaries"], 2)
        self.assertEqual(counts["work_packages"], 3)
        self.assertEqual(counts["max_depth"], 3)

    def test_leaf_hours_sum_leaves_only(self):
        _, _, counts = check(valid_wbs())
        self.assertEqual(counts["leaf_hours"], 70)

    def test_leaf_cost(self):
        _, _, counts = check(valid_wbs())
        self.assertEqual(counts["leaf_cost"], 3400)

    def test_weighted_percent(self):
        # (40*50 + 20*100 + 10*0) / 70 = 57.142... -> 57.1
        _, _, counts = check(valid_wbs())
        self.assertEqual(counts["weighted_percent_complete"], 57.1)

    def test_weighted_not_simple_average(self):
        rows = valid_wbs()
        rows[2]["estimate_hours"] = "80"
        rows[2]["cost"] = "4000"
        _, _, counts = check(rows)
        # (80*50 + 20*100 + 0) / 110 = 54.5, not (50+100+0)/3 = 50
        self.assertEqual(counts["weighted_percent_complete"], 54.5)

    def test_root_rollup_matches_totals(self):
        _, _, counts = check(valid_wbs())
        root = [r for r in counts["rollups"] if r["wbs_code"] == "1"][0]
        self.assertEqual(root["work_packages"], 3)
        self.assertEqual(root["leaf_hours"], 70)
        self.assertEqual(root["leaf_cost"], 3400)
        self.assertEqual(root["weighted_percent_complete"], 57.1)

    def test_branch_rollup(self):
        _, _, counts = check(valid_wbs())
        branch = [r for r in counts["rollups"] if r["wbs_code"] == "1.1"][0]
        self.assertEqual(branch["work_packages"], 2)
        self.assertEqual(branch["leaf_hours"], 60)
        self.assertEqual(branch["weighted_percent_complete"], 66.7)

    def test_by_status(self):
        _, _, counts = check(valid_wbs())
        self.assertEqual(counts["by_status"]["Done"], 1)
        self.assertEqual(counts["by_status"]["In progress"], 1)
        self.assertEqual(counts["by_status"]["Not started"], 1)
        self.assertEqual(counts["by_status"]["Deferred"], 0)

    def test_by_type(self):
        _, _, counts = check(valid_wbs())
        self.assertEqual(counts["by_type"], {"Summary": 2, "Work package": 3})

    def test_case_insensitive_enums(self):
        rows = valid_wbs()
        rows[2]["type"] = "work PACKAGE"
        rows[2]["status"] = "in PROGRESS"
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_padded_enums(self):
        rows = valid_wbs()
        rows[2]["type"] = "  Work package  "
        rows[2]["status"] = " In progress "
        errors, _, _ = check(rows)
        self.assertEqual(errors, [])

    def test_percent_sign_accepted(self):
        rows = valid_wbs()
        rows[2]["percent_complete"] = "50%"
        errors, _, counts = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(counts["weighted_percent_complete"], 57.1)

    def test_cost_derived_from_rate_when_blank(self):
        rows = valid_wbs()
        rows[2]["cost"] = ""
        errors, warnings, counts = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(counts["leaf_cost"], 3400)

    def test_cost_without_rate_accepted(self):
        rows = valid_wbs()
        rows[2]["hourly_rate"] = ""
        errors, warnings, counts = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(counts["leaf_cost"], 3400)

    def test_deferred_zero_percent_is_clean(self):
        rows = valid_wbs()
        rows[4]["status"] = "Deferred"
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_deferred_counts_in_totals(self):
        rows = valid_wbs()
        rows[4]["status"] = "Deferred"
        _, _, counts = check(rows)
        self.assertEqual(counts["leaf_hours"], 70)

    def test_summary_owner_optional(self):
        rows = valid_wbs()
        rows[1]["owner"] = ""
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_decimal_hours(self):
        rows = valid_wbs()
        rows[4]["estimate_hours"] = "12.5"
        rows[4]["cost"] = "500"
        errors, _, counts = check(rows)
        self.assertEqual(errors, [])
        self.assertEqual(counts["leaf_hours"], 72.5)

    def test_summary_line(self):
        _, _, counts = check(valid_wbs())
        self.assertEqual(
            checker.summary_line(counts),
            "5 row(s) -- 2 summaries, 3 work packages, 70 leaf hours, "
            "3,400 leaf cost, 57.1% weighted complete, max depth 3")


class CodeTests(unittest.TestCase):
    def with_code(self, code):
        rows = valid_wbs()
        rows[4]["wbs_code"] = code
        return check(rows)

    def test_missing_code(self):
        errors, _, _ = self.with_code("")
        self.assertTrue(has(errors, "missing wbs_code"))

    def test_1_0_style_rejected(self):
        errors, _, _ = self.with_code("1.0")
        self.assertTrue(has(errors, "invalid wbs_code '1.0'"))

    def test_leading_zero_rejected(self):
        errors, _, _ = self.with_code("1.01")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_root_leading_zero_rejected(self):
        errors, _, _ = self.with_code("01")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_empty_segment_rejected(self):
        errors, _, _ = self.with_code("1..2")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_trailing_dot_rejected(self):
        errors, _, _ = self.with_code("1.2.")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_non_numeric_rejected(self):
        errors, _, _ = self.with_code("1.2a")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_letter_code_rejected(self):
        errors, _, _ = self.with_code("A")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_negative_rejected(self):
        errors, _, _ = self.with_code("1.-1")
        self.assertTrue(has(errors, "invalid wbs_code"))

    def test_second_root_rejected(self):
        errors, _, _ = self.with_code("2")
        self.assertTrue(has(errors, "not under root 1"))

    def test_code_under_other_root_rejected(self):
        errors, _, _ = self.with_code("2.1")
        self.assertTrue(has(errors, "not under root 1"))

    def test_10_is_not_under_root_1(self):
        errors, _, _ = self.with_code("10")
        self.assertTrue(has(errors, "not under root 1"))

    def test_1_10_is_valid_child(self):
        rows = valid_wbs()
        for index in range(3, 11):
            rows.append(row(wbs_code=f"1.{index}",
                            deliverable=f"Deliverable number {index}"))
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertFalse(has(warnings, "numbering gap"))

    def test_duplicate_code(self):
        rows = valid_wbs()
        rows[4]["wbs_code"] = "1.1.1"
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "duplicate wbs_code"))

    def test_missing_root(self):
        errors, _, _ = check(valid_wbs()[1:])
        self.assertTrue(has(errors, "no root row"))

    def test_root_must_be_summary(self):
        rows = valid_wbs()
        rows[0] = row(wbs_code="1", deliverable="Whole project")
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "root must be a Summary"))

    def test_orphan(self):
        rows = valid_wbs()
        rows[4]["wbs_code"] = "1.9.1"
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "orphan -- parent 1.9 is missing"))

    def test_deep_orphan_names_immediate_parent(self):
        rows = valid_wbs()
        rows[4]["wbs_code"] = "1.1.9.1"
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "parent 1.1.9 is missing"))

    def test_numbering_gap_warning(self):
        rows = valid_wbs()
        rows[3]["wbs_code"] = "1.1.3"
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "missing 1.1.2"))

    def test_gap_at_start_warning(self):
        rows = valid_wbs()
        rows[2]["wbs_code"] = "1.1.2"
        rows[3]["wbs_code"] = "1.1.3"
        _, warnings, _ = check(rows)
        self.assertTrue(has(warnings, "missing 1.1.1"))

    def test_depth_over_four_warning(self):
        rows = valid_wbs() + [
            summary("1.3", "Deep branch"),
            summary("1.3.1", "Deeper branch"),
            summary("1.3.1.1", "Deepest branch"),
            row(wbs_code="1.3.1.1.1", deliverable="Very deep leaf"),
            row(wbs_code="1.3.1.1.2", deliverable="Second deep leaf"),
        ]
        errors, warnings, counts = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "depth 5 is over 4"))
        self.assertEqual(counts["max_depth"], 5)


class StructureTests(unittest.TestCase):
    def test_summary_no_children(self):
        rows = valid_wbs() + [summary("1.3", "Empty branch")]
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "Summary row has no children"))

    def test_summary_single_child_warning(self):
        rows = valid_wbs() + [
            summary("1.3", "Thin branch"),
            row(wbs_code="1.3.1", deliverable="Only child leaf"),
        ]
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "single child"))

    def test_work_package_with_children(self):
        rows = valid_wbs()
        rows[4]["wbs_code"] = "1.2"
        rows.append(row(wbs_code="1.2.1", deliverable="Child of leaf"))
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "Work package has children"))

    def test_no_work_packages(self):
        errors, _, _ = check([summary("1", "Root"),
                              summary("1.1"), summary("1.2", "Other")])
        self.assertTrue(has(errors, "no Work package rows"))

    def test_invalid_type(self):
        rows = valid_wbs()
        rows[2]["type"] = "Phase"
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "invalid type 'Phase'"))

    def test_blank_type(self):
        rows = valid_wbs()
        rows[2]["type"] = ""
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "invalid type ''"))

    def test_missing_deliverable(self):
        rows = valid_wbs()
        rows[2]["deliverable"] = ""
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "missing deliverable"))

    def test_duplicate_deliverable_warning(self):
        rows = valid_wbs()
        rows[3]["deliverable"] = rows[2]["deliverable"]
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "duplicate deliverable"))


class SummaryCarriesNumbersTests(unittest.TestCase):
    def carries(self, field, value):
        rows = valid_wbs()
        rows[1][field] = value
        return check(rows)

    def test_summary_hours_error(self):
        errors, _, _ = self.carries("estimate_hours", "60")
        self.assertTrue(has(errors, "Summary row carries estimate_hours"))

    def test_summary_rate_error(self):
        errors, _, _ = self.carries("hourly_rate", "50")
        self.assertTrue(has(errors, "Summary row carries hourly_rate"))

    def test_summary_cost_error(self):
        errors, _, _ = self.carries("cost", "3000")
        self.assertTrue(has(errors, "Summary row carries cost"))

    def test_summary_percent_error(self):
        errors, _, _ = self.carries("percent_complete", "50")
        self.assertTrue(has(errors, "Summary row carries percent_complete"))

    def test_summary_status_error(self):
        errors, _, _ = self.carries("status", "In progress")
        self.assertTrue(has(errors, "Summary row carries status"))

    def test_summary_numbers_not_in_leaf_totals(self):
        rows = valid_wbs()
        rows[1]["estimate_hours"] = "999"
        rows[1]["cost"] = "99999"
        _, _, counts = check(rows)
        self.assertEqual(counts["leaf_hours"], 70)
        self.assertEqual(counts["leaf_cost"], 3400)


class LeafFieldTests(unittest.TestCase):
    def mutate(self, field, value, index=2):
        rows = valid_wbs()
        rows[index][field] = value
        return check(rows)

    def test_leaf_missing_owner(self):
        errors, _, _ = self.mutate("owner", "")
        self.assertTrue(has(errors, "missing owner"))

    def test_leaf_missing_done_when(self):
        errors, _, _ = self.mutate("done_when", "")
        self.assertTrue(has(errors, "missing done_when"))

    def test_leaf_missing_estimate(self):
        errors, _, _ = self.mutate("estimate_hours", "")
        self.assertTrue(has(errors, "missing estimate_hours"))

    def test_leaf_missing_percent(self):
        errors, _, _ = self.mutate("percent_complete", "")
        self.assertTrue(has(errors, "missing percent_complete"))

    def test_leaf_invalid_status(self):
        errors, _, _ = self.mutate("status", "Doing")
        self.assertTrue(has(errors, "invalid status 'Doing'"))

    def test_leaf_blank_status(self):
        errors, _, _ = self.mutate("status", "")
        self.assertTrue(has(errors, "invalid status ''"))

    def test_vague_owner_team(self):
        errors, warnings, _ = self.mutate("owner", "team")
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "vague owner 'team'"))

    def test_vague_owner_padded_tbd(self):
        _, warnings, _ = self.mutate("owner", "  TBD ")
        self.assertTrue(has(warnings, "vague owner"))

    def test_vague_owner_unassigned(self):
        _, warnings, _ = self.mutate("owner", "unassigned")
        self.assertTrue(has(warnings, "vague owner"))

    def test_short_done_when_warning(self):
        errors, warnings, _ = self.mutate("done_when", "done")
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "done_when is 4 characters"))

    def test_no_rate_no_cost_warning(self):
        rows = valid_wbs()
        rows[2]["hourly_rate"] = ""
        rows[2]["cost"] = ""
        errors, warnings, counts = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "neither hourly_rate nor cost"))
        self.assertEqual(counts["leaf_cost"], 1400)


class NumberTests(unittest.TestCase):
    def mutate(self, field, value, index=2):
        rows = valid_wbs()
        rows[index][field] = value
        return check(rows)

    def test_hours_not_a_number(self):
        errors, _, _ = self.mutate("estimate_hours", "forty")
        self.assertTrue(has(errors, "estimate_hours 'forty' is not a plain number in range"))

    def test_hours_with_comma_rejected(self):
        errors, _, _ = self.mutate("estimate_hours", "1,000")
        self.assertTrue(has(errors, "is not a plain number in range"))

    def test_cost_with_currency_rejected(self):
        errors, _, _ = self.mutate("cost", "$2000")
        self.assertTrue(has(errors, "cost '$2000' is not a plain number in range"))

    def test_nan_rejected(self):
        errors, _, _ = self.mutate("estimate_hours", "nan")
        self.assertTrue(has(errors, "is not a plain number in range"))

    def test_inf_rejected(self):
        errors, _, _ = self.mutate("cost", "inf")
        self.assertTrue(has(errors, "is not a plain number in range"))

    def test_zero_hours_error(self):
        errors, _, _ = self.mutate("estimate_hours", "0")
        self.assertTrue(has(errors, "estimate_hours must be above zero"))

    def test_negative_hours_error(self):
        errors, _, _ = self.mutate("estimate_hours", "-5")
        self.assertTrue(has(errors, "estimate_hours must be above zero"))

    def test_negative_rate_error(self):
        errors, _, _ = self.mutate("hourly_rate", "-1")
        self.assertTrue(has(errors, "hourly_rate must be at or above zero"))

    def test_negative_cost_error(self):
        errors, _, _ = self.mutate("cost", "-1")
        self.assertTrue(has(errors, "cost must be at or above zero"))

    def test_percent_over_100(self):
        errors, _, _ = self.mutate("percent_complete", "120")
        self.assertTrue(has(errors, "outside 0 to 100"))

    def test_percent_negative(self):
        errors, _, _ = self.mutate("percent_complete", "-1")
        self.assertTrue(has(errors, "outside 0 to 100"))

    def test_cost_mismatch(self):
        errors, _, _ = self.mutate("cost", "999")
        self.assertTrue(has(errors, "does not equal"))

    def test_cost_within_one_rounding(self):
        errors, _, _ = self.mutate("cost", "2000.99")
        self.assertEqual(errors, [])

    def test_cost_within_half_percent(self):
        errors, _, _ = self.mutate("cost", "2009")
        self.assertEqual(errors, [])

    def test_cost_beyond_half_percent(self):
        errors, _, _ = self.mutate("cost", "2011")
        self.assertTrue(has(errors, "does not equal"))

    def test_estimate_under_8_warning(self):
        rows = valid_wbs()
        rows[2]["estimate_hours"] = "4"
        rows[2]["cost"] = "200"
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "outside the 8-80"))

    def test_estimate_over_80_warning(self):
        rows = valid_wbs()
        rows[2]["estimate_hours"] = "120"
        rows[2]["cost"] = "6000"
        errors, warnings, _ = check(rows)
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "outside the 8-80"))

    def test_estimate_exactly_8_clean(self):
        rows = valid_wbs()
        rows[2]["estimate_hours"] = "8"
        rows[2]["cost"] = "400"
        _, warnings, _ = check(rows)
        self.assertFalse(has(warnings, "8-80"))

    def test_estimate_exactly_80_clean(self):
        rows = valid_wbs()
        rows[2]["estimate_hours"] = "80"
        rows[2]["cost"] = "4000"
        _, warnings, _ = check(rows)
        self.assertFalse(has(warnings, "8-80"))


class StatusPercentTests(unittest.TestCase):
    def mutate(self, status, percent):
        rows = valid_wbs()
        rows[2]["status"] = status
        rows[2]["percent_complete"] = percent
        return check(rows)

    def test_done_not_100(self):
        errors, _, _ = self.mutate("Done", "80")
        self.assertTrue(has(errors, "status Done but percent_complete is 80"))

    def test_not_started_with_progress(self):
        errors, _, _ = self.mutate("Not started", "20")
        self.assertTrue(has(errors, "status Not started"))

    def test_in_progress_zero(self):
        errors, _, _ = self.mutate("In progress", "0")
        self.assertTrue(has(errors, "status In progress"))

    def test_in_progress_100(self):
        errors, _, _ = self.mutate("In progress", "100")
        self.assertTrue(has(errors, "status In progress"))

    def test_deferred_with_progress_warning(self):
        errors, warnings, _ = self.mutate("Deferred", "30")
        self.assertEqual(errors, [])
        self.assertTrue(has(warnings, "Deferred work package"))

    def test_done_100_clean(self):
        errors, warnings, _ = self.mutate("Done", "100")
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])


class VerdictAndRenderTests(unittest.TestCase):
    def test_strict_fails_on_warning(self):
        rows = valid_wbs()
        rows[2]["owner"] = "team"
        errors, warnings, _ = check(rows)
        self.assertEqual(checker.verdict(errors, warnings), "READY")
        self.assertEqual(checker.verdict(errors, warnings, strict=True),
                         "NOT READY")

    def test_render_text_ready(self):
        errors, warnings, counts = check(valid_wbs())
        text = checker.render_text(errors, warnings, counts)
        self.assertTrue(text.startswith("READY: 5 row(s)"))
        self.assertIn("Safe to baseline", text)

    def test_render_report_rollups(self):
        errors, warnings, counts = check(valid_wbs())
        report = checker.render_report(errors, warnings, counts)
        self.assertIn("**Verdict: READY**", report)
        self.assertIn("| 1 | 3 | 70 | 3,400 | 57.1% |", report)
        self.assertIn("- None.", report)


def write_csv(path, rows, header=HEADER):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=header,
                                lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class LoadRowsTests(unittest.TestCase):
    def load_text(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wbs.csv")
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
            return checker.load_rows(path)

    def test_missing_file(self):
        rows, error = checker.load_rows("/nonexistent/wbs.csv")
        self.assertIsNone(rows)
        self.assertIn("file not found", error)

    def test_directory(self):
        rows, error = checker.load_rows(str(ROOT))
        self.assertIsNone(rows)
        self.assertIn("is a directory", error)

    def test_empty_file(self):
        rows, error = self.load_text("")
        self.assertIsNone(rows)
        self.assertIn("file is empty", error)

    def test_header_only(self):
        rows, error = self.load_text(",".join(HEADER) + "\n")
        self.assertIsNone(rows)
        self.assertIn("header only", error)

    def test_missing_column(self):
        rows, error = self.load_text("wbs_code,deliverable\n1,Root\n")
        self.assertIsNone(rows)
        self.assertIn("missing column(s)", error)

    def test_duplicate_header(self):
        header = HEADER + ["status"]
        rows, error = self.load_text(",".join(header) + "\n")
        self.assertIsNone(rows)
        self.assertIn("duplicate column(s)", error)

    def test_extra_fields_row(self):
        text = ",".join(HEADER) + "\n1,Root,Summary,,,,,,,,,extra,more\n"
        rows, error = self.load_text(text)
        self.assertIsNone(rows)
        self.assertIn("more fields than the header", error)

    def test_extra_column_ignored(self):
        # Excel exports carry the Flag column; the checker ignores it.
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wbs.csv")
            rows = [dict(r, Flag="OK") for r in valid_wbs()]
            write_csv(path, rows, header=HEADER + ["Flag"])
            loaded, error = checker.load_rows(path)
        self.assertIsNone(error)
        errors, warnings, _ = check(loaded)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_header_case_insensitive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wbs.csv")
            write_csv(path, valid_wbs(),
                      header=[name.upper() for name in HEADER])
            # DictWriter wrote empty values under upper keys; rewrite raw.
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow([name.upper() for name in HEADER])
            for entry in valid_wbs():
                writer.writerow([entry[name] for name in HEADER])
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(buffer.getvalue())
            loaded, error = checker.load_rows(path)
        self.assertIsNone(error)
        self.assertEqual(len(loaded), 5)

    def test_bom_accepted(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(HEADER)
        for entry in valid_wbs():
            writer.writerow([entry[name] for name in HEADER])
        rows, error = self.load_text("\ufeff" + buffer.getvalue())
        self.assertIsNone(error)
        self.assertEqual(len(rows), 5)

    def test_nul_byte_rejected(self):
        rows, error = self.load_text(",".join(HEADER) + "\n1,Ro\x00ot\n")
        self.assertIsNone(rows)
        self.assertIn("NUL byte", error)

    def test_oversized_field_rejected(self):
        rows = valid_wbs()
        rows[0]["notes"] = "x" * (checker.MAX_FIELD_CHARS + 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wbs.csv")
            write_csv(path, rows)
            loaded, error = checker.load_rows(path)
        self.assertIsNone(loaded)
        self.assertIn("field longer than", error)

    def test_huge_header_rejected(self):
        header = HEADER + [f"extra{i}" for i in range(200)]
        rows, error = self.load_text(",".join(header) + "\n")
        self.assertIsNone(rows)
        self.assertIn("header has", error)

    def test_blank_lines_skipped(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(HEADER)
        for entry in valid_wbs():
            writer.writerow([entry[name] for name in HEADER])
        rows, error = self.load_text(buffer.getvalue() + "\n\n")
        self.assertIsNone(error)
        self.assertEqual(len(rows), 5)


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "wbs_check.py"), *args],
            capture_output=True, text=True)

    def test_clean_example_ready(self):
        result = self.run_cli(
            str(ROOT / "examples" / "clean-work-breakdown-structure.csv"))
        self.assertEqual(result.returncode, 0)
        self.assertIn("READY: 14 row(s) -- 4 summaries, 10 work "
                      "packages, 348 leaf hours, 20,700 leaf cost, "
                      "54.6% weighted complete, max depth 3",
                      result.stdout)

    def test_broken_example_not_ready(self):
        result = self.run_cli(
            str(ROOT / "examples" / "broken-work-breakdown-structure.csv"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("NOT READY: 15 row(s)", result.stdout)
        self.assertEqual(result.stdout.count("  ERROR:"), 23)
        self.assertEqual(result.stdout.count("  WARNING:"), 12)

    def test_blank_example_exit_2(self):
        result = self.run_cli(
            str(ROOT / "examples" / "blank-work-breakdown-structure.csv"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("header only", result.stderr)

    def test_missing_file_exit_2(self):
        result = self.run_cli("/nonexistent/wbs.csv")
        self.assertEqual(result.returncode, 2)

    def test_directory_exit_2(self):
        result = self.run_cli(str(ROOT / "examples"))
        self.assertEqual(result.returncode, 2)

    def test_json_output(self):
        result = self.run_cli(
            str(ROOT / "examples" / "clean-work-breakdown-structure.csv"),
            "--json")
        self.assertEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["verdict"], "READY")
        self.assertEqual(payload["counts"]["leaf_hours"], 348)
        self.assertEqual(payload["counts"]["weighted_percent_complete"],
                         54.6)
        self.assertEqual(len(payload["counts"]["rollups"]), 4)

    def test_strict_clean_still_ready(self):
        result = self.run_cli(
            str(ROOT / "examples" / "clean-work-breakdown-structure.csv"),
            "--strict")
        self.assertEqual(result.returncode, 0)

    def test_report_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = os.path.join(tmp, "report.md")
            result = self.run_cli(
                str(ROOT / "examples" /
                    "clean-work-breakdown-structure.csv"),
                "--report", report)
            self.assertEqual(result.returncode, 0)
            text = Path(report).read_text(encoding="utf-8")
        self.assertIn("# Work breakdown structure check", text)
        self.assertIn("| 1 | 10 | 348 | 20,700 | 54.6% |", text)

    def test_report_refuses_overwrite_input(self):
        path = str(ROOT / "examples" / "clean-work-breakdown-structure.csv")
        result = self.run_cli(path, "--report", path)
        self.assertEqual(result.returncode, 2)

    def test_report_refuses_symlink_to_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "wbs.csv")
            write_csv(target, valid_wbs())
            link = os.path.join(tmp, "link.md")
            os.symlink(target, link)
            result = self.run_cli(target, "--report", link)
            self.assertEqual(result.returncode, 2)
            self.assertIn("must not overwrite", result.stderr)

    def test_help_lists_rules(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("root is a single Summary row", result.stdout)
        self.assertIn("--strict", result.stdout)

    def test_no_args_exit_2(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)

    def test_root_csv_matches_clean_example(self):
        root_csv = (ROOT / "work-breakdown-structure.csv").read_bytes()
        clean = (ROOT / "examples" /
                 "clean-work-breakdown-structure.csv").read_bytes()
        self.assertEqual(root_csv, clean)


class HostileInputTests(unittest.TestCase):
    def test_huge_segment_is_named_error_not_huge_output(self):
        rows = valid_wbs()
        rows.append(row(wbs_code="1.1000000", deliverable="Far away"))
        errors, warnings, _ = check(rows)
        self.assertTrue(has(errors, "at most 6 digits"))
        self.assertLess(sum(len(w) for w in warnings), 2000)

    def test_5000_digit_segment_no_traceback(self):
        rows = valid_wbs()
        rows.append(row(wbs_code="1." + "9" * 5000, deliverable="Far"))
        errors, _, _ = check(rows)
        self.assertTrue(has(errors, "at most 6 digits"))

    def test_gap_warning_is_bounded(self):
        rows = [summary("1", "Root"),
                row(wbs_code="1.999999", deliverable="Last")]
        _, warnings, _ = check(rows)
        gap = [w for w in warnings if "numbering gap" in w]
        self.assertEqual(len(gap), 1)
        self.assertIn("more", gap[0])
        self.assertLess(len(gap[0]), 500)

    def test_overflow_magnitudes_rejected(self):
        rows = valid_wbs()
        rows[2]["estimate_hours"] = "1e308"
        rows[2]["hourly_rate"] = "1e308"
        rows[2]["cost"] = ""
        errors, _, counts = check(rows)
        self.assertTrue(errors)
        self.assertTrue(all(
            counts[k] == counts[k] and abs(counts[k]) != float("inf")
            for k in ("leaf_hours", "leaf_cost")))

    def test_summary_status_not_counted_by_status(self):
        rows = valid_wbs()
        rows[0]["status"] = "In progress"
        _, _, counts = check(rows)
        self.assertEqual(counts["by_status"]["In progress"], 1)


if __name__ == "__main__":
    unittest.main()
