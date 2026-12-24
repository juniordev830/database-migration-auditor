"""Validate a clean extraction and both genuine CLI entry points."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tools.package_candidate import build, FILES


class CandidateTests(unittest.TestCase):
    def test_reproducible_archive_and_isolated_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            a, b = root / "a.zip", root / "b.zip"
            checksum = build(a)
            self.assertEqual(checksum, build(b))
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(FileExistsError):
                build(a)
            extracted = root / "clean"
            with zipfile.ZipFile(a) as package:
                self.assertIsNone(package.testzip())
                self.assertEqual(set(package.namelist()), set(FILES) | {"MANIFEST.json"})
                manifest = json.loads(package.read("MANIFEST.json"))
                self.assertEqual(set(manifest["sha256"]), set(FILES))
                for name, digest in manifest["sha256"].items():
                    self.assertEqual(hashlib.sha256(package.read(name)).hexdigest(), digest)
                package.extractall(extracted)
            sql = root / "V1__fictional.sql"
            sql.write_bytes(b"CREATE TABLE example (id int); DROP TABLE synthetic_private;")
            original = sql.read_bytes()
            for script, fmt in (("audit.py", "counts"), ("advanced_audit.py", "rule-counts")):
                result = subprocess.run([sys.executable, script, str(sql), "--format", fmt],
                                        cwd=extracted, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(json.loads(result.stdout)["counts"]["high"], 1)
                self.assertNotIn("synthetic_private", result.stdout + result.stderr)
                self.assertEqual(sql.read_bytes(), original)
            print(f"Candidate: {a.stat().st_size} bytes SHA256 {checksum}")
