import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InputSafetyTests(unittest.TestCase):
    def run_audit(self, name, *args):
        return subprocess.run([sys.executable, str(ROOT / name), *map(str, args)],
                              capture_output=True, text=True, timeout=2)

    def test_aggregated_diagnostics_omit_private_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "PRIVATE_SYNTHETIC.sql"
            for name, formats in (("audit.py", ("counts",)),
                                  ("advanced_audit.py", ("counts", "rule-counts"))):
                for fmt in formats:
                    with self.subTest(name=name, fmt=fmt):
                        result = self.run_audit(name, missing, "--format", fmt)
                        self.assertEqual(result.returncode, 2)
                        self.assertNotIn("PRIVATE_SYNTHETIC", result.stderr)
                        self.assertFalse(result.stdout)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX FIFO")
    def test_nonregular_inputs_never_block(self):
        with tempfile.TemporaryDirectory() as folder:
            fifo = Path(folder) / "pipe.sql"
            os.mkfifo(fifo)
            for name in ("audit.py", "advanced_audit.py"):
                with self.subTest(name=name):
                    result = self.run_audit(name, fifo)
                    self.assertEqual(result.returncode, 2)
                    self.assertFalse(result.stdout)
                    self.assertNotIn("Traceback", result.stderr)

    def test_aggregated_output_failure_omits_private_path(self):
        with tempfile.TemporaryDirectory() as folder:
            migration = Path(folder) / "V1__synthetic.sql"
            migration.write_text("SELECT 1;", encoding="utf-8")
            destination = Path(folder) / "PRIVATE_SYNTHETIC" / "report.json"
            result = self.run_audit("advanced_audit.py", migration, "--format",
                                    "counts", "--output", destination)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("PRIVATE_SYNTHETIC", result.stderr)
            self.assertFalse(destination.exists())
