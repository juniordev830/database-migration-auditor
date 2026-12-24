"""Regression tests for an outer WHERE, not a WHERE inside a subquery."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from audit import audit
from sql_risk_engine import audit_sql

ROOT = Path(__file__).resolve().parents[1]


class NestedFiltersTests(unittest.TestCase):
    def test_subquery_where_does_not_filter_outer_write(self):
        cases = [
            ("UPDATE documents SET code=(SELECT max(code) FROM records WHERE active=1);",
             "update without WHERE", "DML-UPDATE-ALL"),
            ("UPDATE documents SET code=coalesce((SELECT code FROM records WHERE active=1), 0);",
             "update without WHERE", "DML-UPDATE-ALL"),
            ("DELETE FROM documents USING (SELECT code FROM records WHERE active=1) AS r;",
             "delete without WHERE", "DML-DELETE-ALL"),
        ]
        for sql, reason, rule in cases:
            with self.subTest(sql=sql):
                legacy = audit(sql)[0]
                advanced = audit_sql(sql)[0]
                self.assertEqual((legacy["severity"], legacy["reason"]), ("high", reason))
                self.assertEqual((advanced.severity, advanced.rule_id), ("high", rule))

    def test_outer_where_still_works_after_subquery_and_quoted_parentheses(self):
        cases = [
            "UPDATE documents SET code=(SELECT max(code) FROM records WHERE active=1) WHERE id=2;",
            "UPDATE documents SET text='(' WHERE id IN (SELECT id FROM records WHERE active=1);",
            'UPDATE documents SET "(" = 0 WHERE id=1;',
            "DELETE FROM documents USING (SELECT id FROM records WHERE active=1) AS r WHERE documents.id=r.id;",
        ]
        for sql in cases:
            with self.subTest(sql=sql):
                self.assertEqual(audit(sql)[0]["severity"], "medium")
                self.assertEqual(audit_sql(sql)[0].rule_id, "DML-WRITE")

    def test_outer_tautology_checked_by_advanced_engine(self):
        sql = "UPDATE documents SET code=(SELECT max(code) FROM records WHERE active=1) WHERE TRUE;"
        self.assertEqual(audit_sql(sql)[0].rule_id, "DML-UPDATE-ALL")

    def test_both_cli_gates_and_redacted_reports(self):
        sql = ("-- fictional migration\n"
               "UPDATE documents SET code=(SELECT code FROM records WHERE text='DEMO_PRIVATE_LITERAL');\n")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "V1__fictional.sql"
            path.write_text(sql, encoding="utf-8")
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            for script in ("audit.py", "advanced_audit.py"):
                for format_name in ("counts", "sarif", "json"):
                    with self.subTest(script=script, format=format_name):
                        result = subprocess.run(
                            [sys.executable, str(ROOT / script), str(path), "--format", format_name],
                            capture_output=True, text=True,
                        )
                        self.assertEqual(result.returncode, 2, result.stderr)
                        self.assertNotIn("DEMO_PRIVATE_LITERAL", result.stdout + result.stderr)
                        report = json.loads(result.stdout)
                        if format_name == "counts":
                            self.assertEqual(report["counts"], {"high": 1, "medium": 0, "low": 0})
                        elif format_name == "sarif":
                            finding = report["runs"][0]["results"][0]
                            self.assertEqual(finding["level"], "error")
                            self.assertEqual(finding["locations"][0]["physicalLocation"]["region"]["startLine"], 2)
                        else:
                            self.assertEqual(report["findings"][0]["severity"], "high")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)


if __name__ == "__main__":
    unittest.main()
