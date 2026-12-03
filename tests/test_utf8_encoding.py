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
