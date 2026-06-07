import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.migrations = self.root / "migrations"
        self.migrations.mkdir()
        self.db = self.root / "app.sqlite"
        (self.migrations / "001__create_users.sql").write_text("CREATE TABLE users(id INTEGER PRIMARY KEY);\n", encoding="utf-8")
        (self.migrations / "002__create_posts.sql").write_text("CREATE TABLE posts(id INTEGER PRIMARY KEY, user_id INTEGER);\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "sqlite_migration_guard",
                "--db",
                str(self.db),
                "--migrations",
                str(self.migrations),
                *args,
            ],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_plan_json_exit_zero_for_clean_pending(self):
        result = self.run_cli("plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["pending"]), 2)

    def test_plan_markdown_includes_pending_table(self):
        result = self.run_cli("--format", "markdown", "plan")
        self.assertEqual(result.returncode, 0)
        self.assertIn("| 001 | create_users | apply |", result.stdout)

    def test_apply_json_creates_applied_rows(self):
        result = self.run_cli("apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["results"][0]["applied"])
        followup = self.run_cli("plan")
        self.assertEqual(json.loads(followup.stdout)["pending"], [])

    def test_apply_dry_run_returns_false_applied(self):
        result = self.run_cli("apply", "--dry-run")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertFalse(data["results"][0]["applied"])

    def test_apply_limit_from_cli(self):
        result = self.run_cli("apply", "--limit", "1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(json.loads(result.stdout)["results"]), 1)
        self.assertEqual(len(json.loads(self.run_cli("plan").stdout)["pending"]), 1)

    def test_snapshot_writes_output_file(self):
        self.run_cli("apply")
        output = self.root / "snapshot.json"
        result = self.run_cli("snapshot", "--output", str(output))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("objects", json.loads(output.read_text(encoding="utf-8")))

    def test_drift_exit_two_when_object_added(self):
        self.run_cli("apply")
        snapshot = self.root / "snapshot.json"
        self.run_cli("snapshot", "--output", str(snapshot))
        extra = self.root / "extra.sql"
        extra.write_text("CREATE TABLE extra(id INTEGER);", encoding="utf-8")
        import sqlite3

        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute(extra.read_text(encoding="utf-8"))
            conn.commit()
        result = self.run_cli("drift", "--baseline", str(snapshot))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["findings"][0]["code"], "new-object")

    def test_drift_markdown_no_findings_exit_zero(self):
        self.run_cli("apply")
        snapshot = self.root / "snapshot.json"
        self.run_cli("snapshot", "--output", str(snapshot))
        result = self.run_cli("--format", "markdown", "drift", "--baseline", str(snapshot))
        self.assertEqual(result.returncode, 0)
        self.assertIn("No schema drift", result.stdout)

    def test_invalid_migrations_dir_returns_error(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "sqlite_migration_guard",
                "--db",
                str(self.db),
                "--migrations",
                str(self.root / "missing"),
                "plan",
            ],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
