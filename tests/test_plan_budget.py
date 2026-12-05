"""Normal byte-boundary and terminal contract tests on tiny fixture files."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from migration_plan import MAX_PLAN_BYTES, load_migrations

ROOT = Path(__file__).resolve().parents[1]


class PlanBudgetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.first = self.directory / "V1__a.sql"
        self.second = self.directory / "V2__b.sql"
        self.first.write_bytes(b"SELECT 1;")
        self.second.write_bytes("\ufeff-- Ação\nSELECT 2;".encode("utf-8"))
        self.paths = [str(self.first), str(self.second)]
        self.size = sum(p.stat().st_size for p in (self.first, self.second))

    def test_exact_budget_counts_bom_and_multibyte_text(self):
        loaded = load_migrations(self.paths, max_total_bytes=self.size)
        self.assertEqual(loaded[1].sql, "-- Ação\nSELECT 2;")
        with self.assertRaisesRegex(ValueError, "total size limit"):
            load_migrations(self.paths, max_total_bytes=self.size - 1)

    def test_zero_remaining_allows_empty_sql_file(self):
        empty = self.directory / "V3__empty.sql"
        empty.touch()
        self.assertEqual(load_migrations(self.paths + [str(empty)],
                                         max_total_bytes=self.size)[-1].sql, "")

    def test_per_file_limit_remains_independent(self):
        with self.assertRaisesRegex(ValueError, "migration exceeds size limit"):
            load_migrations(self.paths, max_bytes=8, max_total_bytes=self.size)

    def test_invalid_total_limits(self):
        for limit in (0, -1, True, 3.3, "100", MAX_PLAN_BYTES + 1):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "invalid total size limit"):
                load_migrations(self.paths, max_total_bytes=limit)

    def test_cli_over_budget_preserves_prior_output(self):
        report = self.directory / "relatorio.json"
        report.write_bytes(b"previous report")
        command = [sys.executable, str(ROOT / "advanced_audit.py"),
                   *self.paths, "--output", str(report), "--max-total-bytes"]
        result = subprocess.run(command + [str(self.size - 1)], capture_output=True, text=True,
                                timeout=10)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("total size limit", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(report.read_bytes(), b"previous report")
        success = subprocess.run(command + [str(self.size)], capture_output=True, text=True,
                                 timeout=10)
        self.assertEqual(success.returncode, 0, success.stderr)
        self.assertIsInstance(json.loads(report.read_text(encoding="utf-8"))["findings"], list)
