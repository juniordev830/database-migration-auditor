"""An unsuccessful report publication must leave the previous report intact."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from advanced_audit import main


class ReportPublishTests(unittest.TestCase):
    def test_replace_failure_preserves_previous_report_and_removes_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            migration = folder / "V1__fictional.sql"
            migration.write_text("CREATE TABLE demo (id int);", encoding="utf-8")
            destination = folder / "report.json"
            previous = b'{"previous": true}\n'
            destination.write_bytes(previous)
            error = StringIO()

            def reject_replace(staged, requested):
                self.assertEqual(Path(staged).parent, folder)
                self.assertEqual(Path(requested), destination)
                self.assertEqual(destination.read_bytes(), previous)
                self.assertNotEqual(Path(staged).read_bytes(), previous)
                raise OSError("simulated publication failure")

            with patch("os.replace", side_effect=reject_replace) as replace:
                with redirect_stderr(error), self.assertRaises(SystemExit) as stopped:
                    main([str(migration), "--output", str(destination)])
                replace.assert_called_once()
            self.assertEqual(stopped.exception.code, 2)
            self.assertIn("simulated publication failure", error.getvalue())
            self.assertEqual(destination.read_bytes(), previous)
            self.assertEqual(set(folder.iterdir()), {migration, destination})

    def test_sync_failure_does_not_publish_or_leave_a_partial_file(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            migration = folder / "V1__fictional.sql"
            migration.write_text("CREATE TABLE demo (id int);", encoding="utf-8")
            destination = folder / "report.json"
            with (patch("os.fsync", side_effect=OSError("simulated write failure")),
                  patch("os.replace") as replace,
                  redirect_stderr(StringIO()),
                  self.assertRaises(SystemExit) as stopped):
                main([str(migration), "--output", str(destination)])
            self.assertEqual(stopped.exception.code, 2)
            replace.assert_not_called()
            self.assertFalse(destination.exists())
            self.assertEqual(set(folder.iterdir()), {migration})
