import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import sql_lexer

from migration_plan import Migration, audit_plan, load_migrations
from advanced_audit import main, render

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "advanced_audit.py"


class MigrationPlanTests(unittest.TestCase):
    def test_flyway_and_numeric_versions(self):
        self.assertEqual(Migration("V1__init.sql", "").version, (1,))
        self.assertEqual(Migration("V2_3__add_column.sql", "").version, (2, 3))
        self.assertEqual(Migration("12_update.sql", "").version, (12,))
        self.assertEqual(Migration("notes.sql", "").version, None)

    def test_invalid_migration_name_and_content(self):
        with self.assertRaises(ValueError):
            Migration("README.md", "SELECT 1")
        with self.assertRaises(TypeError):
            Migration("V1__init.sql", None)

    def test_duplicate_version_is_high_risk(self):
        files = [
            Migration("V1__users.sql", "CREATE TABLE users(id int)"),
            Migration("V1__orders.sql", "CREATE TABLE orders(id int)"),
        ]
        findings = audit_plan(files)
        self.assertIn("PLAN-DUPLICATE-VERSION", [f.rule_id for f in findings])

    def test_out_of_order_version_is_medium_risk(self):
        files = [
            Migration("V3__third.sql", "SELECT 1"),
            Migration("V2__second.sql", "SELECT 2"),
        ]
        findings = audit_plan(files)
        self.assertIn("PLAN-OUT-OF-ORDER", [f.rule_id for f in findings])
        self.assertNotIn("PLAN-OUT-OF-ORDER",
                         [f.rule_id for f in audit_plan(files, check_order=False)])

    def test_repeated_table_creation_is_flagged(self):
        files = [
            Migration("V1__first.sql", "CREATE TABLE customers(id int)"),
            Migration("V2__second.sql", "CREATE TABLE customers(id int)"),
        ]
        findings = audit_plan(files)
        self.assertIn("PLAN-DUPLICATE-TABLE", [f.rule_id for f in findings])

    def test_drop_then_recreate_is_not_duplicate(self):
        files = [
            Migration("V1__first.sql", "CREATE TABLE customers(id int)"),
            Migration("V2__second.sql", "DROP TABLE customers; CREATE TABLE customers(id int)"),
        ]
        findings = audit_plan(files)
        self.assertNotIn("PLAN-DUPLICATE-TABLE", [f.rule_id for f in findings])

    def test_drop_list_clears_only_the_named_tables(self):
        files = [
            Migration(
                "V1__initial.sql",
                'CREATE TABLE public.customers(id int); '
                'CREATE TABLE "public"."orders,archive"(id int); '
                'CREATE TABLE untouched(id int);',
            ),
            Migration(
                "V2__recreate.sql",
                'DROP TABLE IF EXISTS public.customers, "public"."orders,archive" CASCADE; '
                'CREATE TABLE public.customers(id int); '
                'CREATE TABLE "public"."orders,archive"(id int); '
                'CREATE TABLE untouched(id int);',
            ),
        ]
        repeated = [f.reason for f in audit_plan(files) if f.rule_id == "PLAN-DUPLICATE-TABLE"]
        self.assertEqual(repeated, ["table created more than once: untouched"])

    def test_quoted_schema_qualified_table_names(self):
        files = [
            Migration("V1__first.sql", 'CREATE TABLE "public"."Customers"(id int)'),
            Migration("V2__second.sql", 'CREATE TABLE "public"."Customers"(id int)'),
        ]
        findings = audit_plan(files)
        self.assertIn("PLAN-DUPLICATE-TABLE", [f.rule_id for f in findings])

    def test_literal_dot_in_table_name_is_not_a_schema_separator(self):
        files = [
            Migration("V1__initial.sql", 'CREATE TABLE "archive.users"(id int)'),
            Migration("V2__schema.sql", "CREATE TABLE archive.users(id int)"),
            Migration("V3__drop_literal.sql", 'DROP TABLE "archive.users"'),
            Migration("V4__repeat_schema.sql", "CREATE TABLE archive.users(id int)"),
        ]
        repeats = [finding.file for finding in audit_plan(files)
                   if finding.rule_id == "PLAN-DUPLICATE-TABLE"]
        self.assertEqual(repeats, ["V4__repeat_schema.sql"])

    def test_duplicate_file_path_is_flagged(self):
        file = Migration("V1__init.sql", "SELECT 1")
        findings = audit_plan([file, file])
        self.assertIn("PLAN-DUPLICATE-FILE", [f.rule_id for f in findings])

    def test_lex_error_does_not_crash_plan_analysis(self):
        findings = audit_plan([Migration("V1__bad.sql", "SELECT 'broken")])
        self.assertEqual([f.rule_id for f in findings], ["LEX-ERROR"])

    def test_tokenizes_each_migration_only_once(self):
        files = [
            Migration("V1__first.sql", "CREATE TABLE samples(id int);"),
            Migration("V1__second.sql", "CREATE TABLE samples(id int);"),
        ]
        with patch("sql_lexer.tokenize", wraps=sql_lexer.tokenize) as tokenize:
            findings = audit_plan(files)
        self.assertEqual(tokenize.call_count, len(files))
        self.assertIn("PLAN-DUPLICATE-VERSION", [f.rule_id for f in findings])
        self.assertIn("PLAN-DUPLICATE-TABLE", [f.rule_id for f in findings])

    def test_file_count_limit(self):
        with self.assertRaises(ValueError):
            audit_plan([Migration("V1__x.sql", "")] * 1001)

    def test_load_migrations_reads_utf8_and_checks_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "V1__data.sql"
            file.write_text("SELECT 'café';", encoding="utf-8")
            migrations = load_migrations([str(file)])
            self.assertEqual(len(migrations), 1)
            self.assertIn("café", migrations[0].sql)
            with self.assertRaises(ValueError):
                load_migrations([str(file)], max_bytes=5)
            with self.assertRaises(ValueError):
                load_migrations([])
            with self.assertRaises(ValueError):
                load_migrations([str(file)], max_bytes=0)

    def test_loader_rejects_noninteger_or_boolean_byte_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            sql = Path(directory) / "V1__x.sql"
            sql.write_text("SELECT 1", encoding="utf-8")
            for limit in (False, True, None, "2048", 1.5, float("nan")):
                with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "file size limit"):
                    load_migrations([str(sql)], max_bytes=limit)

    def test_loader_enforces_raw_byte_limit_for_multibyte_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            sql = Path(directory) / "V1__utf8.sql"
            sql.write_text("-- Ação\nSELECT 1;", encoding="utf-8")
            size = len(sql.read_bytes())
            self.assertEqual(load_migrations([str(sql)], max_bytes=size)[0].sql,
                             sql.read_text(encoding="utf-8"))
            with self.assertRaisesRegex(ValueError, "size limit"):
                load_migrations([str(sql)], max_bytes=size - 1)
            sql.write_bytes(b"SELECT \xff;")
            with self.assertRaisesRegex(ValueError, "cannot read migration"):
                load_migrations([str(sql)])

    def test_missing_file_is_readable_error(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            load_migrations(["nonexistent.sql"])

    def test_all_report_formats_render(self):
        findings = audit_plan([Migration("V1__users.sql", "DROP TABLE users")])
        for format_name in ("json", "sarif", "csv", "markdown", "summary"):
            with self.subTest(format=format_name):
                self.assertTrue(render(findings, format_name))
        with self.assertRaises(ValueError):
            render(findings, "unsupported")

    def test_cli_json_and_fail_thresholds(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "V1__users.sql"
            file.write_text("DROP TABLE users;", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(file)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["counts"]["high"], 1)
            allowed = subprocess.run(
                [sys.executable, str(SCRIPT), str(file), "--fail-on", "none"],
                capture_output=True, text=True)
            self.assertEqual(allowed.returncode, 0)

    def test_cli_counts_omits_details_and_preserves_failure_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "V1__example.sql"
            file.write_text("CREATE TABLE example(id int); DROP TABLE example;", encoding="utf-8")
            command = [sys.executable, str(SCRIPT), str(file)]
            detailed = subprocess.run(command, capture_output=True, text=True)
            report = json.loads(detailed.stdout)
            result = subprocess.run([*command, "--format", "counts"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stderr, "")
            self.assertEqual(json.loads(result.stdout), {
                "version": 1, "total": report["total"], "counts": report["counts"],
            })
            permitted = subprocess.run([*command, "--format", "counts", "--fail-on", "none"],
                                       capture_output=True, text=True)
            self.assertEqual(permitted.returncode, 0)
            self.assertEqual(permitted.stdout, result.stdout)

    def test_cli_sarif_and_output_file(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "V1__users.sql"
            output = Path(directory) / "report.sarif"
            file.write_text("CREATE TABLE users(id int);", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(file), "--format", "sarif",
                 "--output", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertEqual(json.loads(output.read_text())["version"], "2.1.0")

    def test_cli_reports_create_statement_position_for_repeated_table(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "V1__first.sql"
            second = root / "V2__second.sql"
            first.write_text("CREATE TABLE imaginary (id INT);", encoding="utf-8")
            second.write_text("SELECT 1;\nSELECT 2;   CREATE TABLE imaginary (id INT);",
                              encoding="utf-8")

            for fmt in ("json", "sarif", "csv"):
                with self.subTest(format=fmt):
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), first.name, second.name, first.name,
                         "--format", fmt],
                        cwd=root, capture_output=True, text=True, check=False)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stderr, "")
                    if fmt == "json":
                        records = [
                            (f["rule_id"], f["file"], f["line"], f["column"])
                            for f in json.loads(result.stdout)["findings"]]
                    elif fmt == "sarif":
                        records = []
                        for finding in json.loads(result.stdout)["runs"][0]["results"]:
                            location = finding["locations"][0]["physicalLocation"]
                            records.append((finding["ruleId"], location["artifactLocation"]["uri"],
                                            location["region"]["startLine"],
                                            location["region"]["startColumn"]))
                    else:
                        records = [
                            (f["rule_id"], f["file"], int(f["line"]), int(f["column"]))
                            for f in csv.DictReader(result.stdout.splitlines())]
                    self.assertIn(("PLAN-DUPLICATE-TABLE", second.name, 2, 13), records)
                    self.assertIn(("PLAN-DUPLICATE-FILE", first.name, 1, 1), records)

    def test_cli_detects_aliases_without_confusing_equal_file_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "alpha.sql"
            second = root / "beta.sql"
            first.write_text("SELECT 1;", encoding="utf-8")
            second.write_text("SELECT 1;", encoding="utf-8")
            hardlink = root / "mesmo-arquivo.sql"
            hardlink.hardlink_to(first)

            def audit(*inputs):
                return subprocess.run(
                    [sys.executable, str(SCRIPT), *inputs],
                    cwd=root, capture_output=True, text=True, check=False)

            for alias in (str(first), hardlink.name):
                with self.subTest(alias=alias):
                    result = audit(first.name, alias)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    findings = json.loads(result.stdout)["findings"]
                    repeated = [f for f in findings if f["rule_id"] == "PLAN-DUPLICATE-FILE"]
                    self.assertEqual([f["file"] for f in repeated], [alias])

            distinct = audit(first.name, second.name)
            self.assertEqual(distinct.returncode, 0, distinct.stdout)
            self.assertNotIn("PLAN-DUPLICATE-FILE",
                             [f["rule_id"] for f in json.loads(distinct.stdout)["findings"]])
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_cli_multi_file_order_check(self):
        with tempfile.TemporaryDirectory() as directory:
            second = Path(directory) / "V2__second.sql"
            first = Path(directory) / "V1__first.sql"
            second.write_text("SELECT 1", encoding="utf-8")
            first.write_text("SELECT 2", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(second), str(first)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn("PLAN-OUT-OF-ORDER", result.stdout)

    def test_cli_missing_file_returns_readable_error(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "missing.sql"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("not found", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_cli_rejects_output_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            sql = Path(directory) / "V1__x.sql"
            target = Path(directory) / "real.txt"
            link = Path(directory) / "link.txt"
            sql.write_text("SELECT 1", encoding="utf-8")
            target.write_text("original", encoding="utf-8")
            link.symlink_to(target)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(sql), "--output", str(link)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(target.read_text(), "original")

    def test_cli_never_overwrites_a_migration_with_its_report(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "V1__first.sql"
            second = Path(directory) / "V2__second.sql"
            original = b"DROP TABLE users;"
            first.write_text("SELECT 1", encoding="utf-8")
            second.write_bytes(original)
            alias = Path(directory) / "alias.sql"
            alias.hardlink_to(second)
            for destination in (second, second.parent / "." / second.name, alias):
                with self.subTest(destination=destination):
                    second.write_bytes(original)
                    result = subprocess.run(
                        [sys.executable, str(SCRIPT), str(first), str(second),
                         "--output", str(destination)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("migration input", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(second.read_bytes(), original)

    def test_cli_rejects_broken_output_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            sql = Path(directory) / "V1__x.sql"
            target = Path(directory) / "missing.txt"
            link = Path(directory) / "link.txt"
            sql.write_text("SELECT 1", encoding="utf-8")
            link.symlink_to(target)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(sql), "--output", str(link)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(target.exists())
            self.assertTrue(link.is_symlink())


if __name__ == "__main__":
    unittest.main()
