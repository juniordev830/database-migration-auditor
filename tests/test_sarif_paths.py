import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]


class SarifPathsTest(unittest.TestCase):
    def read_sarif(self, script, folder, source):
        result = subprocess.run(
            [sys.executable, str(ROOT / script), str(source), "--format", "sarif"],
            cwd=folder, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        return report["runs"][0]["results"][0]["locations"][0]["physicalLocation"]

    def test_relative_and_absolute_sql_paths_resolve_in_both_cli_reports(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            relative = Path("pasta fictícia") / "V1__esboço #10%.sql"
            absolute = folder / relative
            absolute.parent.mkdir()
            absolute.write_text("\nCREATE TABLE itens_teste (id INTEGER);\n", encoding="utf-8")
            for script in ("audit.py", "advanced_audit.py"):
                with self.subTest(script=script, path="relative"):
                    location = self.read_sarif(script, folder, relative)
                    uri = location["artifactLocation"]["uri"]
                    parsed = urlsplit(uri)
                    self.assertEqual((parsed.scheme, parsed.netloc, parsed.query, parsed.fragment),
                                     ("", "", "", ""))
                    self.assertEqual(unquote(parsed.path), relative.as_posix())
                    self.assertIn("%23", uri)
                    self.assertIn("%25", uri)
                    self.assertIn("%20", uri)
                    self.assertEqual(location["region"]["startLine"], 2)
                with self.subTest(script=script, path="absolute"):
                    location = self.read_sarif(script, folder, absolute)
                    self.assertEqual(location["artifactLocation"]["uri"], absolute.as_uri())
                    self.assertEqual(location["region"]["startLine"], 2)
