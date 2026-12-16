import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'audit.py'


class AuditCliTests(unittest.TestCase):
    def test_default_json_and_thresholds(self):
        with tempfile.TemporaryDirectory() as directory:
            migration = Path(directory) / 'migration.sql'
            migration.write_text('CREATE TABLE users (id int); UPDATE users SET id=2 WHERE id=1;', encoding='utf-8')
            default = subprocess.run([sys.executable, str(SCRIPT), str(migration)], capture_output=True, text=True)
            self.assertEqual(default.returncode, 0)
            self.assertEqual(json.loads(default.stdout)['high_risk'], 0)
            strict = subprocess.run([sys.executable, str(SCRIPT), str(migration), '--fail-on', 'medium', '--format', 'summary'], capture_output=True, text=True)
            self.assertEqual(strict.returncode, 2)
            self.assertIn('Medium: 1', strict.stdout)
            self.assertIn('Low: 1', strict.stdout)

    def test_sarif_format_contains_findings(self):
        with tempfile.TemporaryDirectory() as directory:
            migration = Path(directory) / 'migration.sql'
            migration.write_text('DROP TABLE users;', encoding='utf-8')
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(migration), '--format', 'sarif'],
                capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 2)
            report = json.loads(result.stdout)
            self.assertEqual(report['version'], '2.1.0')
            self.assertEqual(report['runs'][0]['results'][0]['level'], 'error')

    def test_none_does_not_fail_on_high_risk(self):
        with tempfile.TemporaryDirectory() as directory:
            migration = Path(directory) / 'migration.sql'
            migration.write_text('DROP TABLE users;', encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), str(migration), '--fail-on', 'none'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)['high_risk'], 1)

    def test_counts_share_only_totals_without_changing_exit_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'privado.sql'
            path.write_text('DROP TABLE tabela_ficticia;', encoding='utf-8')
            command = [sys.executable, str(SCRIPT), str(path), '--format', 'counts']
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout), {
                'version': 1, 'total': 1, 'counts': {'high': 1, 'medium': 0, 'low': 0},
            })
            self.assertNotIn('tabela_ficticia', result.stdout)
            self.assertNotIn('privado.sql', result.stdout)
            quiet = subprocess.run([*command, '--fail-on', 'none'], capture_output=True, text=True)
            self.assertEqual(quiet.returncode, 0)
            self.assertEqual(quiet.stdout, result.stdout)

    def test_report_min_severity_filters_every_format_but_not_exit_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            migration = Path(directory) / 'migration.sql'
            migration.write_text('CREATE TABLE demo (id int); SELECT 1;', encoding='utf-8')
            command = [sys.executable, str(SCRIPT), str(migration),
                       '--report-min-severity', 'medium', '--fail-on', 'low']
            for format in ('json', 'counts', 'summary', 'sarif'):
                with self.subTest(format=format):
                    result = subprocess.run([*command, '--format', format],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stderr, '')
                    self.assertNotIn('CREATE TABLE', result.stdout)
                    if format == 'json':
                        self.assertEqual([f['severity'] for f in json.loads(result.stdout)['findings']],
                                         ['medium'])
                    elif format == 'counts':
                        self.assertEqual(json.loads(result.stdout), {
                            'version': 1, 'total': 1, 'counts': {'high': 0, 'medium': 1, 'low': 0},
                        })
                    elif format == 'summary':
                        self.assertIn('Total: 1 | High: 0 | Medium: 1 | Low: 0', result.stdout)
                    else:
                        entries = json.loads(result.stdout)['runs'][0]['results']
                        self.assertEqual([f['level'] for f in entries], ['warning'])

    def test_missing_file_gives_a_readable_error(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / 'missing.sql'
            result = subprocess.run([sys.executable, str(SCRIPT), str(missing)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('cannot read migration file', result.stderr)
            self.assertNotIn('Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()
