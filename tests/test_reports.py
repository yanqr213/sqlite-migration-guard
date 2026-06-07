import tempfile
import unittest
from pathlib import Path

from sqlite_migration_guard.core import MigrationGuard
from sqlite_migration_guard.reports import render_plan_markdown, render_results_markdown, write_json


class ReportTests(unittest.TestCase):
    def test_write_json_returns_and_writes_sorted_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            text = write_json({"b": 1, "a": 2}, output)
            self.assertTrue(text.startswith("{\n  \"a\""))
            self.assertEqual(output.read_text(encoding="utf-8"), text)

    def test_plan_markdown_renders_empty_pending_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            migrations = root / "migrations"
            migrations.mkdir()
            guard = MigrationGuard(root / "db.sqlite", migrations)
            markdown = render_plan_markdown(guard.plan())
            self.assertIn("No pending migrations", markdown)
            self.assertIn("No drift detected", markdown)

    def test_results_markdown_renders_no_selection(self):
        markdown = render_results_markdown([])
        self.assertIn("No migrations selected", markdown)


if __name__ == "__main__":
    unittest.main()
