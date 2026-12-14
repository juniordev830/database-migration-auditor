"""Rule aggregates are shareable without including SQL source information."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "advanced_audit.py"


class RuleCountsCliTests(unittest.TestCase):
    def run_audit(self, sql, *args):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "V1__fictional-notebook.sql"
            source.write_text(sql, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), str(source), *args],
                capture_output=True, text=True, timeout=10,
            )

    def test_rule_counts_match_full_report_without_exposing_source(self):
        sql = ("CREATE TABLE fictional_alpha (id int);\n"
               "CREATE TABLE fictional_beta (id int);\n"
               "CREATE INDEX fictional_index ON fictional_beta (id);\n")
        full = self.run_audit(sql, "--fail-on", "medium")
        grouped = self.run_audit(sql, "--format", "rule-counts", "--fail-on", "medium")
        self.assertEqual(full.returncode, 2, full.stderr)
        self.assertEqual(grouped.returncode, 2, grouped.stderr)
        self.assertEqual(grouped.stderr, "")
        full_report = json.loads(full.stdout)
        report = json.loads(grouped.stdout)
        self.assertEqual(set(report), {"version", "total", "counts", "rules"})
        self.assertEqual(report["version"], 1)
        self.assertEqual(report["total"], full_report["total"])
        self.assertEqual(report["counts"], full_report["counts"])
        expected = {}
        for finding in full_report["findings"]:
            rule = finding["rule_id"]
            expected[rule] = expected.get(rule, 0) + 1
        self.assertEqual(sorted(expected.values()), [1, 2])
        self.assertEqual(report["rules"], expected)
        self.assertEqual(list(report["rules"]), sorted(expected))
        self.assertNotIn("fictional", grouped.stdout)
        self.assertNotIn("statement", grouped.stdout)

    def test_rule_counts_includes_empty_mapping_for_no_findings(self):
        result = self.run_audit("-- nota fictícia sem instruções\n", "--format", "rule-counts")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "version": 1, "total": 0,
            "counts": {"high": 0, "medium": 0, "low": 0}, "rules": {},
        })

    def test_report_severity_filter_does_not_weaken_exit_threshold(self):
        sql = ("CREATE TABLE fictional_alpha (id int);\n"
               "CREATE INDEX fictional_index ON fictional_alpha (id);\n")
        filtered = self.run_audit(sql, "--format", "rule-counts", "--report-min-severity", "medium")
        self.assertEqual(filtered.returncode, 0, filtered.stderr)
        report = json.loads(filtered.stdout)
        self.assertEqual(report["total"], 1)
        self.assertEqual(report["counts"], {"high": 0, "medium": 1, "low": 0})
        self.assertEqual(list(report["rules"].values()), [1])

        hidden = self.run_audit(sql, "--format", "counts", "--report-min-severity", "high",
                                "--fail-on", "medium")
        self.assertEqual(hidden.returncode, 2, hidden.stderr)
        self.assertEqual(hidden.stderr, "")
        self.assertEqual(json.loads(hidden.stdout)["total"], 0)

        invalid = self.run_audit(sql, "--report-min-severity", "none")
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(invalid.stdout, "")
