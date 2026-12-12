import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = "CREATE TABLE exemplo (rotulo text);\n"


class Utf8EncodingTests(unittest.TestCase):
    def test_both_clis_produce_the_same_report_with_and_without_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            migration = Path(directory) / "V1__exemplo.sql"
            for script in ("audit.py", "advanced_audit.py"):
                with self.subTest(script=script):
                    command = [sys.executable, str(ROOT / script), str(migration)]
                    migration.write_text(EXAMPLE, encoding="utf-8")
                    standard = subprocess.run(command, capture_output=True, text=True, timeout=10)
                    migration.write_text(EXAMPLE, encoding="utf-8-sig")
                    with_bom = subprocess.run(command, capture_output=True, text=True, timeout=10)
                    self.assertEqual(standard.returncode, 0, standard.stderr)
                    self.assertEqual(with_bom.returncode, 0, with_bom.stderr)
                    self.assertEqual(with_bom.stdout, standard.stdout)

    def test_advanced_identifies_invalid_utf8_and_preserves_previous_report(self):
        with tempfile.TemporaryDirectory() as directory:
            valid = Path(directory) / "V1__valid.sql"
            invalid = Path(directory) / "V2__invalid.sql"
            destination = Path(directory) / "report.json"
            valid.write_text(EXAMPLE, encoding="utf-8")
            invalid.write_bytes(b"-- example \xff\nSELECT 1;")
            previous_report = b'{"previous": true}\n'
            destination.write_bytes(previous_report)
            result = subprocess.run(
                [sys.executable, str(ROOT / "advanced_audit.py"), str(valid), str(invalid),
                 "--output", str(destination)],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn(str(invalid), result.stderr)
            self.assertIn("invalid UTF-8", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(destination.read_bytes(), previous_report)

    def test_advanced_report_bytes_are_independent_of_terminal_encoding(self):
        with tempfile.TemporaryDirectory() as directory:
            migration = Path(directory) / "V1__café.sql"
            migration.write_text(EXAMPLE, encoding="utf-8")
            destination = Path(directory) / "report"
            env = {**os.environ, "PYTHONIOENCODING": "ascii"}
            for format_name in ("json", "sarif", "csv", "markdown", "summary", "counts", "rule-counts"):
                with self.subTest(format=format_name):
                    command = [sys.executable, str(ROOT / "advanced_audit.py"), str(migration),
                               "--format", format_name, "--fail-on", "low"]
                    standard = subprocess.run(command, env=env, capture_output=True, timeout=10)
                    saved = subprocess.run(command + ["--output", str(destination)],
                                           env=env, capture_output=True, timeout=10)
                    self.assertEqual(standard.returncode, 2)
                    self.assertEqual(saved.returncode, 2)
                    self.assertEqual(standard.stderr, b"")
                    self.assertEqual(saved.stderr, b"")
                    self.assertEqual(standard.stdout, destination.read_bytes())
                    self.assertFalse(standard.stdout.startswith(b"\xef\xbb\xbf"))
                    report = standard.stdout.decode("utf-8")
                    if format_name in ("json", "csv", "markdown", "summary"):
                        self.assertIn("café.sql", report)
                    if format_name == "csv":
                        self.assertTrue(standard.stdout.endswith(b"\r\n"))
                        self.assertNotIn(b"\r\r\n", standard.stdout)
